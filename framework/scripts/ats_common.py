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
line: identified, confirmed, probed, recorded, moved, retired, revived, superseded, corrected,
removed.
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
BOARD_STATUS = ("live", "unverified", "retired")
VERDICT_SOURCE = ("", "probe", "recorded")
SOURCE_NAME = re.compile(r"[a-z0-9_]{1,40}")
RESERVED_SOURCES = {"identify_validation"}       # a source names an overview file in data/
NOT_A_SYSTEM = {"unidentified", "custom", "none"}  # files that hold employers, not a vendor's boards
SYSTEM_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,29}")   # a system is a file name: nothing that could be a path
# The systems the probe has an adapter for, and the ids each one's requests need. ONE definition:
# the probe, the identifier, the marker and the validator all read it from here.
ADAPTER_IDS = {"workday": ("host", "board_id", "site"), "oracle": ("host", "board_id"),  # leak-scan: allow
               "eightfold": ("host", "board_id"), "amazon-jobs": ()}
BY = ("script", "probe", "browser", "observed")       # who saw it; never who was searching or why

LOG_FIELDS = ["date", "company", "system", "host", "event", "by", "detail"]
EVENTS = ("identified", "confirmed", "probed", "recorded", "moved", "retired", "revived",
          "superseded", "corrected", "removed")
ENDS_A_ROW = ("moved", "superseded", "removed")       # after one of these a (company, system) may have no row
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?:\(\d{3}\)\s*|\b\d{3}[.\-\s])\d{3}[.\-\s]\d{4}\b")
# an AUTHOR speaking, not an employer's tagline quoted from its site ("Join our team", "We are hiring")
FIRST_PERSON = re.compile(r"\bI (?:saw|found|believe|think|could|did|was|am|have|searched|checked)\b"
                          r"|\b(?:we|We) (?:saw|found|believe|think|could|did|searched|checked|applied)\b"
                          r"|\b(?:my|My|our|Our) (?:earlier|own|note|notes|search|sweep|tracker|application|applications|row|rows)\b"
                          r"|\b[Ss]omeone must\b")


def personal(text):
    """Why a piece of free text does not belong in a public file, or '' when it is fine."""
    if EMAIL.search(text):
        return "a contact address"
    if PHONE.search(text):
        return "a phone number"
    if FIRST_PERSON.search(text):
        return "first-person text"
    return ""


def clean_text(text, limit=400):
    """One line, no leading character a spreadsheet would run as a formula."""
    t = re.sub(r"\s+", " ", str(text)).strip()
    return t.lstrip("=+@-\t ")[:limit]


def valid_date(value, allow_future=False):
    try:
        d = date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return allow_future or d <= date.today()


def today():
    return date.today().isoformat()


def read_rows(path):
    """(fieldnames, rows) of one working file; a BOM is tolerated."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


class locked:
    """Hold the folder's lock for a read-modify-write, so two scripts (a probe run and a mark,
    say) cannot overwrite each other's rows. A no-op where the platform has no flock."""

    def __init__(self, ats_dir):
        self.path = Path(ats_dir) / ".lock"

    def __enter__(self):
        self.fh = None
        try:
            import fcntl
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.fh = open(self.path, "w")
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        except (ImportError, OSError):
            pass
        return self

    def __exit__(self, *exc):
        if self.fh:
            self.fh.close()
        return False


def board_key(row):
    """What makes a row one board: an employer can have several sites on one host."""
    return (row["company"].lower(), row["host"].lower(), row["board_id"].lower(), row["site"].lower())


def update_row(path, key, changes):
    """Under the folder lock, re-read the file, change the one row with that board_key, write
    it back. Returns False when the row is no longer there (someone moved or removed it)."""
    path = Path(path)
    with locked(path.parent):
        fields, rows = read_rows(path)
        hit = [r for r in rows if board_key(r) == key]
        if len(hit) != 1:
            return False
        hit[0].update(changes)
        write_rows(path, rows, fields or FIELDS)
    return True


def write_rows(path, rows, fields=FIELDS):
    """Rewrite one working file through a temp file: CRLF, the canonical column order."""
    path = Path(path)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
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
    company, system, host, event, by, detail (date defaults to today). Every entry is
    checked BEFORE anything is written, so a bad one cannot leave half a batch behind."""
    entries = list(entries)
    if not entries:
        return
    for e in entries:
        if e.get("event") not in EVENTS:
            raise ValueError(f"unknown log event {e.get('event')!r}")
        if e.get("date") and not valid_date(e["date"]):
            raise ValueError(f"bad log date {e.get('date')!r}")
    path = log_path(ats_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    if not new:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            if fh.tell():
                fh.seek(-1, os.SEEK_END)
                glue = fh.read(1) != b"\n"
            else:
                glue = False
    with open(path, "a", newline="", encoding="utf-8") as fh:
        if not new and glue:
            fh.write("\r\n")            # a log that lost its last newline must not swallow the next line
        w = csv.DictWriter(fh, fieldnames=LOG_FIELDS, extrasaction="ignore", restval="", lineterminator="\r\n")
        if new:
            w.writeheader()
        for e in entries:
            w.writerow({**{k: clean_text(e.get(k, ""), 120) for k in ("company", "system", "host", "event", "by")},
                        "date": e.get("date") or today(), "detail": clean_text(e.get("detail", ""))})
