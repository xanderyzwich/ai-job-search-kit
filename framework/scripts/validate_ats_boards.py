#!/usr/bin/env python3
"""Check the ATS board map is well-formed: columns, values, duplicates, and that each `yes` is earned.

The map is edited by four scripts and, now and then, by hand after a browser pass. This is the
one check that reads every working file and says what is wrong, so a bad row is caught at the
next close rather than by the next sweep. It makes no network calls.

Usage:
  validate_ats_boards.py [<data dir>]     default: framework/ats_boards/data
Exit 0 when clean, 1 when anything is wrong (each problem is printed with its file and company).

WHAT IT CHECKS
  shape       every working file has exactly the shared columns, CRLF line endings, no BOM
  values      browserless, board_status, verdict_source and source are from their vocabularies;
              dates are YYYY-MM-DD; no contact address or first-person text in notes
  a `yes`     has job_fetch_ok = yes, a count, a check date, verdict_source = probe, and a
              board that is `live`; a `retired` board carries no `yes`
  hand rows   verdict_source = recorded has a check date and a method that says who recorded it
  identity    every placed row says how it was identified (identified_on, identified_by)
  duplicates  one row per (company, system, host); one employer per board (system, host,
              board_id, site); an employer in one source only
  overviews   data/<source>.csv is what build_ats_index.py would write
  the log     has its columns and only known events; every working-file board appears in it
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402
import build_ats_index as indexer  # noqa: E402

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
FIRST_PERSON = re.compile(r"\b(I (found|believe|could|did|saw)|my (earlier|own)|someone must)\b")


def validate(data):
    data = Path(data)
    problems = []
    rows_all = []
    for path in sorted((data / "ats").glob("*.csv")):
        raw = path.read_bytes()
        where = path.name
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append(f"{where}: starts with a BOM")
        if b"\n" in raw.replace(b"\r\n", b""):
            problems.append(f"{where}: has a line ending that is not CRLF")
        fields, rows = common.read_rows(path)
        if fields != common.FIELDS:
            problems.append(f"{where}: columns differ from the shared shape")
            continue
        system = path.stem
        for r in rows:
            who = f"{where}: {r['company']}"
            rows_all.append((system, r))
            if not r["company"]:
                problems.append(f"{where}: a row has no company")
            if not common.SOURCE_NAME.fullmatch(r["source"]) or r["source"] in common.RESERVED_SOURCES:
                problems.append(f"{who}: source {r['source']!r} is not a valid list name")
            if r["browserless"] not in common.BROWSERLESS:
                problems.append(f"{who}: browserless {r['browserless']!r}")
            if r["board_status"] not in common.BOARD_STATUS:
                problems.append(f"{who}: board_status {r['board_status']!r}")
            if r["verdict_source"] not in common.VERDICT_SOURCE:
                problems.append(f"{who}: verdict_source {r['verdict_source']!r}")
            for k in ("status_on", "identified_on", "confirmed_on", "last_checked"):
                if r[k] and not DATE.fullmatch(r[k]):
                    problems.append(f"{who}: {k} {r[k]!r} is not a date")
            if r["browserless"] == "yes":
                if not (r["job_fetch_ok"] == "yes" and r["open_jobs"] and r["last_checked"]):
                    problems.append(f"{who}: `yes` without a fetch, a count and a check date")
                if r["verdict_source"] != "probe":
                    problems.append(f"{who}: `yes` not written by the probe")
                if r["board_status"] != "live":
                    problems.append(f"{who}: `yes` on a board that is {r['board_status']}")
            if r["board_status"] in ("live", "moved", "retired") and not r["status_on"]:
                problems.append(f"{who}: board_status {r['board_status']} has no date")
            if r["verdict_source"] == "recorded" and not (r["last_checked"] and r["method"]):
                problems.append(f"{who}: a recorded verdict needs a date and a method saying who recorded it")
            if r["verdict_source"] == "" and r["browserless"] in ("yes", "partial", "blocked", "needs-browser"):
                problems.append(f"{who}: verdict {r['browserless']} has no verdict_source")
            if system not in ("unidentified",) and not (r["identified_on"] and r["identified_by"]):
                problems.append(f"{who}: no record of how it was identified")
            if r["confirmed_on"] and not r["confirmed_by"]:
                problems.append(f"{who}: confirmed_on without confirmed_by")
            if r["front_end"] and ("/" in r["front_end"] or " " in r["front_end"]):
                problems.append(f"{who}: front_end is not a bare host")
            if EMAIL.search(r["notes"] + r["method"]):
                problems.append(f"{who}: a contact address in notes or method")
            if FIRST_PERSON.search(r["notes"]):
                problems.append(f"{who}: first-person text in notes")
    seen, boards, sources = {}, {}, {}
    for system, r in rows_all:
        k = (r["company"].lower(), system, r["host"].lower())
        if k in seen:
            problems.append(f"{system}.csv: {r['company']} is listed twice for {r['host'] or 'the same board'}")
        seen[k] = 1
        if system not in common.NOT_A_SYSTEM and r["host"] and (r["board_id"] or r["site"]):
            b = (system, r["host"].lower(), r["board_id"].lower(), r["site"].lower())
            if b in boards and boards[b].lower() != r["company"].lower():
                problems.append(f"{system}.csv: one board is filed under two employers: {boards[b]} and {r['company']}")
            boards[b] = r["company"]
        s = sources.setdefault(r["company"].lower(), r["source"])
        if s != r["source"]:
            problems.append(f"{r['company']}: appears under two sources ({s}, {r['source']})")
    # overviews
    old = indexer.DATA
    indexer.DATA = data
    try:
        built = indexer.build()
        for bad in getattr(indexer.build, "blanks", []) + getattr(indexer.build, "bad", []):
            problems.append(f"source problem: {bad}")
        for src, (text, _) in built.items():
            target = data / f"{src}.csv"
            if not target.exists() or target.read_bytes().decode("utf-8") != text:
                problems.append(f"{target.name}: out of date; run build_ats_index.py")
    finally:
        indexer.DATA = old
    # the log
    log = data / "log" / "observations.csv"
    if not log.exists():
        problems.append("log/observations.csv is missing")
    else:
        with open(log, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if list(reader.fieldnames or []) != common.LOG_FIELDS:
                problems.append("log/observations.csv: columns differ from the shared shape")
                entries = []
            else:
                entries = list(reader)
        logged = set()
        for n, e in enumerate(entries, 2):
            if e["event"] not in common.EVENTS:
                problems.append(f"log line {n}: unknown event {e['event']!r}")
            if not DATE.fullmatch(e["date"] or ""):
                problems.append(f"log line {n}: bad date")
            logged.add((e["company"].lower(), e["system"]))
        for system, r in rows_all:
            if (r["company"].lower(), system) not in logged:
                problems.append(f"{system}.csv: {r['company']} has no line in the log")
    return problems, len(rows_all)


def main(argv):
    data = Path(argv[1]) if len(argv) > 1 else common.DATA
    problems, n = validate(data)
    for p in problems[:60]:
        print(f"  !! {p}")
    if problems:
        print(f"validate_ats_boards: {len(problems)} problem(s) in {n} row(s)")
        return 1
    print(f"validate_ats_boards: {n} row(s) checked — OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
