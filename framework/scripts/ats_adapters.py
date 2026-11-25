#!/usr/bin/env python3
"""Per-system adapters for the ATS board map: how a search and a posting fetch are built and read, and what each API can do.

Imported by ats_probe.py (which asks one question of a board: does a search and a fetch
answer today?), by ats_harvest.py (which pages a search for listings) and by
ats_fetch_postings.py (which fetches the postings a harvest kept). Not run on its own.
The requests, the response parsing, the capability facts and the 429 manners exist HERE and
nowhere else, so the three cannot disagree about how a system is asked.

PER SYSTEM (`ADAPTERS[<system>]`, the system being the working file's name):
  search(row, query="", offset=0)   -> Page: status, total, listings (title, job_id, url,
                                       location, posted, where the response has them)
  fetch(row, listing)               -> Posting: status, ok (the body parsed as the posting)
  describe(posting data)            -> the job description and the other fields a skill
                                       establishes the posting carries, or None
`row` is a row of the system's working file (host, board_id, site). Neither call sleeps,
retries around a refusal, signs in or submits anything; pacing belongs to the caller.

CAPABILITIES SAYS ONLY WHAT THIS REPOSITORY HAS SEEN WORK. A value of `unproven` means no
skill, probe or recorded check here establishes it; it is not a claim that the API cannot do
it. Do not promote one to `yes` from memory of how a vendor's API usually behaves: check it
on a real board, write what was seen in that system's skill, and then change it here. The
README's request table and capability table are rendered from this module
(`readme_request_row`, `readme_capability_row`) and a test compares them, so they cannot drift.

The same care applies to the field names a listing is read from. Those marked `unproven` in
the comments below are read with `.get` and left blank when absent, so a wrong guess costs a
blank column, never a wrong value.
"""
import email.utils
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = "ai-job-search-kit-ats-probe/1.0 (anonymous read-only board check; see the project README)"
HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$")
IP_RE = re.compile(r"^\d+(\.\d+){3}$")
UNPROVEN = "unproven"
WAIT_429 = 30            # seconds a 429 is waited out when it names no wait of its own
RETRY_AFTER_MAX = 120    # a 429 that asks for longer than this is not waited out: the board is left alone
MAX_429 = 2              # 429s one board (or one host, for posting fetches) may give in a whole run

# What each system's search API can do, as far as this repository has seen. Where each fact
# comes from:
#   workday      skills/boards/workday-cross-tenant.md (searchText, offset paging, 20 a page);
#                the 2,000 reporting cap was seen by the probe and is in the README
#   oracle       skills/ats/oracle-recruiting-cloud.md (the keyword finder term, limit/offset,  leak-scan: allow
#                pages of up to 200, rows stop at offset 10,000); no reporting cap on the total
#                is recorded
#   eightfold    skills/boards/eightfold.md (PCSX query and start, 10 a page, 429s on bursts,
#                about 2.5s spacing ran clean)
#   amazon-jobs  only the probe's own one-row request; the 10,000 cap was seen by the probe
# keyword          can the search take a search term
# location_filter  is a server-side location parameter established (none is, for any system)
# page_size        rows asked for per page; page_size_max where a larger page is known to work
# count_cap        the total stops counting here, so a total equal to it is a floor
# paging           the parameter that pages, or `unproven`
# max_offset       rows stop coming back past this offset
# min_delay        the fewest seconds between requests that the probe, the harvester and the
#                  posting fetcher hold this system to. min_delay_source says where the figure is
#                  from: `skill` is a spacing that system's skill records as having run clean
#                  (eightfold, after 429s on bursts); `default` is the tools' own floor, NOT an
#                  observation: nothing in this repository measured a pace for those systems
# description      where the posting fetch carries the job description, as that system's skill
#                  records it, or `unproven` (ats_fetch_postings.py then fetches nothing for it):
#   workday      skills/boards/workday-cross-tenant.md: jobPostingInfo holds title, location,
#                remoteType, postedOn and jobDescription
#   oracle       skills/ats/oracle-recruiting-cloud.md: the detail text is ExternalDescriptionStr  leak-scan: allow
#   eightfold    skills/boards/eightfold.md names jobDescription on the PCSX detail; that it sits
#                under `data` is the probe's own check of the response, not a recorded reading
#   amazon-jobs  nothing recorded: the posting is an HTML page and no skill says what it carries
CAPABILITIES = {
    "workday": {"keyword": "yes", "location_filter": UNPROVEN, "page_size": 20, "page_size_max": 20,
                "count_cap": 2000, "paging": "offset", "max_offset": None, "min_delay": 1.0,
                "min_delay_source": "default", "description": "jobPostingInfo.jobDescription"},
    "oracle": {"keyword": "yes", "location_filter": UNPROVEN, "page_size": 25, "page_size_max": 200,  # leak-scan: allow
               "count_cap": None, "paging": "offset", "max_offset": 10000, "min_delay": 1.0,
               "min_delay_source": "default", "description": "items[0].ExternalDescriptionStr"},
    "eightfold": {"keyword": "yes", "location_filter": UNPROVEN, "page_size": 10, "page_size_max": 10,
                  "count_cap": None, "paging": "start", "max_offset": None, "min_delay": 2.5,
                  "min_delay_source": "skill", "description": "data.jobDescription"},
    "amazon-jobs": {"keyword": UNPROVEN, "location_filter": UNPROVEN, "page_size": 25, "page_size_max": 25,
                    "count_cap": 10000, "paging": UNPROVEN, "max_offset": None, "min_delay": 1.0,
                    "min_delay_source": "default", "description": UNPROVEN},
}
# The probe's name for the same fact: the totals that are a floor, per system.
CAPS = {name: (cap["count_cap"],) for name, cap in CAPABILITIES.items() if cap["count_cap"]}


def retry_after(headers):
    """Seconds a 429 asked the client to wait (Retry-After, as seconds or as a date), or None."""
    try:
        value = (headers.get("Retry-After", "") or "").strip()
    except Exception:
        return None
    if value.isdigit():
        return int(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0, math.ceil((when - datetime.now(timezone.utc)).total_seconds()))


class _SameHost(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only on the host that was asked, and never from https to http.
    Anything else is not followed: urllib then raises the 3xx, and `call` hands it back with
    the address it pointed at, so the caller can report the board instead of reading a stranger."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlparse(req.full_url), urllib.parse.urlparse(newurl)
        if (new.hostname or "").lower() != (old.hostname or "").lower() or (old.scheme == "https" and new.scheme != "https"):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# the default handlers and the default (verifying) TLS context; only the redirect rule differs
_SAME_HOST = urllib.request.build_opener(_SameHost)


def call(url, body=None, accept="application/json", tries=3, ua=UA, info=None, same_host=False):
    """(status, text, final_url). status 0 = network error, -1 = TLS certificate
    would not verify. A 429 is retried
    after Retry-After (or a growing backoff), NEVER SOONER THAN IT ASKED, and not at all when it
    asks for more than RETRY_AFTER_MAX seconds; `tries=1` hands the 429 back. `info`, when given,
    receives `retry_after` (the seconds a 429 asked for, or None). `same_host=True` does not
    follow a redirect to another host or down to http: the 3xx comes back with the address it
    pointed at as final_url."""
    for attempt in range(tries):
        headers = {"User-Agent": ua, "Accept": accept}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if info is not None:
            info["retry_after"] = None
        try:
            req = urllib.request.Request(url, data, headers)
            opener = _SAME_HOST.open if same_host else urllib.request.urlopen
            with opener(req, timeout=30) as r:
                return r.status, r.read(3_000_000).decode("utf8", "replace"), r.geturl()
        except urllib.error.HTTPError as e:
            if e.code == 429:
                asked = retry_after(e.headers)
                if info is not None:
                    info["retry_after"] = asked
                if attempt < tries - 1 and (asked is None or asked <= RETRY_AFTER_MAX):
                    time.sleep(max(asked if asked is not None else 8 * (attempt + 1), 8))
                    continue
            if same_host and 300 <= e.code < 400:
                where = e.headers.get("Location") if e.headers else None
                base = e.geturl() or url
                return e.code, "", urllib.parse.urljoin(base, where) if where else base
            return e.code, e.read(400).decode("utf8", "replace"), e.geturl() or url
        except Exception as e:  # DNS, timeout, TLS
            # a certificate that will not verify is repeatable, not a bad minute: -1,
            # so it is recorded on the row. Verification is NEVER switched off.
            return (-1 if "CERTIFICATE_VERIFY_FAILED" in str(e) else 0), str(e)[:100], url
    return 429, "backoff exhausted", url


def ask_politely(send, counts, key, info):
    """One request with the 429 manners the harvester and the posting fetcher share.

    `send()` makes the request (through a `call` with tries=1 that fills `info`) and returns
    something with a `.status`. `counts[key]` is how many 429s that board or host has given in
    this run. A first 429 is waited out ONCE: for as long as its Retry-After asks (never
    sooner), or WAIT_429 seconds when it names none or names less; the same request is then
    sent again. The run stops asking that board when a 429 asks for more than RETRY_AFTER_MAX
    seconds, or at its MAX_429th 429 of the run, consecutive or not. So a board costs at most
    ONE request more than the pages asked of it.

    Returns (result, requests made, why to stop or '', seconds waited)."""
    result = send()
    if result.status != 429:
        return result, 1, "", 0
    counts[key] = counts.get(key, 0) + 1
    if counts[key] >= MAX_429:
        return result, 1, "a second 429 in this run: it asked for less, so it was left alone", 0
    asked = (info or {}).get("retry_after")
    if asked is not None and asked > RETRY_AFTER_MAX:
        return result, 1, (f"a 429 asked for a wait of {asked}s, more than the {RETRY_AFTER_MAX}s a run waits: "
                           "left alone, try again later"), 0
    wait = max(asked or 0, WAIT_429)
    time.sleep(wait)
    result = send()
    if result.status == 429:
        counts[key] += 1
        return result, 2, "a second 429 in this run: it asked for less, so it was left alone", wait
    return result, 2, "", wait


def is_transient(status):
    return status == 0 or status == 429 or status >= 500


def jload(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def seg(value):
    """One URL path segment, encoded; a CSV value cannot add a path or a host."""
    return urllib.parse.quote(str(value), safe="")


def valid_host(host):
    return bool(host) and bool(HOST_RE.match(host)) and not IP_RE.match(host) and "." in host


def text(value):
    """A response value as one clean line of text; '' for anything that is not a plain value."""
    if isinstance(value, bool) or value is None or isinstance(value, (dict, list)):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


class Page:
    """One page of search results. `raw` is the result list exactly as the response held it;
    `listings` is the parsed form of every item in it that could be read."""

    def __init__(self, status, final_url="", shape_ok=False, total=None, raw=None, listings=None):
        self.status, self.final_url, self.shape_ok = status, final_url, shape_ok
        self.total, self.raw, self.listings = total, raw if raw is not None else [], listings or []

    def count(self):
        return len(self.raw) if isinstance(self.raw, list) else 0


class Posting:
    """One posting fetch. `ok` means the body parsed as the posting, not merely a 200."""

    def __init__(self, status, ok=False, final_url="", data=None):
        self.status, self.ok, self.final_url, self.data = status, ok, final_url, data


class Adapter:
    name = ""            # the system, which is the working file's name
    label = ""           # how the probe names the search in a method
    method = ""          # what the probe writes when both calls were made
    fetch_miss = ""      # why a 200 was still not the posting
    key_field = ""       # the field of a result that a fetch needs
    key_default = None
    search_doc = ()      # (verb, URL template, JSON body template or "", how to page) for the README
    fetch_doc = ""       # URL template of the posting fetch, for the README

    @property
    def cap(self):
        return CAPABILITIES[self.name]

    # --- the search -------------------------------------------------------------------
    def request(self, row, query="", offset=0, limit=None):
        """(url, body) of one search request; body is None for a GET."""
        raise NotImplementedError

    def read(self, data):
        """(shape_ok, total, raw result list) from a parsed search response."""
        raise NotImplementedError

    def listing(self, row, item):
        """One result as title, job_id, url, location, posted, fetch_key, api_url."""
        raise NotImplementedError

    def usable(self, key):
        return bool(key)

    def query_problem(self, query):
        """Why this system cannot be sent that search term, or ''."""
        return ""

    def first_key(self, page):
        """The fetch key of the first result, read the way the probe always has."""
        raw = page.raw
        first = raw[0] if raw and isinstance(raw[0], dict) else None
        return first.get(self.key_field, self.key_default) if first else self.key_default

    def search(self, row, query="", offset=0, limit=None, call=call):
        url, body = self.request(row, query, offset, limit)
        status, payload, final = call(url, body) if body is not None else call(url)
        if status != 200:
            return Page(status, final)
        shape_ok, total, raw = self.read(jload(payload))
        if not shape_ok:
            return Page(status, final)
        listings = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                listings.append(self.listing(row, item))
            except Exception:       # one odd result must not cost the page
                continue
        return Page(status, final, True, total, raw, listings)

    # --- one posting ------------------------------------------------------------------
    def fetch_url(self, row, key):
        raise NotImplementedError

    def posting_ok(self, row, key, status, payload, final):
        raise NotImplementedError

    def fetch(self, row, listing, call=call):
        key = listing["fetch_key"]
        status, payload, final = call(self.fetch_url(row, key))
        data = jload(payload) if status == 200 else None
        return Posting(status, self.posting_ok(row, key, status, data, final), final, data)

    def describe(self, data):
        """What a fetched posting says, read ONLY from fields this system's skill establishes:
        a dict with `desc` (the description exactly as the API gave it, usually HTML) and any of
        title, location, remote, posted. None when CAPABILITIES marks the description unproven
        or the body is not the posting."""
        return None


class Workday(Adapter):
    name, label = "workday", "workday"
    method = "workday cxs POST search + GET posting"
    fetch_miss = "fetch did not parse as a posting"
    key_field, key_default = "externalPath", ""
    search_doc = ("POST", "https://{host}/wday/cxs/{board_id}/{site}/jobs",
                  '{"appliedFacets":{},"limit":{limit},"offset":{offset},"searchText":"{query}"}', "page with `offset`")
    fetch_doc = "https://{host}/wday/cxs/{board_id}/{site}{externalPath}"

    def base(self, row):
        return f"https://{row['host']}/wday/cxs/{seg(row['board_id'])}/{seg(row['site'])}"

    def request(self, row, query="", offset=0, limit=None):
        return self.base(row) + "/jobs", {"appliedFacets": {}, "limit": limit or self.cap["page_size"],
                                          "offset": offset, "searchText": query}

    def read(self, data):
        if not isinstance(data, dict):
            return False, None, []
        return True, data.get("total"), data.get("jobPostings") or []

    def usable(self, key):
        return key.startswith("/job/")

    def listing(self, row, item):
        path = item.get("externalPath")
        path = path if isinstance(path, str) and path.startswith("/job/") else ""
        last = path.rstrip("/").rsplit("/", 1)[-1]
        # the requisition id is the path's trailing _<id> segment (the system's skill)
        job_id = last.rsplit("_", 1)[-1] if "_" in last else last
        return {"title": text(item.get("title")), "job_id": job_id,
                "url": f"https://{row['host']}/{seg(row['site'])}{path}" if path else "",
                "location": text(item.get("locationsText")),      # unproven field name for a result row
                "posted": text(item.get("postedOn")),             # unproven for a result row (proven on the posting)
                "fetch_key": path, "api_url": self.base(row) + path if path else ""}

    def fetch_url(self, row, key):
        return self.base(row) + key

    def posting_ok(self, row, key, status, data, final):
        return isinstance(data, dict) and isinstance(data.get("jobPostingInfo"), dict)

    def describe(self, data):
        info = data.get("jobPostingInfo") if isinstance(data, dict) else None
        if not isinstance(info, dict):
            return None
        desc = info.get("jobDescription")
        return {"desc": desc if isinstance(desc, str) else "", "title": text(info.get("title")),
                "location": text(info.get("location")), "remote": text(info.get("remoteType")),
                "posted": text(info.get("postedOn"))}


class RecruitingCloud(Adapter):
    name, label = "oracle", "oracle"  # leak-scan: allow
    method = "oracle hcmRestApi findReqs + ById"  # leak-scan: allow
    fetch_miss = "fetch returned no posting"
    key_field, key_default = "Id", None
    search_doc = ("GET", "https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&"
                         "expand=requisitionList.secondaryLocations&"
                         "finder=findReqs;siteNumber={board_id},limit={limit},offset={offset},keyword={query},"
                         "sortBy=POSTING_DATES_DESC", "",
                  "page with `offset`; leave `keyword` out for the whole board")
    fetch_doc = ('https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&'
                 'finder=ById;Id="{Id}",siteNumber={board_id}')

    def root(self, row):
        return f"https://{row['host']}/hcmRestApi/resources/latest"

    def request(self, row, query="", offset=0, limit=None):
        # without the expand the response carries the total but no requisition list,
        # which reads as "nothing to fetch" and silently caps every row at partial
        finder = f"findReqs;siteNumber={seg(row['board_id'])},limit={limit or self.cap['page_size']}"
        if offset:
            finder += f",offset={int(offset)}"
        if query:
            finder += f",keyword={seg(query)}"
        if limit is None:
            # a paged pull is sorted, so a posting added mid-run moves a row down, not out. The
            # probe's one-row check (it passes a limit) stays the exact request it has always sent.
            finder += ",sortBy=POSTING_DATES_DESC"
        return (f"{self.root(row)}/recruitingCEJobRequisitions?onlyData=true&"
                f"expand=requisitionList.secondaryLocations&finder={finder}"), None

    def read(self, data):
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list) or not items or not isinstance(items[0], dict):
            return False, None, []
        return True, items[0].get("TotalJobsCount"), items[0].get("requisitionList") or []

    def query_problem(self, query):
        # the term travels inside the finder, where these three characters are its syntax
        return "it holds a comma, a semicolon or a double quote, which this system's finder reads as syntax" \
            if re.search(r'[,;"]', query) else ""

    def listing(self, row, item):
        rid = text(item.get("Id"))
        site = seg(row["board_id"])
        return {"title": text(item.get("Title")), "job_id": rid,
                "url": f"https://{row['host']}/hcmUI/CandidateExperience/en/sites/{site}/job/{seg(rid)}" if rid else "",
                "location": text(item.get("PrimaryLocation")), "posted": text(item.get("PostedDate")),
                "fetch_key": rid, "api_url": self.fetch_url(row, rid) if rid else ""}

    def fetch_url(self, row, key):
        return (f'{self.root(row)}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&'
                f'finder=ById;Id="{seg(key)}",siteNumber={seg(row["board_id"])}')

    def posting_ok(self, row, key, status, data, final):
        got = data.get("items") if isinstance(data, dict) else None
        return isinstance(got, list) and bool(got)

    def describe(self, data):
        got = data.get("items") if isinstance(data, dict) else None
        if not isinstance(got, list) or not got or not isinstance(got[0], dict):
            return None
        desc = got[0].get("ExternalDescriptionStr")
        return {"desc": desc if isinstance(desc, str) else ""}


class Eightfold(Adapter):
    name, label = "eightfold", "eightfold pcsx"
    method = "eightfold pcsx search + position_details"
    fetch_miss = "fetch did not parse as a posting"
    key_field, key_default = "id", None
    search_doc = ("GET", "https://{host}/api/pcsx/search?domain={board_id}&query={query}&start={offset}", "",
                  "page with `start`")
    fetch_doc = "https://{host}/api/pcsx/position_details?position_id={id}&domain={board_id}"

    def request(self, row, query="", offset=0, limit=None):
        return (f"https://{row['host']}/api/pcsx/search?domain={seg(row['board_id'])}"
                f"&query={seg(query)}&start={int(offset)}"), None

    def read(self, data):
        body = data.get("data") if isinstance(data, dict) else None
        if not isinstance(body, dict):
            return False, None, []
        return True, body.get("count"), body.get("positions") or []

    def listing(self, row, item):
        pid = text(item.get("id"))
        where = item.get("locations")                      # unproven on a PCSX result (proven on the classic API)
        where = "; ".join(text(w) for w in where if text(w)) if isinstance(where, list) else text(item.get("location"))
        posted = item.get("postedTs")                      # unproven field name
        if isinstance(posted, (int, float)) and not isinstance(posted, bool) and posted > 0:
            posted = datetime.fromtimestamp(posted, timezone.utc).date().isoformat()
        link = item.get("positionUrl")                     # unproven field name; absent, the path is built from the id
        link = link if isinstance(link, str) and link.startswith("/") else (f"/careers/job/{seg(pid)}" if pid else "")
        return {"title": text(item.get("name")) or text(item.get("title")),      # unproven field names
                # the employer's own requisition number where the result has it, else the internal id
                "job_id": text(item.get("displayJobId")) or pid,
                "url": f"https://{row['host']}{link}" if link else "",
                "location": where, "posted": text(posted),
                "fetch_key": pid, "api_url": self.fetch_url(row, pid) if pid else ""}

    def fetch_url(self, row, key):
        return f"https://{row['host']}/api/pcsx/position_details?position_id={seg(key)}&domain={seg(row['board_id'])}"

    def posting_ok(self, row, key, status, data, final):
        return isinstance(data, dict) and isinstance(data.get("data"), dict) and bool(data["data"])

    def describe(self, data):
        body = data.get("data") if isinstance(data, dict) else None
        if not isinstance(body, dict):
            return None
        desc = body.get("jobDescription")
        return {"desc": desc if isinstance(desc, str) else ""}


class AmazonJobs(Adapter):
    name, label = "amazon-jobs", "amazon-jobs"
    method = "amazon-jobs search.json + posting page"
    fetch_miss = "fetch landed on a different page"
    key_field, key_default = "job_path", ""
    search_doc = ("GET", "https://{host}/en/search.json?base_query={query}&result_limit={limit}", "",
                  "first page only: no paging parameter is proven")
    fetch_doc = "https://{host}{job_path}"

    def host(self, row):
        return row["host"] or "www.amazon.jobs"

    def request(self, row, query="", offset=0, limit=None):
        # offset is not sent: no paging parameter is established for this system (CAPABILITIES)
        return (f"https://{self.host(row)}/en/search.json?base_query={seg(query)}"
                f"&result_limit={limit or self.cap['page_size']}"), None

    def read(self, data):
        if not isinstance(data, dict):
            return False, None, []
        return True, data.get("hits"), data.get("jobs") or []

    def usable(self, key):
        return key.startswith("/")

    def listing(self, row, item):
        path = item.get("job_path")
        path = path if isinstance(path, str) and path.startswith("/") else ""
        m = re.search(r"/jobs/([^/?#]+)", path)
        url = f"https://{self.host(row)}{path}" if path else ""
        return {"title": text(item.get("title")),                 # unproven field name
                "job_id": m.group(1) if m else "",
                "url": url,
                "location": text(item.get("location")),           # unproven field name
                "posted": text(item.get("posted_date")),          # unproven field name
                "fetch_key": path, "api_url": url}

    def fetch_url(self, row, key):
        return f"https://{self.host(row)}{key}"

    def posting_ok(self, row, key, status, data, final):
        # a redirect to a login or home page also answers 200; the page must be the posting
        f = urllib.parse.urlparse(final)
        return status == 200 and f.netloc == self.host(row) and f.path.rstrip("/") == key.split("?")[0].rstrip("/")

    def fetch(self, row, listing, call=call):
        key = listing["fetch_key"]
        status, _, final = call(self.fetch_url(row, key), accept="text/html")
        return Posting(status, self.posting_ok(row, key, status, None, final), final)


ADAPTERS = {a.name: a for a in (Workday(), RecruitingCloud(), Eightfold(), AmazonJobs())}
assert set(ADAPTERS) == set(CAPABILITIES), "an adapter and its capabilities must be declared together"


def fill(template, **values):
    """Put values into a {placeholder} template; braces that name nothing are left alone."""
    for k, v in values.items():
        template = template.replace("{" + k + "}", str(v))
    return template


def readme_request_row(system):
    """The README's request-table row for one system, rendered from the adapter."""
    a = ADAPTERS[system]
    verb, url, body, paging = a.search_doc
    limit = a.cap["page_size"]
    search = f"`{verb} {fill(url, limit=limit)}`"
    if body:
        search += f" with `{fill(body, limit=limit)}`"
    return f"| `{system}` | {search}; {paging} | `GET {a.fetch_doc}` |"


def readme_capability_row(system):
    """The README's capability-table row for one system, rendered from CAPABILITIES."""
    c = CAPABILITIES[system]
    size = str(c["page_size"]) + (f" (up to {c['page_size_max']})" if c["page_size_max"] != c["page_size"] else "")
    cap = f"{c['count_cap']:,}" if c["count_cap"] else "none recorded"
    paging = f"`{c['paging']}`" if c["paging"] != UNPROVEN else UNPROVEN
    if c["max_offset"]:
        paging += f" (rows stop at {c['max_offset']:,})"
    pace = f"{c['min_delay']}s, " + ("the spacing its skill records" if c["min_delay_source"] == "skill" else "the tools' default floor")
    desc = f"`{c['description']}`" if c["description"] != UNPROVEN else UNPROVEN
    return f"| `{system}` | {c['keyword']} | {c['location_filter']} | {size} | {cap} | {paging} | {pace} | {desc} |"
