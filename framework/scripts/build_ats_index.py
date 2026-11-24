#!/usr/bin/env python3
"""Generate the single Fortune 500 overview (data/fortune_500.csv) from the per-system working files.

framework/ats_boards/data/ats/<system>.csv are the files a sweep reads and the
probe writes, one per job-board system. This builds the ONE file a person opens
to see the whole list at a glance: every company, which system it runs, and
whether it is searchable without a browser, with the date that was last checked.
It is GENERATED: it holds nothing the working files do not, so editing it by
hand is lost on the next build. Fix the working file (or re-run ats_probe.py)
and rebuild.

Usage:
  build_ats_index.py            write ats_boards/data/fortune_500.csv
  build_ats_index.py --check    exit 1 if the file on disk is not what a rebuild
                                would write (nothing is written)
"""
import csv
import io
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "ats_boards" / "data"
OUT = DATA / "fortune_500.csv"
SOURCE = "fortune_500"
COLUMNS = ["company", "ats", "browserless", "open_jobs", "job_fetch_ok",
           "last_checked", "method", "careers_url", "notes"]


def build():
    rows = []
    for path in sorted((DATA / "ats").glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("source") == SOURCE:
                    rows.append({**{c: r.get(c, "") for c in COLUMNS}, "ats": path.stem})
    rows.sort(key=lambda r: r["company"].lower())
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\r\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue(), len(rows)


def main(argv):
    text, n = build()
    if "--check" in argv:
        current = OUT.read_bytes().decode("utf-8") if OUT.exists() else ""
        if current != text:
            print(f"build_ats_index: {OUT.name} is out of date; rebuild it")
            return 1
        print(f"build_ats_index: {OUT.name} is current ({n} rows)")
        return 0
    OUT.write_bytes(text.encode("utf-8"))
    print(f"build_ats_index: wrote {OUT} ({n} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
