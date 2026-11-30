#!/usr/bin/env python3
"""Fetch the postings a map harvest kept into the job-description cache: each one through its system's own API, politely, with a completion gate.

ats_harvest.py writes harvest.json: the listings a sweep of the ATS board map kept. This is
the step after the coordinator's dedup: it fetches each surviving posting through the same
adapter the probe uses (the registered adapter's `fetch`, ats_adapters.ADAPTERS[<system>]),
reads the job description from the field that system's skill establishes, and writes one file
per posting into a cache folder, in the file naming and record shape fetch_jds.py produces.
The scoring step reads either cache without caring which script filled it.

Usage (run from the repository root, like every command this script prints):
  ats_fetch_postings.py <harvest.json> --cache <dir> [--only <file>] [--failures <file>]
                        [--require-rate 0.95] [--delay S] [--limit N] [--dry-run]
  ats_fetch_postings.py -h | --help

  <harvest.json>   the harvester's output (a list of records). A record needs system, host,
                   board_id, site and fetch_key, which the harvester writes. Only records of a
                   harvest are fetched: this script never asks for a posting id from anywhere
                   else, because a posting API can answer for a posting that has closed
  --cache          folder for the fetched postings, one JSON file each. A posting already there
                   (the SAME url, read from the file) is not fetched again, so a re-run resumes
  --only           fetch only these: a file of job ids or URLs, one per line (# comments), or a
                   JSON list of them, or of objects with a `url` or `job_id`. The coordinator
                   dedups harvest.json against the tracker first and lists the survivors here.
                   AN ENTRY THAT MATCHES NO RECORD COUNTS AGAINST THE GATE and is listed: a
                   survivors list that does not match the harvest is the case the gate is for.
                   Prefer URLs: a job id is only unique within one board. A record's `api_url`
                   is accepted too; on a system whose posting fetch is the board's list
                   (`board_fetch`: Ashby) every posting of a board shares one api_url, so such an
                   entry selects every posting of that board. A failures file from an earlier
                   run works as --only
  --failures       where to write what went wrong, one JSON object per line (default
                   fetch_failures.jsonl beside harvest.json). Rewritten by every real run.
                   fetch_index.json and fallback_urls.json (below) are written beside it
  --require-rate   the fetched fraction below which the run is NOT COMPLETE (default 0.95)
  --delay          seconds between requests (default 1.5, floor 1.0, at most 3600; a system with
                   its own floor in ats_adapters.CAPABILITIES is never asked faster than that)
  --limit          fetch at most this many of the selected records. Such a run ends PARTIAL,
                   never COMPLETE: the rest were not attempted
  --dry-run        print the plan (how many postings, per host, how many requests at most) and
                   stop: no request is made and nothing is written
An option this script does not know is refused (exit 2), never ignored.

WHAT IS READ FROM A POSTING. Only fields that the system's skill establishes; where that is,
per system, is `description` in ats_adapters.CAPABILITIES. A posting whose description field
is absent or empty is a failure, never an empty file. A fetched description is not proof the
posting is still open: some posting APIs answer for closed postings.

EVERY FAILURE HAS A `kind`, and the kind decides what it does to the gate. The values of `kind`
in fetch_failures.jsonl are exactly these five (KINDS):
  gone          the posting answered 404 or 410: it closed. NOT counted against the rate.
                (Where the fetch is the board's list, `board_fetch`, a 404 is the BOARD's and
                is `retryable`, never `gone`: it does not say a posting closed.)
                Listed by name. Drop it from the survivors list and count it as closed
  unfetchable   the record's system is one whose posting description is `unproven` in
                ats_adapters.CAPABILITIES, so this script asks nothing. NOT counted against the
                rate. Listed by name. Score it from the public page, or skip it: the public
                URLs of these records are written to fallback_urls.json, a plain JSON list
                that fetch_jds.py takes as it is
  refused       the host answered 401 or 403 to this posting, or had already refused another
                one in this run (the host is stopped at its first refusal, so the rest on it
                are not asked). COUNTED against the rate. NEVER "run it again": the request
                is not to be sent again today, with these headers or any other. Take these
                out of the survivors list, or leave them to the browser pass
  retryable     everything else that was asked or could not be (a 429 stop, a timeout, a 5xx,
                a redirect, a posting with no description, a record this script cannot ask
                for). COUNTED against the rate. A 200 that could not be read (no description,
                not the posting) does not heal by itself: its `what_to_do` says to take it out
                and send its URL to the browser pass if it repeats unchanged on a second run.
                A posting missing from its board's list (`board_fetch`) is `not-listed` in its
                attempts, with the adapter's reason, and its `what_to_do` (NOT_LISTED) says to
                drop it from the survivors list: a re-run or a browser pass adds nothing
  unmatched     an --only entry that matches no record of the harvest. COUNTED against the rate

THE COMPLETION GATE. The rate is postings in the cache over (selected records, minus gone,
minus unfetchable, plus unmatched --only entries). Below --require-rate the run prints NOT
COMPLETE and exits 1, so a partial set of descriptions cannot be handed to scoring looking
whole. "Run it again" is printed only when something is retryable, and never of a refused
posting: for those it says not to run against that host again today. Running again never
heals a closed posting, an unproven system or a refusal. At or above the rate it prints
COMPLETE (exit 0), or PARTIAL (exit 0) when --limit cut the selection; the closing line names
everything that is NOT in the cache (gone, unfetchable, refused, failed, an unmatched --only
entry). With nothing selected it exits 2 and writes nothing.

THE CACHE FILE. Named by fetch_jds.cache_name() on the record's `url` (the public posting
address), so the two scripts name the same posting the same way. That name is the END of the
URL, so two employers' postings can share it: the cached file's own `url` is compared with
the record's on a hit and again before a write, and a name already used by a DIFFERENT url
gets the same name plus a short hash of the whole url (both names are looked at for a hit
before a free one is taken, so one posting is never stored twice). The name actually used for every
posting is in fetch_index.json (url, job_id, company, file, and whether it was new or already
cached) and a disambiguated name is printed. A record that appears twice is fetched once. A
file THIS script wrote holds what fetch_jds.py writes (url, title, org, desc, salary, posted)
plus location, remote, job_id, system and api_url. `desc` is the description exactly as the
API gave it (usually HTML), as fetch_jds.py keeps the page's own; `salary` is null because no
system has a pay field (the pay text, when there is any, is in the description). A file that
fetch_jds.py wrote into the same cache (the fallback) has only that script's six keys, its
`desc` is the public page's and its `salary` may hold something; fetch_index.json lists both
kinds as `cached`.

A POLITE CLIENT, THE SAME RULES AS THE HARVESTER. One user agent for the whole run (a
browser's, ats_adapters.base.UA), never switched or varied after a refusal, and a refused
request is never sent again; a pause after every request, never under the system's own floor;
no retry around a failure (a later run resumes from the cache); a refusal (401/403) stops that
HOST for the rest of the run, is its own kind of failure (`refused`) and is never the subject
of "run it again"; a first 429 is waited out once, for as long as its Retry-After
asks and at least 30 seconds, and the posting asked again; a 429 that asks for more than two
minutes, or a host's second 429 in the run, stops the host; two transient failures in a row
stop the host (any answer that is not transient in between starts the count again); a
redirect to another host, or from https down to http, is not followed; TLS verification is
never disabled; no sign-in, no form submission. The "at most N request(s)" in the plan counts
every re-ask. Where a system's API is one shared host, a stop there ends the run for every
remaining posting of that system. Where a system's posting fetch IS the board's whole list (its
module's `board_fetch`: Ashby), each board's list is asked for AT MOST ONCE in a run and every
other posting of that board is picked from the answer already held: such a posting costs no
request (`requests=` counts only what went to the network), no pause, and no count toward a
host's stop rules, and its `attempts` say it was not asked again.

THE BOUNDARY. The harvest file, --cache, --only and --failures are refused when they point
inside the public repository outside private/: listings and descriptions gathered for one
person's search must never sit one `git add` from public. This script never writes to the
map or its log.
"""
import hashlib
import json
import math
import os
import shlex
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_adapters as adapters  # noqa: E402
import ats_common as common  # noqa: E402
import fetch_jds  # noqa: E402    (for cache_name: one definition of how a posting's file is named)

MIN_DELAY = 1.0
MAX_DELAY = 3600
DEFAULT_DELAY = 1.5
DEFAULT_RATE = 0.95
VALUE_OPTS = ("--cache", "--only", "--failures", "--require-rate", "--delay", "--limit")
ASKED = {}                       # what the last request's 429 asked for (`retry_after`), filled by ats_adapters.call
GONE, UNFETCHABLE, REFUSED, RETRYABLE, UNMATCHED = "gone", "unfetchable", "refused", "retryable", "unmatched"
KINDS = (GONE, UNFETCHABLE, REFUSED, RETRYABLE, UNMATCHED)       # every value `kind` can hold in fetch_failures.jsonl
NOT_TRANSIENT = ("a posting that answers 200 without being readable does not heal by asking again: if this repeats unchanged on a "
                 "second run, take it out of the survivors list, note it, and send its public URL to the browser pass")
NOT_LISTED = ("the posting is not on its board's list any more, which is that system's only posting call: drop it from the survivors "
              "list and note it as no longer listed; running again and a browser pass add nothing")
WHAT_TO_DO = {
    REFUSED: "the host refused (401/403): do NOT run this again against that host today, and never with other headers. Take these "
             "out of the survivors list, or leave them to the browser pass",
    GONE: "the posting closed: drop it from the survivors list and count it as closed; running again will not bring it back",
    UNFETCHABLE: "this script cannot read it: score it from the public page (fetch_jds.py on fallback_urls.json, or the browser "
                 "pass) or skip it",
    RETRYABLE: "read the attempts; when the cause has passed, run it again (the cache resumes)",
    UNMATCHED: "no record of the harvest has this --only entry: correct it against harvest.json (the record's `url`) or take it "
               "out of the --only file",
}


class Refused(Exception):
    """Bad input: say why, change nothing, exit 2."""


def call(url, body=None, accept="application/json"):
    """One request, never retried here; a redirect to another host is not followed. The user
    agent is the one the probe, the harvester and this script send (ats_adapters.base.UA) and
    nothing here varies it."""
    return adapters.call(url, body, accept, tries=1, info=ASKED, same_host=True)


def host_of(url):
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def shown(path):
    """A path as a command should spell it: relative to the repository when it is inside it."""
    p = Path(path).resolve()
    try:
        return p.relative_to(common.REPO_ROOT).as_posix()
    except ValueError:
        return str(p)


def parse(argv):
    args = list(argv[1:])
    opts = {name: None for name in VALUE_OPTS}
    dry, pos = False, []
    k = 0
    while k < len(args):
        a = args[k]
        name, eq, val = a.partition("=")
        if name in opts:
            if not eq:
                if k + 1 >= len(args) or args[k + 1].startswith("--"):
                    raise Refused(f"{name} needs a value")
                val = args[k + 1]
                k += 1
            if not val.strip():
                raise Refused(f"{name} needs a value")
            if opts[name] is not None:
                raise Refused(f"{name} was given twice")
            opts[name] = val
        elif a == "--dry-run":
            dry = True
        elif a.startswith("-"):
            # never ignored: a mistyped --dry-run would otherwise send real requests
            raise Refused(f"unknown option {a}")
        else:
            pos.append(a)
        k += 1
    return pos, opts, dry


def read_only(path):
    """The ids and URLs named by an --only file, in any of its accepted forms."""
    p = Path(path)
    if not p.is_file():
        raise Refused(f"--only file {path} does not exist")
    raw = p.read_text(encoding="utf-8-sig")

    def names(value):
        if isinstance(value, str):
            return [value.strip()] if value.strip() else []
        if isinstance(value, dict):
            return [str(value[k]).strip() for k in ("url", "job_id") if isinstance(value.get(k), str) and value[k].strip()]
        return []
    wanted = []
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if isinstance(data, list):
        for item in data:
            wanted += names(item)
    elif isinstance(data, dict):
        wanted += names(data) or [k.strip() for k in data if k.strip()]       # one object, or an object keyed by URL
    else:
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                item = json.loads(line) if line.startswith("{") else line     # a failures file is one object per line
            except ValueError:
                item = line
            wanted += names(item)
    return list(dict.fromkeys(wanted))


def record_url(rec):
    """The address a record's cache file is named by: its public `url`, else its `api_url`;
    None when it has neither as text."""
    url = rec.get("url") or rec.get("api_url")
    return url if isinstance(url, str) and url else None


def problem_with(rec):
    """Why a record cannot be fetched by this script without asking anyone: (kind, why), or
    ('', '') when it can. A value of the wrong type is a counted failure, never a traceback."""
    system = rec.get("system")
    if not isinstance(system, str) or system not in adapters.ADAPTERS:
        return RETRYABLE, f"not asked: no adapter for system {system!r}"
    if adapters.CAPABILITIES[system]["description"] == adapters.UNPROVEN:
        return UNFETCHABLE, f"not asked: where a {system} posting carries its description is unproven"
    a = adapters.ADAPTERS[system]
    if not isinstance(rec.get("fetch_key"), str) or not a.usable(rec["fetch_key"]):
        return RETRYABLE, "not asked: the record has no usable fetch_key (harvest again with the current harvester)"
    if any(not isinstance(rec.get(k, ""), str) for k in ("host", "board_id", "site")):
        return RETRYABLE, "not asked: the record's host, board_id or site is not text"
    if a.host_problem({"host": rec.get("host", "")}):         # a system with its own API host needs none from the record
        return RETRYABLE, "not asked: the record's host is not a plain hostname"
    return "", ""


def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def cached_url(path):
    """The `url` a cache file says it holds; None when there is no file, '' when the file is
    there and does not say (so its name is taken and it is nobody's hit)."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return data["url"] if isinstance(data, dict) and isinstance(data.get("url"), str) else ""


def cache_file(cache, url, taken):
    """(path, already cached) for a posting URL. The name is fetch_jds.cache_name(url) unless a
    DIFFERENT url already has that name, in the cache or earlier in this run (`taken`, name ->
    url): then it is that name plus a short hash of the whole url. A hit is a file whose own
    `url` is this url, never a name alone."""
    plain = fetch_jds.cache_name(url)
    other = plain[:-len(".json")] + "_" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:10] + ".json"
    held = {name: cached_url(Path(cache) / name) for name in (plain, other)}
    for name in (plain, other):                  # a hit under EITHER name first: a free plain name must not hide a
        if held[name] == url:                    # posting already stored under its hashed one (two files, one url)
            return Path(cache) / name, True
    for name in (plain, other):
        if held[name] is None and taken.get(name, url) == url:
            return Path(cache) / name, False
    # both names are held by other postings (a hash clash on top of a name clash): never overwrite
    raise Refused(f"the cache names {plain} and {other} are both in use by other postings; clear the cache folder's stale files")


def fetch_one(rec, state, pause):
    """Fetch one posting. Returns (cache record or None, attempts, kind of failure or ''):
    attempts is what each request did, kept on success too, as fetch_jds.py keeps it."""
    system = rec["system"]
    a = adapters.ADAPTERS[system]
    row = {"host": rec.get("host", ""), "board_id": rec.get("board_id", ""), "site": rec.get("site", "")}
    url = a.fetch_url(row, rec["fetch_key"])
    asked = host_of(url)
    if asked in state["stopped_hosts"]:
        # a posting on a host that REFUSED is refused too: "run it again" must never be said of it
        return None, [f"not asked: {state['stopped_hosts'][asked]} earlier in this run"], REFUSED if asked in state["refused_hosts"] else RETRYABLE
    attempts = []

    # where one answer serves every posting of a board (`board_fetch`), the run's memo is passed, so each board's
    # list is asked for at most once; a Posting read from it says `asked=False` and costs no request
    more = {"memo": state["boards"]} if a.board_fetch else {}

    def send():
        try:
            return a.fetch(row, {"fetch_key": rec["fetch_key"]}, call=call, **more)
        except Exception as e:                           # an odd response must not cost the rest of the run
            return adapters.Posting(0, final_url=f"adapter error {type(e).__name__}")
    post, sent, stop, waited = adapters.ask_politely(send, state["counts"], asked, ASKED)
    reused = not post.asked
    if reused:                                           # nothing went to the network: no request, no pause
        attempts.append("the board's list was already read in this run: not asked again")
    else:
        state["requests"] += sent
        time.sleep(pause)
    if waited:
        attempts.append(f"HTTP429 > waited {waited}s")
    status = post.status
    if stop:
        state["stopped_hosts"][asked] = "this host answered 429 and was left alone"
        return None, attempts + ["HTTP429", stop], RETRYABLE
    transient = status in (0, -1) or status >= 500
    if not transient and not reused:
        state["transient"][asked] = 0                    # any answer that is not transient: not "two in a row"
    landed = host_of(post.final_url)
    downgraded = url.startswith("https:") and str(post.final_url).startswith("http:")
    if (landed and landed != asked) or downgraded or 300 <= status < 400:
        to = "plain http on the same host" if downgraded and landed == asked else (landed or "another address")
        return None, attempts + [f"redirected to {to}; not followed"], RETRYABLE
    if status in (401, 403):
        state["stopped_hosts"][asked] = f"this host refused a posting fetch (HTTP {status})"
        state["refused_hosts"].add(asked)
        return None, attempts + [f"HTTP{status}", "refused; not retried, not worked around"], REFUSED
    if status != 200:
        if status == -1:
            attempts.append("TLS certificate did not verify (verification is never disabled)")
        elif status == 0:
            attempts.append(str(post.final_url) if str(post.final_url).startswith("adapter error") else "network error")
        else:
            attempts.append(f"HTTP{status}")
        if transient and not reused:                     # a held answer is not a second failure of the host
            state["transient"][asked] = state["transient"].get(asked, 0) + 1
            if state["transient"][asked] >= 2:
                state["stopped_hosts"][asked] = "this host failed twice in a row and was left alone"
        if status in (404, 410) and a.board_fetch:
            # the BOARD's list answered 404, not the posting: that says nothing about whether this posting closed
            return None, attempts + ["the board's list is not there (not proof the posting closed)"], RETRYABLE
        return None, attempts, GONE if status in (404, 410) else RETRYABLE
    attempts.append("HTTP200")
    if not post.ok:
        if a.board_fetch and post.why == a.fetch_miss:
            # the board's list answered and does not hold this id: no longer listed (never called closed)
            return None, attempts + [f"not-listed: {post.why}"], RETRYABLE
        return None, attempts + ["not-a-posting" + (f": {post.why}" if post.why else "")], RETRYABLE
    said = a.describe(post.data)
    if not said or not said["desc"].strip():
        return None, attempts + [f"no-description (the field {adapters.CAPABILITIES[system]['description']} is absent or empty)"], RETRYABLE
    return {"url": record_url(rec) or "",
            "title": said.get("title") or rec.get("title") or rec.get("role") or "",
            "org": rec.get("company", ""),
            "desc": said["desc"],
            "salary": None,
            "posted": said.get("posted") or rec.get("posted") or "",
            "location": said.get("location") or rec.get("location") or "",
            "remote": said.get("remote") or rec.get("remote") or "unknown",
            "job_id": rec.get("job_id", ""), "system": system, "api_url": rec.get("api_url", "")}, attempts, ""


def run(argv):
    pos, opts, dry = parse(argv)
    if len(pos) != 1:
        raise Refused("give exactly one harvest file (the harvest.json that ats_harvest.py wrote)")
    if not opts["--cache"]:
        raise Refused("--cache <dir> is required (a folder under private/, for example private/temp/<sweep_id>/jd_cache)")
    harvest = Path(pos[0])
    failures_path = Path(opts["--failures"]) if opts["--failures"] else harvest.parent / "fetch_failures.jsonl"
    for name, value in (("the harvest file", harvest), ("--cache", opts["--cache"]), ("--only", opts["--only"]),
                        ("--failures", failures_path)):
        if value and common.in_public_repo(value):
            raise Refused(f"refusing {name} {value}: it is inside the PUBLIC repository (outside private/).\n"
                          "  Listings and job descriptions gathered for one person's search stay under private/.")
    index_path, fallback_path = failures_path.parent / "fetch_index.json", failures_path.parent / "fallback_urls.json"
    try:
        rate_min = float(opts["--require-rate"]) if opts["--require-rate"] else DEFAULT_RATE
        delay = float(opts["--delay"]) if opts["--delay"] else DEFAULT_DELAY
        limit = int(opts["--limit"]) if opts["--limit"] else None
    except ValueError:
        raise Refused("--require-rate and --delay are numbers and --limit is a whole number")
    if not (math.isfinite(rate_min) and 0 <= rate_min <= 1):
        raise Refused("--require-rate is a fraction from 0 to 1")
    if not (math.isfinite(delay) and MIN_DELAY <= delay <= MAX_DELAY):
        raise Refused(f"--delay must be a number of seconds from {MIN_DELAY} to {MAX_DELAY}; "
                      "a faster pace is refused because these are other people's servers")
    if limit is not None and limit < 1:
        raise Refused("--limit must be 1 or more")
    cache = Path(opts["--cache"])
    if cache.exists() and not cache.is_dir():
        raise Refused(f"--cache {cache} is not a folder")
    if not harvest.is_file():
        raise Refused(f"{harvest} does not exist; give the harvest.json that ats_harvest.py wrote")
    try:
        records = json.loads(harvest.read_text(encoding="utf-8-sig"))
    except ValueError:
        raise Refused(f"{harvest} is not JSON")
    if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
        raise Refused(f"{harvest} is not a list of harvest records. For a plain list of posting URLs, use fetch_jds.py")
    notes = []
    report = harvest.parent / "harvest_report.json"
    if report.is_file():
        try:
            if json.loads(report.read_text(encoding="utf-8")).get("complete") is False:
                notes.append("the harvest beside this file was interrupted (`complete: false` in harvest_report.json): "
                             "it holds only the boards that finished")
        except (ValueError, AttributeError):
            pass

    unmatched = []
    if opts["--only"]:
        wanted = read_only(opts["--only"])
        if not wanted:
            raise Refused(f"{opts['--only']} names no job id or URL")
        hit = set()
        chosen = []
        for r in records:
            mine = {str(r.get(k)) for k in ("job_id", "url", "api_url") if r.get(k)} & set(wanted)
            if mine:
                chosen.append(r)
                hit |= mine
        unmatched = [w for w in wanted if w not in hit]
        records = chosen
    # a record that appears twice (the same url) is one posting: selected and fetched once
    seen_urls, single, repeats = set(), [], 0
    for r in records:
        url = record_url(r)
        if url:
            if url in seen_urls:
                repeats += 1
                continue
            seen_urls.add(url)
        single.append(r)
    records = single
    selected = len(records)
    if limit and limit < selected:
        records = records[:limit]
    cut = selected - len(records)                        # what --limit left unattempted

    def failure(r, url, kind, attempts):
        # a 200 that could not be read is counted like any retryable failure, but it will not heal by itself
        stuck = kind == RETRYABLE and any(a.startswith(("not-a-posting", "no-description")) for a in attempts)
        return {"url": url, "job_id": r.get("job_id", "") if isinstance(r.get("job_id", ""), str) else "",
                "company": r.get("company", "") if isinstance(r.get("company", ""), str) else "",
                "title": next((r[k] for k in ("title", "role") if isinstance(r.get(k), str) and r[k]), ""),
                "system": r.get("system") if isinstance(r.get("system"), str) else "",
                "kind": kind, "attempts": attempts,
                "what_to_do": NOT_LISTED if kind == RETRYABLE and any(a.startswith("not-listed") for a in attempts)
                else NOT_TRANSIENT if stuck else WHAT_TO_DO[kind]}

    todo, failures, index, taken, renamed = [], [], [], {}, []
    cached = 0
    for r in records:
        url = record_url(r)
        if not url:
            failures.append(failure(r, "", RETRYABLE, ["not asked: the record has no url to name its cache file by"]))
            continue
        kind, why = problem_with(r)
        path, hit = cache_file(cache, url, taken)
        if hit:
            cached += 1
            index.append({"url": url, "job_id": r.get("job_id", ""), "company": r.get("company", ""), "file": path.name, "status": "cached"})
            continue
        if kind:
            failures.append(failure(r, url, kind, [why]))
            continue
        taken[path.name] = url
        if path.name != fetch_jds.cache_name(url):
            renamed.append((url, path.name))
        todo.append((r, url, path))
    failures += [{"url": w if "://" in w else "", "job_id": "" if "://" in w else w, "company": "", "title": "", "system": "",
                  "kind": UNMATCHED, "attempts": ["--only names this and no record in the harvest has it"],
                  "what_to_do": WHAT_TO_DO[UNMATCHED]} for w in unmatched]
    hosts, boards, asks = {}, set(), 0
    for r, _, _ in todo:
        a = adapters.ADAPTERS[r["system"]]
        where = a.fetch_url({"host": r.get("host", ""), "board_id": r.get("board_id", ""), "site": r.get("site", "")}, r["fetch_key"])
        h = host_of(where)
        hosts[h] = hosts.get(h, 0) + 1
        if not a.board_fetch:
            asks += 1
        elif where not in boards:                        # one list serves every posting of its board: asked once
            boards.add(where)
            asks += 1
    most = asks + len(hosts)                             # every request once, plus the ONE re-ask a host's 429 can cost
    systems = sorted({r["system"] for r, _, _ in todo})
    floors = {s: adapters.CAPABILITIES[s]["min_delay"] for s in systems}

    def count(kind):
        return sum(1 for f in failures if f["kind"] == kind)

    print(f"ats_fetch_postings: {len(records)} posting(s) selected: {len(todo)} to fetch, {cached} already cached, "
          f"{count(RETRYABLE)} that cannot be asked for, {count(UNFETCHABLE)} unfetchable (not counted against the rate)"
          + (f"; {len(unmatched)} --only entr{'y' if len(unmatched) == 1 else 'ies'} matched no record (counted against the rate)" if unmatched else ""))
    if repeats:
        print(f"  {repeats} record(s) repeat a url already selected: each posting is fetched once")
    if cut:
        print(f"  --limit {limit}: the first {len(records)} of {selected} selected; the other {cut} are not attempted in this run")
    print(f"  pace: one request every {max([delay] + list(floors.values()))}s at the slowest (--delay {delay}s, and never "
          f"under a system's own floor); at most {most} request(s) in all, the one re-ask a host's 429 can cost included")
    for h, n in sorted(hosts.items()):
        print(f"  {'would fetch' if dry else 'fetch'} {n} posting(s) from {h}")
    for url, name in renamed:
        print(f"  cache name taken by another posting: {url} {'would be' if dry else 'is'} written as {name}")
    unproven = sorted({f["system"] for f in failures if f["kind"] == UNFETCHABLE})
    for s in unproven:
        notes.append(f"{s}: where its posting carries the description is unproven (its `capabilities` in the ats_adapters package), so its "
                     f"postings are not fetched here and are not counted against the rate; their public URLs go to {fallback_path.name} "
                     "for fetch_jds.py, or to the browser pass")
    for n in notes:
        print(f"  NOTE: {n}")
    for w in unmatched:
        print(f"  --only names {w!r}, which no record in the harvest has (reported, not guessed; it counts against the rate)")
    if not records and not unmatched:
        print("ats_fetch_postings: nothing to fetch: no record was selected. No request was made and nothing was written.")
        return 2
    if dry:
        print("ats_fetch_postings: dry run, no request was made and nothing was written")
        return 0

    cache.mkdir(parents=True, exist_ok=True)
    state = {"counts": {}, "stopped_hosts": {}, "refused_hosts": set(), "transient": {}, "requests": 0, "boards": {}}
    ok = 0
    try:
        for i, (r, url, path) in enumerate(todo, 1):
            pause = max(delay, adapters.CAPABILITIES[r["system"]]["min_delay"])
            rec, attempts, kind = fetch_one(r, state, pause)
            if rec:
                if cached_url(path) not in (None, url):          # checked again BEFORE the write: never over another posting
                    failures.append(failure(r, url, RETRYABLE, attempts + [f"not written: {path.name} came to hold another posting during the run"]))
                    continue
                write_atomic(path, json.dumps(rec, ensure_ascii=False))      # as it lands: an interrupt costs one posting
                ok += 1
                index.append({"url": url, "job_id": r.get("job_id", ""), "company": r.get("company", ""), "file": path.name, "status": "new"})
            else:
                failures.append(failure(r, url, kind, attempts))
            if i % 40 == 0:
                print(f"  {i}/{len(todo)}  new={ok} failed={len(failures)} cached={cached}", flush=True)
    finally:
        # rewritten by every real run, so an old file cannot describe a newer one; kept on an interrupt
        write_atomic(failures_path, "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in failures))
        write_atomic(index_path, json.dumps(index, indent=1, ensure_ascii=False) + "\n")
        fallback = list(dict.fromkeys(f["url"] for f in failures if f["kind"] == UNFETCHABLE and f["url"]))
        if fallback:
            write_atomic(fallback_path, json.dumps(fallback, indent=1, ensure_ascii=False) + "\n")
        elif fallback_path.exists():
            fallback_path.unlink()                       # an old list must not describe a newer run

    have = ok + cached
    gone, unfetchable, retryable, refused = count(GONE), count(UNFETCHABLE), count(RETRYABLE), count(REFUSED)
    eligible = len(records) - gone - unfetchable + len(unmatched)
    rate = have / eligible if eligible else 1.0
    said = f"{have}/{eligible} ({rate:.1%})" if eligible else "0/0 (nothing this script can fetch was selected)"
    print(f"\nfetched {said}  new={ok} already-cached={cached} failed={retryable + refused + len(unmatched)}  "
          f"gone={gone} unfetchable={unfetchable} (neither counted against the rate)  requests={state['requests']}")
    for h, why in sorted(state["stopped_hosts"].items()):
        print(f"  STOPPED {h}: {why}")
    counted = [f for f in failures if f["kind"] in (RETRYABLE, REFUSED, UNMATCHED)]
    if counted:
        tally = {}
        for f in counted:
            key = " > ".join(f["attempts"]) or "none"
            tally[key] = tally.get(key, 0) + 1
        print("FAILURE MODES -- read these before running it again:")
        for k, v in sorted(tally.items(), key=lambda x: -x[1]):
            print(f"  {v:4d}  {k}")

    def listed(kind, head):
        rows = [f for f in failures if f["kind"] == kind]
        if rows:
            print(f"{head} ({len(rows)}):")
            for f in rows:
                print("    " + " | ".join(x for x in (f["company"], f["title"], f["url"] or f["job_id"]) if x))
    listed(GONE, "GONE, not counted against the rate. The posting closed (HTTP 404 or 410): drop each from the survivors list and "
                 "count it as closed")
    listed(UNFETCHABLE, "UNFETCHABLE, not counted against the rate. This script cannot read these: score them from the public page, "
                        "or skip them")
    if unfetchable and fallback:
        fallback_failures = failures_path.parent / "fallback_failures.jsonl"
        print(f"    their public URLs are in {shown(fallback_path)}, a plain JSON list fetch_jds.py takes as it is:")
        print(f"    python3 framework/scripts/fetch_jds.py {shlex.quote(shown(fallback_path))} --cache {shlex.quote(shown(cache))} "
              f"--failures {shlex.quote(shown(fallback_failures))}")
        tried = set(read_only(fallback_failures)) & set(fallback) if fallback_failures.is_file() else set()
        if tried:
            # fetch_jds.py has been here: printing the command alone would read as "do it again"
            print(f"    {len(tried)} of these ALREADY FAILED in fetch_jds.py ({shown(fallback_failures)} says why for each). Read it "
                  "before running that command again: a page that refused, or that carries no JobPosting block, will not "
                  "change by asking again and goes to the browser pass or is skipped")
    listed(REFUSED, "REFUSED, COUNTED against the rate. The host answered 401 or 403 (to one of these; the rest on it were then not "
                    "asked). Do NOT run this again against that host today, and never with other headers: take these out of the "
                    "survivors list, or leave them to the browser pass")
    listed(UNMATCHED, "UNMATCHED, COUNTED against the rate. --only names these and no record of the harvest has them: correct each "
                      "against harvest.json, or take it out of the --only file")
    print(f"  failures written to {failures_path} ({len(failures)}), and the file name of every cached posting to {index_path.name}")
    if rate < rate_min:
        print(f"\nNOT COMPLETE: {rate:.1%} is below the required {rate_min:.0%}.")
        print("DO NOT SCORE THIS SET AS THE WHOLE HARVEST. The gaps are not random (a stopped host is one")
        print("employer's postings), so anything counted off it is skewed.")
        if retryable:
            print(f"{retryable} failure(s) may pass on another try: run it again to resume from the cache"
                  + (" (only after the refused ones below are out of the list)." if refused else ".")
                  + " One that repeats unchanged on a second run is not transient: take it out of the survivors list and send "
                    "its URL to the browser pass.")
        if refused:
            print(f"{refused} posting(s) are on a host that REFUSED: do not run this again against that host today. Take them out "
                  "of the survivors list (or leave them to the browser pass) before any other run.")
        if unmatched:
            print(f"{len(unmatched)} --only entr{'y' if len(unmatched) == 1 else 'ies'} matched no record: running again will not change that; fix the list.")
        return 1
    left_out = "".join(f"; {n} {what}" for n, what in (
        (gone, "gone"), (unfetchable, "unfetchable"), (refused, "refused (not to be asked again today)"), (retryable, "failed"),
        (len(unmatched), f"--only entr{'y' if len(unmatched) == 1 else 'ies'} that matched no record")) if n)
    tail = f" Listed above and NOT in the cache{left_out}." if left_out else ""
    if cut:
        print(f"PARTIAL -- {have} description(s) in the cache for the first {len(records)} of {selected} selected; "
              f"the other {cut} were not attempted (--limit). Not the whole harvest: do not score it as one.{tail}")
        return 0
    if not have:
        print(f"COMPLETE, WITH NOTHING FETCHED -- none of the selected postings can be fetched by this script.{tail}")
        return 0
    print(f"COMPLETE -- safe to score. {have} description(s) in the cache.{tail}")
    return 0


def main(argv):
    if any(a in ("-h", "--help") for a in argv[1:]):
        print(__doc__)
        return 0
    try:
        return run(argv)
    except Refused as e:
        print(f"ats_fetch_postings: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
