#!/usr/bin/env python3
"""Generate the overview files (data/<source>.csv) from the per-system working files.

framework/ats_boards/data/ats/<system>.csv are the files a sweep reads and the probe
writes, one per job-board system. Each row carries a `source`, the published list its
employer came from. This builds ONE overview per source (fortune_500.csv, sp500.csv, ...)
that a person opens to see the whole list at a glance: every company, which system it
runs, and whether it is searchable without a browser, with the date last checked. They
are GENERATED: they hold nothing the working files do not, so editing one by hand is lost
on the next build. Fix the working file (or re-run ats_probe.py) and rebuild.

Usage:
  build_ats_index.py            write ats_boards/data/<source>.csv for every source
  build_ats_index.py --check    exit 1 if any file on disk is not what a rebuild would
                                write (nothing is written)
"""
import csv
import io
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "ats_boards" / "data"
SOURCE_NAME = re.compile(r"[a-z0-9_]{1,40}")
RESERVED = {"identify_validation"}           # a source is a file name: it must not collide with other files in data/
COLUMNS = ["company", "ats", "board_status", "browserless", "verdict_source", "open_jobs", "job_fetch_ok",
           "last_checked", "method", "identified_by", "confirmed_by", "careers_url", "notes"]


def build():
    """{source: (csv text, row count)} for every source present in the working files."""
    by_source = {}
    blanks = []
    bad = []
    for path in sorted((DATA / "ats").glob("*.csv")):
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                src = r.get("source") or ""
                if src and (not SOURCE_NAME.fullmatch(src) or src in RESERVED):
                    bad.append(f"{path.stem}: {r.get('company', '?')} ({src!r})")
                elif src:
                    by_source.setdefault(src, []).append({**{c: r.get(c, "") for c in COLUMNS}, "ats": path.stem})
                else:
                    blanks.append(f"{path.stem}: {r.get('company', '?')}")
    build.blanks, build.bad = blanks, bad
    out = {}
    for src, rows in by_source.items():
        rows.sort(key=lambda r: (r["company"].lower(), r["ats"]))
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
        out[src] = (buf.getvalue(), len(rows))
    return out


def main(argv):
    built = build()
    stale = []
    if build.bad:
        print("build_ats_index: invalid `source` value (lowercase letters, digits, underscores; not reserved): "
              + "; ".join(build.bad[:5]))
        return 2
    if build.blanks:
        print(f"build_ats_index: {len(build.blanks)} row(s) have no `source` and are left out of every overview: "
              + "; ".join(build.blanks[:5]))
    for src, (text, n) in sorted(built.items()):
        target = DATA / f"{src}.csv"
        if "--check" in argv:
            current = target.read_bytes().decode("utf-8") if target.exists() else ""
            if current != text:
                stale.append(target.name)
            else:
                print(f"build_ats_index: {target.name} is current ({n} rows)")
        else:
            target.write_bytes(text.encode("utf-8"))
            print(f"build_ats_index: wrote {target} ({n} rows)")
    if stale:
        print(f"build_ats_index: out of date, rebuild: {', '.join(stale)}")
        return 1
    return 1 if (build.blanks and "--check" in argv) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
