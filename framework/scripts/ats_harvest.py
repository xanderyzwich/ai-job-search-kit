#!/usr/bin/env python3
"""Harvest listings from boards in the ATS map: search the picked employers' boards for the instance's terms and write the listings privately.

The map (framework/ats_boards/data/ats/<system>.csv) says WHERE a large employer's board is
and whether a script can search it. This script does ONE step of the sweep pipeline for those
boards, the listing harvest (step 3): it reads the PUBLIC map for where to search, PRIVATE
files for what to search for and whose boards, and writes what it finds to a PRIVATE folder.
It does not probe (step 2 is ats_probe.py --only on the picked boards, on the day), does
not dedup against the tracker, does not fetch postings (ats_fetch_postings.py does, from this
script's harvest.json), and does not score, write tracker rows or touch the sweep ledger
(framework/skills/ats-board-sweep.md is the method end to end).

Usage:
  ats_harvest.py <system> --out <dir> --terms <file> (--employers <file> | --company "<Name>" ... | --oldest N [--source <name>])
                 [--notes <file>] [--sweep-id <id>] [--data <data dir>] [--profile <file>]
                 [--max-pages N] [--max-age-days N] [--delay S] [--dry-run]
  ats_harvest.py <system> --out <dir> --all (--employers <file> | --company "<Name>" ... | --oldest N) [...]
  ats_harvest.py <system> --list [--notes <file>] [--source <name>] [--data <data dir>] [--max-age-days N]
  ats_harvest.py -h | --help

  <system>        a system the map has an adapter for (the working file's name)
  --list          print the rows of that system a script can search today (browserless = yes,
                  board_status = live) and stop: the candidates to show the owner. Each row
                  carries the instance's own `last_swept` and `listings_seen` for that board,
                  read from the notes file, and the rows are sorted the board swept longest ago
                  first, with the NEVER-SWEPT ones (no notes row, or a blank `last_swept`) first
                  of all. A notes file that does not exist yet means every board is never-swept.
                  No request is made and nothing is written
  --oldest        how many boards to choose BY RULE instead of by name: the N searchable boards
                  of the system (browserless = yes, board_status = live, checked within
                  --max-age-days) with the oldest `last_swept`, never-swept first, ties broken by
                  company name so the same files always choose the same boards. N is required
                  (there is no default) and is a whole number from 1 to 50. Not combined with
                  --company or --employers. See CHOOSING BY RULE below
  --source        keep only rows whose `source` column in the map is this name (one published
                  list, for example); with --list or --oldest only. A name no row of the system
                  carries is refused, with the sources that are present
  --out           folder for harvest.json, harvest_dropped.json and harvest_report.json. A
                  folder that already holds a harvest.json is refused: one run, one folder
                  (so one folder per system: private/temp/<sweep_id>/)
  --terms         text file, one search term per line; blank lines and # comments are skipped.
                  Required unless --all. A term file with no terms is refused
  --employers     text file, one company name per line (as the map spells it, any case); # comments
  --company       one company name; may be given several times, and together with --employers
  --notes         the instance's board notes (CSV, schema in framework/CONTRACT.md), keyed like
                  the map: company, system, host, board_id, site (so an employer's two boards
                  on one system are two rows). With --list and --oldest it defaults to
                  private/data/ats_boards/board_notes.csv; a run that NAMES its employers reads
                  and stamps notes only when --notes is given. A board's
                  `terms` there replace the --terms file for that board, and its
                  `location_filter` keeps only listings whose location text holds one of its
                  |-separated pieces. After each board that answered, the script stamps that
                  board's row: last_swept, listings_seen, updated_on, sweep_id (the --sweep-id,
                  or BLANK when none was given) and a BLANK listings_kept (the old figure
                  described the previous sweep). It adds the row if it is missing and never
                  touches terms, location_filter or quirks
  --sweep-id      the open sweep's id, recorded in the report and the notes
  --data          the map's data folder (default framework/ats_boards/data); a private folder
                  of the same shape works too
  --profile       the instance's profile (default private/profile.yml); see DROPS below
  --max-pages     pages per term per board (default 5, at most 50)
  --max-age-days  a row whose last_checked is older is skipped, not searched (default 30). A
                  backstop, not the check: the sweep's own probe of the picked rows comes first
  --delay         seconds between requests (default 1.5, floor 1.0, at most 3600; a system with
                  its own floor in ats_adapters.CAPABILITIES is never asked faster than that)
  --all           pull the whole board with an EMPTY query instead of terms. Explicit on
                  purpose, and still held to --max-pages
  --dry-run       print the plan (which boards, which terms, how many requests at most) and
                  stop: no request is made and nothing is written
An option this script does not know is refused (exit 2), never ignored.

WHICH ROWS ARE SEARCHED. Only rows with `browserless = yes` AND `board_status = live` whose
`last_checked` is no older than --max-age-days. Anything else that was named is listed as
skipped with the reason and what to do next (the exact ats_probe.py command where a re-check
is the answer, "leave it" where the board refused a script). A name the map does not hold for
this system is reported, never guessed at. The OWNER picks the employers: there is no "every
row" option. A run with nothing to search exits 2 and writes nothing, so --out stays usable.

CHOOSING BY RULE (--oldest N). This is still the owner choosing: the owner sets the rule and
the number, and the script applies them where a session would otherwise have to pick names.
It is NOT an every-row option: N is required, has no default and stops at 50, and one run is
one system. Excluded employers (constraints.excluded_employers) are left out BEFORE the N are
counted, so they never use up a place. A searchable board whose check is older than
--max-age-days is not chosen: the plan counts those and prints the probe command that
refreshes them (and names the ones that would have been chosen first). THE DRY-RUN PLAN IS THE
CONFIRMATION STEP: it prints exactly which boards the rule chose and each one's last sweep
date, and a real run prints the same list again before its first request. Show the dry run to
the owner before running it for real. The rule moves on by itself: a board that answers is
stamped with today's `last_swept` in the notes file, so the next --oldest run chooses the
ones after it.

DROPS HAPPEN HERE, BEFORE ANY POSTING IS FETCHED, AND ARE COUNTED. The rules are the
instance's, read from its profile at run time; this script names the keys, never the values:
  role_criteria.level_avoid_words   a list; a listing whose TITLE holds one as a whole word
                                    (or phrase) is dropped and written to harvest_dropped.json
  constraints.excluded_employers    a list; a named employer whose company name holds one as a
                                    whole word (or phrase) is skipped with no request made
Every entry must be text (YAML reads a bare no, yes, on, off or a number as something else:
quote it), or the profile is refused. A --profile path that does not exist is refused; only
the DEFAULT profile being absent means "no rules", and the report says so. A profile that
cannot be read is refused, because a run that silently drops nothing is not the run that was
asked for.

A POLITE CLIENT, THE SAME RULES AS THE PROBE AND THE POSTING FETCHER. An identifying user
agent; a pause after every request, never under the system's own floor; a refusal (401/403)
stops that HOST for the rest of the run and is reported; a first 429 is waited out once, for
as long as its Retry-After asks and at least 30 seconds, and the page asked again; a 429 that
asks for more than two minutes, or a board's second 429 in the run (in a row or not), stops
the board and its host; nothing is retried around or bypassed; a redirect to another host is
not followed; TLS verification is never disabled; no sign-in, no form submission. The "at most
N request(s)" in the plan counts every re-ask, so it is a true ceiling.

THE END OF A TERM'S RESULTS is an empty page or a page shorter than the page size, never the
reported total alone (a total can be a reporting cap, or missing after the first page). When
the rows read fall short of the largest total the board reported, the report's `truncated`
says so; a total equal to a system's reporting cap is a floor, and `floors` says so.

THIS SCRIPT NEVER WRITES TO THE MAP OR ITS LOG. A board that answers 404/410, or whose search
is redirected to another host, goes into the report's `board_issues` with the probe command
that re-checks it and the ats_mark.py command to run if the re-check agrees; a refusal goes
there too (the probe records that verdict itself). A timeout, a 5xx or a certificate that
will not verify is reported and changes nothing.

THE BOUNDARY. --out, --terms, --notes (with --list too) and --employers are refused when they point inside the
public repository outside private/: search terms, employer picks and results are one person's
search and must never sit one `git add` from public.

OUTPUT, all in --out, REWRITTEN AFTER EVERY BOARD (temp file, then rename), so an interrupt
keeps the boards that finished; the report says `complete: false` until the last one is done:
  harvest.json          one record per listing kept. It carries the harvest row of
                        framework/skills/agent-contracts.md (company, role, url, comp, location,
                        remote, posted, live; comp is blank and remote and live are `unknown`
                        until the posting is read) and, beside it, system, host, board_id, site,
                        title (the same text as role), job_id, query, api_url and fetch_key
                        (what ats_fetch_postings.py needs to fetch the posting). One record per
                        job id per board, however many terms found it
  harvest_dropped.json  the listings dropped by level word or location filter, with the reason
  harvest_report.json   per board: terms run, requests, pages, listings seen, duplicates,
                        drops, kept, floors, anything that stopped it; plus `skipped`,
                        `not_in_map`, `board_issues`, `complete` and totals. `screened` in the
                        totals is the number the sweep ledger wants (listings seen, before drops).
                        `selection` says how the boards were chosen: `named`, or `oldest` with
                        the count, the source, each board chosen and its last sweep date, and
                        how many were left out as excluded or as past --max-age-days
"""
import csv
import json
import math
import os
import re
import shlex
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_adapters as adapters  # noqa: E402
import ats_common as common  # noqa: E402

UA = "ai-job-search-kit-ats-harvest/1.0 (anonymous read-only job search; see the project README)"
ROOT = Path(__file__).resolve().parent.parent.parent
MIN_DELAY = 1.0
DEFAULT_DELAY = 1.5
DEFAULT_PAGES = 5
PAGE_LIMIT = 50                  # the hard limit on --max-pages, with or without --all
DEFAULT_MAX_AGE = 30
MAX_DELAY = 3600                 # a pause longer than this is a typo (and time.sleep refuses an infinite one)
WAIT_429 = adapters.WAIT_429     # the 429 manners are defined once, in ats_adapters (base.ask_politely)
TERM_MAX = 120
NOTES_FIELDS = ["company", "system", "host", "board_id", "site", "terms", "location_filter", "quirks",
                "last_swept", "sweep_id", "listings_seen", "listings_kept", "updated_on"]
# the only columns this script writes; listings_kept is only ever BLANKED (it described the sweep before)
NOTES_WRITES = ("last_swept", "sweep_id", "listings_seen", "listings_kept", "updated_on")
# the harvest row of framework/skills/agent-contracts.md first, then what the later steps need
CONTRACT_FIELDS = ("company", "role", "url", "comp", "location", "remote", "posted", "live")
RECORD_FIELDS = CONTRACT_FIELDS + ("system", "host", "board_id", "site", "title", "job_id", "query", "api_url", "fetch_key")
ASKED = {}                       # what the last request's 429 asked for (`retry_after`), filled by ats_adapters.call
SWEEP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
VALUE_OPTS = ("--out", "--terms", "--employers", "--notes", "--sweep-id", "--data", "--profile",
              "--max-pages", "--max-age-days", "--delay", "--oldest", "--source")
LIST_OPTS = ("--data", "--max-age-days", "--notes", "--source")      # all that --list takes
OLDEST_MAX = 50                  # the most boards --oldest may choose in one run
GUARDED = ("--out", "--terms", "--notes", "--employers")


class Refused(Exception):
    """Bad input: say why, change nothing, exit 2."""


def call(url, body=None, accept="application/json"):
    """One request, never retried here: a 429 comes back so the run can count it, with what it
    asked for in ASKED. A redirect to another host is not followed."""
    return adapters.call(url, body, accept, tries=1, ua=UA, info=ASKED, same_host=True)


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def word_rx(phrases):
    """One regex that finds any of the phrases as whole words, or None when there are none."""
    parts = [r"\s+".join(re.escape(w) for w in p.split()) for p in phrases if p.split()]
    return re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")(?!\w)", re.I) if parts else None


def shown(path):
    """A path as a command should spell it: relative to the repository when it is inside it."""
    p = Path(path).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


# --- inputs -------------------------------------------------------------------------------

def parse(argv):
    args = list(argv[1:])
    opts = {name: None for name in VALUE_OPTS}
    flags = {"--dry-run": False, "--all": False, "--list": False}
    companies, pos = [], []
    k = 0
    while k < len(args):
        a = args[k]
        name, eq, val = a.partition("=")
        if name in opts or name == "--company":
            if not eq:
                if k + 1 >= len(args) or args[k + 1].startswith("--"):
                    raise Refused(f"{name} needs a value")
                val = args[k + 1]
                k += 1
            if not val.strip():
                raise Refused(f"{name} needs a value")
            if name == "--company":
                companies.append(val.strip())
            elif opts[name] is not None:
                raise Refused(f"{name} was given twice")
            else:
                opts[name] = val
        elif a in flags:
            flags[a] = True
        elif a.startswith("-"):
            # never ignored: a mistyped --dry-run would otherwise send real requests
            raise Refused(f"unknown option {a}")
        else:
            pos.append(a)
        k += 1
    return pos, opts, flags, companies


def read_lines(path, what):
    p = Path(path)
    if not p.is_file():
        raise Refused(f"{what} file {path} does not exist")
    out = []
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line not in out:
            out.append(line)
    return out


def check_terms(terms, adapter, where):
    for t in terms:
        if len(t) > TERM_MAX:
            raise Refused(f"a search term in {where} is longer than {TERM_MAX} characters")
        why = adapter.query_problem(t)
        if why:
            raise Refused(f"the search term {t!r} in {where} cannot be sent to {adapter.name}: {why}")


def read_notes(path):
    """(fields, rows) of the notes file; a missing file is an empty one with the standard header."""
    p = Path(path)
    if not p.exists():
        return list(NOTES_FIELDS), []
    with open(p, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields, rows = list(reader.fieldnames or []), list(reader)
    missing = [c for c in NOTES_FIELDS if c not in fields]
    if missing:
        raise Refused(f"the notes file {path} lacks column(s) {missing}; its columns are in framework/CONTRACT.md")
    for n, row in enumerate(rows, 2):
        if None in row or None in row.values():      # a rewrite would silently drop or invent a cell
            raise Refused(f"the notes file {path} has a ragged row (record {n}: wrong number of cells); fix it by hand first")
    return fields, rows


def notes_key(row, system=None):
    return (norm(row["company"]), system or norm(row.get("system")), norm(row["host"]), norm(row["board_id"]), norm(row["site"]))


def default_notes():
    """Where an instance keeps its board notes (framework/CONTRACT.md), for the two modes that
    read `last_swept` without being told a path: --list and --oldest. Measured from
    ats_common.REPO_ROOT, so a test's stand-in repository is what a test reads and writes."""
    return common.REPO_ROOT / "private" / "data" / "ats_boards" / "board_notes.csv"


def swept_on(note):
    """The date a notes row says its board was last swept, or None for NEVER: no row, a blank
    `last_swept`, or a value that is not a date."""
    try:
        return date.fromisoformat(((note or {}).get("last_swept") or "").strip())
    except ValueError:
        return None


def sweep_order(row, last):
    """Sort key: never-swept first, then the oldest sweep; ties by company name, then by the
    board's own ids, so the same files always give the same order."""
    return (last is not None, last or date.min, norm(row["company"]), norm(row["host"]), norm(row["board_id"]), norm(row["site"]))


def write_notes(path, fields, rows, bom=False):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f"{p.suffix}.{os.getpid()}.tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore", restval="", lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, p)


def stamp_notes(notes_path, system, board, sweep_id):
    """Stamp ONE board's row, now. Under the lock on the notes folder the file is read again,
    so an edit made while the run was in flight (a person's, or another system's harvest) is
    kept: only this board's row changes, and in it only NOTES_WRITES. A new stamp sets sweep_id
    to this run's id or blank and blanks listings_kept, which described the sweep before."""
    p = Path(notes_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    today = common.today()
    with common.locked(p.parent):
        bom = p.exists() and p.read_bytes()[:3] == b"\xef\xbb\xbf"
        fields, rows = read_notes(p)
        key = notes_key(board, system)
        row = next((r for r in rows if norm(r.get("system")) == system and notes_key(r) == key), None)
        if row is None:
            row = {f: "" for f in fields}
            row.update(company=board["company"], system=system, host=board["host"], board_id=board["board_id"], site=board["site"])
            rows.append(row)
        row.update(last_swept=today, sweep_id=sweep_id or "", listings_seen=str(board["listings_seen"]),
                   listings_kept="", updated_on=today)
        write_notes(p, fields, rows, bom)


def read_drop_rules(profile, explicit=False):
    """The instance's level words and excluded employers. Returns (level words, excluded
    employers, notes for the report). The keys are named here; the values never are.
    `explicit` means the caller typed the path: one that is not there is then a mistake, not
    an instance without a profile."""
    p = Path(profile)
    if not p.is_file():
        if explicit:
            raise Refused(f"--profile {profile} does not exist. The drop rules are part of the run; "
                          "leave --profile out only when the instance has no profile")
        return [], [], [f"no profile at {shown(p)}: no level or excluded-employer drops were applied"]
    try:
        import yaml
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except ImportError:
        raise Refused("the profile cannot be read without PyYAML, which the kit's other scripts already use; "
                      "the drop rules are part of the run, so it is not started without them")
    except Exception as e:
        raise Refused(f"the profile {shown(p)} did not parse ({type(e).__name__}); the drop rules are part of the run")
    if not isinstance(data, dict):
        raise Refused(f"the profile {shown(p)} is not a mapping of keys")

    def listed(section, key):
        value = (data.get(section) or {}).get(key) if isinstance(data.get(section), dict) else None
        if value is None:
            return None
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list) or any(not isinstance(v, str) for v in value):
            # YAML reads a bare no/yes/on/off as a boolean and a bare number as a number: a word
            # that became something else would be counted as a rule and match nothing
            raise Refused(f"{section}.{key} in the profile must be a list of words or names, each one text; "
                          "put quotes round an entry YAML reads as something else (no, yes, on, off, a number)")
        return [v.strip() for v in value if v.strip()]

    notes = []
    words = listed("role_criteria", "level_avoid_words")
    excluded = listed("constraints", "excluded_employers")
    if words is None:
        prose = (data.get("role_criteria") or {}).get("level_avoid") if isinstance(data.get("role_criteria"), dict) else None
        notes.append("role_criteria.level_avoid_words is not set: no level drop was applied"
                     + (" (role_criteria.level_avoid is set, but it is prose for a reader; "
                        "the words to drop on go in level_avoid_words)" if prose else ""))
    if excluded is None:
        notes.append("constraints.excluded_employers is not set: no employer was excluded")
    return words or [], excluded or [], notes


# --- the plan -----------------------------------------------------------------------------

def probe_command(csv_path, company):
    return f"python3 framework/scripts/ats_probe.py {shlex.quote(shown(csv_path))} --only {shlex.quote(company)}"


def mark_command(ats_dir, system, row, action, detail, several):
    cmd = (f"python3 framework/scripts/ats_mark.py {shlex.quote(shown(ats_dir))} {system} "
           f"{shlex.quote(row['company'])} {action} --detail {shlex.quote(detail)}")
    if several:                      # the employer has more than one board on this system: say which
        for opt, col in (("--host", "host"), ("--board-id", "board_id"), ("--site", "site")):
            if row[col]:
                cmd += f" {opt} {shlex.quote(row[col])}"
    return cmd


def next_step(row, csv_path):
    """What to do about a row that is not searched because of its status or verdict:
    (text, command or '')."""
    probe = probe_command(csv_path, row["company"])
    status, verdict = row["board_status"], row["browserless"]
    if status == "retired":
        return "leave it: someone saw this board gone. If it is seen working again, ats_mark.py (live) revives it", ""
    if verdict == "blocked":
        return "leave it: the board refused a script, and a refusal is never retried or worked around", ""
    if verdict == "needs-browser":
        return "leave it to a browser pass: a script cannot search this board", ""
    if verdict == "n/a":
        return "leave it: there is no central board to search", ""
    if verdict == "partial" and status == "live":
        return ("not swept by script: its search answers but a posting could not be fetched. "
                "If that may have changed, re-probe it and run the dry run again"), probe
    return "probe it (one board, one check), then run the dry run again", probe


def searchable_rows(system, csv_path, source=None):
    """The rows of one system a script can search (browserless = yes, board_status = live),
    kept to one `source` when one is given. An unknown source is refused with the ones present."""
    fields, rows = common.read_rows(csv_path)
    lacking = [c for c in ("company", "host", "board_id", "site", "browserless", "board_status", "last_checked") if c not in fields]
    if lacking:
        raise Refused(f"{csv_path} lacks column(s) {lacking}")
    if source:
        present = sorted({r.get("source", "") for r in rows if r.get("source")})
        if source not in present:
            raise Refused(f"no row of {system} has source {source!r}; the sources in {shown(csv_path)} are: {', '.join(present) or '(none)'}")
        rows = [r for r in rows if r.get("source") == source]
    return [r for r in rows if r["browserless"] == "yes" and r["board_status"] == "live"]


def row_problem(system, row, csv_path, max_age, today):
    """Why a row whose status and verdict allow a search is still not searched:
    (kind, reason, next step, re-check command), kind being 'ids', 'host' or 'stale'; or
    ('', '', '', '') when it can be. Also returns the age of its check in days (None when unusable)."""
    try:
        age = (today - date.fromisoformat(row["last_checked"])).days
    except (TypeError, ValueError):
        age = None
    absent = [k for k in common.ADAPTER_IDS[system] if not row[k]]
    if absent:
        return ("ids", f"no {', '.join(absent)} recorded",
                "the row's ids are incomplete: correct them with ats_mark.py (corrected), then probe it", ""), age
    if system != "amazon-jobs" and not adapters.valid_host(row["host"]):
        return ("host", "host is not a plain hostname",
                "the row's host is wrong: correct it with ats_mark.py (corrected), then probe it", ""), age
    if age is None or age > max_age or age < 0:
        how = "has no usable date" if age is None or age < 0 else f"is {age} days old"
        return ("stale", f"last_checked {how} (limit {max_age})", "re-verify it first, then run the dry run again",
                probe_command(csv_path, row["company"])), age
    return ("", "", "", ""), age


def select_oldest(system, csv_path, notes_rows, excluded, max_age, count, source=None):
    """The `count` searchable boards of one system swept longest ago, never-swept first, ties by
    company name. Excluded employers are left out BEFORE counting. A searchable row whose check
    is past --max-age-days (or whose ids are unusable) is not chosen; it is counted. Nothing
    here makes a request. Returns a dict: chosen [(row, last swept or None)], excluded [rows],
    stale [(row, last)], unusable [rows], pool (rows that could have been chosen)."""
    notes = {notes_key(n): n for n in notes_rows if norm(n.get("system")) == system}
    excluded_rx, today = word_rx(excluded), date.today()
    out = {"chosen": [], "excluded": [], "stale": [], "unusable": [], "pool": 0}
    ready = []
    for row in searchable_rows(system, csv_path, source):
        if excluded_rx and excluded_rx.search(row["company"]):
            out["excluded"].append(row)
            continue
        last = swept_on(notes.get(notes_key(row, system)))
        (kind, _, _, _), _ = row_problem(system, row, csv_path, max_age, today)
        if kind == "stale":
            out["stale"].append((row, last))
        elif kind:
            out["unusable"].append(row)
        else:
            ready.append((row, last))
    ready.sort(key=lambda pair: sweep_order(*pair))
    out["stale"].sort(key=lambda pair: sweep_order(*pair))
    out["pool"], out["chosen"] = len(ready), ready[:count]
    return out


def make_plan(system, csv_path, names, default_terms, notes_rows, excluded, max_age, pull_all, max_pages, picked=None):
    """Sort the named employers into boards to search, rows skipped (with why and what next),
    and names the map does not hold. `picked`, when given, is the rows --oldest chose: each is
    planned as ONE board (an employer's other boards on the system are not pulled in with it)
    and `names` is not read. Nothing here makes a request."""
    fields, rows = common.read_rows(csv_path)
    lacking = [c for c in ("company", "host", "board_id", "site", "browserless", "board_status", "last_checked") if c not in fields]
    if lacking:
        raise Refused(f"{csv_path} lacks column(s) {lacking}")
    by_name = {}
    for r in rows:
        by_name.setdefault(norm(r["company"]), []).append(r)
    notes = {notes_key(n): n for n in notes_rows if norm(n.get("system")) == system}
    excluded_rx = word_rx(excluded)
    adapter, cap = adapters.ADAPTERS[system], adapters.CAPABILITIES[system]
    pages = 1 if cap["paging"] == adapters.UNPROVEN else max_pages    # an unproven paging parameter is never sent
    today = date.today()
    targets, skipped, not_in_map, seen = [], [], [], set()
    work = []                                    # (row, how many boards its employer has on this system)
    if picked is not None:
        work = [(row, len(by_name.get(norm(row["company"]), []))) for row in picked]
    else:
        for name in names:
            if norm(name) in seen:
                continue
            seen.add(norm(name))
            hits = by_name.get(norm(name))
            if not hits:
                not_in_map.append(name)
                continue
            work += [(row, len(hits)) for row in hits]
    for row, boards in work:
        def skip(reason, next_="", recheck="", **more):
            entry = {"company": row["company"], "host": row["host"], "reason": reason, "next": next_, **more}
            if recheck:
                entry["recheck"] = recheck
            skipped.append(entry)
        if excluded_rx and excluded_rx.search(row["company"]):
            skip("excluded employer (constraints.excluded_employers in the profile)", excluded=True)
            continue
        if row["board_status"] != "live":
            skip(f"board_status is {row['board_status'] or 'blank'}, not live (browserless is {row['browserless'] or 'blank'})",
                 *next_step(row, csv_path))
            continue
        if row["browserless"] != "yes":
            skip(f"browserless is {row['browserless'] or 'blank'}, not yes", *next_step(row, csv_path))
            continue
        (kind, reason, next_, recheck), age = row_problem(system, row, csv_path, max_age, today)
        if kind:
            skip(reason, next_, recheck)
            continue
        note = notes.get(notes_key(row, system), {})
        own = [t.strip() for t in (note.get("terms") or "").split("|") if t.strip()]
        if own:
            check_terms(own, adapter, f"the notes row for {row['company']}")
        queries = [""] if pull_all else (list(dict.fromkeys(own)) or list(default_terms))
        if not queries:
            raise Refused(f"no search terms for {row['company']}: the terms file is empty and its notes row has none. "
                          "An empty search is the whole board; ask for that with --all")
        where = [w.strip() for w in (note.get("location_filter") or "").split("|") if w.strip()]
        targets.append({"row": row, "queries": queries, "own_terms": bool(own) and not pull_all,
                        "location_filter": where, "several": boards > 1, "age": age, "pages": pages,
                        "last_swept": swept_on(note),
                        # every page once, plus the ONE re-ask a board can cost (ats_adapters.ask_politely)
                        "most": len(queries) * pages + 1})
    return targets, skipped, not_in_map


def capability_notes(system, pull_all):
    """What is unproven about this system, said in the plan as well as in the report."""
    cap, out = adapters.CAPABILITIES[system], []
    if cap["keyword"] == adapters.UNPROVEN and not pull_all:
        out.append("keyword search is unproven for this system: check that the results change with the term")
    if cap["paging"] == adapters.UNPROVEN:
        out.append("no paging parameter is proven for this system: the first page of each term only, whatever --max-pages says")
    return out


# --- the run ------------------------------------------------------------------------------

def host_of(url):
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def public_detail(detail, fallback):
    """A --detail this script writes into a command must be one a public file accepts."""
    return detail if not common.personal(detail) else fallback


def harvest_board(system, target, pause, level_rx, csv_path, records, dropped, issues, state):
    """Search one board for its terms. Appends kept listings to `records`, dropped ones to
    `dropped`, anything about the board itself to `issues`; returns the board's report entry.
    `state` is the run's memory across boards: `counts` (429s per board) and `stopped_hosts`."""
    adapter, cap = adapters.ADAPTERS[system], adapters.CAPABILITIES[system]
    row, where = target["row"], [w.lower() for w in target["location_filter"]]
    ats_dir = Path(csv_path).parent
    host = host_of(adapter.request(row)[0])
    out = {"company": row["company"], "host": row["host"], "board_id": row["board_id"], "site": row["site"],
           "terms_from": "notes" if target["own_terms"] else ("--all" if target["queries"] == [""] else "terms file"),
           "queries_run": [], "requests": 0, "pages": 0, "listings_seen": 0, "duplicates": 0,
           "dropped_level": 0, "dropped_location": 0, "location_unknown": 0, "kept": 0,
           "floors": [], "truncated": [], "stopped": "", "notes": [], "answered": False}
    if host in state["stopped_hosts"]:
        out["stopped"] = f"not asked: {state['stopped_hosts'][host]} earlier in this run"
        return out
    if cap["keyword"] == adapters.UNPROVEN and target["queries"] != [""]:
        out["notes"].append("keyword search is unproven for this system: check that the results change with the term")
    if target["queries"] == [""]:
        out["notes"].append("an empty query is not always the whole board: a board can scope it (by location, for one), "
                            "so read the total as a lower bound")
    seen, seen_elsewhere = set(), set()
    transient = 0
    board = common.board_key(row)

    def issue(kind, saw, then, alt=""):
        entry = {"company": row["company"], "system": system, "host": row["host"], "board_id": row["board_id"],
                 "site": row["site"], "kind": kind, "seen": saw,
                 "recheck": probe_command(csv_path, row["company"]), "then": then}
        if alt:
            entry["or"] = alt
        issues.append(entry)

    for query in target["queries"]:
        label = query or "(empty query: the whole board)"
        out["queries_run"].append(query)
        offset, reported = 0, None
        for page_no in range(target["pages"]):
            page, sent, stop, waited = adapters.ask_politely(
                lambda: adapter.search(row, query, offset, call=call), state["counts"], board, ASKED)
            out["requests"] += sent
            time.sleep(pause)
            if waited:
                out["notes"].append(f"{label}: a 429 on page {page_no + 1} was waited out for {waited}s and the page asked again")
            if stop:
                out["stopped"] = stop
                state["stopped_hosts"][host] = "this host answered 429 and was left alone"
                return out
            status = page.status
            asked_url = adapter.request(row, query, offset)[0]
            asked, landed = host_of(asked_url), host_of(page.final_url)
            elsewhere = bool(landed and asked and landed != asked)
            downgraded = asked_url.startswith("https:") and str(page.final_url).startswith("http:")
            if elsewhere or downgraded or 300 <= status < 400:
                to = landed if elsewhere else ("plain http on the same host" if downgraded else "another address")
                saw = f"search is redirected to {to}"
                out["stopped"] = saw + "; it was not followed and nothing was read from it"
                detail = public_detail(f"search redirects to {to}", "search redirects to another host")
                issue("redirected", saw, mark_command(ats_dir, system, row, "retired", detail, target["several"]),
                      "if the employer now uses another board, mark it moved instead of retired: "
                      "ats_mark.py --help lists the --to-host, --to-board-id and --to-site it takes")
                return out
            if status in (404, 410):
                saw = f"search answers HTTP {status}"
                out["stopped"] = saw
                issue("gone", saw, mark_command(ats_dir, system, row, "retired", saw, target["several"]))
                return out
            if status in (401, 403):
                out["stopped"] = f"search refused (HTTP {status}); not retried, not worked around"
                state["stopped_hosts"][host] = f"this host refused a search (HTTP {status})"
                issue("refused", f"search refused (HTTP {status})",
                      "nothing to mark by hand: the probe records a refusal itself (browserless = blocked)")
                return out
            if status != 200:
                if status == -1:
                    why = "TLS certificate did not verify (verification is never disabled)"
                elif adapters.is_transient(status):
                    why = "network error" if status == 0 else f"HTTP {status}"
                else:
                    out["stopped"] = (f"search answered HTTP {status}; re-check the board: "
                                      + probe_command(csv_path, row["company"]))
                    return out
                transient += 1
                out["notes"].append(f"{label}: {why} on page {page_no + 1}; a transient failure, nothing changed")
                if transient >= 2:
                    out["stopped"] = "two transient failures in a row; left alone for this run, nothing changed"
                    return out
                break                                   # this term is over; the next one gets one try
            transient = 0
            if not page.shape_ok:
                out["stopped"] = ("search returned an unexpected shape; re-check the board: "
                                  + probe_command(csv_path, row["company"]))
                return out
            out["answered"] = True
            out["pages"] += 1
            total = page.total if isinstance(page.total, int) and not isinstance(page.total, bool) else None
            if total is not None:
                reported = max(reported or 0, total)    # a later page that reports less, or nothing, lowers nothing
            if page_no == 0 and cap["count_cap"] and page.total == cap["count_cap"]:
                out["floors"].append(f"{label}: total {page.total} is the API's reporting cap, so it is a floor; "
                                     "the real count is higher and needs narrower terms to see")
            for item in page.listings:
                key = item["job_id"] or item["url"] or f"{item['title']}|{item['location']}"
                if key in seen:
                    out["duplicates"] += 1
                    continue
                record = {"company": row["company"], "role": item["title"], "url": item["url"], "comp": "",
                          "location": item["location"], "remote": "unknown", "posted": item["posted"], "live": "unknown",
                          "system": system, "host": row["host"], "board_id": row["board_id"], "site": row["site"],
                          "title": item["title"], "job_id": item["job_id"], "query": query,
                          "api_url": item["api_url"], "fetch_key": item["fetch_key"]}
                record = {k: record[k] for k in RECORD_FIELDS}
                hit = level_rx.search(item["title"]) if level_rx else None
                if hit:
                    seen.add(key)
                    out["listings_seen"] += 1
                    out["dropped_level"] += 1
                    dropped.append({**record, "dropped": "level word in the title", "matched": hit.group(0)})
                    continue
                # the location is judged BEFORE the id is taken as seen: two positions can share one
                # requisition number, and the one in the right place must not be lost as a duplicate
                # of the one that was dropped
                if where and item["location"] and not any(w in item["location"].lower() for w in where):
                    there = (key, item["location"].lower())
                    if there in seen_elsewhere:
                        out["duplicates"] += 1
                        continue
                    seen_elsewhere.add(there)
                    out["listings_seen"] += 1
                    out["dropped_location"] += 1
                    dropped.append({**record, "dropped": "location filter"})
                    continue
                seen.add(key)
                out["listings_seen"] += 1
                if where and not item["location"]:
                    out["location_unknown"] += 1         # nothing to judge it by: kept, and counted
                out["kept"] += 1
                records.append(record)
            got = page.count()
            offset += got
            of = reported if reported is not None else "an unknown total"
            if got == 0 or got < cap["page_size"]:
                # the end of the results: an empty page or a short one, never the total alone
                if reported is not None and offset < reported:
                    out["truncated"].append(f"{label}: the results ended at {offset} row(s) though the board reported "
                                            f"{reported}; read the count as incomplete")
                break
            if cap["paging"] == adapters.UNPROVEN:
                out["truncated"].append(f"{label}: first page only ({offset} of {of}); "
                                        "no paging parameter is proven for this system")
                break
            if cap["max_offset"] and offset >= cap["max_offset"]:
                out["truncated"].append(f"{label}: rows stop at offset {cap['max_offset']} on this system")
                break
            if page_no == target["pages"] - 1:
                out["truncated"].append(f"{label}: stopped at --max-pages {target['pages']} with {offset} of {of} rows read")
    return out


def write_json(path, data):
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def list_candidates(system, csv_path, max_age, notes_path, source=None):
    """Print the rows a script can search today, the board swept longest ago first and the
    never-swept ones first of all: what to show the owner. No request, no write."""
    rows = searchable_rows(system, csv_path, source)
    there = Path(notes_path).is_file()
    notes = {notes_key(n): n for n in read_notes(notes_path)[1] if norm(n.get("system")) == system}
    today = date.today()
    listed = sorted(((r, notes.get(notes_key(r, system))) for r in rows), key=lambda pair: sweep_order(pair[0], swept_on(pair[1])))
    print(f"ats_harvest: {system} rows a script can search (browserless = yes, board_status = live), from {shown(csv_path)}"
          + (f", source {source}" if source else ""))
    print(f"  the board swept longest ago first, never-swept first of all; last_swept and listings_seen are this instance's, from {shown(notes_path)}"
          + ("" if there else " (no such file yet: every board is never-swept)"))
    print("  last_swept | listings_seen | company | host | site | last_checked | open_jobs")
    for r, note in listed:
        try:
            age = (today - date.fromisoformat(r.get("last_checked", ""))).days
        except (TypeError, ValueError):
            age = None
        stale = "" if age is not None and 0 <= age <= max_age else f"   (not checked within {max_age} days: probe it before sweeping)"
        last = swept_on(note)
        print(f"  {last.isoformat() if last else 'never'} | {(note or {}).get('listings_seen', '') if last else ''} | "
              f"{r['company']} | {r.get('host', '')} | {r.get('site', '')} | {r.get('last_checked', '')} | {r.get('open_jobs', '')}{stale}")
    print(f"ats_harvest: {len(listed)} row(s). The owner picks: by name (--company / --employers), or by rule with --oldest N, "
          "which takes the N at the top of this list that were checked recently enough. Then probe the picks today "
          "(ats_probe.py --only) and run the dry run")
    return 0


def run(argv):
    pos, opts, flags, companies = parse(argv)
    if len(pos) != 1:
        raise Refused("give exactly one system (the working file's name, for example workday)")
    system = pos[0]
    if not common.SYSTEM_NAME.fullmatch(system) or system not in adapters.ADAPTERS:
        raise Refused(f"no adapter for {system!r}; the systems a script can search are {', '.join(sorted(adapters.ADAPTERS))}")
    dry, pull_all = flags["--dry-run"], flags["--all"]
    try:
        max_pages = int(opts["--max-pages"]) if opts["--max-pages"] else DEFAULT_PAGES
        max_age = int(opts["--max-age-days"]) if opts["--max-age-days"] else DEFAULT_MAX_AGE
        delay = float(opts["--delay"]) if opts["--delay"] else DEFAULT_DELAY
    except ValueError:
        raise Refused("--max-pages and --max-age-days are whole numbers and --delay is a number of seconds")
    if not 1 <= max_pages <= PAGE_LIMIT:
        raise Refused(f"--max-pages must be 1 to {PAGE_LIMIT}")
    if max_age < 0:
        raise Refused("--max-age-days cannot be negative")
    if not (math.isfinite(delay) and MIN_DELAY <= delay <= MAX_DELAY):
        raise Refused(f"--delay must be a number of seconds from {MIN_DELAY} to {MAX_DELAY}; "
                      "a faster pace is refused because these are other people's servers")
    oldest, source = None, opts["--source"]
    if opts["--oldest"] is not None:
        if not re.fullmatch(r"\d{1,4}", opts["--oldest"].strip()) or not 1 <= int(opts["--oldest"]) <= OLDEST_MAX:
            raise Refused(f"--oldest takes how many boards to choose, a whole number from 1 to {OLDEST_MAX}; there is no default "
                          "and no every-row option")
        oldest = int(opts["--oldest"])
    data_dir = Path(opts["--data"]) if opts["--data"] else common.DATA
    csv_path = data_dir / "ats" / f"{system}.csv"
    if flags["--list"]:
        used = [n for n in VALUE_OPTS if opts[n] and n not in LIST_OPTS] + [f for f in ("--dry-run", "--all") if flags[f]]
        if used or companies:
            raise Refused("--list only reads the map and the notes: it takes --data, --max-age-days, --notes and --source, "
                          f"not {', '.join(used) or '--company'}")
        if opts["--notes"] and common.in_public_repo(opts["--notes"]):
            raise Refused(f"refusing --notes {opts['--notes']}: it is inside the PUBLIC repository (outside private/).\n"
                          "  The notes are one person's search; keep them under private/.")
        if not csv_path.is_file():
            raise Refused(f"{csv_path} does not exist; --data takes the map's data folder (the one that holds ats/)")
        try:
            return list_candidates(system, csv_path, max_age, opts["--notes"] or default_notes(), source)
        except BrokenPipeError:
            # the reader stopped reading (`--list | head`): a listing has nothing to finish, so end
            # quietly. Only here: a real run that loses its output must not look like a clean one
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            return 0
    if oldest and (companies or opts["--employers"]):
        raise Refused("--oldest chooses the boards by rule (the ones swept longest ago); give it, or name the employers "
                      "with --company / --employers, not both")
    if source and not oldest:
        raise Refused("--source narrows --list and --oldest to one published list; a run that names its employers has no use for it")
    if not opts["--out"]:
        raise Refused("--out <dir> is required (a folder under private/, for example private/temp/<sweep_id>)")
    for name in GUARDED:
        if opts[name] and common.in_public_repo(opts[name]):
            raise Refused(f"refusing {name} {opts[name]}: it is inside the PUBLIC repository (outside private/).\n"
                          "  Search terms, employer picks and results are one person's search; keep them under private/.")
    if pull_all and opts["--terms"]:
        raise Refused("--all pulls the whole board with an empty query; give it or --terms, not both")
    if not pull_all and not opts["--terms"]:
        raise Refused("--terms <file> is required (or --all, to pull whole boards with an empty query)")
    if not oldest and not companies and not opts["--employers"]:
        raise Refused("name the employers: --employers <file> or --company \"<Name>\", or choose by rule with --oldest N "
                      "(the owner picks them; there is no every-row option)")
    if opts["--sweep-id"] and not SWEEP_ID.fullmatch(opts["--sweep-id"]):
        raise Refused("--sweep-id is letters, digits, dots, dashes and underscores")
    out_dir = Path(opts["--out"])
    if out_dir.exists() and not out_dir.is_dir():
        raise Refused(f"--out {out_dir} is not a folder")
    if (out_dir / "harvest.json").exists():
        raise Refused(f"{out_dir} already holds a harvest.json (an interrupted run leaves one too, marked "
                      "`complete: false` in its report); one run, one folder: give a fresh --out")
    if not csv_path.is_file():
        raise Refused(f"{csv_path} does not exist; --data takes the map's data folder (the one that holds ats/)")
    adapter = adapters.ADAPTERS[system]

    terms = []
    if not pull_all:
        terms = read_lines(opts["--terms"], "--terms")
        if not terms:
            raise Refused(f"{opts['--terms']} holds no search terms. An empty search is the whole board; ask for that with --all")
        check_terms(terms, adapter, "the terms file")
    names = list(companies) + (read_lines(opts["--employers"], "--employers") if opts["--employers"] else [])
    if not names and not oldest:
        raise Refused("no employers were named")
    # --oldest reads last_swept from the notes and its stamps are what move a board down the
    # order, so it always has a notes file: the one given, or the instance's own (CONTRACT.md)
    notes_file = opts["--notes"] or (default_notes() if oldest else None)
    notes_rows = read_notes(notes_file)[1] if notes_file else []
    level_words, excluded, rule_notes = read_drop_rules(opts["--profile"] or ROOT / "private" / "profile.yml",
                                                        explicit=bool(opts["--profile"]))
    chosen = select_oldest(system, csv_path, notes_rows, excluded, max_age, oldest, source) if oldest else None
    targets, skipped, not_in_map = make_plan(system, csv_path, names, terms, notes_rows, excluded, max_age, pull_all, max_pages,
                                             picked=[row for row, _ in chosen["chosen"]] if oldest else None)
    if oldest:                                   # an excluded employer was never a candidate: reported, like a named one
        skipped += [{"company": r["company"], "host": r["host"], "next": "", "excluded": True,
                     "reason": "excluded employer (constraints.excluded_employers in the profile)"} for r in chosen["excluded"]]
    selection = {"rule": "named"}
    if oldest:
        selection = {"rule": "oldest", "count": oldest, "source": source or "", "searchable_after_exclusions": chosen["pool"],
                     "chosen": [{"company": r["company"], "host": r["host"], "board_id": r["board_id"], "site": r["site"],
                                 "last_swept": last.isoformat() if last else ""} for r, last in chosen["chosen"]],
                     "excluded_before_counting": len(chosen["excluded"]), "stale_not_considered": len(chosen["stale"]),
                     "unusable_not_considered": len(chosen["unusable"])}
    pause = max(delay, adapters.CAPABILITIES[system]["min_delay"])
    most = sum(t["most"] for t in targets)
    pages = targets[0]["pages"] if targets else max_pages

    print(f"ats_harvest: {system}, {len(targets)} board(s) to search, {len(skipped)} skipped, {len(not_in_map)} not in the map")
    print(f"  pace: one request every {pause}s; at most {pages} page(s) per term; at most {most} request(s) in all, "
          "the one re-ask a board's 429 can cost included"
          + (f" (the system's own floor raised --delay from {delay}s)" if pause > delay else ""))
    for n in capability_notes(system, pull_all):
        print(f"  NOTE: {n}")
    print(f"  drop rules: {len(level_words)} level word(s), {len(excluded)} excluded employer(s)")
    for n in rule_notes:
        print(f"  NOTE: {n}")
    if oldest:
        # the choice, printed BEFORE any request, in a dry run and in a real one alike
        short = "" if len(chosen["chosen"]) == oldest else f" (only {len(chosen['chosen'])} could be chosen)"
        print(f"  chosen by rule, --oldest {oldest}" + (f" --source {source}" if source else "") + f"{short}: the searchable board(s) "
              f"swept longest ago, never-swept first, ties by company name; {chosen['pool']} could have been chosen, "
              f"{len(chosen['excluded'])} excluded employer(s) left out before counting")
        for k, (r, last) in enumerate(chosen["chosen"], 1):
            print(f"    {k}. {r['company']} ({r['host']}" + (f", site {r['site']}" if r["site"] else "") + f"): last swept {last.isoformat() if last else 'never'}")
        print(f"  notes: {shown(notes_file)} is where last_swept is read" + ("" if Path(notes_file).is_file() else " (no such file yet: every board is never-swept)")
              + ("" if dry else "; each board that answers is stamped there"))
        if chosen["stale"]:
            csv_shown = shlex.quote(shown(csv_path))
            print(f"  NOT CONSIDERED: {len(chosen['stale'])} searchable board(s) whose last_checked is past --max-age-days {max_age} "
                  "(or has no usable date). Refresh them with the probe, then run the dry run again:")
            print(f"      python3 framework/scripts/ats_probe.py {csv_shown}        (every row of the file; one board: add --only \"<Company>\")")
            edge = sweep_order(*chosen["chosen"][-1]) if len(chosen["chosen"]) == oldest else None
            ahead = [(r, last) for r, last in chosen["stale"] if edge is None or sweep_order(r, last) < edge][:oldest]
            for r, last in ahead:
                print(f"      would have been chosen first: {r['company']} (last swept {last.isoformat() if last else 'never'}): "
                      f"{probe_command(csv_path, r['company'])}")
        if chosen["unusable"]:
            print(f"  NOT CONSIDERED: {len(chosen['unusable'])} searchable row(s) with incomplete ids or a host that is not a host name; "
                  "correct them with ats_mark.py (corrected), then probe them")
    for t in targets:
        r = t["row"]
        what = "the whole board (--all)" if pull_all else f"{len(t['queries'])} term(s) from {'its notes row' if t['own_terms'] else 'the terms file'}"
        line = f"  {'would search' if dry else 'search'} {r['company']} ({system} {r['host']}): {what}, at most {t['most']} request(s)"
        if t["location_filter"]:
            line += f", location filter of {len(t['location_filter'])} piece(s)"
        print(line)
        if t["age"]:
            print(f"      last checked {t['age']} day(s) ago; the sweep's probe step for it is: {probe_command(csv_path, r['company'])}")
        if dry and not pull_all:
            for q in t["queries"]:
                print(f"      term: {q}")
    for s in skipped:
        print(f"  skipped {s['company']} ({s['host'] or 'no host'}): {s['reason']}")
        if s["next"]:
            print(f"      next: {s['next']}")
        if s.get("recheck"):
            print(f"      {s['recheck']}")
    for name in not_in_map:
        print(f"  not in the map for {system}: {name!r} (reported, not guessed; check the spelling against the working file)")
    if not targets:
        print("ats_harvest: nothing to search: " + ("the rule chose no board" if oldest else "no named employer has a row")
              + " a script may search today. "
              "No request was made and nothing was written" + (" (dry run)" if dry else "") + ".")
        return 2
    if dry:
        print("ats_harvest: dry run, no request was made and nothing was written")
        return 0

    level_rx = word_rx(level_words)
    records, dropped, issues, boards, notes_problems = [], [], [], [], []
    state = {"counts": {}, "stopped_hosts": {}}
    stamped = 0

    def write_all(complete):
        totals = {k: sum(b[k] for b in boards) for k in ("requests", "pages", "listings_seen", "duplicates", "dropped_level",
                                                        "dropped_location", "location_unknown", "kept")}
        totals["screened"] = totals["listings_seen"]
        totals["excluded_employers"] = sum(1 for s in skipped if s.get("excluded"))
        totals["boards_searched"] = sum(1 for b in boards if b["answered"])
        totals["boards_stopped"] = sum(1 for b in boards if b["stopped"])
        report = {"system": system, "date": common.today(), "sweep_id": opts["--sweep-id"] or "",
                  "complete": complete, "boards_planned": len(targets), "boards_done": len(boards),
                  "pull": "all" if pull_all else "terms", "delay": pause, "max_pages": max_pages, "max_age_days": max_age,
                  "request_ceiling": most, "selection": selection, "capabilities": adapters.CAPABILITIES[system],
                  "drop_rules": {"level_words": len(level_words), "excluded_employers": len(excluded), "notes": rule_notes},
                  "totals": totals, "employers": [{k: v for k, v in b.items() if k != "answered"} for b in boards],
                  "skipped": [{k: v for k, v in s.items() if k != "excluded"} for s in skipped],
                  "not_in_map": not_in_map, "board_issues": issues, "notes_stamped": stamped, "notes_problems": notes_problems}
        out_dir.mkdir(parents=True, exist_ok=True)
        write_json(out_dir / "harvest.json", records)
        write_json(out_dir / "harvest_dropped.json", dropped)
        write_json(out_dir / "harvest_report.json", report)
        return totals

    for t in targets:
        b = harvest_board(system, t, pause, level_rx, csv_path, records, dropped, issues, state)
        boards.append(b)
        if notes_file and b["answered"]:                # a board that never answered was not swept
            try:
                stamp_notes(notes_file, system, b, opts["--sweep-id"])
                stamped += 1
            except (Refused, OSError) as e:
                notes_problems.append(f"{b['company']}: its notes row was not stamped ({e})")
        write_all(complete=False)                       # after EVERY board: an interrupt keeps what finished
        print(f"  {b['company']:<28} terms={len(b['queries_run'])} requests={b['requests']} pages={b['pages']} "
              f"seen={b['listings_seen']} kept={b['kept']}" + (f"  STOPPED: {b['stopped']}" if b["stopped"] else ""), flush=True)
    totals = write_all(complete=True)

    print(f"ats_harvest: {totals['requests']} request(s), {totals['listings_seen']} listing(s) seen (screened), "
          f"{totals['duplicates']} duplicate(s), {totals['dropped_level']} dropped by level word, "
          f"{totals['dropped_location']} by location filter, {totals['kept']} kept")
    for b in boards:
        for line in b["floors"] + b["truncated"] + b["notes"]:
            print(f"  {b['company']}: {line}")
    for line in notes_problems:
        print(f"  NOTES: {line}")
    if issues:
        print(f"  BOARD ISSUES ({len(issues)}): nothing was marked. Re-check each with the probe, then mark what it confirms:")
        for i in issues:
            print(f"    {i['company']} ({i['host']}): {i['seen']}")
            print(f"      1. {i['recheck']}")
            print(f"      2. {i['then']}")
            if i.get("or"):
                print(f"         {i['or']}")
    print(f"  wrote {shown(out_dir / 'harvest.json')} ({len(records)}), harvest_dropped.json ({len(dropped)}), harvest_report.json"
          + (f"; stamped {stamped} notes row(s)" if notes_file else ""))
    print("  next: dedup harvest.json against the tracker, then fetch the survivors' postings with "
          "framework/scripts/ats_fetch_postings.py (framework/skills/ats-board-sweep.md)")
    return 0


def main(argv):
    if any(a in ("-h", "--help") for a in argv[1:]):
        print(__doc__)
        return 0
    try:
        return run(argv)
    except Refused as e:
        print(f"ats_harvest: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
