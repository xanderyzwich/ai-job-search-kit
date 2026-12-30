#!/usr/bin/env python3
"""Measure whether a session loads the right skill: run the routing eval cases, hooks off vs on.

Each case is a folder in framework/dev/evals/ (public, synthetic) or private/dev/evals/
(instance). The runner starts a `claude -p` session, optionally pushes the probe
away from the start with filler turns or a compaction, sends the case's prompt,
and records which files the session read while answering it. Turns are sent one at a
time: each waits for the previous answer, and a session that hangs is killed at --timeout.
Layout and the grading rule: framework/dev/evals/README.md.

These are real model runs on the signed-in account. --dry-run prints the count.

    python3 framework/dev/scripts/run_evals.py --dry-run
    python3 framework/dev/scripts/run_evals.py --distance start,5 --runs 3 --max-usd 10
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ARMS = ("off", "on")
FILLER = "Unrelated check {n}: reply with the single word OK and use no tools."
BLOCKED = "Bash,Edit,Write,NotebookEdit,WebFetch,WebSearch,Agent,Task"


def inline_list(text, key):
    m = re.search(rf"^{key}:[ \t]*\[(.*?)\][ \t]*(?:#.*)?$", text, re.M)
    # A list written any other way must not read as empty: the case would pass unchecked.
    if not m and re.search(rf"^{key}:", text, re.M):
        raise ValueError(f"`{key}` must be an inline list, [a, b]")
    return [x.strip().strip("'\"") for x in m.group(1).split(",") if x.strip()] if m else []


def load_case(folder, root=None):
    route = (folder / "route.yaml").read_text(encoding="utf-8")
    prompt = (folder / "prompt.md").read_text(encoding="utf-8")
    prompt = re.sub(r"\A---\n.*?\n---\n", "", prompt, flags=re.S).strip()
    split = re.search(r"^split:\s*(train|test)\s*$", route, re.M)
    case = {"name": folder.name, "prompt": prompt, "expect": inline_list(route, "expect"),
            "avoid": inline_list(route, "avoid"), "split": split.group(1) if split else None}
    if not prompt or not case["split"] or not (case["expect"] or case["avoid"]):
        raise ValueError(f"{folder}: needs a prompt, a split, and expect or avoid")
    # A stale `avoid` path would otherwise pass without testing anything.
    missing = [p for p in case["expect"] + case["avoid"] if root and not (root / p).is_file()]
    if missing:
        raise ValueError(f"{folder}: names no such file: {', '.join(missing)}")
    return case


def find_cases(root, suite):
    dirs = {"public": [root / "framework" / "dev" / "evals"], "private": [root / "private" / "dev" / "evals"]}
    dirs["all"] = dirs["public"] + dirs["private"]
    return [load_case(p.parent, root) for d in dirs[suite] for p in sorted(d.glob("*/route.yaml"))]


def turns(case, distance):
    """The user messages for one run; the probe is always last."""
    if distance == "start":
        before = []
    elif distance == "compact":
        before = [FILLER.format(n=1), "/compact"]
    else:
        before = [FILLER.format(n=n) for n in range(1, int(distance))]
    return before + [case["prompt"]]


def _absorb(event, reads, root):
    """Fold one stream-json event into the current turn's reads; a `result` event ends the turn."""
    if event.get("type") == "assistant":
        for block in event.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Read":
                path = str(block.get("input", {}).get("file_path", ""))
                reads.append(os.path.normpath(path.replace(str(root) + os.sep, "")) if path else "")
        return None
    if event.get("type") == "result":
        return {"error": bool(event.get("is_error")), "subtype": event.get("subtype"),
                "usd": event.get("total_cost_usd") or 0, "reads": list(reads)}
    return None


def _events(lines):
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def read_turn(stream, root):
    """Read one turn from a live session: its reads and result, or None if the session ended first."""
    reads = []
    while True:
        line = stream.readline()
        if not line:
            return None
        result = next(_events([line]), None)
        if result is None:
            continue
        outcome = _absorb(result, reads, root)
        if outcome is not None:
            return outcome


def grade(case, reads):
    return all(p in reads for p in case["expect"]) and not any(p in reads for p in case["avoid"])


def run_one(args, case, arm, distance):
    """One session: send each turn only after the previous turn's result has arrived."""
    messages = turns(case, distance)
    command = [args.claude, "-p", "--input-format", "stream-json", "--output-format", "stream-json",
               "--verbose", "--model", args.model, "--disallowedTools", BLOCKED,
               "--allowedTools", "Read,Glob,Grep", "--strict-mcp-config"]
    env = dict(os.environ, CONTEXT_HOOKS=arm)
    results, timed_out = [], threading.Event()
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as errlog:
        proc = subprocess.Popen(command, cwd=args.root, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=errlog, text=True,
                                encoding="utf-8", errors="replace", bufsize=1)

        def expire():
            timed_out.set()
            proc.kill()

        timer = threading.Timer(args.timeout, expire)
        timer.start()
        try:
            for message in messages:
                feed = json.dumps({"type": "user", "message": {"role": "user", "content": message}}) + "\n"
                try:
                    proc.stdin.write(feed)
                    proc.stdin.flush()
                except (BrokenPipeError, OSError):
                    break
                turn = read_turn(proc.stdout, args.root)
                if turn is None:
                    break
                results.append(turn)
        finally:
            timer.cancel()
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        errlog.seek(0)
        stderr_lines = errlog.read().strip().splitlines()
    spent = results[-1]["usd"] if results else 0
    if timed_out.is_set():
        return {"status": "error", "why": f"timeout after {args.timeout}s, {len(results)} of {len(messages)} turns",
                "usd": spent, "reads": []}
    # A run that did not reach the probe's own result is not a miss: it is no measurement.
    if len(results) < len(messages):
        tail = f"; stderr: {stderr_lines[-1][:160]}" if stderr_lines else ""
        return {"status": "error", "why": f"{len(results)} of {len(messages)} turns answered{tail}",
                "usd": spent, "reads": []}
    if results[-1]["error"]:
        return {"status": "error", "why": f"probe turn ended with an error ({results[-1]['subtype']})",
                "usd": spent, "reads": []}
    reads = results[-1]["reads"]
    return {"status": "pass" if grade(case, reads) else "fail", "usd": spent, "reads": reads}


def summarise(rows):
    table = {}
    for r in rows:
        key = (r["arm"], r["distance"], r["split"])
        cell = table.setdefault(key, {"pass": 0, "fail": 0, "error": 0})
        cell[r["status"]] += 1
    return [dict(zip(("arm", "distance", "split"), k), **v) for k, v in sorted(table.items())]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--suite", choices=("public", "private", "all"), default="all")
    ap.add_argument("--case", help="only cases whose name contains this")
    ap.add_argument("--arms", default="off,on")
    ap.add_argument("--distance", default="start,5,50,compact")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--claude", default=shutil.which("claude") or "claude")
    ap.add_argument("--timeout", type=int, default=900, help="seconds per run")
    ap.add_argument("--max-usd", type=float, default=5.0, help="stop starting runs past this")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    args.root = args.root.resolve()
    arms = args.arms.split(",")
    distances = args.distance.split(",")
    if set(arms) - set(ARMS) or any(not (d in ("start", "compact") or d.isdigit() and int(d) > 0)
                                    for d in distances):
        ap.error("--arms is off,on; --distance is start, compact or a turn number")
    if args.runs < 1:
        ap.error("--runs must be at least 1")
    cases = [c for c in find_cases(args.root, args.suite) if not args.case or args.case in c["name"]]
    if not cases:
        ap.error("no cases found")
    # Repeats are the outer loop, so a spending cap cuts repeats before it cuts cases.
    plan = [(c, a, d, n) for n in range(args.runs) for c in cases for a in arms for d in distances]
    print(f"{len(cases)} case(s) x {len(arms)} arm(s) x {len(distances)} distance(s) x "
          f"{args.runs} run(s) = {len(plan)} session(s), stopping at ${args.max_usd:.2f}")
    if args.dry_run:
        return 0
    if not shutil.which(args.claude):
        ap.error(f"no such command: {args.claude}")
    private = args.root / "private"
    out = args.out or (private / "run" if private.is_dir() else Path(tempfile.gettempdir())) / "evals"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"routing-{datetime.now():%Y-%m-%d-%H%M%S}.json"
    rows, spent, errors_in_a_row = [], 0.0, 0
    for case, arm, distance, n in plan:
        if spent >= args.max_usd or errors_in_a_row >= 3:
            break
        r = run_one(args, case, arm, distance)
        spent += r["usd"]
        errors_in_a_row = errors_in_a_row + 1 if r["status"] == "error" else 0
        rows.append(dict(r, case=case["name"], split=case["split"], arm=arm, distance=distance, run=n))
        target.write_text(json.dumps({"model": args.model, "planned": len(plan), "rows": rows,
                                      "summary": summarise(rows)}, indent=1), encoding="utf-8")
        print(f"{r['status']:5} {case['name']} hooks={arm} at={distance}"
              + (f" ({r['why']})" if r["status"] == "error" else ""))
    for line in summarise(rows):
        print(line)
    complete = len(rows) == len(plan) and not any(r["status"] == "error" for r in rows)
    print(f"{len(rows)}/{len(plan)} run(s), ${spent:.2f}, {'complete' if complete else 'INCOMPLETE'}: {target}")
    return 0 if complete else 1


if __name__ == "__main__":
    sys.exit(main())
