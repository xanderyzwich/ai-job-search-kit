#!/usr/bin/env python3
"""Split a sweep's postings into scoring batches, draw the overlap sample, and compare the two scorers' rankings.

    score_batches.py plan  <sweep_id> [--postings FILE] [--cache DIR] [--gate FILE] [--size N]
    score_batches.py check <sweep_id>

PLAN, before scoring. Two rules that were once only written down, done here so they cannot be skipped
quietly (`framework/skills/agent-contracts.md`, "Dispatching"):
  - batches are interleaved: each employer's postings are dealt across the batches like cards, so one
    employer's boilerplate requirements cannot fill a batch and skew it;
  - about one posting in ten also goes to a second scorer. Disjoint batches cannot show that two
    scorers disagree, or that the formula misleads all of them the same way.
FILE is a JSON list or a CSV with `company` and `file` on every row, and `id` where the file's name is
not to be the id. The default is `private/run/<sweep_id>/fetch_index.json`, which ats_fetch_postings.py
wrote. DIR is where the files are (default: the `jd_cache` folder beside FILE if there is one, else
FILE's own folder). --gate names a JSON list with `url` and `result`; a posting whose result is `fail`
is left out. The batch size comes from the `score` agent record unless --size says otherwise.
Run it once per chunk of a sweep: postings already planned are left alone and the sample keeps to one
in ten of the whole sweep.

It writes `score_plan.json` and one file per agent in `batches/`. Each names the postings to read and
the folder to write to: `scores/` for a first score, `scores_overlap/` for the sample. (The second and third
scores of postings near the bar are another step, in `scores_second/` and `scores_third/`.) Give every batch
file to a NEW agent, so no agent scores a posting twice and none has seen the first score.

CHECK, after scoring. For each sampled posting it finds the place the first score gives it among the
sweep's postings and the place the second would, and compares the places, not the raw scores. A move of
more than LARGE_MOVE of the list is reported. That is a question for the owner about a rule or the
formula, not a correction: no score is changed. It writes `overlap_check.json`, which `sweep.py end`
looks for, and exits 1 while any first or second score is missing.
"""
import argparse
import csv
import json
import math
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

import fit_score

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_ONE_IN = 10
LARGE_MOVE = 0.20          # share of the list a posting may move before it is worth a look
DEFAULT_SIZE = 20


def run_dir(sweep_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", sweep_id):
        sys.exit(f"Not a sweep id: {sweep_id!r}")
    folder = ROOT / "private" / "run" / sweep_id
    if not folder.is_dir():
        sys.exit(f"No folder {folder}. Is the sweep id right?")
    return folder


def record_limit(key, default=None):
    """A number from the `score` agent record; the instance's overlay wins."""
    for path in (ROOT / "private/agents/score.yml", ROOT / "framework/agents/score.yml"):
        if path.exists():
            m = re.search(rf"^{key}:\s*(\d+)", path.read_text(encoding="utf-8"), re.M)
            if m:
                return int(m.group(1))
    return default


def read_postings(path):
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        sys.exit(f"{path} is not a list of postings.")
    return rows


def shown(path):
    """The path as an agent working from the repository root would name it."""
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def load_postings(path, cache, gate):
    """-> [{id, company, file}], with every problem reported at once."""
    failed = set()
    if gate:
        failed = {g.get("url") for g in read_postings(gate) if g.get("result") == "fail"} - {None, ""}
    out, bad, ids, dropped = [], [], set(), 0
    for n, r in enumerate(read_postings(path), 1):
        if r.get("url") in failed:
            dropped += 1
            continue
        company, name = str(r.get("company") or "").strip(), str(r.get("file") or "").strip()
        pid = str(r.get("id") or "").strip() or Path(name).stem
        if not company or not name:
            bad.append(f"entry {n}: no {'company' if not company else 'file'}")
        elif not re.fullmatch(r"[^/\\]+", pid) or pid in (".", ".."):
            bad.append(f"entry {n}: the id {pid!r} cannot be a file name")
        elif pid in ids:
            bad.append(f"entry {n}: the id {pid!r} is used twice")
        elif not (cache / name).is_file():
            bad.append(f"entry {n}: no file {cache / name}")
        ids.add(pid)
        out.append({"id": pid, "company": company, "file": shown(cache / name)})
    if bad:
        sys.exit("Nothing planned.\n  " + "\n  ".join(bad[:20]) + (f"\n  and {len(bad) - 20} more" if len(bad) > 20 else ""))
    return out, dropped


def interleave(postings, size):
    """Deal the postings into batches of at most `size`, an employer at a time, so each is spread evenly."""
    if not postings:
        return []
    by_company = defaultdict(list)
    for p in postings:
        by_company[" ".join(p["company"].lower().split())].append(p)
    dealt = [p for _, group in sorted(by_company.items(), key=lambda kv: (-len(kv[1]), kv[0])) for p in group]
    count = math.ceil(len(dealt) / size)
    return [dealt[i::count] for i in range(count)]


def cmd_plan(a):
    folder = run_dir(a.sweep_id)
    path = a.postings or folder / "fetch_index.json"
    if not path.exists():
        sys.exit(f"No {path}. Name the list of postings with --postings.")
    cache = a.cache or (path.parent / "jd_cache" if (path.parent / "jd_cache").is_dir() else path.parent)
    size = a.size if a.size is not None else record_limit("batch_size", DEFAULT_SIZE)
    if size < 1:
        sys.exit("--size must be at least 1.")
    postings, dropped = load_postings(path, cache, a.gate)
    plan_path = folder / "score_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {"sweep_id": a.sweep_id, "chunks": []}
    planned = {i for c in plan["chunks"] for i in c["ids"]}
    sampled = {i for c in plan["chunks"] for i in c["sample"]}
    new = [p for p in postings if p["id"] not in planned]
    if dropped:
        print(f"{dropped} left out: failed the gate")
    if not new:
        print("Nothing new to plan.")
        return 0
    want = max(0, math.ceil((len(planned) + len(new)) / SAMPLE_ONE_IN) - len(sampled))
    chunk = len(plan["chunks"]) + 1
    # Seeded by the sweep and chunk: the same plan can be drawn again, and nobody picks the sample.
    sample = random.Random(f"{a.sweep_id}:{chunk}").sample(sorted(new, key=lambda p: p["id"]), min(want, len(new)))
    batch_dir = folder / "batches"
    for name in ("batches", "scores", "scores_overlap"):
        (folder / name).mkdir(exist_ok=True)
    files = []
    for group, target in ((new, "scores"), (sample, "scores_overlap")):
        for batch in interleave(group, size):
            f = batch_dir / f"{chunk:02d}-{len(files) + 1:02d}.json"
            f.write_text(json.dumps({"write_to": shown(folder / target), "postings": batch}, indent=1, ensure_ascii=False), encoding="utf-8")
            files.append((f, len(batch), target))
    plan["chunks"].append({"ids": [p["id"] for p in new], "sample": [p["id"] for p in sample],
                           "batches": [f.name for f, _, _ in files]})
    plan_path.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(new)} postings from {len({p['company'].lower() for p in new})} employers; {len(sample)} also go to a second scorer")
    for f, n, target in files:
        print(f"  {shown(f)}  {n} postings -> {target}/")
    limit = record_limit("max_parallel")
    if limit and len(files) > limit:
        print(f"{len(files)} batches; run at most {limit} agents at once")
    print("Give each file to a NEW agent. After scoring: score_batches.py check " + a.sweep_id)
    return 0


def load_scores(folder):
    """-> {id: record} from a folder of score files, each one record or a list of them."""
    out = {}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            print(f"  not readable, counted as missing: {shown(path)}")
            continue
        if isinstance(data, dict):
            out[path.stem] = data
        else:
            out.update({str(r["id"]): r for r in data if isinstance(r, dict) and r.get("id")})
    return out


def score_of(record):
    return fit_score.score_row(record)["rank_score"]


def place(score, others):
    """How many of `others` rank above `score`; a tie counts half."""
    return sum(1.0 if o > score else 0.5 if o == score else 0.0 for o in others)


def cmd_check(a):
    folder = run_dir(a.sweep_id)
    plan_path = folder / "score_plan.json"
    if not plan_path.exists():
        sys.exit("OVERLAP SAMPLE NOT DRAWN: this sweep has no score_plan.json, so its batches were not made by"
                 " `score_batches.py plan`\nand nothing shows whether two scorers would agree.")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    ids = [i for c in plan["chunks"] for i in c["ids"]]
    sample = [i for c in plan["chunks"] for i in c["sample"]]
    first, second = load_scores(folder / "scores"), load_scores(folder / "scores_overlap")
    no_first = [i for i in ids if i not in first]
    no_second = [i for i in sample if i not in second]
    scores = {i: s for i in ids if i in first and (s := score_of(first[i])) is not None}
    rows, unscored = [], []
    for i in sample:
        if i not in first or i not in second:
            continue
        one, two = scores.get(i), score_of(second[i])
        name = f"{first[i].get('company', '')}: {first[i].get('title') or first[i].get('role') or i}"
        if one is None or two is None:
            if one is not two:
                unscored.append(name)
            continue
        others = [s for j, s in scores.items() if j != i]
        p1, p2 = place(one, others), place(two, others)
        move = abs(p2 - p1) / len(others) if others else 0.0
        rows.append({"id": i, "name": name, "first": one, "second": two, "first_place": p1 + 1, "second_place": p2 + 1,
                     "moved": round(move, 3), "large": move > LARGE_MOVE,
                     "crosses_bar": (one >= fit_score.BAR) != (two >= fit_score.BAR)})
    complete = not no_first and not no_second
    (folder / "overlap_check.json").write_text(json.dumps(
        {"sweep_id": a.sweep_id, "complete": complete, "sampled": len(sample), "no_first_score": no_first,
         "no_second_score": no_second, "one_scorer_gave_no_score": unscored, "compared": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    if no_second:
        print(f"OVERLAP SAMPLE INCOMPLETE: {len(no_second)} of {len(sample)} have no second score: {', '.join(no_second[:10])}")
    if no_first:
        print(f"{len(no_first)} of {len(ids)} planned postings have no first score: {', '.join(no_first[:10])}")
    for r in sorted(rows, key=lambda r: -r["moved"]):
        print(f"{'LARGE' if r['large'] else 'ok   '}  place {r['first_place']:g} -> {r['second_place']:g} of {len(scores)}"
              f"   score {r['first']:g} -> {r['second']:g}{'   CROSSES THE BAR' if r['crosses_bar'] else ''}   {r['name'][:70]}")
    for name in unscored:
        print(f"LARGE  one scorer gave a score and the other none: {name[:70]}")
    if rows:
        shift = sum(r["second"] - r["first"] for r in rows) / len(rows)
        print(f"{len(rows)} compared; {sum(r['large'] for r in rows)} moved more than {LARGE_MOVE:.0%} of the list;"
              f" the second score was {shift:+.1f} points on average")
    if unscored or any(r["large"] for r in rows):
        print("Tell the owner about each LARGE one: it may be a rule or formula defect. Change no score because of it.")
    return 0 if complete else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan")
    s.add_argument("sweep_id")
    s.add_argument("--postings", type=Path)
    s.add_argument("--cache", type=Path)
    s.add_argument("--gate", type=Path)
    s.add_argument("--size", type=int)
    s.set_defaults(fn=cmd_plan)
    c = sub.add_parser("check")
    c.add_argument("sweep_id")
    c.set_defaults(fn=cmd_check)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
