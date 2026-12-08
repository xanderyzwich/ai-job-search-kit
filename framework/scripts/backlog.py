#!/usr/bin/env python3
"""The scored-but-never-applied check.

THE PROBLEM THIS EXISTS FOR: a stack rank gets worked top-down and the day
ends. The roles below the waterline are not rejections -- nobody decided
against them -- they just ran out of daylight. They stay `researching`
forever, and the only way they have ever surfaced is someone deciding to
comb back through the tracker by hand. Rows do not raise their own hands.

    backlog.py [--min 100] [--all] [--unscored] [--reqs] [--stale-days N]

Lists `researching` rows whose score clears the bar, newest first, with the
two things that decide whether the number can be trusted. A row is on one of two
scales, and `row_floor` holds it to the bar of its own (see TWO SCALES below).

RANKED ON THE WEAKEST DIMENSION, NOT THE ONLY ONE. A row carries a score per
requirement set -- `tech_fit` and `mgmt_fit` -- and ranks on min() of the ones
it has. A posting strong on one half and short on the other must not average
its way up, and a dimension the posting never asked about is N/A rather than
zero, so a row with only `tech_fit` ranks exactly as it always did. The
dimensions are printed beside the score when a row has more than one.

READ THE REQUIREMENTS, NOT JUST THE SCORE. A 22-JD pass on 2026-09-15 found
EVERY batch put a vagueness artifact in its top two, and the requirement count
predicted it every time -- an entry-level req scored 150 while the most
trustworthy row in the pass scored 77. A score computed against few
requirements is inflated. The `reqs` column shows how many each dimension
names (`3t/2m`); `--reqs` prints the requirements themselves. THIN marks two or
fewer hard requirements. A trailing `*` marks a legacy row storing a bare count
rather than a list -- the contract says never read that integer as a one-item
list.

AGE IS A LIVENESS QUESTION. A role scored seven weeks ago is probably no
longer posted. Old rows are listed last and flagged, not hidden -- the
check is "is this worth re-verifying", not "is this dead". Note the age is
measured from when the role was FOUND, not when it was posted; a listing
can already be months old on the day it is swept.

TWO SCALES, ONE LIST. A row scored by the labelled method (fit_score.py: items marked `s:` or `b:`) is on
the 80-point scale and ranks on min() of its technical score, its management score and its core-work
score; every other row is on the legacy scale described below, unchanged. `row_floor` is the one place
that decides which bar a row is held to, and daily_log.py reads it.

THE BAR HAS TO BEND FOR POSTINGS WITH NO PREFERRED LIST (LEGACY ROWS ONLY). tech_fit is
`hard_match_pct + 0.5 * nice_match_pct`, so a JD that names no
preferred/nice-to-have section CANNOT SCORE ABOVE 100 -- a flawless match
lands exactly on the threshold and a single missed requirement drops it
under. Screening on a flat 100 therefore excludes the cleanest matches in
the tracker for a reason that has nothing to do with fit. Rows recorded with
`nice_reqs=0` are admitted down to `--min minus --margin` and flagged
NO-PREF. `--margin` covers the other one-off shapes too; widen it rather
than inventing a second threshold.
"""
import argparse
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fit_score

ROOT = Path(__file__).resolve().parent.parent
PRIV = ROOT if (ROOT / "job_tracker.csv").exists() else ROOT.parent / "private"
TRACKER = PRIV / "job_tracker.csv"

# The single definition of the bar. daily_log.py imports it rather than
# repeating the number, because a threshold written in two places drifts in
# one of them and nothing announces it.
DEFAULT_MIN = 100.0
DEFAULT_MARGIN = 15.0
# The bar for a row scored by the labelled method is `fit_score.BAR`: that module is the one definition
# of it and of how such a row is scored. A row is of that kind when its `hard_reqs` carry `s:`/`b:` labels
# (`fit_score.is_labelled`); every other row keeps the legacy bar above, margin and all.

DISOWN = re.compile(r"\bWAS WRONG\b|NEEDS RESCORE|\bRESCORE\b|OVERSTATED"
                    r"|INFLATED|artifact-inflated", re.I)
SCORE_IN_NOTES = re.compile(r"tech_fit\s*[=:]?\s*\d")


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def row_date(r):
    """Best available date for the row: the sweep that found it."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})", r.get("sweep_id", "") or "")
    if m:
        return m.group(1)
    m = re.search(r"(\d{4}-\d{2}-\d{2})", r.get("found_via", "") or "")
    return m.group(1) if m else ""


def req_count(cell):
    """How many requirements a cell describes, and whether it LISTS them.

    The column holds a pipe-delimited list of requirements ("+Java | -Go").
    Rows scored before that change hold a bare integer count instead; the
    contract says to distinguish the two and never read an integer as a
    one-item list. Returns (count, is_listed).
    """
    cell = (cell or "").strip()
    if not cell:
        return None, False
    if "|" in cell or cell[:1] in "+-~":
        return len([x for x in cell.split("|") if x.strip()]), True
    n = num(cell)
    return (int(n), False) if n is not None else (None, False)


def row_scale(r):
    """`labelled` for a row scored by the labelled method (fit_score.py), else `legacy`."""
    return "labelled" if fit_score.is_labelled(r.get("hard_reqs")) else "legacy"


def row_floor(r, legacy_min=DEFAULT_MIN, margin=DEFAULT_MARGIN, bar=None):
    """The score a row has to reach to be listed, and whether it gets the no-preferred allowance.

    A labelled row is held to `fit_score.BAR` with no allowance: a posting that names no preferred items
    already scores 0 on that adjustment rather than losing the half-weight ceiling. A legacy row keeps the
    old bar, lowered by the margin when it recorded `nice_reqs = 0`."""
    if row_scale(r) == "labelled":
        return (fit_score.BAR if bar is None else bar), False
    no_pref = (r.get("nice_reqs", "").strip() == "0")
    return (legacy_min - margin if no_pref else legacy_min), no_pref


def row_score(r):
    """Rank a row by min() of the scoring dimensions it actually has.

    Per the contract: the bar is per dimension and there is no composite, so a
    row short on one half must not average its way up. A dimension the posting
    does not ask about is N/A, not zero -- which is why this takes the minimum
    over the dimensions PRESENT rather than over both. For a row with only
    tech_fit that is tech_fit, so rows scored before the second dimension
    existed rank exactly as they always did.
    """
    dims = {}
    for key, short in (("tech_fit", "T"), ("mgmt_fit", "M")):
        v = num(r.get(key))
        if v is not None:
            dims[short] = v
    if dims and row_scale(r) == "labelled":
        c = fit_score.core_score(r.get("core_work"))   # the third dimension, where the row has one
        if c is not None:
            dims["C"] = c
    if not dims:
        return None, {}
    return min(dims.values()), dims


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--min", type=float, default=DEFAULT_MIN,
                   help=f"floor for a legacy row (default {DEFAULT_MIN:.0f})")
    p.add_argument("--bar", type=float, default=None,
                   help=f"floor for a row scored by the labelled method (default {fit_score.BAR:.0f})")
    p.add_argument("--margin", type=float, default=DEFAULT_MARGIN,
                   help="how far below the floor a no-preferred-list posting"
                        f" still counts (default {DEFAULT_MARGIN:.0f})")
    p.add_argument("--all", action="store_true", help="include rows below the floor")
    p.add_argument("--unscored", action="store_true",
                   help="also list researching rows that were never scored")
    p.add_argument("--reqs", action="store_true",
                   help="print each row's requirement lists under it")
    p.add_argument("--stale-days", type=int, default=21,
                   help="flag rows older than this (default 21)")
    a = p.parse_args()

    rows = list(csv.DictReader(TRACKER.open()))
    research = [r for r in rows if r.get("application_status", "").strip() == "researching"]

    hits, needs_rescore, unscored = [], [], []
    for r in research:
        score, dims = row_score(r)
        if score is None:
            (needs_rescore if SCORE_IN_NOTES.search(r.get("notes", "")) else unscored).append(r)
        else:
            floor, no_pref = row_floor(r, a.min, a.margin, a.bar)
            # THE SCORE RANKS, IT DOES NOT GATE. A row whose min() falls under the
            # floor only because ONE dimension is short must still surface -- the
            # floor was calibrated for a single dimension, and letting it hide a
            # split row would turn the ranking rule into the score-gate the
            # contract forbids. It ranks low and carries SPLIT.
            if a.all or score >= floor or max(dims.values()) >= floor:
                hits.append((score, r, no_pref, dims))

    hits.sort(key=lambda x: (row_date(x[1]), x[0]), reverse=True)
    today = date.today()

    print(f"SCORED (legacy >= {a.min:.0f}, labelled >= {a.bar if a.bar is not None else fit_score.BAR:.0f}),"
          f" STATUS researching, NEVER APPLIED: {len(hits)}")
    print(f"{'score':>6}  {'reqs':>12}  {'found':10}  {'age':>4}  company / role")
    print("-" * 100)
    for score, r, no_pref, dims in hits:
        n_hard, listed = req_count(r.get("hard_reqs"))
        n_mgmt, _ = req_count(r.get("mgmt_reqs"))
        parts = [f"{n_hard}t" if n_hard is not None else "?t"]
        if n_mgmt:
            parts.append(f"{n_mgmt}m")
        reqs = "/".join(parts) + ("" if listed else "*")
        flags = []
        if len(dims) > 1:
            flags.append("+".join(f"{k}{v:.0f}" for k, v in dims.items()))
        if row_scale(r) == "labelled":
            flags.append("80-SCALE")      # scored by fit_score.py: its own scale and bar, not the legacy 100
        if no_pref:
            flags.append("NO-PREF")       # ceiling is 100; read the score as hard-match %
        # THIN counts requirements ACROSS dimensions: 2 technical plus 3 management
        # is a five-requirement posting, not a thin one.
        total_reqs = sum(x for x in (n_hard, n_mgmt) if x)
        if (n_hard is not None or n_mgmt is not None) and total_reqs <= 2:
            flags.append("THIN")          # too few requirements for the score to mean much
        if len(dims) > 1 and min(dims.values()) < row_floor(r, a.min, a.margin, a.bar)[0] <= max(dims.values()):
            flags.append("SPLIT")         # one dimension clears, the other does not
        d = row_date(r)
        age = ""
        if d:
            try:
                age = (today - datetime.strptime(d, "%Y-%m-%d").date()).days
                if age > a.stale_days:
                    flags.append("STALE")
            except ValueError:
                pass
        print(f"{score:6.1f}  {reqs:>12}  {d or '?':10}  {str(age):>4}  "
              f"{r['company'][:34]} - {r['role'][:40]}"
              + (f"   [{' '.join(flags)}]" if flags else ""))
        if a.reqs:
            for key, label in (("hard_reqs", "tech"), ("mgmt_reqs", "mgmt")):
                cell = (r.get(key) or "").strip()
                if cell and ("|" in cell or cell[:1] in "+-~"):
                    print(f"{'':>8}{label}: " + "  ".join(x.strip() for x in cell.split("|")))

    if needs_rescore:
        print(f"\nSCORE RECORDED IN NOTES BUT NOT TRUSTED: {len(needs_rescore)}")
        print("  (conflicting values, or the note itself disowns the score)")
        for r in needs_rescore[:20]:
            print(f"    {r['company'][:36]} - {r['role'][:44]}")

    # Never-scored rows split in two, because they are not one problem.
    # A row with a live URL can still be scored retroactively; a row without
    # one cannot be recovered without re-finding the posting. And many were
    # never scored because the search process is supposed to gate on
    # geography and pay BEFORE scoring -- so a missing score is often a
    # decision, not an omission. Only the scoreable half is a backlog.
    scoreable = [r for r in unscored if r.get("job_url", "").strip()]
    no_url = [r for r in unscored if not r.get("job_url", "").strip()]
    if a.unscored:
        print(f"\nNEVER SCORED, HAS A URL -- scoreable retroactively if still"
              f" live: {len(scoreable)}")
        for r in sorted(scoreable, key=row_date, reverse=True)[:60]:
            print(f"    {row_date(r) or '?':10}  {r['company'][:32]} - {r['role'][:38]}")
        print(f"\nNEVER SCORED, NO URL -- needs re-finding first: {len(no_url)}")
        for r in no_url[:20]:
            print(f"    {row_date(r) or '?':10}  {r['company'][:32]} - {r['role'][:38]}")
    else:
        print(f"\n{len(unscored)} researching rows were never scored "
              f"({len(scoreable)} still have a URL and could be scored"
              f" retroactively -- `--unscored` to list them).")


if __name__ == "__main__":
    main()
