"""What every ATS adapter shares: the one HTTP function, the 429 manners, and the Page, Posting and Adapter shapes.

Imported by the package's `__init__.py` and by each system's module (workday.py and the
rest). Never run, and never imported by a script directly: scripts say `import ats_adapters`.
Nothing here knows one vendor. It must not import ats_common.py: that module reads the
adapters' ids from this package, and an import back would be a cycle.

`call` and `ask_politely` read `_SAME_HOST`, `WAIT_429`, `RETRY_AFTER_MAX` and `MAX_429` from
THIS module. A test that replaces one replaces it here (`ats_adapters.base`), not on the
package: the package's name for it is only a second reference to the same object.

CAPABILITIES SAY ONLY WHAT THIS REPOSITORY HAS SEEN WORK. Each system's module declares its
own `capabilities` beside its adapter, with where each fact comes from. A value of `unproven`
means no skill, probe or recorded check here establishes it; it is not a claim that the API
cannot do it. Do not promote one to `yes` from memory of how a vendor's API usually behaves:
check it on a real board, write what was seen in that system's skill, and then change it in
that system's module. The keys:
  keyword          can the search take a search term: `yes`, `unproven`, or `local` (the API has
                   NO keyword search: the harvester pulls the board ONCE per run and matches
                   every term against the titles itself, never one request per term)
  location_filter  is a server-side location parameter established (none is, for any system)
  page_size        rows asked for per page; page_size_max where a larger page is known to work
  count_cap        the total stops counting here, so a total equal to it is a floor
  paging           the parameter that pages, `unproven`, or `whole-board` (one request returns
                   every listing: there is nothing to page, and page_size is None)
  max_offset       rows stop coming back past this offset
  min_delay        the fewest seconds between requests that the probe, the harvester and the
                   posting fetcher hold this system to. min_delay_source says where the figure is
                   from: `skill` is a spacing that system's skill records as having run clean;
                   `default` is the tools' own floor, NOT an observation: nothing in this
                   repository measured a pace for those systems
  description      where the posting fetch carries the job description, as that system's skill
                   records it, or `unproven` (ats_fetch_postings.py then fetches nothing for it)

THE USER AGENT IS ONE CONSTANT, `UA`, AND IT IS A BROWSER'S. It is the string fetch_jds.py
sends, read from that script so there is one definition. The probe, the harvester and the
posting fetcher all send it, for the whole of a run. WHAT DOES NOT CHANGE: it is never
switched, rotated or varied after a 401/403, a CAPTCHA, a login wall or a robots rule, and no
code path here sends a refused request again with other headers. `call` builds its headers in
one place and a refusal (401/403) is handed back on the first answer, whatever `tries` says.
`UA_CLASS` is the word the probe writes into a verdict's `method`, so a reader of the map can
tell which user agent a verdict was earned with.

AN ADAPTER MAY DECLARE ITS OWN API HOST (`api_host`). For most systems the row's `host` is
where the API answers. Where it is not (a vendor with one shared API host for every
employer, or a system with one fixed site), the module names the API host and the scripts do
not require the row's `host` to be a host name. The per-host stop rules then act on that
shared host: one refusal or a second 429 ends the run for every remaining board of the
system. That is the cautious reading and it is kept.

The same care applies to the field names a listing is read from. Those marked `unproven` in
a module's comments are read with `.get` and left blank when absent, so a wrong guess costs a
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

import fetch_jds                 # for UA alone: the one definition of the browser user agent the kit sends

UA = fetch_jds.UA                # ONE user agent for the probe, the harvester and the fetcher; never varied within a run
UA_CLASS = "browser UA"          # what the probe writes into a verdict's `method`
HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$")
IP_RE = re.compile(r"^\d+(\.\d+){3}$")
UNPROVEN = "unproven"
LOCAL = "local"                  # `keyword`: no server-side search; terms are matched against titles after ONE pull
WHOLE_BOARD = "whole-board"      # `paging`: one request returns every listing
WAIT_429 = 30            # seconds a 429 is waited out when it names no wait of its own
RETRY_AFTER_MAX = 120    # a 429 that asks for longer than this is not waited out: the board is left alone
MAX_429 = 2              # 429s one board (or one host, for posting fetches) may give in a whole run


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
    asks for more than RETRY_AFTER_MAX seconds; `tries=1` hands the 429 back. NOTHING ELSE IS
    EVER SENT AGAIN: a refusal (401/403) or any other answer comes back on the first try, and
    the headers of a re-ask after a 429 are the same ones (one user agent for the whole run). `info`, when given,
    receives `retry_after` (the seconds a 429 asked for, or None). `same_host=True` does not
    follow a redirect to another host or down to http: the 3xx comes back with the address it
    pointed at as final_url."""
    headers = {"User-Agent": ua, "Accept": accept}       # built ONCE: a re-ask cannot carry other headers
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(tries):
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
        return result, 1, "a second 429 in this run: the board was left alone for the rest of it", 0
    asked = (info or {}).get("retry_after")
    if asked is not None and asked > RETRY_AFTER_MAX:
        return result, 1, (f"a 429 asked for a wait of {asked}s, more than the {RETRY_AFTER_MAX}s a run waits: "
                           "left alone, try again later"), 0
    wait = max(asked or 0, WAIT_429)
    time.sleep(wait)
    result = send()
    if result.status == 429:
        counts[key] += 1
        return result, 2, "a second 429 in this run: the board was left alone for the rest of it", wait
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
    key_example = ""     # a fetch key shaped as this system's are, for the documented-request test
    probe_request = ()   # (URL template, body bytes or None) of the probe's one-row empty-query request: what the
    #                      map's verdicts were earned with. A test runs the probe and compares, so it is changed only
    #                      on purpose, together with a re-probe of the system's rows
    api_host = ""        # the host this system's API answers on when that is NOT the row's `host` (see the docstring)
    min_delay_evidence = ""   # where min_delay_source is `skill`: the words of the skill that record the spacing
    notes = ()           # cautions about this system, printed in a plan and copied verbatim into the map's README
    search_doc = ()      # (verb, URL template, JSON body template or "", how to page) for the README
    fetch_doc = ""       # URL template of the posting fetch, for the README
    ids = ()             # the columns of a map row this system's requests need (ats_common.ADAPTER_IDS is built from these)
    capabilities = None  # what this system's API is known to do; the keys are in this module's docstring
    skill = ""           # the system's skill: a file name under framework/skills/ats/, or "" when none is written

    @property
    def cap(self):
        return self.capabilities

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

    def host_problem(self, row):
        """Why this row's `host` cannot be asked, or ''. A system that declares its own API
        host does not depend on the row's."""
        if self.api_host:
            return ""
        return "" if valid_host(row.get("host")) else "host is not a plain hostname"

    def matches(self, title, term):
        """LOCAL keyword match, for a system whose API has no search: the title holds every
        word of the term, case ignored (as a whole word or as part of one). An empty term
        matches every title."""
        low = str(title or "").lower()
        return all(w in low for w in str(term or "").lower().split())

    def sample(self, page, most=5):
        """Up to `most` titles of a search page, for a person to compare with the employer."""
        return [l["title"] for l in page.listings if l.get("title")][:most]

    def method_note(self, page):
        """Anything the probe should add to its `method` about what this search showed, or ''."""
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


def fill(template, **values):
    """Put values into a {placeholder} template; braces that name nothing are left alone."""
    for k, v in values.items():
        template = template.replace("{" + k + "}", str(v))
    return template
