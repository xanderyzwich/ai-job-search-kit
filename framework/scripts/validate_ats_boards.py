#!/usr/bin/env python3
"""Check the ATS board map is well-formed: columns, values, duplicates, the log, and that each `yes` is earned.

The map is written by several scripts (identify, probe, mark, index). This is the one check
that reads every working file and the log and says what is wrong, so a bad row is caught at
the next close rather than by the next sweep. It makes no network calls.

Usage:
  validate_ats_boards.py [<data dir>]     default: framework/ats_boards/data
  validate_ats_boards.py -h | --help
The folder is the DATA folder (the one holding ats/, log/ and the overviews), which is also
what build_ats_index.py takes; ats_mark.py takes the ats/ folder inside it.
Exit 0 when clean, 1 when anything is wrong (each problem is printed with its file and company).

WHAT IT CHECKS
  shape       every working file is named for a system, has exactly the shared columns, CRLF
              line endings, no BOM, and no stray whitespace in a cell
  values      browserless, board_status, verdict_source and source are from their vocabularies;
              dates are real and not in the future; the company is one clean line; careers_url
              is an http(s) URL; no contact address, phone number, currency amount or
              first-person text in company, careers_url, board_id, site, notes, method,
              identified_by or confirmed_by (a net for the obvious shapes, not proof)
  a `yes`     has job_fetch_ok = yes, a count, a check date, verdict_source = probe, a board
              that is `live`, and (like every probe-able row) the ids its system needs
  a verdict   anything with a check date says who wrote it; a `recorded` verdict's method says
              it was recorded (or begins "page fingerprint", the earliest hand records); a
              `retired` board carries no verdict; a `live` board's verdict, if the probe wrote
              it, is yes or partial (the probe sets `unverified` when a search stops answering)
  identity    every placed row says how it was identified, and has a host or a board id unless
              it is a file of employers with no vendor board (custom, none, unidentified)
  duplicates  one row per board (company, system, host, board_id, site); one employer per
              board; an employer in one source only
  overviews   data/<source>.csv is what build_ats_index.py would write
  the log     has its columns, CRLF line endings, real dates, known events and writers, a
              company and a system name on every line, nothing personal; and it is COUNTED
              against the rows: per employer and system, the `identified` lines minus the
              lines that end a row (moved, superseded, removed) must equal the rows in that
              system's file. So a row with no log line, and a row or file deleted by hand, are
              both noticed, also after a move within one system and when an employer has two
              boards on one system. (unidentified.csv may hold MORE rows than the count: the
              identifier logs an employer it could not place as `recorded`.)

WHAT IT CANNOT CHECK. That a board really belongs to the employer, that a log line was not
edited or deleted (a deleted `probed` or `confirmed` line leaves the counts as they were), WHICH
of two boards on one system a hand deletion took (the log names the host, not the ids), or
that a verdict is still true today; those need a browser, git, and the probe.
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402
import build_ats_index as indexer  # noqa: E402

VERDICTS = ("yes", "partial", "blocked", "needs-browser")
RECORDED_METHOD = ("recorded ", "page fingerprint")
TEXT_COLUMNS = ("company", "careers_url", "board_id", "site", "notes", "method", "identified_by", "confirmed_by")
URL = re.compile(r"https?://\S+")


def validate(data):
    data = Path(data)
    problems = []
    rows_all = []
    for path in sorted((data / "ats").glob("*.csv")):
        raw = path.read_bytes()
        where = path.name
        system = path.stem
        if not common.SYSTEM_NAME.fullmatch(system):
            problems.append(f"{where}: the file name is not a system name")
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append(f"{where}: starts with a BOM")
        if b"\n" in raw.replace(b"\r\n", b""):
            problems.append(f"{where}: has a line ending that is not CRLF")
        fields, rows = common.read_rows(path)
        if fields != common.FIELDS:
            problems.append(f"{where}: columns differ from the shared shape")
            continue
        need = common.ADAPTER_IDS.get(system)
        for r in rows:
            who = f"{where}: {r['company']}"
            if None in r or any(v is None for v in r.values()):
                problems.append(f"{who}: a ragged row (wrong number of cells)")
                continue
            rows_all.append((system, r))
            if not r["company"]:
                problems.append(f"{where}: a row has no company")
            elif r["company"] != common.clean_text(r["company"], 120):
                problems.append(f"{who}: the company is not one clean line")
            if r["careers_url"] and not URL.fullmatch(r["careers_url"]):
                problems.append(f"{who}: careers_url is not an http(s) URL")
            if any(v != v.strip() for v in r.values()):
                problems.append(f"{who}: a cell has leading or trailing whitespace")
            if not common.SOURCE_NAME.fullmatch(r["source"]) or r["source"] in common.RESERVED_SOURCES:
                problems.append(f"{who}: source {r['source']!r} is not a valid list name")
            if r["browserless"] not in common.BROWSERLESS:
                problems.append(f"{who}: browserless {r['browserless']!r}")
            if r["board_status"] not in common.BOARD_STATUS:
                problems.append(f"{who}: board_status {r['board_status']!r}")
            if r["verdict_source"] not in common.VERDICT_SOURCE:
                problems.append(f"{who}: verdict_source {r['verdict_source']!r}")
            for k in ("status_on", "identified_on", "confirmed_on", "last_checked"):
                if r[k] and not common.valid_date(r[k]):
                    problems.append(f"{who}: {k} {r[k]!r} is not a real past date")
            if r["browserless"] == "yes":
                if not (r["job_fetch_ok"] == "yes" and r["open_jobs"] and r["last_checked"]):
                    problems.append(f"{who}: `yes` without a fetch, a count and a check date")
                if r["verdict_source"] != "probe":
                    problems.append(f"{who}: `yes` not written by the probe")
                if r["board_status"] != "live":
                    problems.append(f"{who}: `yes` on a board that is {r['board_status']}")
                if need is None:
                    problems.append(f"{who}: `yes` in a system the probe has no adapter for")
            if need and r["browserless"] in ("yes", "partial", "untested") and any(not r[k] for k in need):
                problems.append(f"{who}: {r['browserless']} but the ids {system} needs are missing")
            if r["board_status"] in ("live", "retired") and not r["status_on"]:
                problems.append(f"{who}: board_status {r['board_status']} has no date")
            if r["board_status"] == "retired" and (r["browserless"] in VERDICTS or r["verdict_source"]):
                problems.append(f"{who}: a retired board still carries a verdict")
            if r["board_status"] == "live" and r["browserless"] not in ("yes", "partial") and r["verdict_source"] == "probe":
                problems.append(f"{who}: live, but the probe's last verdict is {r['browserless']}")
            if r["last_checked"] and not r["verdict_source"]:
                problems.append(f"{who}: a check date with no verdict_source")
            if r["verdict_source"] and not (r["last_checked"] and r["method"]):
                problems.append(f"{who}: a verdict needs its date and method")
            if r["verdict_source"] == "recorded" and not r["method"].startswith(RECORDED_METHOD):
                problems.append(f"{who}: a recorded verdict's method must say it was recorded")
            if not r["verdict_source"] and r["browserless"] in VERDICTS:
                problems.append(f"{who}: verdict {r['browserless']} has no verdict_source")
            if system != "unidentified" and not (r["identified_on"] and r["identified_by"]):
                problems.append(f"{who}: no record of how it was identified")
            if system not in common.NOT_A_SYSTEM and not (r["host"] or r["board_id"]):
                problems.append(f"{who}: a board with neither host nor id")
            if bool(r["confirmed_on"]) != bool(r["confirmed_by"]):
                problems.append(f"{who}: confirmed_on and confirmed_by must come together")
            for k in ("host", "front_end"):
                if r[k] and ("/" in r[k] or " " in r[k]):
                    problems.append(f"{who}: {k} is not a bare host")
            for k in TEXT_COLUMNS:
                why = common.personal(r[k], kind="id" if k in ("careers_url", "board_id", "site") else "text")
                if why:
                    problems.append(f"{who}: {why} in {k}")
    seen, boards, sources = {}, {}, {}
    for system, r in rows_all:
        k = (system,) + common.board_key(r)
        if k in seen:
            problems.append(f"{system}.csv: {r['company']} is listed twice for the same board")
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
    built = indexer.build(data)
    for bad in getattr(indexer.build, "blanks", []) + getattr(indexer.build, "bad", []):
        problems.append(f"source problem: {bad}")
    for src, (text, _) in built.items():
        target = data / f"{src}.csv"
        if not target.exists() or target.read_bytes().decode("utf-8") != text:
            problems.append(f"{target.name}: out of date; run build_ats_index.py {data}")
    # the log
    log = data / "log" / "observations.csv"
    if not log.exists():
        problems.append("log/observations.csv is missing")
        return problems, len(rows_all)
    if b"\n" in log.read_bytes().replace(b"\r\n", b""):
        problems.append("log/observations.csv: has a line ending that is not CRLF")
    with open(log, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if list(reader.fieldnames or []) != common.LOG_FIELDS:
            problems.append("log/observations.csv: columns differ from the shared shape")
            return problems, len(rows_all)
        entries = list(reader)
    # (company, system) -> rows the log says exist: +1 for each `identified`, -1 for each line
    # that ends a row. An ending with nothing to end (a waiting row the identifier logged as
    # `recorded`, then placed) leaves the count at zero.
    logged, name = {}, {}
    for n, e in enumerate(entries, 2):
        if None in e or any(v is None for v in e.values()):
            problems.append(f"log line {n}: a ragged line (wrong number of cells)")
            continue
        if e["event"] not in common.EVENTS:
            problems.append(f"log line {n}: unknown event {e['event']!r}")
        if e["by"] not in common.BY:
            problems.append(f"log line {n}: unknown writer {e['by']!r}")
        if not common.valid_date(e["date"]):
            problems.append(f"log line {n}: bad date")
        if not e["company"].strip():
            problems.append(f"log line {n}: no company")
        if not common.SYSTEM_NAME.fullmatch(e["system"]):
            problems.append(f"log line {n}: {e['system']!r} is not a system name")
        why = common.personal(e["detail"])
        if why:
            problems.append(f"log line {n}: {why} in detail")
        key = (e["company"].lower(), e["system"])
        if e["event"] == "identified":
            logged[key] = logged.get(key, 0) + 1
            name[key] = e["company"]
        elif e["event"] in common.ENDS_A_ROW and logged.get(key, 0) > 0:
            logged[key] -= 1
    have = {}
    for system, r in rows_all:
        key = (r["company"].lower(), system)
        have[key] = have.get(key, 0) + 1
        name[key] = r["company"]
    for key in sorted(set(have) | set(logged)):
        company, system = name[key], key[1]
        rows_n, log_n = have.get(key, 0), logged.get(key, 0)
        if rows_n > log_n and system != "unidentified":
            if log_n == 0:
                problems.append(f"{system}.csv: {company} has no `identified` line in the log")
            else:
                problems.append(f"{system}.csv: {company} has {rows_n} rows but the log accounts for {log_n}")
        elif rows_n < log_n:
            problems.append(f"{system}.csv: the log says {company} has {log_n} row(s) here, but the file holds {rows_n}: "
                            f"a row is gone and no moved, superseded or removed line explains it")
    return problems, len(rows_all)


def main(argv):
    if any(a in ("-h", "--help") for a in argv[1:]):
        print(__doc__)
        return 0
    if len(argv) > 2 or any(a.startswith("-") for a in argv[1:]):
        print("validate_ats_boards: one optional argument, the data folder (see --help)")
        return 2
    data = Path(argv[1]) if len(argv) > 1 else common.DATA
    if not (data / "ats").is_dir():
        print(f"validate_ats_boards: {data} holds no ats/ folder; give the data folder, not the ats/ folder inside it")
        return 2
    problems, n = validate(data)
    for p in problems[:60]:
        print(f"  !! {p}")
    if len(problems) > 60:
        print(f"  ... and {len(problems) - 60} more")
    if problems:
        print(f"validate_ats_boards: {len(problems)} problem(s) in {n} row(s)")
        return 1
    print(f"validate_ats_boards: {n} row(s) checked — OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
