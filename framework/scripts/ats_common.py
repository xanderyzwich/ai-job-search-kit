#!/usr/bin/env python3
"""Shared shape of the ATS board map: the columns, the allowed values, and the observation log.

Imported by ats_identify.py, ats_probe.py, ats_mark.py, build_ats_index.py and
validate_ats_boards.py so the column list and the vocabularies exist in ONE place.
Not run on its own.

A ROW HAS THREE PARTS, AND EACH HAS ONE KIND OF WRITER.
  identity      company, source, careers_url, host, board_id, site, front_end,
                identified_on, identified_by, confirmed_on, confirmed_by
                -> written when a board is identified or confirmed; the probe never touches it
  board status  board_status, status_on
                -> is the board still there? `live` when a search last answered, `moved` or
                   `retired` when someone saw it gone; a row is never deleted for that
  verdict       browserless, verdict_source, open_jobs, job_fetch_ok, last_checked, method
                -> can a script search it? written by the probe (`probe`) or recorded by a
                   person or a browser pass (`recorded`), which the probe then leaves alone
  notes         quirks worth knowing; facts about the public site only

THE LOG (data/log/observations.csv) IS APPEND-ONLY. Every change of state gets one dated
line: identified, confirmed, probed, recorded, moved, retired, superseded, corrected, removed.
The working files say what is true now; the log says how it came to be, so a finding is
never lost when a row is corrected, and a board that disappears leaves a record.
"""
import csv
import os
import re
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "ats_boards" / "data"

FIELDS = ["company", "source", "careers_url", "host", "board_id", "site", "front_end",
          "board_status", "status_on",
          "identified_on", "identified_by", "confirmed_on", "confirmed_by",
          "browserless", "verdict_source", "open_jobs", "job_fetch_ok", "last_checked", "method",
          "notes"]
IDENTITY = ("company", "source", "careers_url", "host", "board_id", "site", "front_end",
            "identified_on", "identified_by", "confirmed_on", "confirmed_by")
VERDICT = ("browserless", "verdict_source", "open_jobs", "job_fetch_ok", "last_checked", "method")

BROWSERLESS = ("yes", "partial", "blocked", "needs-browser", "untested", "unknown", "n/a")
BOARD_STATUS = ("live", "unverified", "moved", "retired")
VERDICT_SOURCE = ("", "probe", "recorded")
SOURCE_NAME = re.compile(r"[a-z0-9_]{1,40}")
RESERVED_SOURCES = {"identify_validation"}       # a source names an overview file in data/
NOT_A_SYSTEM = {"unidentified", "custom", "none"}  # files that hold employers, not a vendor's boards

LOG_FIELDS = ["date", "company", "system", "host", "event", "by", "detail"]
EVENTS = ("identified", "confirmed", "probed", "recorded", "moved", "retired", "revived",
          "superseded", "corrected", "removed")


def today():
    return date.today().isoformat()


def read_rows(path):
    """(fieldnames, rows) of one working file; a BOM is tolerated."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def write_rows(path, rows, fields=FIELDS):
    """Rewrite one working file through a temp file: CRLF, the canonical column order."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore", restval="", lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def blank_row(**values):
    row = {k: "" for k in FIELDS}
    row.update(board_status="unverified")
    row.update(values)
    return row


def log_path(ats_dir):
    """The log that belongs to a folder of working files. In the standard layout
    (<data>/ats/) it is <data>/log/observations.csv; for a folder of any other name it
    is kept inside that folder, so a log is never written beside someone's other files."""
    d = Path(ats_dir).resolve()
    return (d.parent if d.name == "ats" else d) / "log" / "observations.csv"


def append_log(ats_dir, entries):
    """Append observation lines; never rewrites what is there. `entries` are dicts with
    company, system, host, event, by, detail (date defaults to today)."""
    entries = list(entries)
    if not entries:
        return
    path = log_path(ats_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=LOG_FIELDS, extrasaction="ignore", restval="", lineterminator="\r\n")
        if new:
            w.writeheader()
        for e in entries:
            if e.get("event") not in EVENTS:
                raise ValueError(f"unknown log event {e.get('event')!r}")
            detail = re.sub(r"\s+", " ", str(e.get("detail", ""))).strip()
            w.writerow({**e, "date": e.get("date") or today(), "detail": detail[:400]})
