#!/usr/bin/env python3
"""Fetch the postings a map harvest kept into the job-description cache: each one through its system's own API, politely, with a completion gate.

ats_harvest.py writes harvest.json: the listings a sweep of the ATS board map kept. This is
the step after the coordinator's dedup: it fetches each surviving posting through the same
adapter the probe uses (ats_adapters.fetch), reads the job description from the field that
system's skill establishes, and writes one file per posting into a cache folder, in the file
naming and record shape fetch_jds.py produces. The scoring step reads either cache without
caring which script filled it.

Usage:
  ats_fetch_postings.py <harvest.json> --cache <dir> [--only <file>] [--failures <file>]
                        [--require-rate 0.95] [--delay S] [--limit N] [--dry-run]
  ats_fetch_postings.py -h | --help

  <harvest.json>   the harvester's output (a list of records). A record needs system, host,
                   board_id, site and fetch_key, which the harvester writes
  --cache          folder for the fetched postings, one JSON file each. A posting already there
                   is not fetched again, so a re-run resumes
  --only           fetch only these: a file of job ids or URLs, one per line (# comments), or a
                   JSON list of them, or of objects with a `url` or `job_id`. The coordinator
                   dedups harvest.json against the tracker first and lists the survivors here.
                   An entry that matches no record is reported. Prefer URLs: a job id is only
                   unique within one board. A failures file from an earlier run works as --only
  --failures       where to write what went wrong, one JSON object per line (default
                   fetch_failures.jsonl beside harvest.json). Rewritten by every real run
  --require-rate   the fetched fraction below which the run is NOT COMPLETE (default 0.95)
  --delay          seconds between requests (default 1.5, floor 1.0, at most 3600; a system with
                   its own floor in ats_adapters.CAPABILITIES is never asked faster than that)
  --limit          fetch at most this many of the selected records
  --dry-run        print the plan (how many postings, per host, how many requests at most) and
                   stop: no request is made and nothing is written
An option this script does not know is refused (exit 2), never ignored.

WHAT IS READ FROM A POSTING. Only fields that the system's skill establishes; where that is,
per system, is `description` in ats_adapters.CAPABILITIES. A system whose value there is
`unproven` is NOT fetched by this script: its records are counted as failures with that
reason, so the gate cannot pass on postings nobody read. Read those with fetch_jds.py on the
record's `url`, or in a browser. A posting whose description field is absent or empty is a
failure too, never an empty file.

THE CACHE FILE. Named by fetch_jds.cache_name() on the record's `url` (the public posting
address), so the two scripts name the same posting the same way. It holds what fetch_jds.py
writes (url, title, org, desc, salary, posted) plus location, remote, job_id, system and
api_url. `desc` is the description exactly as the API gave it (usually HTML), as fetch_jds.py
keeps the page's own; `salary` is null because no system has a pay field (the pay text, when
there is any, is in the description).

A POLITE CLIENT, THE SAME RULES AS THE HARVESTER. An identifying user agent, never a
browser's; a pause after every request, never under the system's own floor; no retry around
a failure (run it again: the cache resumes); a refusal (401/403) stops that HOST for the rest
of the run; a first 429 is waited out once, for as long as its Retry-After asks and at least
30 seconds, and the posting asked again; a 429 that asks for more than two minutes, or a
host's second 429 in the run, stops the host; two transient failures in a row stop the host;
a redirect to another host is not followed; TLS verification is never disabled; no sign-in,
no form submission. The "at most N request(s)" in the plan counts every re-ask.

THE COMPLETION GATE. Below --require-rate the run prints NOT COMPLETE and exits 1, so a
partial set of descriptions cannot be handed to scoring looking whole. With nothing to fetch
it exits 2 and writes nothing.

THE BOUNDARY. The harvest file, --cache, --only and --failures are refused when they point
inside the public repository outside private/: listings and descriptions gathered for one
person's search must never sit one `git add` from public. This script never writes to the
map or its log.
"""
import json
import math
import os
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_adapters as adapters  # noqa: E402
import ats_common as common  # noqa: E402
import fetch_jds  # noqa: E402    (for cache_name: one definition of how a posting's file is named)

UA = "ai-job-search-kit-ats-fetch/1.0 (anonymous read-only posting fetch; see the project README)"
MIN_DELAY = 1.0
MAX_DELAY = 3600
DEFAULT_DELAY = 1.5
DEFAULT_RATE = 0.95
VALUE_OPTS = ("--cache", "--only", "--failures", "--require-rate", "--delay", "--limit")
ASKED = {}                       # what the last request's 429 asked for (`retry_after`), filled by ats_adapters.call


class Refused(Exception):
    """Bad input: say why, change nothing, exit 2."""


def call(url, body=None, accept="application/json"):
    """One request, never retried here; a redirect to another host is not followed."""
    return adapters.call(url, body, accept, tries=1, ua=UA, info=ASKED, same_host=True)


def host_of(url):
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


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


def problem_with(rec):
    """Why a record cannot be fetched by this script without asking anyone, or ''."""
    system = rec.get("system")
    if system not in adapters.ADAPTERS:
        return f"no adapter for system {system!r}"
    if adapters.CAPABILITIES[system]["description"] == adapters.UNPROVEN:
        return f"not asked: where a {system} posting carries its description is unproven"
    if not isinstance(rec.get("fetch_key"), str) or not adapters.ADAPTERS[system].usable(rec["fetch_key"]):
        return "not asked: the record has no usable fetch_key (harvest again with the current harvester)"
    if system != "amazon-jobs" and not adapters.valid_host(rec.get("host")):
        return "not asked: the record's host is not a plain hostname"
    return ""


def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def fetch_one(rec, state, pause):
    """Fetch one posting. Returns (cache record or None, attempts): attempts is what each
    request did, kept on success too, as fetch_jds.py keeps it."""
    system = rec["system"]
    a = adapters.ADAPTERS[system]
    row = {"host": rec.get("host", ""), "board_id": rec.get("board_id", ""), "site": rec.get("site", "")}
    asked = host_of(a.fetch_url(row, rec["fetch_key"]))
    if asked in state["stopped_hosts"]:
        return None, [f"not asked: {state['stopped_hosts'][asked]} earlier in this run"]
    attempts = []

    def send():
        try:
            return a.fetch(row, {"fetch_key": rec["fetch_key"]}, call=call)
        except Exception as e:                           # an odd response must not cost the rest of the run
            return adapters.Posting(0, final_url=f"adapter error {type(e).__name__}")
    post, sent, stop, waited = adapters.ask_politely(send, state["counts"], asked, ASKED)
    state["requests"] += sent
    time.sleep(pause)
    if waited:
        attempts.append(f"HTTP429 > waited {waited}s")
    status = post.status
    if stop:
        state["stopped_hosts"][asked] = "this host answered 429 and was left alone"
        return None, attempts + ["HTTP429", stop]
    landed = host_of(post.final_url)
    if (landed and landed != asked) or 300 <= status < 400:
        return None, attempts + [f"redirected to {landed or 'another address'}; not followed"]
    if status in (401, 403):
        state["stopped_hosts"][asked] = f"this host refused a posting fetch (HTTP {status})"
        return None, attempts + [f"HTTP{status}", "refused; not retried, not worked around"]
    if status != 200:
        if status == -1:
            attempts.append("TLS certificate did not verify (verification is never disabled)")
        elif status == 0:
            attempts.append(str(post.final_url) if str(post.final_url).startswith("adapter error") else "network error")
        else:
            attempts.append(f"HTTP{status}")
        if status in (0, -1) or status >= 500:
            state["transient"][asked] = state["transient"].get(asked, 0) + 1
            if state["transient"][asked] >= 2:
                state["stopped_hosts"][asked] = "this host failed twice in a row and was left alone"
        return None, attempts
    state["transient"][asked] = 0
    attempts.append("HTTP200")
    if not post.ok:
        return None, attempts + ["not-a-posting"]
    said = a.describe(post.data)
    if not said or not said["desc"].strip():
        return None, attempts + [f"no-description (the field {adapters.CAPABILITIES[system]['description']} is absent or empty)"]
    return {"url": rec.get("url") or rec.get("api_url") or "",
            "title": said.get("title") or rec.get("title") or rec.get("role") or "",
            "org": rec.get("company", ""),
            "desc": said["desc"],
            "salary": None,
            "posted": said.get("posted") or rec.get("posted") or "",
            "location": said.get("location") or rec.get("location") or "",
            "remote": said.get("remote") or rec.get("remote") or "unknown",
            "job_id": rec.get("job_id", ""), "system": system, "api_url": rec.get("api_url", "")}, attempts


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
    if limit:
        records = records[:limit]

    todo, cached, failures = [], 0, []
    for r in records:
        url = r.get("url") or r.get("api_url")
        if not isinstance(url, str) or not url:
            failures.append({"url": "", "job_id": r.get("job_id", ""), "company": r.get("company", ""),
                             "attempts": ["not asked: the record has no url to name its cache file by"]})
            continue
        path = cache / fetch_jds.cache_name(url)
        if path.exists():
            cached += 1
            continue
        why = problem_with(r)
        if why:
            failures.append({"url": url, "job_id": r.get("job_id", ""), "company": r.get("company", ""), "attempts": [why]})
            continue
        todo.append((r, url, path))
    hosts = {}
    for r, _, _ in todo:
        a = adapters.ADAPTERS[r["system"]]
        h = host_of(a.fetch_url({"host": r.get("host", ""), "board_id": r.get("board_id", ""), "site": r.get("site", "")}, r["fetch_key"]))
        hosts[h] = hosts.get(h, 0) + 1
    most = len(todo) + len(hosts)                        # every posting once, plus the ONE re-ask a host's 429 can cost
    systems = sorted({r["system"] for r, _, _ in todo})
    floors = {s: adapters.CAPABILITIES[s]["min_delay"] for s in systems}

    print(f"ats_fetch_postings: {len(records)} posting(s) selected: {len(todo)} to fetch, {cached} already cached, "
          f"{len(failures)} that cannot be asked for")
    print(f"  pace: one request every {max([delay] + list(floors.values()))}s at the slowest (--delay {delay}s, and never "
          f"under a system's own floor); at most {most} request(s) in all, the one re-ask a host's 429 can cost included")
    for h, n in sorted(hosts.items()):
        print(f"  {'would fetch' if dry else 'fetch'} {n} posting(s) from {h}")
    unproven = sorted({r.get("system") for r in records if r.get("system") in adapters.CAPABILITIES
                       and adapters.CAPABILITIES[r["system"]]["description"] == adapters.UNPROVEN})
    for s in unproven:
        notes.append(f"{s}: where its posting carries the description is unproven (its `capabilities` in the ats_adapters package), so its "
                     "postings are not fetched here and count as failures; read them with fetch_jds.py on each `url`, or in a browser")
    for n in notes:
        print(f"  NOTE: {n}")
    for w in unmatched:
        print(f"  --only names {w!r}, which no record in the harvest has (reported, not guessed)")
    if not records:
        print("ats_fetch_postings: nothing to fetch: no record was selected. No request was made and nothing was written.")
        return 2
    if dry:
        print("ats_fetch_postings: dry run, no request was made and nothing was written")
        return 0

    cache.mkdir(parents=True, exist_ok=True)
    state = {"counts": {}, "stopped_hosts": {}, "transient": {}, "requests": 0}
    ok = 0
    try:
        for i, (r, url, path) in enumerate(todo, 1):
            pause = max(delay, adapters.CAPABILITIES[r["system"]]["min_delay"])
            rec, attempts = fetch_one(r, state, pause)
            if rec:
                write_atomic(path, json.dumps(rec, ensure_ascii=False))      # as it lands: an interrupt costs one posting
                ok += 1
            else:
                failures.append({"url": url, "job_id": r.get("job_id", ""), "company": r.get("company", ""), "attempts": attempts})
            if i % 40 == 0:
                print(f"  {i}/{len(todo)}  new={ok} failed={len(failures)} cached={cached}", flush=True)
    finally:
        # rewritten by every real run, so an old file cannot describe a newer one; kept on an interrupt
        write_atomic(failures_path, "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in failures))

    have = ok + cached
    rate = have / len(records)
    print(f"\nfetched {have}/{len(records)} ({rate:.1%})  new={ok} already-cached={cached} failed={len(failures)}  "
          f"requests={state['requests']}")
    for h, why in sorted(state["stopped_hosts"].items()):
        print(f"  STOPPED {h}: {why}")
    if failures:
        tally = {}
        for f in failures:
            key = " > ".join(f["attempts"]) or "none"
            tally[key] = tally.get(key, 0) + 1
        print("FAILURE MODES -- read these before running it again:")
        for k, v in sorted(tally.items(), key=lambda x: -x[1]):
            print(f"  {v:4d}  {k}")
    print(f"  failures written to {failures_path} ({len(failures)}); a re-run resumes from the cache")
    if rate < rate_min:
        print(f"\nNOT COMPLETE: {rate:.1%} is below the required {rate_min:.0%}.")
        print("DO NOT SCORE THIS SET AS THE WHOLE HARVEST. The gaps are not random (a stopped host is one")
        print("employer's postings), so anything counted off it is skewed. Run it again to resume from the cache.")
        return 1
    print("COMPLETE -- safe to score.")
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
