#!/usr/bin/env python3
"""Tests for run_evals.py, against a stand-in `claude` that costs nothing."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_evals as E

STUB = """#!/usr/bin/env python3
import json, os, sys
# Answers each message as it arrives, like the real CLI: the runner waits for a result before the next turn.
if os.environ.get("STUB_DIE"):
    sys.exit("Not logged in")
answered = 0
for line in sys.stdin:
    if not line.strip():
        continue
    answered += 1
    if os.environ.get("STUB_STOP_AFTER") and answered > int(os.environ["STUB_STOP_AFTER"]):
        sys.exit("stub stopped early")
    m = json.loads(line)["message"]["content"]
    if m == "Do the thing." and os.environ["CONTEXT_HOOKS"] == "on":
        print(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"file_path": os.getcwd() + "/framework/skills/a.md"}}]}}), flush=True)
    print(json.dumps({"type": "result", "is_error": False, "total_cost_usd": 0.01}), flush=True)
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def case(root, name, route):
    d = root / "framework" / "dev" / "evals" / name
    write(d / "prompt.md", "---\ntags: [routing]\n---\n\nDo the thing.\n")
    write(d / "route.yaml", route)
    return d


def main():
    failures = []

    def check(label, got, want):
        if got != want:
            failures.append(f"{label}: got {got!r}, want {want!r}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        write(root / "framework" / "skills" / "a.md", "# a\n")
        case(root, "hit", "expect: [framework/skills/a.md]\nsplit: train\n")
        case(root, "near-miss", "avoid: [framework/skills/a.md]\nsplit: test\n")
        stub = root / "claude"
        write(stub, STUB)
        stub.chmod(0o755)
        cases = E.find_cases(root, "all")
        check("cases found without private/", [c["name"] for c in cases], ["hit", "near-miss"])
        check("frontmatter stripped", cases[0]["prompt"], "Do the thing.")
        check("start is the probe alone", len(E.turns(cases[0], "start")), 1)
        check("turn 5 puts the probe fifth", len(E.turns(cases[0], "5")), 5)
        check("compact precedes the probe", E.turns(cases[0], "compact")[-2], "/compact")
        argv = ["--root", str(root), "--claude", str(stub), "--runs", "1",
                "--distance", "start,3", "--out", str(root / "out")]
        check("complete run exits 0", E.main(argv), 0)
        report = json.loads(next((root / "out").glob("*.json")).read_text())
        by = {(r["case"], r["arm"], r["distance"]): r["status"] for r in report["rows"]}
        check("hooks on reads the skill", by[("hit", "on", "3")], "pass")
        check("hooks off does not", by[("hit", "off", "3")], "fail")
        check("near miss fails when loaded", by[("near-miss", "on", "start")], "fail")
        check("path made relative", report["rows"][-1]["reads"] in ([], ["framework/skills/a.md"]), True)
        os.environ["STUB_DIE"] = "1"
        try:
            check("a dead CLI is not a pass or a fail", E.main(argv[:-1] + [str(root / "dead")]), 1)
        finally:
            del os.environ["STUB_DIE"]
        dead = json.loads(next((root / "dead").glob("*.json")).read_text())
        check("stops after three errors", [r["status"] for r in dead["rows"]], ["error"] * 3)
        os.environ["STUB_STOP_AFTER"] = "1"
        try:
            check("a session that stops early is an error, not a miss",
                  E.main(argv[:-1] + [str(root / "early")]), 1)
        finally:
            del os.environ["STUB_STOP_AFTER"]
        early = json.loads(next((root / "early").glob("*.json")).read_text())
        hit3 = next(r for r in early["rows"] if r["case"] == "hit" and r["arm"] == "off" and r["distance"] == "3")
        check("early stop is recorded as an error", hit3["status"], "error")
        check("early stop says how many turns answered",
              hit3.get("why", "").startswith("1 of 3 turns answered"), True)
        stale = case(root, "stale", "avoid: [framework/skills/gone.md]\nsplit: test\n")
        try:
            E.load_case(stale, root)
            check("a case naming a missing file is refused", False, True)
        except ValueError:
            pass
        block = case(root, "block", "expect:\n  - framework/skills/a.md\navoid: [framework/skills/a.md]\nsplit: test\n")
        try:
            E.load_case(block)
            check("a block-style list is refused, not read as empty", False, True)
        except ValueError:
            pass
        bad = case(root, "bad", "split: train\n")
        try:
            E.load_case(bad)
            check("a case that grades nothing is refused", False, True)
        except ValueError:
            pass
    for f in failures:
        print("FAIL", f)
    print("test_run_evals:", "OK" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
