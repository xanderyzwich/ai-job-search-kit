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
200 that is really a redirect to some other page is not a fetch.

VALUES OF `browserless`
  yes            search AND single-posting fetch both worked on last_checked
  partial        search worked, fetch did not (the method says why)
  blocked        the server refused the SEARCH to a script (401/403).
                 RECORDED, NEVER WORKED AROUND: no spoofed browser, no retry storm
  needs-browser  needs browser-issued tokens, a login redirect, or JS to render
  untested       system identified, adapter exists, not yet probed
  unknown        system not identified, no adapter for it yet, or its TLS certificate
                 would not verify on a never-checked row (recorded with the reason,
                 verification never disabled), or the probe otherwise could not complete
  n/a            no central board exists

HAND-RECORDED AND RETIRED ROWS ARE LEFT ALONE. A row whose `verdict_source` is `recorded` carries a verdict
a person or a browser pass wrote (a board that refused a script, or one deliberately not
probed). This script skips it, so a board that already said no is not asked again; only
`--only "<company>" --force` probes such a row. A `retired` row is skipped the same way; a
forced probe of one revives it if a search answers and otherwise writes NOTHING (the row
stays retired, with no verdict). And a row that someone retires, records or corrects WHILE a
run is in flight keeps that mark: each write re-reads the row under the folder's lock first.

A TRANSIENT FAILURE CHANGES NOTHING. A network error, a 5xx, a 429 that outlasted
the backoff, or an adapter crash on an odd response says nothing about whether the
board is searchable, so the row keeps its earlier verdict and date and the run
prints what happened. Overwriting a good verdict with "unknown" because a server
had a bad minute, and stamping today's date on it, would be a false check. (A
certificate that will not verify is recorded as `unknown` with the reason ONLY on a
row that has no real verdict yet; a row that already has one keeps it, because the
cause may be this machine's trust store or a proxy, not the board.)

ADAPTERS (named by the FILE, e.g. workday.csv): workday, oracle, eightfold,  # leak-scan: allow
amazon-jobs. A file of any other system is left exactly as it is; the script
never guesses.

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
  ats_probe.py <file.csv> [<file.csv> ...] [--only "Company"] [--dry-run] [--delay 1.5]
  ats_probe.py framework/ats_boards/data/ats/*.csv
  ats_probe.py -h | --help

  --only     probe one company (case-insensitive exact name); --only=Name works too
  --force    with --only, probe a row even though its verdict was recorded by hand or its
             board is marked retired
  --only-unchecked  probe only rows never checked (blank last_checked), so a batch of
                    new rows does not re-contact boards that already have a verdict
  --dry-run  print what would be probed, write nothing
  --delay    seconds between requests (default 1.5, floor 1.0). Be slow: these
             are other people's servers.
An option this script does not know is refused (exit 2), never ignored: a mistyped --dry-run
must not turn into a real run.

Each file is rewritten after EVERY row (temp file, then rename), so an interrupt
or a crash keeps the work already done. CRLF, column order preserved.
"""
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402

UA = "ai-job-search-kit-ats-probe/1.0 (anonymous read-only board check; see the project README)"
OWNED = common.VERDICT + ("board_status", "status_on")
MIN_DELAY = 1.0
HAND_RECORDED = "recorded "      # a method that begins so was written by a person or a browser pass, not by this script
HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$")
IP_RE = re.compile(r"^\d+(\.\d+){3}$")


class Result:
    """What one adapter learned. `transient` means: learned nothing durable."""

    def __init__(self, verdict="unknown", total="", fetched="", method="", transient=False, tls=False):
        self.verdict, self.total, self.fetched = verdict, total, fetched
        self.method, self.transient, self.tls = method, transient, tls


def call(url, body=None, accept="application/json", tries=3):
    """(status, text, final_url). status 0 = network error, -1 = TLS certificate
    would not verify. A 429 is retried
    after Retry-After (or a growing backoff), never faster."""
    for attempt in range(tries):
        headers = {"User-Agent": UA, "Accept": accept}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        try:
            req = urllib.request.Request(url, data, headers)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read(3_000_000).decode("utf8", "replace"), r.geturl()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < tries - 1:
                try:
                    wait = min(int(e.headers.get("Retry-After", "")), 60)
                except (TypeError, ValueError):
                    wait = 8 * (attempt + 1)
                time.sleep(max(wait, 8))
                continue
            return e.code, e.read(400).decode("utf8", "replace"), url
        except Exception as e:  # DNS, timeout, TLS
            # a certificate that will not verify is repeatable, not a bad minute: -1,
            # so it is recorded on the row. Verification is NEVER switched off.
            return (-1 if "CERTIFICATE_VERIFY_FAILED" in str(e) else 0), str(e)[:100], url
    return 429, "backoff exhausted", url


def is_transient(status):
    return status == 0 or status == 429 or status >= 500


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


def jload(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def seg(value):
    """One URL path segment, encoded; a CSV value cannot add a path or a host."""
    return urllib.parse.quote(str(value), safe="")


def probe_workday(row, pause):
    base = f"https://{row['host']}/wday/cxs/{seg(row['board_id'])}/{seg(row['site'])}"
    st, body, _ = call(base + "/jobs", {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""})
    if st != 200:
        return search_failed(st, "workday")
    d = jload(body)
    if not isinstance(d, dict):
        return Result("unknown", method="workday search returned an unexpected shape")
    total, posts = d.get("total"), d.get("jobPostings") or []
    method = "workday cxs POST search + GET posting"
    path = posts[0].get("externalPath", "") if posts and isinstance(posts[0], dict) else ""
    if not path.startswith("/job/"):
        return fetch_result(total, False, method, note="no fetchable id in the search result")
    time.sleep(pause)
    st2, body2, _ = call(base + path)
    p = jload(body2) if st2 == 200 else None
    ok = isinstance(p, dict) and isinstance(p.get("jobPostingInfo"), dict)
    return fetch_result(total, ok, method, st2, "" if st2 != 200 else "fetch did not parse as a posting")


def probe_oracle(row, pause):  # leak-scan: allow
    root = f"https://{row['host']}/hcmRestApi/resources/latest"
    site = seg(row["board_id"])
    # without the expand the response carries the total but no requisition list,
    # which reads as "nothing to fetch" and silently caps every row at partial
    url = (f"{root}/recruitingCEJobRequisitions?onlyData=true&"
           f"expand=requisitionList.secondaryLocations&"
           f"finder=findReqs;siteNumber={site},limit=1")
    st, body, _ = call(url)
    if st != 200:
        return search_failed(st, "oracle")  # leak-scan: allow
    d = jload(body)
    items = d.get("items") if isinstance(d, dict) else None
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        return Result("unknown", method="oracle search returned an unexpected shape")  # leak-scan: allow
    total, reqs = items[0].get("TotalJobsCount"), items[0].get("requisitionList") or []
    method = "oracle hcmRestApi findReqs + ById"  # leak-scan: allow
    rid = reqs[0].get("Id") if reqs and isinstance(reqs[0], dict) else None
    if not rid:
        return fetch_result(total, False, method, note="no fetchable id in the search result")
    time.sleep(pause)
    st2, body2, _ = call(f'{root}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&'
                         f'finder=ById;Id="{seg(rid)}",siteNumber={site}')
    p = jload(body2) if st2 == 200 else None
    got = p.get("items") if isinstance(p, dict) else None
    ok = isinstance(got, list) and bool(got)
    return fetch_result(total, ok, method, st2, "" if st2 != 200 else "fetch returned no posting")


def probe_eightfold(row, pause):
    host, domain = row["host"], seg(row["board_id"])
    st, body, _ = call(f"https://{host}/api/pcsx/search?domain={domain}&query=&start=0")
    if st != 200:
        return search_failed(st, "eightfold pcsx")
    d = jload(body)
    data = d.get("data") if isinstance(d, dict) else None
    if not isinstance(data, dict):
        return Result("unknown", method="eightfold search returned an unexpected shape")
    total, posts = data.get("count"), data.get("positions") or []
    method = "eightfold pcsx search + position_details"
    pid = posts[0].get("id") if posts and isinstance(posts[0], dict) else None
    if not pid:
        return fetch_result(total, False, method, note="no fetchable id in the search result")
    time.sleep(pause)
    st2, body2, _ = call(f"https://{host}/api/pcsx/position_details?position_id={seg(pid)}&domain={domain}")
    p = jload(body2) if st2 == 200 else None
    ok = isinstance(p, dict) and isinstance(p.get("data"), dict) and bool(p["data"])
    return fetch_result(total, ok, method, st2, "" if st2 != 200 else "fetch did not parse as a posting")


def probe_amazon(row, pause):
    host = row["host"] or "www.amazon.jobs"
    st, body, _ = call(f"https://{host}/en/search.json?base_query=&result_limit=1")
    if st != 200:
        return search_failed(st, "amazon-jobs")
    d = jload(body)
    if not isinstance(d, dict):
        return Result("unknown", method="amazon-jobs search returned an unexpected shape")
    total, jobs = d.get("hits"), d.get("jobs") or []
    method = "amazon-jobs search.json + posting page"
    jp = jobs[0].get("job_path", "") if jobs and isinstance(jobs[0], dict) else ""
    if not jp.startswith("/"):
        return fetch_result(total, False, method, note="no fetchable id in the search result")
    time.sleep(pause)
    st2, _, final = call(f"https://{host}{jp}", accept="text/html")
    f = urllib.parse.urlparse(final)
    # a redirect to a login or home page also answers 200; the page must be the posting
    ok = st2 == 200 and f.netloc == host and f.path.rstrip("/") == jp.split("?")[0].rstrip("/")
    return fetch_result(total, ok, method, st2, "" if st2 != 200 else "fetch landed on a different page")


ADAPTERS = {"workday": probe_workday, "oracle": probe_oracle,  # leak-scan: allow
            "eightfold": probe_eightfold, "amazon-jobs": probe_amazon}
CAPS = {"workday": (2000,), "amazon-jobs": (10000,)}
REQUIRED = common.ADAPTER_IDS
assert set(ADAPTERS) == set(REQUIRED), "an adapter and its required ids must be declared together"


def valid_host(host):
    return bool(host) and bool(HOST_RE.match(host)) and not IP_RE.match(host) and "." in host


def hand_recorded(row):
    return row.get("verdict_source") == "recorded" or row["method"].startswith(HAND_RECORDED)


def probe_file(path, only, dry, pause, unchecked_only=False, force=False):
    """Probe one per-system file. The system is the FILE NAME, so a row cannot
    disagree with the file that holds it. Returns rows probed, or -1 on a bad file."""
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
    for row in rows:
        if only and row["company"].lower() != only:
            continue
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
        if ats != "amazon-jobs" and not valid_host(row["host"]):
            print(f"{row['company']:<28} skipped: host {row['host']!r} is not a plain hostname")
            continue
        if dry:
            print(f"would probe {row['company']} ({ats} {row['host']})")
            continue
        try:
            res = adapter(row, pause)
        except Exception as e:   # an odd response must not cost the rest of the run
            res = Result(method=f"adapter error {type(e).__name__}, not re-verified", transient=True)
        if res.tls and (row.get("board_status") == "live"
                        or (row["last_checked"] and row["browserless"] not in ("untested", "unknown"))):
            # a certificate failure can be THIS machine's trust store or a proxy, and
            # would flip every row of a run at once; a row that already has a real
            # verdict, or a board seen live, keeps what it has. Only a row never checked
            # gets the recorded `unknown`.
            res.transient = True
        if res.transient:
            print(f"{row['company']:<28} {ats:<11} unchanged     {res.method}", flush=True)
            if "429" in res.method:
                time.sleep(30)   # a refusing host gets longer, not the next row at once
            time.sleep(pause)
            continue
        method = res.method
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
        common.append_log(path.parent, entries)
        print(f"{row['company']:<28} {ats:<11} {res.verdict:<13} jobs={res.total!s:<6} "
              f"fetch={res.fetched or '-':<4} {method}", flush=True)
        time.sleep(pause)
    return probed


def main(argv):
    args = list(argv[1:])
    if any(a in ("-h", "--help") for a in args):
        print(__doc__)
        return 0
    opts = {"--only": None, "--delay": None}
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
    try:
        pause = float(opts["--delay"]) if opts["--delay"] else 1.5
    except ValueError:
        print("ats_probe: --delay must be a number of seconds")
        return 2
    if pause < MIN_DELAY:
        print(f"ats_probe: --delay below {MIN_DELAY}s is refused; these are other people's servers")
        return 2
    total = 0
    for path in paths:
        n = probe_file(path, only, dry, pause, unchecked_only, force)
        if n < 0:
            return 2
        total += n
    if not dry:
        print(f"ats_probe: probed {total} row(s) across {len(paths)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
