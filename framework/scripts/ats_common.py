#!/usr/bin/env python3
"""Shared shape of the ATS board map: the columns, the allowed values, and the observation log.

Imported by ats_identify.py, ats_probe.py, ats_harvest.py, ats_fetch_postings.py, ats_mark.py,
build_ats_index.py and validate_ats_boards.py so the column list and the vocabularies exist in ONE place.
Not run on its own. It imports the ats_adapters package for one thing, `ADAPTER_IDS` (which
systems have an adapter and the ids each needs); that package never imports this module.

A ROW HAS THREE PARTS, AND EACH HAS ONE KIND OF WRITER.
  identity      company, source, careers_url, host, board_id, site, front_end,
                identified_on, identified_by, confirmed_on, confirmed_by
                -> written when a board is identified or confirmed; the probe never touches it
  board status  board_status, status_on
                -> is the board still there? `live` when a search last answered, `unverified`
                   when none has been seen answering (or the last one did not), `retired` when
                   someone saw it gone; a row is never deleted for that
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
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_adapters  # noqa: E402  (one way only: nothing in that package imports this module)

DATA = Path(__file__).resolve().parent.parent / "ats_boards" / "data"
# The checkout this script lives in: the root `in_public_repo` measures from. A name of this
# module on purpose, so a test can stand a temp folder in for the repository and a guard that
# regresses writes there, never into the real tree.
REPO_ROOT = Path(__file__).resolve().parent.parent.parent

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
# the probe, the identifier, the marker, the validator and the harvester all read it from here,
# and it is DECLARED in the adapter package, where each system's module states its own `ids`
# beside its requests (ats_adapters/<system>.py). So a system added there is known here with
# no second list to edit. The package never imports this module, so there is no cycle.
ADAPTER_IDS = ats_adapters.ADAPTER_IDS
BY = ("script", "probe", "browser", "observed")       # who saw it; never who was searching or why

LOG_FIELDS = ["date", "company", "system", "host", "event", "by", "detail"]
EVENTS = ("identified", "confirmed", "probed", "recorded", "moved", "retired", "revived",
          "superseded", "corrected", "removed")
# The log is COUNTED per (company, system): every `identified` line is one row that came to be,
# every one of these is one row that ended, and the difference is the number of rows the working
# file must hold. So a writer that takes a row out, or replaces its board, owes one of these, and
# one that puts a board in (a filing, or the new board of a move) owes an `identified` line.
ENDS_A_ROW = ("moved", "superseded", "removed")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?:\(\d{3}\)\s*|\b\d{3}[.\-\s])\d{3}[.\-\s]\d{4}\b")
MONEY = re.compile(r"[$\u20ac\u00a3]\s?\d")            # a currency sign and a digit: a pay figure, never a board fact
# An AUTHOR speaking, not an employer's tagline quoted from its site ("Join our team", "We are
# hiring", "We need you"). So: I or we followed by a past-tense verb (or one of a few present
# ones an author uses), and my/our followed by something only a searcher owns. Two shapes
# that are facts about a site and not an author are let through: a numeral after a label word
# ("Phase I completed"), and a host that begins `me.` or `me-` ("redirects to me.example.com").
# QUOTED TEXT IS CHECKED LIKE ANY OTHER: wrapping a sentence in quotation marks does not make
# it the site's, so a label such as 'My applications' is refused too. Describe such a label
# in other words ("the applications tab"). If a real fact about a site trips a pattern, narrow
# THAT pattern here; never exempt a kind of punctuation.
_NOT_PAST = r"(?!(?:need|feed|seed|speed|succeed|exceed|proceed|breed|bleed|heed|embed)\b)"
_PAST = _NOT_PAST + r"[a-z]+ed|saw|found|got|went|sent|wrote|took|read|ran|heard|knew|thought|believe|think|could|did"
_LABELS = ("Phase", "Part", "Class", "Type", "Level", "Tier", "Stage", "Grade", "Series", "Section", "Title", "Group",
           "Volume", "Chapter", "Category", "Schedule", "Appendix", "Article", "Step", "Zone")
_NOT_NUMERAL = "".join(rf"(?<!{w} )" for w in _LABELS)      # "Phase I", "Level I": a Roman numeral, not a speaker
# Quotation MARKS are taken out before the first-person check (the words inside stay and are
# checked), so a verb cannot hide behind them: "I 'applied' here" reads as "I applied here".
# An apostrophe inside a word (I've, recruiters') is not a quotation mark and is kept.
# A contraction is caught with either apostrophe, the typewriter one and the typographic one
# (I've and I\u2019ve, we're and we\u2019re): a word processor writes the second.
QUOTE_MARKS = re.compile(r'["\u201c\u201d\u2018]|(?<!\w)[\'\u2019]|[\'\u2019](?!\w)')
FIRST_PERSON = re.compile(_NOT_NUMERAL + r"\bI (?:" + _PAST + r"|was|am|have|had|will|would|can|made)\b|\bI['\u2019](?:ve|m|d|ll)\b"
                          r"|\b[Ww]e['\u2019](?:ve|re|d|ll)\b"
                          r"|\b[Ww]e (?:" + _PAST + r"|were)\b"
                          r"|\b[Mm]y (?:earlier|own|note|notes|search|job search|sweep|tracker|application|applications|row|rows|"
                          r"recruiter|contact|contacts|resume|cv|interview|interviews|referral|manager|salary|offer|"
                          r"role|target|targets|list|shortlist)\b"
                          r"|\b[Oo]ur (?:earlier|own|note|notes|search|sweep|tracker|application|applications|row|rows)\b"
                          r"|\b(?:for|to|told|sent|gave|emailed|called) me(?![\w-])(?!\.\w)"
                          r"|\b[Ss]earched for\b"
                          r"|\b[Ss]omeone must\b")


def personal(text, kind="text"):
    """Why a piece of free text does not belong in a public file, or '' when it is fine.
    `kind="id"` is for a cell that holds a URL or a board's id, where a run of digits shaped
    like a phone number is part of the address and is not checked.

    A NET, NOT PROOF. It catches the shapes that are cheap to recognise (an address, a phone
    number, a currency amount, an author speaking in the first person); it cannot recognise a
    person's name, a search term or a private fact written in the third person. Text inside
    quotation marks is checked exactly like text outside them. The rule is
    still the writer's: one fact about the public site. The log is append-only, so a line this
    lets through cannot be taken back."""
    if EMAIL.search(text):
        return "a contact address"
    if kind != "id" and PHONE.search(text):
        return "a phone number"
    if MONEY.search(text):
        return "a currency amount"
    if FIRST_PERSON.search(QUOTE_MARKS.sub("", text)):        # quoted text is checked like any other
        return "first-person text"
    return ""


def in_public_repo(path):
    """True for a path inside this repository but not under private/ (which is its own,
    unpublished repository). The scripts that handle one person's employers, search terms or
    results refuse such a path: a file there is one `git add` from public.

    The path is resolved first, so a symlink or a `..` that leads into the public tree is
    caught. THE LIMIT: it measures from the checkout this script lives in (REPO_ROOT). A second
    clone or worktree of the public repository is "outside" to it and is not refused."""
    root = REPO_ROOT
    rp = Path(path).resolve()
    inside = rp == root or root in rp.parents
    private = (root / "private") == rp or (root / "private") in rp.parents
    return inside and not private


def bare_host(value):
    """True for a host name and nothing else: no scheme, path, port, space or address."""
    return bool(re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", value or ""))


def clean_text(text, limit=400):
    """One line, no leading character a spreadsheet would run as a formula."""
    t = re.sub(r"\s+", " ", str(text)).strip()
    return t.lstrip("=+@-\t ")[:limit].rstrip()       # strip AFTER the cut: it can land on a space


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
    say) cannot overwrite each other's rows. A no-op where the platform has no flock, and
    where the folder does not exist: it never creates one (a mistyped path must not appear
    on disk). The lock file, `.lock`, stays in the folder and is ignored by git."""

    def __init__(self, ats_dir):
        self.path = Path(ats_dir) / ".lock"

    def __enter__(self):
        self.fh = None
        try:
            import fcntl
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


def update_row(path, key, changes, guard=None):
    """Under the folder lock, re-read the file, change the one row with that board_key, write
    it back. Returns False, writing nothing, when the row is no longer there (someone moved,
    corrected or removed it, so its ids changed) or when `guard` says no. `guard` is called
    with the row AS IT IS NOW, not as the caller last read it, and returns True to go ahead:
    it is how a long run declines to overwrite a mark made while it was in flight."""
    path = Path(path)
    with locked(path.parent):
        fields, rows = read_rows(path)
        hit = [r for r in rows if board_key(r) == key]
        if len(hit) != 1:
            return False
        if guard is not None and not guard(hit[0]):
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
