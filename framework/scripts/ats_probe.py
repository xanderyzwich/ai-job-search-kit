#!/usr/bin/env python3
"""Probe the job boards in the ATS working files and write back what is true TODAY.

The working files (framework/ats_boards/data/ats/<system>.csv, one per job-board
system) answer "which board does this employer run, and can a script search it
without a browser?" This script fills in the verdict columns (a person
or a browser pass can record one too, through ats_mark.py), so a value there always has a
date and a method behind it. Nothing is
inferred from a page that merely looks right. The overview files
(data/<source>.csv, one per published list) are generated from these by build_ats_index.py.

WHAT COUNTS AS SEARCHABLE. A board is `yes` only when BOTH worked on the day of
the check: an anonymous search that returned a total, and a fetch of one real
posting taken from that search's own result, whose body parsed as the posting.
A search result that carries no usable id cannot be fetched and is `partial`; a
200 that is really a redirect to some other page is not a fetch. Where a system's module can
say what was wrong with a 200 (`posting_problem`: on Greenhouse the posting must be a JSON
object whose `id` is the id asked for, answered by the API host over https), the row is
`partial` and its `method` says so; a list that landed on another host, or on plain http, is
not an answer at all. A board whose list is too large to read in one response ANSWERS but
cannot be read whole: it is `partial`, with a `method` that says "too large to read in one
response", and stays `live`.

A SYSTEM WHOSE POSTING FETCH IS THE BOARD'S LIST (`board_fetch`: Ashby, which has no
single-posting call). The search's answer IS the list a posting is fetched from, so the probe
sends ONE request per row: the posting check picks the posting whose id the search's first
result carries out of that same answer (the module's `remember`, then its `fetch` with the
memo, which sends nothing). For such a system `yes` means: the search answered from the API
host over https with a readable list, and a posting taken from it by its id carried what the
module reads. It does not mean a second, single-posting request worked: there is none.

VALUES OF `browserless`
  yes            search AND single-posting fetch both worked on last_checked (for a
                 `board_fetch` system: the search's list answered and the posting was picked
                 from it by id, one request in all; see above)
  partial        search worked, and the fetch did not, or was not the posting asked for, or
                 the board is too large to read in one response (the method says which)
  blocked        the server refused the SEARCH (401/403).
                 RECORDED, NEVER WORKED AROUND: the request is not sent again, the user agent
                 is not changed and nothing is retried with other headers
  needs-browser  needs browser-issued tokens, a login redirect, or JS to render
  untested       system identified, adapter exists, not yet probed
  unknown        system not identified; or no adapter for it yet; or a row filed before its
                 system had an adapter and not probed since (a blank last_checked: it is
                 probed like an `untested` one); or its TLS certificate would not verify on a
                 never-checked row (recorded with the reason, verification never disabled); or
                 the probe could not place the board (a 404, another shape, an answer from
                 another host): such a row has a last_checked and a method saying what was seen
  n/a            no central board exists

HAND-RECORDED AND RETIRED ROWS ARE LEFT ALONE. A row whose `verdict_source` is `recorded` carries a verdict
a person or a browser pass wrote (a board that refused a script, or one deliberately not
probed). This script skips it, so a board that already said no is not asked again; only
`--only "<company>" --force` probes such a row. A `retired` row is skipped the same way; a
forced probe of one revives it if a search answers and otherwise writes NOTHING (the row
stays retired, with no verdict). And a row that someone retires, records or corrects WHILE a
run is in flight keeps that mark: each write re-reads the row under the folder's lock first.

A TRANSIENT FAILURE CHANGES NOTHING. A network error, a 5xx, a 429 stop (a first 429 is
waited out once, no sooner than its Retry-After asks and at least thirty seconds, and asked
again; a second one from that host, or one that asks for more than two minutes, stops the
host), or an adapter crash on an odd response says nothing about whether the
board is searchable, so the row keeps its earlier verdict and date and the run
prints what happened. Overwriting a good verdict with "unknown" because a server
had a bad minute, and stamping today's date on it, would be a false check. (A
certificate that will not verify is recorded as `unknown` with the reason ONLY on a
row that has no real verdict yet; a row that already has one keeps it, because the
cause may be this machine's trust store or a proxy, not the board.)

ADAPTERS (named by the FILE, e.g. workday.csv): one per module registered in the ats_adapters
package; the table under "Reading a system's file" in the map's README lists them, rendered
from that package. A file of any other system is left exactly as it is; the script
never guesses. How each system is asked and read (the requests, the parsing, the
reporting caps) is defined once, in the ats_adapters package (one module per system), which the
harvester and the posting fetcher share.

WHEN TO RUN IT. Not before every sweep: the harvester's first search of a board is the check
that the board still answers. The probe is for (a) proving a board the first time (a row that
is `untested` or `unknown` and has never been checked gets its verdict), (b) re-checking a
board where the harvester's board issue names a probe command, BEFORE anything is marked with
ats_mark.py, and (c) refreshing rows whose last_checked is older than the harvester's
--max-age-days. NOT for a board that refused the harvester: a refusal is recorded with
`ats_mark.py ... recorded --verdict blocked`, and this script asks such a board again only
when the owner deliberately chooses to, on a later day (--only "<Company>" --force).
AFTER A REAL RUN the overviews are stale until build_ats_index.py is run: the run's closing
line is that command.

A HOST THAT SAYS NO IS LEFT ALONE FOR THE REST OF THE RUN. After a 401/403 from a host (to a
search or to a posting fetch), or after its second 429 of the run (or one that asks for more
than two minutes), no row on that host is asked again in this run, in this file or the next:
each is printed as "not asked", keeps every cell it had, and is listed at the end. Where a
system's API is one shared host for every employer, that is every remaining row of the system.

THE USER AGENT is a browser's, the one string the probe, the harvester and the posting
fetcher send (ats_adapters.base.UA, which is fetch_jds.py's; the identifier, ats_identify.py,
sends its own identifying string and is not one of them). It is one user agent for the whole
run: never switched, rotated or
varied after a refusal, a CAPTCHA, a login wall or a robots rule, and a refused request is
never sent again. Every verdict this script writes ends its `method` with "browser UA"; a
verdict whose method lacks that marker was earned with the earlier script user agent.

IDENTITY IS NOT PROVEN BY A PROBE. Where a system's capabilities say `identity` is `by-eye`
(a vendor whose board token can belong to another company), the run prints a few sample
titles under the row and the method records how many were shown: a reader (a person or
the coordinating session, never code) compares them with the employer. Nothing here can. The run prints, with them, the ats_mark.py line that
RECORDS a match (`confirmed`); until someone runs it the harvester's --list marks the row.

WHAT THIS SCRIPT WRITES. Only a row's verdict columns (browserless, verdict_source = probe,
open_jobs, job_fetch_ok, last_checked, method) and the board status that follows from them:
board_status = live with its date when a search answers, and board_status = unverified with
no date when a real non-answer (blocked, needs-browser, unknown; never a transient failure
or a certificate that would not verify) replaces it, because `live` means a search last
answered. It never touches how a board was identified or confirmed, never marks a board
moved or retired (ats_mark.py does, when someone sees that), and a change of verdict adds
one line to the append-only log, data/log/observations.csv.

The query is EMPTY on purpose. A total with no search term is the board's whole
inventory and does not depend on anyone's search; no personal term can end up in
a public file through this script.

Usage:
  ats_probe.py <file.csv> [<file.csv> ...] [--only "Company" [--host H] [--board-id B] [--site S]]
               [--force] [--only-unchecked] [--dry-run] [--delay 1.5]
  ats_probe.py framework/ats_boards/data/ats/*.csv
  ats_probe.py -h | --help

  --only     probe one company (case-insensitive exact name; --only=Name works too): EVERY
             board that employer has in the file(s). A name no row carries is an error (exit
             2), never a silent nothing
  --host / --board-id / --site   with --only, when the employer has more than one board on
             that system: keep the row(s) with these ids (the selectors ats_mark.py takes)
  --force    with --only, probe a row even though its verdict was recorded by hand or its
             board is marked retired
  --only-unchecked  probe only rows never checked (blank last_checked), so a batch of
                    new rows does not re-contact boards that already have a verdict
  --dry-run  print what would be probed, write nothing
  --delay    seconds between requests (default 1.5, floor 1.0). Be slow: these
             are other people's servers. A system with its own floor in
             ats_adapters.CAPABILITIES (`min_delay`) is never asked faster than that,
             whatever --delay says and when it is left out; the run says when it raised it.
An option this script does not know is refused (exit 2), never ignored: a mistyped --dry-run
must not turn into a real run.

Each file is rewritten after EVERY row (temp file, then rename), so an interrupt
or a crash keeps the work already done. CRLF, column order preserved.
"""
import csv
import functools
import shlex
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_adapters as adapters  # noqa: E402
import ats_common as common  # noqa: E402

OWNED = common.VERDICT + ("board_status", "status_on")
MIN_DELAY = 1.0
HAND_RECORDED = "recorded "      # a method that begins so was written by a person or a browser pass, not by this script
# The requests, the parsing and the caps live in the ats_adapters package, shared with the harvester
# and the posting fetcher.
# `call` is a name of THIS module on purpose: every probe passes it to the adapter, so the
# one HTTP function the probe uses can be replaced in one place (the offline tests do).
UA, CAPS = adapters.UA, adapters.CAPS
is_transient, jload, seg, valid_host = adapters.is_transient, adapters.jload, adapters.seg, adapters.valid_host
ASKED = {}                       # what the last request's 429 asked for (`retry_after`), filled by ats_adapters.call


def call(url, body=None, accept="application/json"):
    """One request, never retried here: a 429 comes back so the run can count it per host
    (ats_adapters.ask_politely waits a first one out once and stops the host at its second)."""
    return adapters.call(url, body, accept, tries=1, info=ASKED)


def host_of(url):
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def new_state():
    """A run's memory across rows AND files: 429s per host, the hosts that are stopped for the
    rest of the run (host -> why), and the rows that were therefore not asked."""
    return {"counts": {}, "stopped": {}, "not_asked": []}


class Result:
    """What one adapter learned. `transient` means: learned nothing durable."""

    def __init__(self, verdict="unknown", total="", fetched="", method="", transient=False, tls=False):
        self.verdict, self.total, self.fetched = verdict, total, fetched
        self.method, self.transient, self.tls = method, transient, tls
        self.sample = []         # a few titles the search returned, printed for a person; never written to the map
        self.stop = None         # (host, why) when this row's answer stops that host for the rest of the run


def search_failed(status, what):
    """Result for a search that did not return 200."""
    if status == -1:
        return Result("unknown", method=f"{what} search: TLS certificate did not verify (verification is never disabled)", tls=True)
    if is_transient(status):
        return Result(method=f"{what} search HTTP {status}, not re-verified", transient=True)
    if status in (401, 403):
        return Result("blocked", method=f"{what} search refused (HTTP {status})")
    if status in (400, 406, 422):
        return Result("needs-browser", method=f"{what} search HTTP {status}")
    return Result("unknown", method=f"{what} search HTTP {status}")


def fetch_result(total, ok, method, status=None, note=""):
    """Combine a good search with the outcome of the single-posting fetch."""
    t = total if total is not None else ""
    if status == -1:
        # the search just worked on this host, so a certificate failure now says
        # nothing durable about the board
        return Result(method=f"{method} (fetch: TLS certificate did not verify)", transient=True)
    if ok:
        return Result("yes", t, "yes", method)
    why = note or (f"fetch HTTP {status}" + (" refused" if status in (401, 403) else ""))
    return Result("partial", t, "no", f"{method} ({why})")


def probe_system(ats, row, pause, state=None):
    """One search with an EMPTY query and one row asked for, then a fetch of the posting that
    search itself returned. The adapter builds and reads both requests. `state` is the run's
    memory (new_state()): the 429s are counted per HOST there, and a result whose `stop` is
    set tells the caller to leave that host alone for the rest of the run."""
    a = adapters.ADAPTERS[ats]
    state = state if state is not None else new_state()
    host = host_of(a.request(row, limit=1)[0])
    page, _, stopped, _ = adapters.ask_politely(lambda: a.search(row, limit=1, call=call), state["counts"], host, ASKED)
    if stopped:
        res = Result(method=f"{a.label} search HTTP 429 ({stopped}), not re-verified", transient=True)
        res.stop = (host, "answered 429 and was left alone")
        return res
    if page.status != 200:
        res = search_failed(page.status, a.label)
        if page.status in (401, 403):
            res.stop = (host, f"refused a search (HTTP {page.status})")
        return res
    if not a.same_place(page.final_url):
        # an answer that did not come from the host that was asked is not this system's answer
        return Result("unknown", method=f"{a.label} search did not end on {host} over https (it was redirected): not an answer")
    if page.too_large:
        # the search ANSWERS; it cannot be read whole. `partial` keeps the board `live` and out of
        # the searchable set, and no table sends such a row back to the probe
        return Result("partial", "", "no", f"{a.label} search answered, but the response is too large to read in one response "
                                           f"(more than {adapters.READ_LIMIT:,} bytes): none of it was read")
    if not page.shape_ok:
        return Result("unknown", method=f"{a.name} search returned an unexpected shape")
    note = a.method_note(page)
    method = a.method + (f"; {note}" if note else "")
    key = a.first_key(page)
    if not a.usable(key):
        res = fetch_result(page.total, False, method, note="no fetchable id in the search result")
    elif a.board_fetch:
        # the search's answer IS the board's list: the posting is picked from it, and no second request is sent
        memo = {}
        a.remember(memo, row, page)
        post = a.fetch(row, {"fetch_key": key}, call=call, memo=memo)
        res = fetch_result(page.total, post.ok, method, post.status,
                           (post.why or a.fetch_miss) if post.status == 200 and not post.ok else "")
    else:
        time.sleep(pause)
        fetch_host = host_of(a.fetch_url(row, key)) or host
        post, _, stopped, _ = adapters.ask_politely(lambda: a.fetch(row, {"fetch_key": key}, call=call), state["counts"], fetch_host, ASKED)
        if stopped:
            # the search answered; a 429 stop on the fetch says nothing durable about the board
            res = Result(method=f"{a.label} posting fetch HTTP 429 ({stopped}), not re-verified", transient=True)
            res.stop = (fetch_host, "answered 429 and was left alone")
            return res
        # `yes` only when the adapter says the body IS the posting asked for; otherwise say what was wrong
        res = fetch_result(page.total, post.ok, method, post.status,
                           (post.why or a.fetch_miss) if post.status == 200 and not post.ok else "")
        if post.status in (401, 403):
            res.stop = (fetch_host, f"refused a posting fetch (HTTP {post.status})")
    if note:
        res.sample = a.sample(page)
    return res


def probe_workday(row, pause, state=None):
    return probe_system("workday", row, pause, state)


def probe_oracle(row, pause, state=None):  # leak-scan: allow
    return probe_system("oracle", row, pause, state)  # leak-scan: allow


def probe_eightfold(row, pause, state=None):
    return probe_system("eightfold", row, pause, state)


def probe_amazon(row, pause, state=None):
    return probe_system("amazon-jobs", row, pause, state)


# One probe per registered adapter, all of them `probe_system`: a system added to the adapter
# package is probed with nothing added here. (The named functions above are the same call
# under the names the tests and older notes use; a new system needs none.)
ADAPTERS = {name: functools.partial(probe_system, name) for name in adapters.ADAPTERS}
REQUIRED = common.ADAPTER_IDS
assert set(ADAPTERS) == set(REQUIRED) == set(adapters.ADAPTERS), "an adapter and its required ids must be declared together"


def hand_recorded(row):
    return row.get("verdict_source") == "recorded" or row["method"].startswith(HAND_RECORDED)


def probe_file(path, only, dry, pause, unchecked_only=False, force=False, pick=None, matched=None, state=None):
    """Probe one per-system file. The system is the FILE NAME, so a row cannot
    disagree with the file that holds it. Returns rows probed, or -1 on a bad file.
    `pick` narrows --only to the rows with those ids ({column: value}); `matched`, when given,
    is a list that gets one entry per row --only (and `pick`) selected, so the caller can tell
    a name that matched nothing. `state` (new_state()) is shared by every file of one run: a
    host that refused (401/403), or drew its second 429, is NOT ASKED AGAIN in that run; the
    rows on it that were not yet asked are left exactly as they are and listed in
    state["not_asked"]."""
    state = state if state is not None else new_state()
    ats = path.stem
    adapter = ADAPTERS.get(ats)
    if adapter is None:
        print(f"{path.name}: no adapter for '{ats}', left as it is")
        return 0
    if not path.is_file():
        print(f"ats_probe: {path} does not exist")
        return -1
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    missing = [c for c in OWNED + ("host", "board_id", "site", "company") if c not in fields]
    if missing:
        print(f"ats_probe: {path} lacks column(s) {missing}")
        return -1

    today = date.today().isoformat()
    probed = 0
    # the harvester and the posting fetcher hold each system to the same floor (one definition)
    floor = adapters.CAPABILITIES[ats]["min_delay"]
    if floor > pause:
        if not dry:
            print(f"{path.name}: pace raised from {pause}s to this system's floor of {floor}s")
        pause = floor
    boards_of = {}
    for row in rows:
        boards_of[row["company"].lower()] = boards_of.get(row["company"].lower(), 0) + 1
    for row in rows:
        if only and row["company"].lower() != only:
            continue
        if only and any(row[col].lower() != value.lower() for col, value in (pick or {}).items()):
            continue
        if only and matched is not None:
            matched.append(row["company"])
        if unchecked_only and row["last_checked"]:
            continue
        if row.get("board_status") == "retired" and not (only and force):
            print(f"{row['company']:<28} skipped: board is marked retired; use --only with --force to probe it")
            continue
        if hand_recorded(row) and not (only and force):
            # a person or a browser pass recorded that this board refused a script, or chose
            # not to probe it; the probe is not sent back unless that one row is forced
            print(f"{row['company']:<28} skipped: recorded by hand ({row['browserless']}); use --only with --force to probe it")
            continue
        absent = [k for k in REQUIRED[ats] if not row[k]]
        if absent:
            # a guessed id would send someone else's server a bad request and
            # prove nothing; leave the row as it is and say why
            print(f"{row['company']:<28} skipped: no {', '.join(absent)} recorded")
            continue
        if adapters.ADAPTERS[ats].host_problem(row):
            print(f"{row['company']:<28} skipped: host {row['host']!r} is not a plain hostname")
            continue
        shared = adapters.ADAPTERS[ats].api_host          # the API answers there, not on the row's (front-end) host
        asked_host = host_of(adapters.ADAPTERS[ats].request(row, limit=1)[0])
        if dry:
            which = ""
            if shared or boards_of[row["company"].lower()] > 1:   # several boards, or one host for every board: say which
                which = "".join(f", {col} {row[col]}" for col in ("board_id", "site") if row[col])
            print(f"would probe {row['company']} ({ats} {asked_host if shared else row['host']}{which})")
            continue
        if asked_host in state["stopped"]:
            # the host said no (or 429 twice) earlier in this run: the row is not asked and keeps what it has
            print(f"{row['company']:<28} {ats:<11} not asked     {asked_host} {state['stopped'][asked_host]} earlier in this run; "
                  "the row is unchanged", flush=True)
            state["not_asked"].append(f"{row['company']} ({ats}" + (f", board_id {row['board_id']}" if row["board_id"] else "") + ")")
            continue
        try:
            res = adapter(row, pause, state)
        except Exception as e:   # an odd response must not cost the rest of the run
            res = Result(method=f"adapter error {type(e).__name__}, not re-verified", transient=True)
        if res.stop:
            state["stopped"].setdefault(*res.stop)
        if res.tls and (row.get("board_status") == "live"
                        or (row["last_checked"] and row["browserless"] not in ("untested", "unknown"))):
            # a certificate failure can be THIS machine's trust store or a proxy, and
            # would flip every row of a run at once; a row that already has a real
            # verdict, or a board seen live, keeps what it has. Only a row never checked
            # gets the recorded `unknown`.
            res.transient = True
        if res.transient:
            print(f"{row['company']:<28} {ats:<11} unchanged     {res.method}", flush=True)
            time.sleep(pause)    # a host that drew a 429 stop is not asked again in this run at all (state["stopped"])
            continue
        # every verdict says which user agent earned it; one without this marker predates it
        method = f"{res.method}; {adapters.UA_CLASS}"
        if res.total in CAPS.get(ats, ()):
            # these APIs stop counting at a round number, so a total equal to it
            # is a floor, not an inventory; a reader must not mistake it for one
            method += f" (total {res.total} is the API's reporting cap; real count is higher)"
        answered = res.verdict in ("yes", "partial")
        changes = dict(browserless=res.verdict, verdict_source="probe", open_jobs=res.total,
                       job_fetch_ok=res.fetched, last_checked=today, method=method)
        if answered:                                   # a search answered: the board is there
            changes.update(board_status="live", status_on=today)
        else:                                          # a real non-answer: `live` no longer holds
            changes.update(board_status="unverified", status_on="")
        now = {}

        def guard(current):
            """Decide on the row as it is NOW. A mark made while this run was in flight wins:
            a row retired or hand-recorded since the snapshot is left alone unless this very
            row was forced, and a forced probe of a retired board that still does not answer
            writes nothing (a retired row carries no verdict)."""
            forced = bool(only and force)
            now.update(before=current["browserless"], was_retired=current.get("board_status") == "retired")
            if now["was_retired"]:
                now["why"] = "the board is retired and still does not answer" if forced else "the board was retired while it was being probed"
                return forced and answered
            if hand_recorded(current) and not forced:
                now["why"] = "a verdict was recorded by hand while it was being probed"
                return False
            return True
        # re-read and rewrite under the folder lock: a mark made while this run was in
        # flight must not be overwritten by the snapshot this loop started from
        if not common.update_row(path, common.board_key(row), changes, guard):
            why = now.get("why", "the row changed while it was being probed")
            print(f"{row['company']:<28} {ats:<11} unchanged     {why}", flush=True)
            time.sleep(pause)
            continue
        before, was_retired = now["before"], now["was_retired"]
        row.update(changes)
        probed += 1
        entries = []
        if res.verdict != before:                      # the log records changes, not every re-check
            entries.append({"company": row["company"], "system": ats, "host": row["host"], "event": "probed",
                            "by": "probe", "detail": f"{before or 'no verdict'} -> {res.verdict}; {method}"})
        if was_retired and answered:
            entries.append({"company": row["company"], "system": ats, "host": row["host"], "event": "revived",
                            "by": "probe", "detail": "a forced probe found the retired board answering again"})
        with common.locked(path.parent):               # a mark's rollback rewrites the log from a copy it read under this lock
            common.append_log(path.parent, entries)
        print(f"{row['company']:<28} {ats:<11} {res.verdict:<13} jobs={res.total!s:<6} "
              f"fetch={res.fetched or '-':<4} {method}", flush=True)
        if res.sample:
            print(f"{'':<28} sample titles, to compare with the employer by eye (a 200 is not identity): "
                  + " | ".join(res.sample), flush=True)
            if adapters.CAPABILITIES[ats]["identity"] == adapters.BY_EYE and not row.get("confirmed_on"):
                which = "".join(f" {opt} {shlex.quote(row[col])}" for opt, col in (("--host", "host"), ("--board-id", "board_id"), ("--site", "site"))
                                if row[col]) if boards_of[row["company"].lower()] > 1 else ""
                print(f"{'':<28} if they are this employer's, record it (nothing else can): python3 framework/scripts/ats_mark.py "
                      f"{shlex.quote(str(path.parent))} {ats} {shlex.quote(row['company'])} confirmed --detail "
                      f"\"sample titles match the employer\"{which}", flush=True)
        time.sleep(pause)
    return probed


def main(argv):
    args = list(argv[1:])
    if any(a in ("-h", "--help") for a in args):
        print(__doc__)
        return 0
    opts = {"--only": None, "--delay": None, "--host": None, "--board-id": None, "--site": None}
    flags = {"--dry-run": False, "--only-unchecked": False, "--force": False}
    paths = []
    k = 0
    while k < len(args):
        a = args[k]
        name, eq, val = a.partition("=")
        if name in opts:
            if not eq:
                if k + 1 >= len(args) or args[k + 1].startswith("--"):
                    print(f"ats_probe: {name} needs a value")
                    return 2
                val = args[k + 1]
                k += 1
            if not val.strip():
                print(f"ats_probe: {name} needs a value")
                return 2
            opts[name] = val
        elif a in flags:
            flags[a] = True
        elif a.startswith("-"):
            # never ignored: a mistyped --dry-run would otherwise contact every board and write
            print(f"ats_probe: unknown option {a}")
            return 2
        else:
            paths.append(Path(a))
        k += 1
    dry, unchecked_only, force = flags["--dry-run"], flags["--only-unchecked"], flags["--force"]
    if not paths:
        print(__doc__)
        return 2
    only = opts["--only"].lower() if opts["--only"] else None
    pick = {col: opts[name].strip() for name, col in (("--host", "host"), ("--board-id", "board_id"), ("--site", "site")) if opts[name]}
    if pick and not only:
        print("ats_probe: --host, --board-id and --site say WHICH board of one employer; they need --only \"<Company>\"")
        return 2
    try:
        pause = float(opts["--delay"]) if opts["--delay"] else 1.5
    except ValueError:
        print("ats_probe: --delay must be a number of seconds")
        return 2
    if pause < MIN_DELAY:
        print(f"ats_probe: --delay below {MIN_DELAY}s is refused; these are other people's servers")
        return 2
    total, matched, state = 0, [], new_state()
    for path in paths:
        n = probe_file(path, only, dry, pause, unchecked_only, force, pick, matched, state)
        if n < 0:
            return 2
        total += n
    if only and not matched:
        ids = "".join(f" with {col} {value!r}" for col, value in pick.items())
        print(f"ats_probe: no row named {opts['--only']!r}{ids} in {', '.join(str(p) for p in paths)}; nothing was probed "
              "(the name is matched exactly, any case: check it against the working file)")
        return 2
    if not dry:
        print(f"ats_probe: probed {total} row(s) across {len(paths)} file(s)")
        for host, why in sorted(state["stopped"].items()):
            print(f"  STOPPED {host}: it {why}; it was not asked again in this run, and is not to be asked again today")
        if state["not_asked"]:
            print(f"  NOT ASKED ({len(state['not_asked'])}), left exactly as they were: " + "; ".join(state["not_asked"]))
        # the overviews are generated from the working files: until this runs they are stale and the validator fails
        folders = list(dict.fromkeys(p.resolve().parent.parent for p in paths if p.resolve().parent.name == "ats"))
        for folder in folders:
            arg = "" if folder == common.DATA.resolve() else f" {shlex.quote(str(folder))}"
            print(f"ats_probe: the overview is stale until it is rebuilt: python3 framework/scripts/build_ats_index.py{arg}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
