#!/usr/bin/env python3
"""Harvest listings from boards in the ATS map: search the picked employers' boards for the instance's terms and write the listings privately.

The map (framework/ats_boards/data/ats/<system>.csv) says WHERE a large employer's board is
and whether a script can search it. This script does ONE step of the sweep pipeline for those
boards, the listing harvest (steps 2 and 3): it reads the PUBLIC map for where to search, PRIVATE
files for what to search for and whose boards, and writes what it finds to a PRIVATE folder.
It does not probe: its first search of a board IS the check that the board still answers
(ats_probe.py proves a board the first time, re-checks one this script reported, and
refreshes rows past --max-age-days). It does
not dedup against the tracker, does not fetch postings (ats_fetch_postings.py does, from this
script's harvest.json), and does not score, write tracker rows or touch the sweep ledger
(framework/skills/ats-board-sweep.md is the method end to end).

Usage (run from the repository root, like every command this script prints):
  ats_harvest.py <system> --out <dir> --terms <file> (--employers <file> | --company "<Name>" ... | --oldest N [--source <name>])
                 [--notes <file> | --no-notes] [--sweep-id <id>] [--data <data dir>] [--profile <file>]
                 [--max-pages N] [--max-age-days N] [--delay S] [--dry-run]
  ats_harvest.py <system> --out <dir> --all (--employers <file> | --company "<Name>" ... | --oldest N [--source <name>]) [...]
  ats_harvest.py <system> --vocab --out <dir> (--employers <file> | --company "<Name>" ... | --oldest N [--source <name>])
                 [--vocab-terms <file>] [--notes <file> | --no-notes] [--sweep-id <id>] [--data <data dir>]
                 [--profile <file>] [--max-age-days N] [--delay S] [--dry-run]
  ats_harvest.py <system> --list [--notes <file> | --no-notes] [--source <name>] [--data <data dir>] [--max-age-days N]
  ats_harvest.py -h | --help

  <system>        a system the map has an adapter for (the working file's name)
  --list          print the rows of that system a script can search today (browserless = yes,
                  board_status = live) and stop: the candidates to show the owner. Each row
                  carries the instance's own `last_swept`, `listings_seen`, `last_attempted` and
                  `last_outcome` for that board, read from the notes file (and its `board_id`
                  where the system's API is one shared host, so the row's host tells nothing
                  apart), and the rows are
                  sorted the board whose turn was longest ago first, with the NEVER-SWEPT ones
                  (no notes row, a blank `last_swept`, or a value that is not a date, which is
                  shown as unreadable) first of all. A notes file that does not exist yet means
                  every board is never-swept. On a system whose capabilities say identity is
                  `by-eye`, a row nobody has confirmed (a blank `confirmed_on`) is marked; that
                  warns and holds nothing back. No request is made and nothing is written
  --oldest        how many boards to choose BY RULE instead of by name: the N searchable boards
                  of the system (browserless = yes, board_status = live, checked within
                  --max-age-days) whose turn was longest ago, never-swept first, ties broken by
                  company name so the same files always choose the same boards. N is required
                  (there is no default) and is a whole number from 1 to 50, in plain digits. Not
                  combined with --company or --employers. Where it can choose nothing because
                  no row of the system is searchable yet, the plan says why and prints the
                  probe command, as --list does. See CHOOSING BY RULE below
  --vocab         the VOCABULARY PASS instead of a harvest: see below. Takes --vocab-terms, not
                  --terms or --all
  --vocab-terms   text file of vocabulary words, one per line, # comments (default
                  private/data/ats_boards/vocab.txt). This script holds no words of its own. A
                  line that repeats an earlier word in another case is left out, and a line of
                  several words is kept as it is; the plan says so for each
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
                  on one system are two rows). EVERY RUN READS AND STAMPS THEM, named or by
                  rule: the default is private/data/ats_boards/board_notes.csv and --notes
                  gives another path. A board's `terms` there replace the --terms file for that
                  board, and its `location_filter` keeps only listings whose location text holds
                  one of its |-separated pieces. After EVERY board the run tried, the script
                  stamps that board's row: last_attempted and last_outcome (answered, refused,
                  gone, unusable or failed) and updated_on; and, when the board answered a harvest,
                  last_swept, listings_seen, sweep_id (the --sweep-id, or BLANK when none was
                  given) and a BLANK listings_kept (the old figure described the previous
                  sweep). It adds the row if it is missing, adds the newer columns to a file
                  whose header predates them, and never touches terms, location_filter or
                  quirks. A `last_swept` or `last_attempted` that is not a date is read as never
                  and the plan warns about it. A notes file with two rows for one board, or a
                  header that names a column twice, is REFUSED before any request, with the
                  lines or the column named, and nothing is rewritten
  --no-notes      read no notes and stamp none: no board's own terms or location filter is
                  applied, every board counts as never-swept, and nothing records the run. Not
                  with --notes
  --sweep-id      the open sweep's id, recorded in the report and the notes
  --data          the map's data folder (default framework/ats_boards/data); a private folder
                  of the same shape works too
  --profile       the instance's profile (default private/profile.yml); see DROPS below
  --max-pages     pages per term per board (default 5, at most 50)
  --max-age-days  a row whose last_checked is older is skipped, not searched (default 30): the
                  plan prints the probe command that refreshes it
  --delay         seconds between requests (default 1.5, floor 1.0, at most 3600; a system with
                  its own floor in ats_adapters.CAPABILITIES is never asked faster than that)
  --all           pull the whole board with an EMPTY query instead of terms. Explicit on
                  purpose, and still held to --max-pages
  --dry-run       print the plan (which boards, which terms, how many requests at most) and
                  stop: no request is made and nothing is written
An option this script does not know is refused (exit 2), never ignored.
EXIT CODES. 0: at least one board answered (or a dry run, --list or --help). 1: the run was
made and NO board answered: the reports are written, the board issues say what to do, and
there is nothing to dedup. 2: refused input, or nothing to search; nothing was written.

WHICH ROWS ARE SEARCHED. Only rows with `browserless = yes` AND `board_status = live` whose
`last_checked` is no older than --max-age-days. Anything else that was named is listed as
skipped with the reason and what to do next (the exact ats_probe.py command where a re-check
is the answer, "leave it" where the board refused a script, and NEVER the probe again for a
row the probe has already checked and could not place: its `method` is printed with the marks
to choose from). A name the map does not hold for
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
the owner before running it for real.
THE ORDER, AND HOW THE RULE MOVES ON. A board's turn is the later of its `last_swept` and its
`last_attempted` (an answered attempt that was not a sweep, which is a vocabulary pass, takes
no turn). Every board a run tries is stamped, so the next --oldest run chooses the ones
after it. What the stamp says decides what happens next:
  answered   swept; it goes to the back of the order
  failed     transient: a timeout, a 5xx, a certificate that would not verify or a 429 stop.
             Nothing durable was learned, so it is eligible again when its turn comes round
  refused    a 401/403. HELD: not chosen again by --oldest (see below)
  gone       a 404 or 410, or a search redirected away. HELD
  unusable   the board answered, but not with anything this script can use: a 200 in a shape
             that is not the system's, a status that is neither transient nor one of the
             above (a 400, say), or a response too large to read in one response. HELD
A HELD board is not chosen again until the map row's `last_checked` is a LATER DATE than that
attempt, or the row has left the searchable set (a mark, or a probe verdict that is not
`yes`). Dates are whole days, so a check made on the day of the attempt does not count, and
the plan says so in dates: "a check made on or before <date> does not count; eligible after a
probe dated <the next day> or later, or name it with --company". The plan lists such boards
as WAITING ON A RE-CHECK, each with what to do: for a refusal, the ats_mark.py line that
records it (a refused board is not asked again; see A REFUSAL IS RECORDED below); otherwise
the probe command. A run that names the employer (--company) is not held back, because
naming is the owner's explicit choice, but its plan, dry or real, prints a WARNING naming
the earlier outcome and its date.

THE VOCABULARY PASS (--vocab). What a board calls its jobs decides which terms find them. For
each chosen board this asks ONE page per vocabulary word and records, per word, the total the
board reported and the titles on that page, in vocab_report.json in --out, and prints a
table. For a system that returns the whole board in one request (`paging` is `whole-board`
in its capabilities) it makes ONE request per board and counts the words in the titles here.
The request ceiling it prints is true: per board, one request per word (or one in all for a
whole-board system) plus the one re-ask a 429 can cost. Run it ONCE per board, on that
board's first sweep, not every sweep. It stamps `vocab_on`, `last_attempted` and
`last_outcome` in the notes and never `last_swept`, so it takes no turn in the order; A PASS
THAT ONLY FAILED (a transient failure) STAMPS NOTHING AT ALL, for the same reason: an attempt
date would move the board to the back. It NEVER writes a board's `terms`: a
person or the coordinating session reads the report and writes them. For a whole-board system
the report also lists the titles that matched NO word (`unmatched_total`, `unmatched_titles`):
those are the ones that show vocabulary the word list lacks. The words come from a
private file; this public script contains none. Level drops are not applied (the report is
about titles as the board writes them); excluded employers are still never contacted.

LOCAL KEYWORD MATCHING IS BY WHOLE WORD. For a system whose API has no keyword search
(`keyword` is `local`) a harvest pulls the board ONCE, whatever the number of terms, and keeps
a listing for a term when every word of the term is in its title AS A WORD OF ITS OWN (case
ignored, Unicode-aware word boundaries): a term is never found inside a longer word.
`listings_seen`, and so `screened`, then count the listings that MATCHED A TERM, not the
board; the board's own size is `board_total`, per board and in the totals, and the report's
`screened_means` says which reading applies.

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

A POLITE CLIENT, THE SAME RULES AS THE PROBE AND THE POSTING FETCHER. One user agent for the
whole run (a browser's, ats_adapters.base.UA), never switched or varied after a refusal, and a
refused request is never sent again; a pause after every request, never under the system's own floor; a refusal (401/403)
stops that HOST for the rest of the run and is reported; a first 429 is waited out once, for
as long as its Retry-After asks and at least 30 seconds, and the page asked again; a 429 that
asks for more than two minutes, or a HOST's second 429 in the run (in a row or not, from one
board or from two), stops that host and every board still to be asked on it; nothing is
retried around or bypassed; a redirect to another host is
not followed; TLS verification is never disabled; no sign-in, no form submission. The "at most
N request(s)" in the plan counts every re-ask, so it is a true ceiling.

A REFUSAL IS RECORDED, NOT RE-ASKED. When a board answers 401/403 its board issue gives the
exact ats_mark.py line that writes the refusal into the map (`recorded --verdict blocked`,
with the selectors when the employer has several boards). No probe command is printed as the
next step: a probe would send the refused search again. The probe asks a refused board again
only when the owner deliberately chooses to, on a later day.

THE END OF A TERM'S RESULTS is an empty page or a page shorter than the page size, never the
reported total alone (a total can be a reporting cap, or missing after the first page). When
the rows read fall short of the largest total the board reported, the report's `truncated`
says so; a total equal to a system's reporting cap is a floor, and `floors` says so.

THIS SCRIPT NEVER WRITES TO THE MAP OR ITS LOG, AND NO STOP IS SILENT. Every board that
stopped is in the report's `board_issues` with a `kind`, what was seen (`seen`, a plain
sentence) and what to do next: `recheck` (a probe command, present ONLY where a probe is the
right next step), `then`, and sometimes `or`. The kinds:
  refused     401/403. `then` is the ats_mark.py line that records it. No probe
  gone        404/410. The probe re-check, then `ats_mark.py ... retired` if it agrees. Where
              the system's module says what a 404 means (`not_found`: a wrong board token or
              an employer that moved), no probe: the marks to choose from instead
  redirected  the search points at another host or at plain http; it was not followed
  unexpected  a 200 in a shape that is not the system's, or a status that is not an answer
  too-large   the response is too large to read in one response; none of it was read. The
              probe records such a row as `partial`
  throttled   a 429 stop: do not run against that host again today
  failed      two transient failures in a row: nothing to mark, eligible at its turn
What the notes are stamped with: `refused` for refused; `gone` for gone and redirected;
`unusable` for unexpected and too-large; `failed` for throttled and failed.

THE BOUNDARY. --out, --terms, --vocab-terms, --notes (typed or the default, with --list too) and
--employers are refused when they point inside the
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
                        totals is the number the sweep ledger wants (listings seen, before
                        drops; on a local-match system, listings that matched a term:
                        `screened_means` says which, and `board_total` is the boards' size).
                        `max_pages` is null for a whole-board system, which pages nothing.
                        Each board's `outcome` is what the notes were stamped with.
                        `selection` says how the boards were chosen: `rule` is `named`, or
                        `oldest` with `count`, `source`, `chosen` (each board and its
                        `last_swept`), `searchable_after_exclusions`, `excluded_before_counting`,
                        `stale_not_considered`, `unusable_not_considered` and
                        `waiting_on_recheck`
  vocab_report.json     (--vocab only) per board and per word: the reported total and the titles
                        on the page; for a whole-board system also the titles no word matched;
                        `request_ceiling`, `complete`, and the same `selection`
A REAL RUN'S OUTPUT IS NOT TO BE PIPED THROUGH `head`: when the reader stops reading the run
dies after the board in flight and leaves a folder marked `complete: false`. Send it to a file.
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
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_adapters as adapters  # noqa: E402
import ats_common as common  # noqa: E402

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
                "last_swept", "sweep_id", "listings_seen", "listings_kept",
                "last_attempted", "last_outcome", "vocab_on", "updated_on"]
# columns added after the first schema: a file whose header lacks them is read as if they were
# blank, and upgraded under the lock by the first stamp (or by upgrade_notes)
NOTES_ADDED = ("last_attempted", "last_outcome", "vocab_on")
# the only columns this script writes; listings_kept is only ever BLANKED (it described the sweep before)
NOTES_WRITES = ("last_swept", "sweep_id", "listings_seen", "listings_kept", "last_attempted", "last_outcome",
                "vocab_on", "updated_on")
OUTCOMES = ("answered", "refused", "gone", "unusable", "failed")     # what `last_outcome` may hold
# --oldest does not choose a board with one of these again until the probe has checked it on a later date
NEEDS_RECHECK = ("refused", "gone", "unusable")
VOCAB_TITLES = 25                # the most titles kept per word when the words are counted locally
# the harvest row of framework/skills/agent-contracts.md first, then what the later steps need
CONTRACT_FIELDS = ("company", "role", "url", "comp", "location", "remote", "posted", "live")
RECORD_FIELDS = CONTRACT_FIELDS + ("system", "host", "board_id", "site", "title", "job_id", "query", "api_url", "fetch_key")
ASKED = {}                       # what the last request's 429 asked for (`retry_after`), filled by ats_adapters.call
SWEEP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
VALUE_OPTS = ("--out", "--terms", "--employers", "--notes", "--sweep-id", "--data", "--profile",
              "--max-pages", "--max-age-days", "--delay", "--oldest", "--source", "--vocab-terms")
LIST_OPTS = ("--data", "--max-age-days", "--notes", "--source")      # the value options --list takes (and --no-notes)
OLDEST_MAX = 50                  # the most boards --oldest may choose in one run
GUARDED = ("--out", "--terms", "--notes", "--employers", "--vocab-terms")


class Refused(Exception):
    """Bad input: say why, change nothing, exit 2."""


def call(url, body=None, accept="application/json"):
    """One request, never retried here: a 429 comes back so the run can count it, with what it
    asked for in ASKED. A redirect to another host is not followed."""
    return adapters.call(url, body, accept, tries=1, info=ASKED, same_host=True)      # the one user agent: base.UA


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
    flags = {"--dry-run": False, "--all": False, "--list": False, "--vocab": False, "--no-notes": False}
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


def read_words(path):
    """The vocabulary words of a file, one per line. Returns (words, how many lines were left
    out as a repeat of an earlier one in another case, how many hold more than one word).
    Matching ignores case, so `Example` and `example` are one word and the second is dropped;
    a line of several words is kept and counts a title only when it holds every one of them."""
    words, seen, repeats = [], set(), 0
    for line in read_lines(path, "--vocab-terms"):
        key = " ".join(line.lower().split())
        if key in seen:
            repeats += 1
            continue
        seen.add(key)
        words.append(line)
    return words, repeats, sum(1 for w in words if len(w.split()) > 1)


def check_terms(terms, adapter, where):
    for t in terms:
        if len(t) > TERM_MAX:
            raise Refused(f"a search term in {where} is longer than {TERM_MAX} characters")
        why = adapter.query_problem(t)
        if why:
            raise Refused(f"the search term {t!r} in {where} cannot be sent to {adapter.name}: {why}")


def read_notes(path):
    """(fields, rows) of the notes file; a missing file is an empty one with the standard header.
    A file written before NOTES_ADDED existed is accepted: those columns read as blank, and the
    first stamp adds them to the header."""
    p = Path(path)
    if not p.exists():
        return list(NOTES_FIELDS), []
    with open(p, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields, rows, ends = list(reader.fieldnames or []), [], []
        for row in reader:
            rows.append(row)
            ends.append(reader.line_num)             # the line a record ENDS on (a quoted cell can hold line breaks)
    twice = sorted({c for c in fields if fields.count(c) > 1})
    if twice:                                        # a rewrite would put ONE value in both columns: a hand-kept cell is lost
        raise Refused(f"the notes file {path} names the column {', '.join(repr(c) for c in twice)} more than once in its header "
                      "(line 1); keep one of them by hand first. Nothing was asked and nothing was rewritten")
    missing = [c for c in NOTES_FIELDS if c not in fields and c not in NOTES_ADDED]
    if missing:
        raise Refused(f"the notes file {path} lacks column(s) {missing}; its columns are in framework/CONTRACT.md")
    first = {}
    for n, (row, line) in enumerate(zip(rows, ends), 2):
        if None in row or None in row.values():      # a rewrite would silently drop or invent a cell
            raise Refused(f"the notes file {path} has a ragged row (record {n}: wrong number of cells); fix it by hand first")
        key = notes_key(row)
        if key in first:                             # reads would take one row and the stamp the other
            raise Refused(f"the notes file {path} has two rows for one board ({row['company']}, {row.get('system', '')}, host "
                          f"{row['host'] or 'blank'}, board_id {row['board_id'] or 'blank'}, site {row['site'] or 'blank'}): the "
                          f"records ending on lines {first[key]} and {line}. Merge them by hand first. Nothing was asked and "
                          "nothing was rewritten")
        first[key] = line
    return fields, rows


def upgraded(fields):
    """The header with any of NOTES_ADDED it lacks put in, in the schema's order, before
    `updated_on`; a column of the file's own is kept where it is."""
    out = list(fields)
    for col in NOTES_ADDED:
        if col not in out:
            out.insert(out.index("updated_on") if "updated_on" in out else len(out), col)
    return out


def upgrade_notes(path):
    """Bring an existing notes file's header up to NOTES_FIELDS, under the folder lock, keeping
    every row and every cell. Returns True when the file was rewritten. A missing file is left
    missing (the first stamp creates it with the full header)."""
    p = Path(path)
    if not p.exists():
        return False
    with common.locked(p.parent):
        bom = p.read_bytes()[:3] == b"\xef\xbb\xbf"
        fields, rows = read_notes(p)
        if upgraded(fields) == fields:
            return False
        write_notes(p, upgraded(fields), rows, bom)
    return True


def notes_key(row, system=None):
    return (norm(row["company"]), system or norm(row.get("system")), norm(row["host"]), norm(row["board_id"]), norm(row["site"]))


def default_notes():
    """Where an instance keeps its board notes (framework/CONTRACT.md): what every run reads and
    stamps unless --notes gives another path or --no-notes says none. Measured from
    ats_common.REPO_ROOT, so a test's stand-in repository is what a test reads and writes."""
    return common.REPO_ROOT / "private" / "data" / "ats_boards" / "board_notes.csv"


def default_vocab():
    """Where an instance keeps its vocabulary words for --vocab (framework/CONTRACT.md)."""
    return common.REPO_ROOT / "private" / "data" / "ats_boards" / "vocab.txt"


def note_date(note, column):
    """(the date in that column of a notes row or None, the raw value when it is there and is
    NOT a date). No row, a blank cell and an unreadable value are all None: never."""
    raw = ((note or {}).get(column) or "").strip()
    try:
        return date.fromisoformat(raw), ""
    except ValueError:
        return None, raw


def swept_on(note):
    """The date a notes row says its board was last swept, or None for NEVER: no row, a blank
    `last_swept`, or a value that is not a date."""
    return note_date(note, "last_swept")[0]


def last_turn(note):
    """When a board last had its turn in the order: the later of `last_swept` and
    `last_attempted`, or None for never. An ANSWERED attempt later than the last sweep is a
    vocabulary pass (a harvest that answers stamps both dates alike): it takes no turn, so the
    harvest that follows a vocabulary pass still finds the board where it was."""
    swept, tried = swept_on(note), note_date(note, "last_attempted")[0]
    if tried and ((note or {}).get("last_outcome") or "").strip() == "answered" and (swept is None or tried > swept):
        tried = None
    return max((d for d in (swept, tried) if d), default=None)


def unreadable(note, company):
    """A warning for each date of a notes row that is there and cannot be read."""
    return [f"the notes row for {company} has a `{col}` that is not a date ({raw!r}): it is read as never; "
            "write it as YYYY-MM-DD or blank it" for col in ("last_swept", "last_attempted")
            for raw in (note_date(note, col)[1],) if raw]


def waiting_on_recheck(row, note):
    """True when the board refused, was gone or was unusable at its last attempt and the probe
    has not checked it on a later date since. --oldest does not choose such a board. Dates are
    whole days: a check made on the day of the attempt does not count."""
    if ((note or {}).get("last_outcome") or "").strip() not in NEEDS_RECHECK:
        return False
    tried = note_date(note, "last_attempted")[0]
    if tried is None:
        return False
    try:
        return not date.fromisoformat(row["last_checked"]) > tried
    except (TypeError, ValueError):
        return True


def counts_from(note):
    """The first date a probe's check counts as a re-check: the day after the last attempt."""
    tried = note_date(note, "last_attempted")[0]
    return (tried + timedelta(days=1)).isoformat() if tried else ""


def held_text(note):
    """What a plan says of a board that is waiting on a re-check: the date rule, in dates."""
    tried = note_date(note, "last_attempted")[0]
    return (f"a check made on or before {tried.isoformat()} does not count; eligible after a probe dated {counts_from(note)} or "
            "later, or name it with --company")


def tried_text(note):
    """' ; last tried <date>: <outcome>' for a plan line, when the last attempt was not the last sweep."""
    tried, outcome = note_date(note, "last_attempted")[0], ((note or {}).get("last_outcome") or "").strip()
    if tried is None or (tried == swept_on(note) and outcome == "answered"):
        return ""
    return f"; last tried {tried.isoformat()}: {outcome or 'no outcome recorded'}"


def sweep_order(row, last):
    """Sort key: never-swept first, then the oldest turn; ties by company name, then by the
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


def stamp_notes(notes_path, system, board, sweep_id, vocab=False):
    """Stamp ONE board's row, now, whatever the board did: `last_attempted`, `last_outcome` and
    `updated_on` always; `last_swept`, `sweep_id`, `listings_seen` and a blank `listings_kept`
    when it answered a harvest; `vocab_on` when it answered a vocabulary pass (which never
    touches `last_swept`). Under the lock on the notes folder the file is read again, so an
    edit made while the run was in flight (a person's, or another system's harvest) is kept:
    only this board's row changes, and in it only NOTES_WRITES. A file whose header predates
    NOTES_ADDED gets those columns here. A VOCABULARY PASS THAT ONLY FAILED (a transient
    failure) STAMPS NOTHING and returns False: an attempt date would take the board's turn in
    the order, and a vocabulary pass takes none."""
    assert board["outcome"] in OUTCOMES, board["outcome"]
    if vocab and board["outcome"] == "failed":
        return False
    p = Path(notes_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    today = common.today()
    with common.locked(p.parent):
        bom = p.exists() and p.read_bytes()[:3] == b"\xef\xbb\xbf"
        fields, rows = read_notes(p)
        fields = upgraded(fields)
        key = notes_key(board, system)
        row = next((r for r in rows if norm(r.get("system")) == system and notes_key(r) == key), None)
        if row is None:
            row = {f: "" for f in fields}
            row.update(company=board["company"], system=system, host=board["host"], board_id=board["board_id"], site=board["site"])
            rows.append(row)
        row.update(last_attempted=today, last_outcome=board["outcome"], updated_on=today)
        if vocab:
            if board["answered"]:
                row["vocab_on"] = today
        elif board["answered"]:
            row.update(last_swept=today, sweep_id=sweep_id or "", listings_seen=str(board["listings_seen"]), listings_kept="")
        write_notes(p, fields, rows, bom)
    return True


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
    stretch = listed("role_criteria", "level_stretch_words")
    both = sorted({w.lower() for w in (words or [])} & {w.lower() for w in (stretch or [])})
    if both:
        notes.append("role_criteria.level_stretch_words and level_avoid_words both hold " + ", ".join(both)
                     + ": the drop list wins and those titles are dropped, not shown apart; take the word out of one list")
    return words or [], excluded or [], notes


# --- the plan -----------------------------------------------------------------------------

def which_board(row):
    """The probe's and the marker's selectors for ONE board of an employer that has several."""
    return "".join(f" {opt} {shlex.quote(row[col])}" for opt, col in (("--host", "host"), ("--board-id", "board_id"), ("--site", "site"))
                   if row.get(col))


def probe_command(csv_path, company, row=None):
    """The probe line that re-checks an employer's board(s) on this system. With `row` (an
    employer that has several boards here) it names that one board."""
    return (f"python3 framework/scripts/ats_probe.py {shlex.quote(shown(csv_path))} --only {shlex.quote(company)}"
            + (which_board(row) if row else ""))


def mark_command(ats_dir, system, row, action, detail, several, extra=""):
    cmd = (f"python3 framework/scripts/ats_mark.py {shlex.quote(shown(ats_dir))} {system} "
           f"{shlex.quote(row['company'])} {action}{extra} --detail {shlex.quote(detail)}")
    if several:                      # the employer has more than one board on this system: say which
        cmd += which_board(row)
    return cmd


def blocked_command(ats_dir, system, row, several, detail="search refused to a script"):
    """The line that writes a refusal into the map WITHOUT asking the board again."""
    return mark_command(ats_dir, system, row, "recorded", detail, several, extra=" --verdict blocked")


def where_text(system, row):
    """A board in a list or a choice line: its host, and the ids that tell it from every other
    board there (the board id always, where the system's API host is one shared host and the
    row's host is only a front end many rows share)."""
    bits = [row.get("host") or "no host"]
    if adapters.ADAPTERS[system].api_host and row.get("board_id"):
        bits.append(f"board_id {row['board_id']}")
    if row.get("site"):
        bits.append(f"site {row['site']}")
    return ", ".join(bits)


def board_text(system, row, several):
    """How a plan line names a board: the host, and the ids that tell it from the employer's
    other boards (always the board id where the system's API host is not the row's)."""
    ids = []
    if (several or adapters.ADAPTERS[system].api_host) and row["board_id"]:
        ids.append(f"board_id {row['board_id']}")
    if row["site"]:
        ids.append(f"site {row['site']}")
    return f"{system} {row['host'] or 'no host'}" + "".join(f", {i}" for i in ids)


def next_step(row, csv_path):
    """What to do about a row that is not searched because of its status or verdict:
    (text, command or ''). No answer here leads back to itself: a row the probe has already
    checked and could not place is never sent to the probe again."""
    probe = probe_command(csv_path, row["company"])
    system = Path(csv_path).stem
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
        return ("not swept by script: its search answers but a posting could not be fetched, or the board could not be read "
                "whole (its `method` says which). Re-probe it only if that may have changed, then rebuild the overview "
                "(build_ats_index.py) and run the dry run again"), probe
    if row["last_checked"] and verdict == "unknown":
        # the probe has ALREADY been here: sending the reader back to it would be a circle
        said = common.clean_text(row.get("method", ""), 160) or "no method recorded"
        gone = adapters.ADAPTERS[system].not_found if system in adapters.ADAPTERS else ""
        if gone and "HTTP 404" in said:
            what = f"{gone}. Correct the token (ats_mark.py corrected), or mark the board moved or retired"
        else:
            what = ("another probe will say the same until something changes. If the board is gone or moved, mark it "
                    "(ats_mark.py retired / moved); if its ids are wrong, correct them (ats_mark.py corrected); if it needs a "
                    "browser, record that (ats_mark.py recorded --verdict needs-browser)")
        return f"do NOT probe it again as it stands: the probe checked it on {row['last_checked']} and wrote: {said}. {what}", ""
    return ("probe it (every board this employer has on the system; --host, --board-id or --site pick one), rebuild the overview "
            "(build_ats_index.py), then run the dry run again"), probe


def map_rows(system, csv_path, source=None):
    """Every row of one system's working file, kept to one `source` when one is given. An
    unknown source is refused with the ones present."""
    fields, rows = common.read_rows(csv_path)
    lacking = [c for c in ("company", "host", "board_id", "site", "browserless", "board_status", "last_checked") if c not in fields]
    if lacking:
        raise Refused(f"{csv_path} lacks column(s) {lacking}")
    if source:
        present = sorted({r.get("source", "") for r in rows if r.get("source")})
        if source not in present:
            raise Refused(f"no row of {system} has source {source!r}; the sources in {shown(csv_path)} are: {', '.join(present) or '(none)'}")
        rows = [r for r in rows if r.get("source") == source]
    return rows


def searchable(row):
    """A row a script can search: the verdict says yes AND the board is live. The one test
    --list, --oldest and the plan share."""
    return row["browserless"] == "yes" and row["board_status"] == "live"


def searchable_rows(system, csv_path, source=None):
    """The rows of one system a script can search, kept to one `source` when one is given."""
    return [r for r in map_rows(system, csv_path, source) if searchable(r)]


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
    if adapters.ADAPTERS[system].host_problem(row):          # a system with its own API host needs none from the row
        return ("host", "host is not a plain hostname",
                "the row's host is wrong: correct it with ats_mark.py (corrected), then probe it", ""), age
    if age is None or age > max_age or age < 0:
        how = "has no usable date" if age is None or age < 0 else f"is {age} days old"
        return ("stale", f"last_checked {how} (limit {max_age})", "re-verify it first, then run the dry run again",
                probe_command(csv_path, row["company"])), age
    return ("", "", "", ""), age


def select_oldest(system, csv_path, notes_rows, excluded, max_age, count, source=None):
    """The `count` searchable boards of one system whose turn was longest ago, never-swept
    first, ties by company name. Excluded employers are left out BEFORE counting. Not chosen,
    and counted instead: a searchable row whose check is past --max-age-days, one whose ids are
    unusable, and one that refused, was gone or was unusable at its last attempt and has not been re-checked
    by the probe since. Nothing here makes a request. Returns a dict: chosen [(row, turn or
    None, note)], excluded [rows], stale [(row, turn)], unusable [rows], waiting [(row, note)],
    pool (rows that could have been chosen), warnings [text], boards_of {company: how many
    boards it has in this system's file}."""
    notes = {notes_key(n): n for n in notes_rows if norm(n.get("system")) == system}
    excluded_rx, today = word_rx(excluded), date.today()
    out = {"chosen": [], "excluded": [], "stale": [], "unusable": [], "waiting": [], "pool": 0, "warnings": [], "boards_of": {}}
    ready = []
    for row in map_rows(system, csv_path):
        out["boards_of"][norm(row["company"])] = out["boards_of"].get(norm(row["company"]), 0) + 1
    for row in searchable_rows(system, csv_path, source):
        if excluded_rx and excluded_rx.search(row["company"]):
            out["excluded"].append(row)
            continue
        note = notes.get(notes_key(row, system))
        out["warnings"] += unreadable(note, row["company"])
        last = last_turn(note)
        (kind, _, _, _), _ = row_problem(system, row, csv_path, max_age, today)
        if kind and kind != "stale":
            out["unusable"].append(row)
        elif waiting_on_recheck(row, note):
            out["waiting"].append((row, note))
        elif kind == "stale":
            out["stale"].append((row, last))
        else:
            ready.append((row, last, note))
    ready.sort(key=lambda trio: sweep_order(trio[0], trio[1]))
    out["stale"].sort(key=lambda pair: sweep_order(*pair))
    out["waiting"].sort(key=lambda pair: sweep_order(pair[0], last_turn(pair[1])))
    out["pool"], out["chosen"] = len(ready), ready[:count]
    return out


def requests_at_most(cap, queries, pages):
    """The most requests one board can cost: every page asked once, plus the ONE re-ask a
    board's 429 can cost (ats_adapters.ask_politely). A system whose keyword search is LOCAL is
    pulled once whatever the number of terms."""
    return (pages if cap["keyword"] == adapters.LOCAL else len(queries) * pages) + 1


def make_plan(system, csv_path, names, default_terms, notes_rows, excluded, max_age, pull_all, max_pages, picked=None, vocab=False):
    """Sort the named employers into boards to search, rows skipped (with why and what next),
    and names the map does not hold. `picked`, when given, is the rows --oldest chose: each is
    planned as ONE board (an employer's other boards on the system are not pulled in with it)
    and `names` is not read. `vocab` plans the vocabulary pass: `default_terms` are then the
    words, asked one page each, and a board's own terms are not read. Nothing here makes a
    request. Returns (targets, skipped, not in the map, warnings)."""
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
    # an unproven paging parameter is never sent, a whole-board system has nothing to page, and
    # the vocabulary pass asks one page per word
    pages = 1 if vocab or cap["paging"] in (adapters.UNPROVEN, adapters.WHOLE_BOARD) else max_pages
    today = date.today()
    targets, skipped, not_in_map, warnings, seen = [], [], [], [], set()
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
        if picked is None:                       # --oldest already collected these for every candidate
            warnings += unreadable(note, row["company"])
            if waiting_on_recheck(row, note):    # naming is allowed, and is never silent about what it overrides
                tried = note_date(note, "last_attempted")[0]
                warnings.append(f"{row['company']} ({board_text(system, row, boards > 1)}) was {note.get('last_outcome', '').strip()} "
                                f"when last tried, on {tried.isoformat()}, and no probe dated after that has checked it "
                                f"(last_checked {row['last_checked'] or 'blank'}): naming it asks that board again")
        own = [] if vocab else [t.strip() for t in (note.get("terms") or "").split("|") if t.strip()]
        if own:
            check_terms(own, adapter, f"the notes row for {row['company']}")
        queries = [""] if pull_all else (list(dict.fromkeys(own)) or list(default_terms))
        if not queries:
            raise Refused(f"no search terms for {row['company']}: the terms file is empty and its notes row has none. "
                          "An empty search is the whole board; ask for that with --all")
        where = [] if vocab else [w.strip() for w in (note.get("location_filter") or "").split("|") if w.strip()]
        targets.append({"row": row, "queries": queries, "own_terms": bool(own) and not pull_all,
                        "location_filter": where, "several": boards > 1, "age": age, "pages": pages,
                        "last_swept": swept_on(note), "note": note,
                        "most": requests_at_most(cap, queries, pages)})
    return targets, skipped, not_in_map, warnings


def capability_notes(system, pull_all, vocab=False):
    """What is unproven or unusual about this system, said in the plan as well as in the report."""
    a, cap, out = adapters.ADAPTERS[system], adapters.CAPABILITIES[system], []
    if cap["keyword"] == adapters.UNPROVEN and not pull_all:
        out.append("keyword search is unproven for this system: check that the results change with the term")
    # a generated caution is left out where the module's own notes already state it (`notes_cover`)
    if cap["keyword"] == adapters.LOCAL and not pull_all and "keyword" not in a.notes_cover:
        out.append("this system's API has no keyword search: each board is pulled ONCE and every "
                   + ("word is counted in" if vocab else "term is matched against") + " the titles here, by whole word "
                   "(a title matches when every word of the term is in it as a word of its own, case ignored)")
    if cap["paging"] == adapters.UNPROVEN:
        out.append("no paging parameter is proven for this system: the first page of each term only, whatever --max-pages says")
    if a.api_host and "api_host" not in a.notes_cover:
        out.append(f"every board of this system is asked on {a.api_host}" + (" unless its row names a host" if not a.ids else "")
                   + ": a refusal or a second 429 there stops the run for every board still to come")
    out += [n for n in a.notes if n not in out]
    return out


def why_nothing(system, csv_path, every):
    """The lines that say why a system has nothing a script can search, with the probe command
    for the rows never checked. --list and an --oldest plan that could choose nothing print them."""
    tally = {}
    for r in every:
        key = f"{r['browserless'] or 'blank'} / {r['board_status'] or 'blank'}"
        tally[key] = tally.get(key, 0) + 1
    said = ", ".join(f"{n} {k}" for k, n in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0]))) or "no rows at all"
    lines = [f"  nothing a script can search yet. The {len(every)} row(s) of {system} here are (browserless / board_status): {said}.",
             "  A row becomes searchable when the probe proves it (a search AND a posting fetch that answer). To probe the rows "
             "never checked, then rebuild the overview:",
             f"      python3 framework/scripts/ats_probe.py {shlex.quote(shown(csv_path))} --only-unchecked",
             "      python3 framework/scripts/build_ats_index.py"]
    if every and not any(not r.get("last_checked") for r in every):
        lines[1] = ("  Every row here has already been checked, so --only-unchecked would probe none: read each row's `method` for "
                    "why it is not searchable before probing one again by name (--only).")
        del lines[2:]
    return lines


# --- the run ------------------------------------------------------------------------------

def host_of(url):
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def public_detail(detail, fallback):
    """A --detail this script writes into a command must be one a public file accepts."""
    return detail if not common.personal(detail) else fallback


def board_entry(row):
    return {"company": row["company"], "host": row["host"], "board_id": row["board_id"], "site": row["site"]}


LATER = "the board is eligible again when its turn comes round, or a later run may name it with --company"


def ask(system, target, pause, csv_path, issues, state, out, query, offset, label, page_no):
    """ONE search request of one board, with everything that can end the board or the term.
    Returns (page, verdict). verdict is 'ok' (the page answered as this system's board),
    'term' (a transient failure: this term is over, the next gets one try) or 'stop' (the
    board is finished for this run: out['stopped'] says why and out['stop_kind'] what kind of
    stop it was). A refused request is never sent again: the one re-ask here is after a 429,
    and the 429s are counted PER HOST, so a shared API host stops at its second one whichever
    boards drew them. EVERY STOP ADDS A BOARD ISSUE: its kind, what was seen in a plain
    sentence, and the next command (a probe only where a probe is the right next step)."""
    adapter = adapters.ADAPTERS[system]
    row, ats_dir = target["row"], Path(csv_path).parent
    several = target["several"]
    host = host_of(adapter.request(row)[0])
    board = common.board_key(row)
    probe = probe_command(csv_path, row["company"], row if several else None)
    if_yes = ("nothing to mark by hand: the probe writes what it finds (a verdict that is not `yes` takes the row out of the "
              "searchable set, and its `method` says why). If it says `yes` again, --oldest takes the board once that probe is "
              "dated after this attempt")

    def issue(kind, saw, then, recheck="", alt=""):
        entry = {"company": row["company"], "system": system, "host": row["host"], "board_id": row["board_id"],
                 "site": row["site"], "kind": kind, "seen": saw}
        if recheck:                          # only where a probe is the right next step
            entry["recheck"] = recheck
        entry["then"] = then
        if alt:
            entry["or"] = alt
        issues.append(entry)

    def stop(why, kind="failed"):
        out["stopped"], out["stop_kind"] = why, kind
        return None, "stop"

    page, sent, stopped, waited = adapters.ask_politely(
        lambda: adapter.search(row, query, offset, call=call), state["counts"], host, ASKED)
    out["requests"] += sent
    time.sleep(pause)
    if waited:
        out["notes"].append(f"{label}: a 429 on page {page_no + 1} was waited out for {waited}s and the page asked again")
    if stopped:
        state["stopped_hosts"][host] = "this host answered 429 and was left alone"
        issue("throttled", f"{host} answered 429: {stopped}",
              f"nothing to mark and no probe: do not run against {host} again today; {LATER}")
        return stop(stopped)
    status = page.status
    asked_url = adapter.request(row, query, offset)[0]
    asked, landed = host_of(asked_url), host_of(page.final_url)
    elsewhere = bool(landed and asked and landed != asked)
    downgraded = asked_url.startswith("https:") and str(page.final_url).startswith("http:")
    if elsewhere or downgraded or 300 <= status < 400:
        to = landed if elsewhere else ("plain http on the same host" if downgraded else "another address")
        saw = f"search is redirected to {to}"
        detail = public_detail(f"search redirects to {to}", "search redirects to another host")
        issue("redirected", saw, mark_command(ats_dir, system, row, "retired", detail, several), probe,
              "if the employer now uses another board, mark it moved instead of retired: "
              "ats_mark.py --help lists the --to-host, --to-board-id and --to-site it takes")
        return stop(saw + "; it was not followed and nothing was read from it", "gone")
    if status in (404, 410):
        saw = f"search answers HTTP {status}"
        if adapter.not_found:
            # this system's skill records what a 404 means: sending the probe would ask the same wrong address again
            issue("gone", f"{saw}: {adapter.not_found}", mark_command(ats_dir, system, row, "retired", saw, several),
                  alt="if the board id is wrong, correct it instead (ats_mark.py ... corrected, with the right --to-board-id); if "
                      "the employer moved to another system, mark it moved (--to-system, with the new ids). ats_mark.py --help "
                      "lists the options")
        else:
            issue("gone", saw, mark_command(ats_dir, system, row, "retired", saw, several), probe)
        return stop(saw, "gone")
    if status in (401, 403):
        state["stopped_hosts"][host] = f"this host refused a search (HTTP {status})"
        issue("refused", f"search refused (HTTP {status}); the board is not asked again",
              blocked_command(ats_dir, system, row, several, f"search refused (HTTP {status}) to a script"))
        return stop(f"search refused (HTTP {status}); not retried, not worked around", "refused")
    if status != 200:
        if status == -1:
            why = "TLS certificate did not verify (verification is never disabled)"
        elif adapters.is_transient(status):
            why = "network error" if status == 0 else f"HTTP {status}"
        else:
            saw = f"search answered HTTP {status}, which is not an answer this system's board gives"
            issue("unexpected", saw, if_yes, probe)
            return stop(f"search answered HTTP {status}; re-check the board: {probe}", "unusable")
        state["transient"][board] = state["transient"].get(board, 0) + 1
        out["notes"].append(f"{label}: {why} on page {page_no + 1}; a transient failure, nothing changed")
        if state["transient"][board] >= 2:
            issue("failed", f"two transient failures in a row (the last: {why})",
                  f"nothing to mark and no probe: nothing durable was learned; {LATER}")
            return stop("two transient failures in a row; left alone for this run, nothing changed")
        return None, "term"                             # this term is over; the next one gets one try
    state["transient"][board] = 0
    if page.too_large:
        saw = (f"search answered, but the response is too large to read in one response (more than {adapters.READ_LIMIT:,} "
               "bytes); none of it was read")
        issue("too-large", saw, "nothing to mark by hand: the probe records the row as `partial` (its search answers but cannot "
              "be read whole), and the board is then left to a keyword front end or a browser pass, not to this script", probe)
        return stop(f"{saw}; re-check the board: {probe}", "unusable")
    if not page.shape_ok:
        issue("unexpected", "search answered 200 in a shape that is not this system's", if_yes, probe)
        return stop(f"search returned an unexpected shape; re-check the board: {probe}", "unusable")
    out["answered"] = True
    out["pages"] += 1
    return page, "ok"


def finish(out):
    """Set the board's `outcome`: the word its notes row is stamped with, or `not tried` for a
    board that was never asked (which is not stamped). A stop that needs a re-check (refused,
    gone, unusable) outranks an earlier answer: a board that answered and then refused is
    `refused`."""
    kind = out.pop("stop_kind", "")
    if not out["tried"]:
        out["outcome"] = "not tried"
    else:
        out["outcome"] = kind if kind in NEEDS_RECHECK else ("answered" if out["answered"] else "failed")
    return out


def harvest_board(system, target, pause, level_rx, csv_path, records, dropped, issues, state):
    """Search one board for its terms. Appends kept listings to `records`, dropped ones to
    `dropped`, anything about the board itself to `issues`; returns the board's report entry.
    `state` is the run's memory across boards: `counts` (429s per HOST), `transient` and
    `stopped_hosts`. A board whose host was stopped earlier in the run is NOT TRIED: its entry
    says so (`tried` False, outcome `not tried`) and the caller does not stamp it."""
    adapter, cap = adapters.ADAPTERS[system], adapters.CAPABILITIES[system]
    row, where = target["row"], [w.lower() for w in target["location_filter"]]
    local = cap["keyword"] == adapters.LOCAL
    host = host_of(adapter.request(row)[0])
    out = {**board_entry(row),
           "terms_from": "notes" if target["own_terms"] else ("--all" if target["queries"] == [""] else "terms file"),
           "queries_run": [], "requests": 0, "pages": 0, "listings_seen": 0, "duplicates": 0,
           "dropped_level": 0, "dropped_location": 0, "location_unknown": 0, "kept": 0,
           "floors": [], "truncated": [], "stopped": "", "notes": [], "answered": False, "tried": True}
    if host in state["stopped_hosts"]:
        out["stopped"] = f"not asked: {state['stopped_hosts'][host]} earlier in this run"
        out["tried"] = False
        return finish(out)
    if cap["keyword"] == adapters.UNPROVEN and target["queries"] != [""]:
        out["notes"].append("keyword search is unproven for this system: check that the results change with the term")
    if target["queries"] == [""] and not local:
        out["notes"].append("an empty query is not always the whole board: a board can scope it (by location, for one), "
                            "so read the total as a lower bound")
    seen, seen_elsewhere = set(), set()

    def take(item, query):
        """One listing a term found: a duplicate, a drop or a kept record, and counted as such."""
        key = item["job_id"] or item["url"] or f"{item['title']}|{item['location']}"
        if key in seen:
            out["duplicates"] += 1
            return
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
            return
        # the location is judged BEFORE the id is taken as seen: two positions can share one
        # requisition number, and the one in the right place must not be lost as a duplicate
        # of the one that was dropped
        if where and item["location"] and not any(w in item["location"].lower() for w in where):
            there = (key, item["location"].lower())
            if there in seen_elsewhere:
                out["duplicates"] += 1
                return
            seen_elsewhere.add(there)
            out["listings_seen"] += 1
            out["dropped_location"] += 1
            dropped.append({**record, "dropped": "location filter"})
            return
        seen.add(key)
        out["listings_seen"] += 1
        if where and not item["location"]:
            out["location_unknown"] += 1         # nothing to judge it by: kept, and counted
        out["kept"] += 1
        records.append(record)

    def pull(query, label, each):
        """Page one query as far as the limits allow, handing every page to `each`. Returns
        False when the board is finished for this run."""
        offset, reported = 0, None
        for page_no in range(target["pages"]):
            page, verdict = ask(system, target, pause, csv_path, issues, state, out, query, offset, label, page_no)
            if verdict == "stop":
                return False
            if verdict == "term":
                return True
            total = page.total if isinstance(page.total, int) and not isinstance(page.total, bool) else None
            if total is not None:
                reported = max(reported or 0, total)    # a later page that reports less, or nothing, lowers nothing
            if page_no == 0 and cap["count_cap"] and page.total == cap["count_cap"]:
                out["floors"].append(f"{label}: total {page.total} is the API's reporting cap, so it is a floor; "
                                     "the real count is higher and needs narrower terms to see")
            each(page)
            got = page.count()
            offset += got
            of = reported if reported is not None else "an unknown total"
            if cap["paging"] == adapters.WHOLE_BOARD:
                return True                             # one request is the whole board: there is no next page
            if got == 0 or got < cap["page_size"]:
                # the end of the results: an empty page or a short one, never the total alone
                if reported is not None and offset < reported:
                    out["truncated"].append(f"{label}: the results ended at {offset} row(s) though the board reported "
                                            f"{reported}; read the count as incomplete")
                return True
            if cap["paging"] == adapters.UNPROVEN:
                out["truncated"].append(f"{label}: first page only ({offset} of {of}); "
                                        "no paging parameter is proven for this system")
                return True
            if cap["max_offset"] and offset >= cap["max_offset"]:
                out["truncated"].append(f"{label}: rows stop at offset {cap['max_offset']} on this system")
                return True
            if page_no == target["pages"] - 1:
                out["truncated"].append(f"{label}: stopped at --max-pages {target['pages']} with {offset} of {of} rows read")
        return True

    if local:
        # no keyword search on the server: ONE pull of the board, then every term against the titles
        board_listings = []
        ok = pull("", "(the whole board, pulled once)", lambda page: board_listings.extend(page.listings))
        if ok and out["answered"]:
            out["board_total"] = len(board_listings)
            for query in target["queries"]:
                out["queries_run"].append(query)
                for item in board_listings:
                    if adapter.matches(item["title"], query):
                        take(item, query)
        return finish(out)
    for query in target["queries"]:
        label = query or "(empty query: the whole board)"
        out["queries_run"].append(query)
        if not pull(query, label, lambda page, query=query: [take(item, query) for item in page.listings]):
            break
    return finish(out)


def vocab_board(system, target, pause, csv_path, issues, state):
    """The vocabulary pass for one board: ONE page per word (or ONE request in all where the
    system returns the whole board), and per word the reported total and the titles on that
    page. Nothing is dropped, kept or deduplicated: the entry is a description of the board.
    For a whole-board system it also carries `unmatched_total` and `unmatched_titles`: the
    titles that hold none of the words."""
    adapter, cap = adapters.ADAPTERS[system], adapters.CAPABILITIES[system]
    row = target["row"]
    local = cap["keyword"] == adapters.LOCAL
    host = host_of(adapter.request(row)[0])
    out = {**board_entry(row), "requests": 0, "pages": 0, "counted": "locally" if local else "by the board",
           "words": [], "stopped": "", "notes": [], "answered": False, "tried": True}
    if host in state["stopped_hosts"]:
        out["stopped"] = f"not asked: {state['stopped_hosts'][host]} earlier in this run"
        out["tried"] = False
        return finish(out)
    if cap["keyword"] == adapters.UNPROVEN:
        out["notes"].append("keyword search is unproven for this system: totals that do not change with the word mean it is ignored")
    if local:
        page, verdict = ask(system, target, pause, csv_path, issues, state, out, "", 0, "(the whole board, pulled once)", 0)
        if verdict == "ok":
            out["board_total"] = len(page.listings)
            for word in target["queries"]:
                titles = [item["title"] for item in page.listings if adapter.matches(item["title"], word)]
                out["words"].append({"word": word, "total": len(titles), "titles": titles[:VOCAB_TITLES]})
            # the whole board is in hand, so the titles NO word matched are known too, and they are
            # the ones that show vocabulary the word list lacks
            none = [item["title"] for item in page.listings
                    if not any(adapter.matches(item["title"], word) for word in target["queries"])]
            out["unmatched_total"], out["unmatched_titles"] = len(none), none[:VOCAB_TITLES]
        return finish(out)
    for word in target["queries"]:
        page, verdict = ask(system, target, pause, csv_path, issues, state, out, word, 0, word, 0)
        if verdict == "stop":
            break
        if verdict == "term":
            out["words"].append({"word": word, "total": None, "titles": [], "note": "not read: a transient failure"})
            continue
        entry = {"word": word, "total": page.total if isinstance(page.total, int) and not isinstance(page.total, bool) else None,
                 "titles": [item["title"] for item in page.listings]}
        if cap["count_cap"] and page.total == cap["count_cap"]:
            entry["note"] = "the total is the API's reporting cap, so it is a floor"
        out["words"].append(entry)
    return finish(out)


def write_json(path, data):
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def list_candidates(system, csv_path, max_age, notes_path, source=None):
    """Print the rows a script can search today, the board whose turn was longest ago first and
    the never-swept ones first of all: what to show the owner. No request, no write."""
    every = map_rows(system, csv_path, source)
    rows = [r for r in every if searchable(r)]
    there = bool(notes_path) and Path(notes_path).is_file()
    notes = {notes_key(n): n for n in (read_notes(notes_path)[1] if notes_path else []) if norm(n.get("system")) == system}
    today = date.today()
    listed = sorted(((r, notes.get(notes_key(r, system))) for r in rows), key=lambda pair: sweep_order(pair[0], last_turn(pair[1])))
    print(f"ats_harvest: {system} rows a script can search (browserless = yes, board_status = live), from {shown(csv_path)}"
          + (f", source {source}" if source else ""))
    where = (f"from {shown(notes_path)}" + ("" if there else " (no such file yet: every board is never-swept)")) if notes_path \
        else "not read (--no-notes): every board is shown as never-swept"
    print("  the board whose turn was longest ago first, never-swept first of all; last_swept, listings_seen, last_attempted and "
          f"last_outcome are this instance's, {where}")
    shared = bool(adapters.ADAPTERS[system].api_host)        # the row's host is then only a front end: the board id tells boards apart
    by_eye = adapters.CAPABILITIES[system]["identity"] == adapters.BY_EYE
    print("  last_swept | listings_seen | company | host | " + ("board_id | " if shared else "")
          + "site | last_checked | open_jobs | last_attempted | last_outcome")
    unconfirmed = 0
    for r, note in listed:
        try:
            age = (today - date.fromisoformat(r.get("last_checked", ""))).days
        except (TypeError, ValueError):
            age = None
        marks = "" if age is not None and 0 <= age <= max_age else f"   (not checked within {max_age} days: probe it before sweeping)"
        if waiting_on_recheck(r, note):
            marks += f"   (waiting on a re-check: --oldest will not choose it; {held_text(note)})"
        if by_eye and not (r.get("confirmed_on") or "").strip():
            unconfirmed += 1
            marks += "   (identity not confirmed)"
        last, bad = note_date(note, "last_swept")
        tried, bad_tried = note_date(note, "last_attempted")
        swept = last.isoformat() if last else ("never" + (f" (unreadable last_swept {bad!r})" if bad else ""))
        attempted = tried.isoformat() if tried else (f"(unreadable last_attempted {bad_tried!r})" if bad_tried else "")
        print(f"  {swept} | {(note or {}).get('listings_seen', '') if last else ''} | "
              f"{r['company']} | {r.get('host', '')} | " + (f"{r.get('board_id', '')} | " if shared else "")
              + f"{r.get('site', '')} | {r.get('last_checked', '')} | {r.get('open_jobs', '')} | "
              f"{attempted} | {((note or {}).get('last_outcome') or '') if tried else ''}{marks}")
    if not listed:
        for line in why_nothing(system, csv_path, every):
            print(line)
    if unconfirmed:
        print(f"  NOTE: {unconfirmed} row(s) are marked `identity not confirmed`: on this system a 200 does not prove a board is the "
              "employer's, and no code can. Compare the sample titles the probe printed with the employer and record a match "
              "(ats_mark.py ... confirmed --detail \"sample titles match the employer\"); a board whose titles are another "
              "company's is removed or corrected. This is a warning: a sweep is not held back by it")
    print(f"ats_harvest: {len(listed)} row(s). The owner picks: by name (--company / --employers), or by rule with --oldest N, "
          "which takes the first N of this order that it may choose. Left out of that count: excluded employers, rows with "
          f"incomplete ids, rows not checked within --max-age-days ({max_age}) and boards waiting on a re-check; the dry run prints "
          "the real choice. No probe is needed first for a row checked within that limit: the harvest's first search of a board "
          "is the check that it still answers")
    return 0


def run(argv):
    pos, opts, flags, companies = parse(argv)
    if len(pos) != 1:
        raise Refused("give exactly one system (the working file's name, for example workday)")
    system = pos[0]
    if not common.SYSTEM_NAME.fullmatch(system) or system not in adapters.ADAPTERS:
        raise Refused(f"no adapter for {system!r}; the systems a script can search are {', '.join(sorted(adapters.ADAPTERS))}")
    dry, pull_all, vocab = flags["--dry-run"], flags["--all"], flags["--vocab"]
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
        # plain digits only: \d and int() would both read a digit of another script as a number
        if not re.fullmatch(r"[0-9]{1,4}", opts["--oldest"].strip()) or not 1 <= int(opts["--oldest"]) <= OLDEST_MAX:
            raise Refused(f"--oldest takes how many boards to choose, a whole number from 1 to {OLDEST_MAX} in plain digits; "
                          "there is no default and no every-row option")
        oldest = int(opts["--oldest"])
    if flags["--no-notes"] and opts["--notes"]:
        raise Refused("--no-notes reads and stamps no notes; give it or --notes <file>, not both")
    notes_file = None if flags["--no-notes"] else (opts["--notes"] or default_notes())
    if notes_file and common.in_public_repo(notes_file):      # the default path too: private/ can be a link into the public tree
        raise Refused(f"refusing the notes file {notes_file}: it is inside the PUBLIC repository (outside private/).\n"
                      "  The notes are one person's search; keep them under private/.")
    data_dir = Path(opts["--data"]) if opts["--data"] else common.DATA
    csv_path = data_dir / "ats" / f"{system}.csv"
    if flags["--list"]:
        used = [n for n in VALUE_OPTS if opts[n] and n not in LIST_OPTS] + [f for f in ("--dry-run", "--all", "--vocab") if flags[f]]
        if used or companies:
            raise Refused("--list only reads the map and the notes: it takes --data, --max-age-days, --notes (or --no-notes) "
                          f"and --source, not {', '.join(used) or '--company'}")
        if not csv_path.is_file():
            raise Refused(f"{csv_path} does not exist; --data takes the map's data folder (the one that holds ats/)")
        try:
            return list_candidates(system, csv_path, max_age, notes_file, source)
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
    words_file = None
    if vocab:
        if pull_all or opts["--terms"] or opts["--max-pages"]:
            raise Refused("--vocab asks one page per vocabulary word: it takes --vocab-terms, not --terms, --all or --max-pages")
        words_file = opts["--vocab-terms"] or default_vocab()
    elif opts["--vocab-terms"]:
        raise Refused("--vocab-terms is the word list of the vocabulary pass; give it with --vocab")
    for name, value in [(n, opts[n]) for n in GUARDED] + [("the vocabulary file", words_file)]:
        if value and common.in_public_repo(value):
            raise Refused(f"refusing {name} {value}: it is inside the PUBLIC repository (outside private/).\n"
                          "  Search terms, employer picks and results are one person's search; keep them under private/.")
    if not vocab:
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
    if vocab and (out_dir / "vocab_report.json").exists():
        raise Refused(f"{out_dir} already holds a vocab_report.json; one vocabulary pass, one folder: give a fresh --out")
    if not vocab and (out_dir / "harvest.json").exists():
        raise Refused(f"{out_dir} already holds a harvest.json (an interrupted run leaves one too, marked "
                      "`complete: false` in its report); one run, one folder: give a fresh --out")
    if not csv_path.is_file():
        raise Refused(f"{csv_path} does not exist; --data takes the map's data folder (the one that holds ats/)")
    adapter = adapters.ADAPTERS[system]

    terms = []
    if vocab:
        if not Path(words_file).is_file():
            raise Refused(f"the vocabulary file {shown(words_file)} does not exist. It is the instance's own list of words, one "
                          "per line (a line of several words counts a title only when it holds every one of them); this "
                          "script holds none. Write it, or give another with --vocab-terms")
        terms, word_repeats, word_phrases = read_words(words_file)
        if not terms:
            raise Refused(f"{shown(words_file)} holds no vocabulary words")
        check_terms(terms, adapter, "the vocabulary file")
    elif not pull_all:
        terms = read_lines(opts["--terms"], "--terms")
        if not terms:
            raise Refused(f"{opts['--terms']} holds no search terms. An empty search is the whole board; ask for that with --all")
        check_terms(terms, adapter, "the terms file")
    names = list(companies) + (read_lines(opts["--employers"], "--employers") if opts["--employers"] else [])
    if not names and not oldest:
        raise Refused("no employers were named")
    # EVERY run reads the notes (a board's own terms and location filter) and stamps them, named
    # or by rule; --oldest also reads the dates its order is made of. --no-notes is the only way out
    notes_fields, notes_rows = read_notes(notes_file) if notes_file else (list(NOTES_FIELDS), [])
    level_words, excluded, rule_notes = read_drop_rules(opts["--profile"] or ROOT / "private" / "profile.yml",
                                                        explicit=bool(opts["--profile"]))
    chosen = select_oldest(system, csv_path, notes_rows, excluded, max_age, oldest, source) if oldest else None
    targets, skipped, not_in_map, warnings = make_plan(
        system, csv_path, names, terms, notes_rows, excluded, max_age, pull_all, max_pages,
        picked=[row for row, _, _ in chosen["chosen"]] if oldest else None, vocab=vocab)
    if oldest:                                   # an excluded employer was never a candidate: reported, like a named one
        warnings = chosen["warnings"] + warnings
        skipped += [{"company": r["company"], "host": r["host"], "next": "", "excluded": True,
                     "reason": "excluded employer (constraints.excluded_employers in the profile)"} for r in chosen["excluded"]]
    selection = {"rule": "named"}
    if oldest:
        selection = {"rule": "oldest", "count": oldest, "source": source or "", "searchable_after_exclusions": chosen["pool"],
                     "chosen": [{**board_entry(r), "last_swept": swept_on(note).isoformat() if swept_on(note) else ""}
                                for r, _, note in chosen["chosen"]],
                     "excluded_before_counting": len(chosen["excluded"]), "stale_not_considered": len(chosen["stale"]),
                     "unusable_not_considered": len(chosen["unusable"]), "waiting_on_recheck": len(chosen["waiting"])}
    cap = adapters.CAPABILITIES[system]
    pause = max(delay, cap["min_delay"])
    most = sum(t["most"] for t in targets)
    pages = targets[0]["pages"] if targets else (1 if vocab else max_pages)
    what_run = "vocabulary pass" if vocab else "harvest"

    print(f"ats_harvest: {system}, {what_run}, {len(targets)} board(s) to search, {len(skipped)} skipped, {len(not_in_map)} not in the map")
    per = ("one request per board, whatever the number of " + ("words" if vocab else "terms")) if cap["keyword"] == adapters.LOCAL \
        else ("one page per word" if vocab else f"at most {pages} page(s) per term")
    print(f"  pace: one request every {pause}s; {per}; at most {most} request(s) in all, "
          "the one re-ask a board's 429 can cost included"
          + (f" (the system's own floor raised --delay from {delay}s)" if pause > delay else ""))
    for n in capability_notes(system, pull_all, vocab):
        print(f"  NOTE: {n}")
    if vocab:
        print(f"  vocabulary: {len(terms)} word(s) from {shown(words_file)}; no listing is kept or dropped, and no board's `terms` is written")
        if word_repeats:
            print(f"  NOTE: {word_repeats} line(s) of the vocabulary file repeat an earlier word in another case and were left out "
                  "(case is ignored when words are matched)")
        if word_phrases:
            print(f"  NOTE: {word_phrases} line(s) of the vocabulary file hold more than one word: such a line is asked as it is, "
                  "and where the words are counted here it counts a title only when the title holds every one of them")
    print(f"  drop rules: {len(level_words)} level word(s), {len(excluded)} excluded employer(s)"
          + (" (level words are not applied in a vocabulary pass)" if vocab else ""))
    for n in rule_notes:
        print(f"  NOTE: {n}")
    stamps = ("`last_attempted`, `last_outcome` and, when the board answers, `vocab_on`" if vocab
              else "`last_attempted` and `last_outcome`, and `last_swept` too when the board answers")
    if notes_file:
        state_of = "" if Path(notes_file).is_file() else " (no such file yet: every board is never-swept, and a real run creates it)"
        if upgraded(notes_fields) != notes_fields:
            state_of += " (its header predates some columns: a real run adds them, keeping every row)"
        print(f"  notes: {shown(notes_file)}{state_of} is read for each board's own terms, location filter and dates; "
              + (f"a real run stamps every board it tries there ({stamps})" if dry else f"every board tried is stamped there ({stamps})"))
    else:
        print("  notes: none (--no-notes): no board's own terms or location filter is applied, every board counts as never-swept, "
              "and nothing is stamped")
    for w in warnings:
        print(f"  WARNING: {w}")
    if cap["identity"] == adapters.BY_EYE:
        loose = [t["row"]["company"] for t in targets if not (t["row"].get("confirmed_on") or "").strip()]
        if loose:
            print(f"  NOTE: {len(loose)} board(s) in this plan have no `confirmed_on` ({', '.join(loose[:5])}"
                  + (", ..." if len(loose) > 5 else "") + "): on this system a 200 does not prove a board is the employer's, and no "
                  "code can. Compare the probe's sample titles with the employer and record a match with ats_mark.py (confirmed). "
                  "A warning only: the run goes ahead")
    if oldest:
        # the choice, printed BEFORE any request, in a dry run and in a real one alike
        short = "" if len(chosen["chosen"]) == oldest else f" (only {len(chosen['chosen'])} could be chosen)"
        print(f"  chosen by rule, --oldest {oldest}" + (f" --source {source}" if source else "") + f"{short}: the searchable board(s) "
              f"whose turn was longest ago, never-swept first, ties by company name; {chosen['pool']} could have been chosen, "
              f"{len(chosen['excluded'])} excluded employer(s) left out before counting")
        for k, (r, _, note) in enumerate(chosen["chosen"], 1):
            last = swept_on(note)
            print(f"    {k}. {r['company']} ({where_text(system, r)}): last swept {last.isoformat() if last else 'never'}{tried_text(note)}")
        csv_shown = shlex.quote(shown(csv_path))
        if not chosen["pool"] and not (chosen["waiting"] or chosen["stale"] or chosen["unusable"] or chosen["excluded"]):
            for line in why_nothing(system, csv_path, map_rows(system, csv_path, source)):     # the reason, as --list gives it
                print(line)
        if chosen["waiting"]:
            print(f"  WAITING ON A RE-CHECK: {len(chosen['waiting'])} board(s) that refused, were gone or were unusable when last "
                  "tried. They are not chosen again until the probe has checked them on a LATER date than that attempt (dates are "
                  "whole days), or the owner names one with --company. What to do about each:")
            for r, note in chosen["waiting"]:
                tried = note_date(note, "last_attempted")[0]
                several = chosen["boards_of"].get(norm(r["company"]), 0) > 1      # name the ONE board
                outcome = (note.get("last_outcome") or "").strip()
                print(f"      {r['company']} ({where_text(system, r)}): {outcome} on {tried.isoformat()}, last_checked "
                      f"{r['last_checked'] or 'blank'}: {held_text(note)}")
                if outcome == "refused":
                    print("          record the refusal in the map (no request is made); a refused board is not asked again unless "
                          "the owner deliberately chooses to, on a later day:")
                    print(f"          {blocked_command(Path(csv_path).parent, system, r, several)}")
                elif outcome == "gone" and adapter.not_found:
                    print(f"          a mark is the next step here, not a probe ({adapter.not_found}): correct, move or retire it "
                          "with ats_mark.py (the board issue of that run printed the commands; ats_mark.py --help lists them)")
                else:
                    print(f"          {probe_command(csv_path, r['company'], r if several else None)}")
        if chosen["stale"]:
            print(f"  NOT CONSIDERED: {len(chosen['stale'])} searchable board(s) whose last_checked is past --max-age-days {max_age} "
                  "(or has no usable date). Refresh them with the probe, then run the dry run again:")
            print(f"      python3 framework/scripts/ats_probe.py {csv_shown}        (every row of the file; one employer: add --only \"<Company>\")")
            edge = sweep_order(chosen["chosen"][-1][0], chosen["chosen"][-1][1]) if len(chosen["chosen"]) == oldest else None
            ahead = [(r, last) for r, last in chosen["stale"] if edge is None or sweep_order(r, last) < edge][:oldest]
            for r, last in ahead:
                print(f"      would have been chosen first: {r['company']} (last turn {last.isoformat() if last else 'never'}): "
                      f"{probe_command(csv_path, r['company'])}")
        if chosen["unusable"]:
            print(f"  NOT CONSIDERED: {len(chosen['unusable'])} searchable row(s) with incomplete ids or a host that is not a host name; "
                  "correct them with ats_mark.py (corrected), then probe them")
    for t in targets:
        r = t["row"]
        if vocab:
            what = f"{len(t['queries'])} vocabulary word(s)"
        else:
            what = "the whole board (--all)" if pull_all else f"{len(t['queries'])} term(s) from {'its notes row' if t['own_terms'] else 'the terms file'}"
        line = f"  {'would search' if dry else 'search'} {r['company']} ({board_text(system, r, t['several'])}): {what}, at most {t['most']} request(s)"
        if t["location_filter"]:
            line += f", location filter of {len(t['location_filter'])} piece(s)"
        print(line)
        if vocab and (t["note"].get("vocab_on") or "").strip():
            print(f"      its vocabulary was already read on {t['note']['vocab_on'].strip()}: once per board is the rule")
        if not vocab and not pull_all and not t["own_terms"] and not (t["note"].get("vocab_on") or "").strip() and t["last_swept"] is None:
            print("      never swept and no vocabulary pass on record: a first sweep reads the board's vocabulary first (--vocab)")
        if dry and not pull_all:
            for q in t["queries"]:
                print(f"      {'word' if vocab else 'term'}: {q}")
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
    local, whole = cap["keyword"] == adapters.LOCAL, cap["paging"] == adapters.WHOLE_BOARD
    screened_means = "" if vocab else (
        "listings whose title matched a term, before any drop: this system has no server-side search, so the board is pulled "
        "whole and only matching listings are counted (the boards' own size is `board_total`)" if local and not pull_all
        else "listings the searches returned, before any drop")
    records, dropped, issues, boards, notes_problems = [], [], [], [], []
    state = {"counts": {}, "stopped_hosts": {}, "transient": {}}
    stamped = 0
    counted = ("requests", "pages") if vocab else ("requests", "pages", "listings_seen", "duplicates", "dropped_level",
                                                   "dropped_location", "location_unknown", "kept")

    def write_all(complete):
        totals = {k: sum(b[k] for b in boards) for k in counted}
        if not vocab:
            totals["screened"] = totals["listings_seen"]
            if local:                            # the boards' own size, which `screened` is NOT on such a system
                totals["board_total"] = sum(b.get("board_total", 0) for b in boards)
        totals["excluded_employers"] = sum(1 for s in skipped if s.get("excluded"))
        totals["boards_searched"] = sum(1 for b in boards if b["answered"])
        totals["boards_stopped"] = sum(1 for b in boards if b["stopped"])
        report = {"system": system, "date": common.today(), "sweep_id": opts["--sweep-id"] or "",
                  "complete": complete, "boards_planned": len(targets), "boards_done": len(boards),
                  "pull": "vocabulary" if vocab else ("all" if pull_all else "terms"), "delay": pause,
                  "max_pages": 1 if vocab else (None if whole else max_pages), "max_age_days": max_age,
                  "request_ceiling": most, "selection": selection, "capabilities": cap, "screened_means": screened_means,
                  "drop_rules": {"level_words": len(level_words), "excluded_employers": len(excluded), "notes": rule_notes},
                  "totals": totals, "employers": [{k: v for k, v in b.items() if k not in ("answered", "tried")} for b in boards],
                  "skipped": [{k: v for k, v in s.items() if k != "excluded"} for s in skipped],
                  "not_in_map": not_in_map, "board_issues": issues,
                  "notes_file": shown(notes_file) if notes_file else "", "notes_stamped": stamped, "notes_problems": notes_problems}
        out_dir.mkdir(parents=True, exist_ok=True)
        if vocab:
            report["words"] = terms
            write_json(out_dir / "vocab_report.json", report)
        else:
            write_json(out_dir / "harvest.json", records)
            write_json(out_dir / "harvest_dropped.json", dropped)
            write_json(out_dir / "harvest_report.json", report)
        return totals

    for t in targets:
        had = len(issues)
        if vocab:
            b = vocab_board(system, t, pause, csv_path, issues, state)
        else:
            b = harvest_board(system, t, pause, level_rx, csv_path, records, dropped, issues, state)
        boards.append(b)
        if b["outcome"] == "failed" and len(issues) == had:
            # every term met a transient failure and none was a stop: still a board that gave nothing, and not silent
            issues.append({**board_entry(t["row"]), "system": system, "kind": "failed",
                           "seen": "no request of this board was answered in this run (" + ("; ".join(b["notes"]) or "transient failures") + ")",
                           "then": f"nothing to mark and no probe: nothing durable was learned; {LATER}"})
        if notes_file and b["tried"]:                   # every board that was asked, whatever it answered
            try:
                if stamp_notes(notes_file, system, b, opts["--sweep-id"], vocab=vocab):
                    stamped += 1
                else:                                   # a vocabulary pass that only failed: no stamp, so it takes no turn
                    b["notes"].append("the vocabulary pass failed here and stamped nothing, so the board keeps its place in the order")
            except (Refused, OSError) as e:
                notes_problems.append(f"{b['company']}: its notes row was not stamped ({e})")
        write_all(complete=False)                       # after EVERY board: an interrupt keeps what finished
        if vocab:
            print(f"  {b['company']:<28} words={len(b['words'])} requests={b['requests']} outcome={b['outcome']}"
                  + (f"  STOPPED: {b['stopped']}" if b["stopped"] else ""), flush=True)
        else:
            print(f"  {b['company']:<28} terms={len(b['queries_run'])} requests={b['requests']} pages={b['pages']} "
                  f"seen={b['listings_seen']} kept={b['kept']}" + (f"  STOPPED: {b['stopped']}" if b["stopped"] else ""), flush=True)
    totals = write_all(complete=True)

    if vocab:
        print(f"ats_harvest: vocabulary pass, {totals['requests']} request(s) of at most {most}, {totals['boards_searched']} board(s) answered")
        for b in boards:
            if not b["words"]:
                continue
            print(f"  {b['company']} ({board_text(system, b, True)}), counted {b['counted']}"
                  + (f", {b['board_total']} listing(s) on the board" if "board_total" in b else "") + ":")
            print(f"      {'word':<28} {'total':>7}  titles recorded")
            for w in b["words"]:
                total = "?" if w["total"] is None else str(w["total"])
                print(f"      {w['word']:<28} {total:>7}  {len(w['titles'])}" + (f"   ({w['note']})" if w.get("note") else ""))
            if "unmatched_total" in b:
                print(f"      {'(matched no word)':<28} {b['unmatched_total']:>7}  {len(b['unmatched_titles'])}   (in the report as "
                      "`unmatched_titles`: the titles that show vocabulary the word list lacks)")
    else:
        seen_as = (f"{totals['listings_seen']} listing(s) matched a term (screened; the boards hold {totals['board_total']} in all)"
                   if "board_total" in totals and not pull_all else f"{totals['listings_seen']} listing(s) seen (screened)")
        print(f"ats_harvest: {totals['requests']} request(s), {seen_as}, "
              f"{totals['duplicates']} duplicate(s), {totals['dropped_level']} dropped by level word, "
              f"{totals['dropped_location']} by location filter, {totals['kept']} kept")
    for b in boards:
        for line in b.get("floors", []) + b.get("truncated", []) + b["notes"]:
            print(f"  {b['company']}: {line}")
    for line in notes_problems:
        print(f"  NOTES: {line}")
    if issues:
        print(f"  BOARD ISSUES ({len(issues)}): nothing was marked. For each, what was seen and what to do next, in order (a probe "
              "is named only where a probe is the right next step):")
        for i in issues:
            print(f"    {i['company']} ({where_text(system, i)}) [{i['kind']}]: {i['seen']}")
            steps = [i[k] for k in ("recheck", "then") if i.get(k)]
            for n, step in enumerate(steps, 1):
                print(f"      {n}. {step}")
            if i.get("or"):
                print(f"         or: {i['or']}")
        print("    --oldest will not choose a board that refused, was gone or was unusable again until a probe dated AFTER today has "
              "checked it (a check made today does not count), or its row has left the searchable set; a board that only failed "
              "is eligible at its turn. After any probe or mark: python3 framework/scripts/build_ats_index.py")
    did = f"; stamped {stamped} notes row(s) in {shown(notes_file)}" if notes_file else "; no notes were stamped (--no-notes)"
    if not totals["boards_searched"]:
        # every board stopped (or was never asked): there is nothing to dedup, and the run must not end like one that worked
        print(f"  wrote {shown(out_dir / ('vocab_report.json' if vocab else 'harvest_report.json'))}{did}")
        print(f"  next: NO BOARD ANSWERED, so there is nothing to {'read' if vocab else 'dedup or fetch'}. Act on the board issues "
              "above; this folder is used (one run, one folder), so a later run takes a fresh --out")
        return 1
    if vocab:
        print(f"  wrote {shown(out_dir / 'vocab_report.json')}{did}")
        print("  next: read the report, then write each board's own `terms` in its notes row by hand where the default terms would "
              "miss its titles (this script never writes `terms`); then the harvest (framework/skills/ats-board-sweep.md)")
        return 0
    print(f"  wrote {shown(out_dir / 'harvest.json')} ({len(records)}), harvest_dropped.json ({len(dropped)}), harvest_report.json{did}")
    if cap["description"] == adapters.UNPROVEN:
        print(f"  next: dedup harvest.json against the tracker. Where a {system} posting carries its description is unproven, so "
              "framework/scripts/ats_fetch_postings.py fetches none of these: run it on the survivors all the same, and it writes "
              "fallback_urls.json, the list of their public pages that framework/scripts/fetch_jds.py takes; or leave them to the "
              "browser pass (framework/skills/ats-board-sweep.md)")
    else:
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
