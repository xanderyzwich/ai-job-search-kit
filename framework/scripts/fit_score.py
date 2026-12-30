#!/usr/bin/env python3
"""The one definition of how a scorer's judgements become numbers; run it over the score records before ranking.

A scoring agent decides WHICH requirements a candidate meets and what the job mostly IS. It does not
do the arithmetic. This module turns those judgements into the stored scores, so a constant lives in
one place and a tracker row can be re-scored from its own columns.

    fit_score.py scores.json [more.json ...] [--core core.json ...] [--out rows.csv]

Each input is one scorer record or a JSON list of them, using the tracker's column names (`hard_reqs`, `nice_reqs`,
`mgmt_reqs`, `core_work`). It prints one line per record and, with --out, writes the computed columns.

THE ITEMS. Every requirement is one item in a pipe-delimited cell, `+s:` or `-s:` (a skill, met or
missed) or `+b:` or `-b:` (a baseline: plain years, a degree, work authorization, "communicates well").
A third mark, `~s:` or `~b:`, is ADJACENT: close enough to transfer, counted at ITEM_ADJACENT of a met
item. A candidate who is a little short of a stated number of years, or who has worked beside a
technology without owning it, is neither a clean hit nor a clean miss, and a binary mark forced scorers
to disagree about which way to round. The instance's scoring terms file says which marks apply.
A baseline is something nearly every candidate meets and nearly every posting repeats, so it carries
BASELINE_WEIGHT of a skill and cannot lift a score on its own. Years tied to a domain are a skill.
A cell whose items carry no label is a row scored before labels existed: every item counts as a skill
(`is_labelled` is how a reader tells the two apart, and a bare integer is a legacy count, never a list).

THE REQUIRED SCORE. 100 * (met weight + K * PRIOR_REQUIRED) / (total weight + K). The prior is a few
imaginary items, scored at the pooled match rate, added to every list. A short list therefore moves
less than a long one: three items all met do not reach 100, and a list of twenty barely feels the
prior. No list at all scores 100 * PRIOR_REQUIRED, not 100 and not 0.

THE PREFERRED ADJUSTMENT. 50 * (shrunk preferred rate - PRIOR_PREFERRED), the same shrinkage toward the
pooled preferred match rate. It is positive above that rate and negative below it, and an empty list
adds exactly 0, so a posting that names no preferred items is neither rewarded nor penalised.

THE SET RULE. A second requirement set (management duties) scores like the required list. The score of
a row is the minimum over the sets present; a set the posting does not ask about is absent, not zero.

THE CORE-WORK SCORE. `core_work` holds the two or three kinds of work the job mostly consists of, as
`share:mark:work` items (shares sum to 100). Each is `met` (the candidate has done this work),
`adjacent` (close enough to transfer) or `missed`; the score is the share-weighted value, 0 to 100.
It catches the posting whose requirement list matches while the job is another kind of work.

THE RANK SCORE is the minimum of the scores present: required (with its preferred adjustment),
management, core. The bar is BAR. It ranks; it does not gate (CONTRACT: the score ranks, a gate is a
separate register).

THE CONSTANTS ARE DEFAULTS, NOT LAWS. They were set once, on one candidate's history, and the skill
`match-gap-scoring.md` says how to measure them again. Change them HERE and nowhere else.
"""
import csv
import json
import sys

K = 3                      # imaginary items in the prior
PRIOR_REQUIRED = 0.70      # pooled rate at which a candidate meets a required item
PRIOR_PREFERRED = 0.40     # pooled rate at which a candidate meets a preferred item
BASELINE_WEIGHT = 0.25     # a baseline item against a skill's 1
BAR = 80.0                 # the working bar on the rank score
MARK_VALUE = {"met": 1.0, "adjacent": 0.7, "missed": 0.0}
PREFERRED_SPAN = 50        # points a fully met, long preferred list adds or a fully missed one removes
ITEM_ADJACENT = MARK_VALUE["adjacent"]   # an adjacent item (`~`) counts what an adjacent core-work mark counts


def items(cell):
    """The items of a pipe-delimited cell as (value, kind) pairs; kind is 's' or 'b'.

    The value is 1.0 for met (`+`), ITEM_ADJACENT for adjacent (`~`) and 0.0 for missed (`-`).
    A bare integer is a legacy count and has no items. An unlabelled item is a skill."""
    out = []
    for raw in (cell or "").split("|"):
        raw = raw.strip()
        if not raw or raw[0] not in "+-~":
            continue
        kind = "b" if raw[1:3].lower() == "b:" else "s"
        out.append(({"+": 1.0, "~": ITEM_ADJACENT}.get(raw[0], 0.0), kind))
    return out


def is_labelled(cell):
    """True when any item carries an `s:` or `b:` label: the cell was written by the labelled method."""
    for raw in (cell or "").split("|"):
        raw = raw.strip()
        if raw[:1] in ("+", "-", "~") and raw[1:3].lower() in ("s:", "b:"):
            return True
    return False


def shrunk(its, prior):
    """Weighted met rate pulled toward `prior` by K imaginary items."""
    total = sum(1.0 if kind == "s" else BASELINE_WEIGHT for _, kind in its)
    got = sum(met * (1.0 if kind == "s" else BASELINE_WEIGHT) for met, kind in its)
    return (got + K * prior) / (total + K)


def required_score(cell):
    return 100 * shrunk(items(cell), PRIOR_REQUIRED)


def preferred_adjustment(cell):
    return PREFERRED_SPAN * (shrunk(items(cell), PRIOR_PREFERRED) - PRIOR_PREFERRED)


def tech_fit(hard_cell, nice_cell):
    """The technical dimension: the required score plus the preferred adjustment."""
    return required_score(hard_cell) + preferred_adjustment(nice_cell)


def mgmt_fit(mgmt_cell):
    """The management dimension, or None when the posting names no management requirements."""
    return required_score(mgmt_cell) if items(mgmt_cell) else None


def core_items(cell, skipped=None):
    """`share:mark:work` items as (share, mark) pairs; an item that does not parse is skipped.

    A list passed as `skipped` receives each skipped item's text, so a caller can report the count."""
    out = []
    for raw in (cell or "").split("|"):
        raw = raw.strip()
        if not raw:
            continue
        parts = raw.split(":", 2)
        try:
            share = float(parts[0].strip().rstrip("%"))
            mark = parts[1].strip().lower()
        except (ValueError, IndexError):
            mark = None
        if mark in MARK_VALUE:
            out.append((share, mark))
        elif skipped is not None:
            skipped.append(raw)
    return out


def core_score(cell):
    """Share-weighted value of the core-work items, 0 to 100, or None when there are none."""
    its = core_items(cell)
    total = sum(s for s, _ in its)
    if not its or total <= 0:
        return None
    return sum(s * MARK_VALUE[m] for s, m in its) * 100 / total


def rank_score(tech, mgmt=None, core=None):
    """The minimum of the scores present, or None when none is."""
    present = [x for x in (tech, mgmt, core) if x is not None]
    return min(present) if present else None


def score_row(row):
    """The stored and ranking numbers for one scorer record (tracker column names)."""
    h = row.get("hard_reqs") or ""
    t = tech_fit(h, row.get("nice_reqs")) if items(h) else None
    m = mgmt_fit(row.get("mgmt_reqs"))
    c = core_score(row.get("core_work"))
    r = rank_score(t, m, c)      # the dimensions present, as backlog.py ranks a row
    rnd = lambda x: None if x is None else round(x, 1)
    return {"tech_fit": rnd(t), "mgmt_fit": rnd(m), "core_score": rnd(c), "rank_score": rnd(r)}


def records(path):
    """The scorer records in a file: a list of them, or the one record a scoring agent writes per posting."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [data] if isinstance(data, dict) else data


def main(argv):
    paths, cores, out = [], [], None
    it = iter(argv)
    for a in it:
        if a == "--core":
            cores.append(next(it, None))
        elif a == "--out":
            out = next(it, None)
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            paths.append(a)
    if not paths or None in cores or (out is None and "--out" in argv):
        print(__doc__)
        return 2
    core_cells = {}
    for p in cores:
        for r in records(p):
            core_cells[str(r.get("id"))] = r.get("core_work") or ""
    rows = []
    for p in paths:
        for r in records(p):
            r = dict(r)
            if not r.get("core_work"):
                r["core_work"] = core_cells.get(str(r.get("id")), "")
            r.update({k: ("" if v is None else v) for k, v in score_row(r).items()})
            rows.append(r)
    skipped = []
    for r in rows:
        core_items(r.get("core_work"), skipped)
    if skipped:
        print(f"{len(skipped)} core-work item(s) did not parse and were skipped: " + "; ".join(x[:40] for x in skipped[:5]))
    for r in sorted(rows, key=lambda r: -(r["rank_score"] if r["rank_score"] != "" else -1)):
        print(f"{r['rank_score']!s:>6}  tech {r['tech_fit']!s:>6}  mgmt {r['mgmt_fit']!s:>6}  "
              f"core {r['core_score']!s:>6}  {str(r.get('company', ''))[:24]:24} {str(r.get('title') or r.get('role') or '')[:40]}")
    print(f"{len(rows)} records; bar {BAR:.0f}; {sum(1 for r in rows if r['rank_score'] != '' and r['rank_score'] >= BAR)} clear it")
    if out:
        cols = []
        for r in rows:
            cols += [k for k in r if k not in cols]
        with open(out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
