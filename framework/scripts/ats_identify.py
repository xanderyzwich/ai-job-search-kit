#!/usr/bin/env python3
"""Identify which applicant-tracking system each employer's careers site runs, in parallel.

STEP ONE of two. This answers "what does this employer run, and what are the
identifiers?" and nothing else. Whether a board can be searched without a browser
is step two (ats_probe.py), run later on the rows this files. Identification is
cheap and parallel; proof is slower and careful, so they are separate passes.

THE LADDER, cheapest first, stopping at the first step that names a system:
  1. homepage      a link on the homepage straight to a known vendor host, else the
                   careers link (own domain, or a domain whose name IS the company's)
  2. careers page  links on it to a known vendor host
  3. jobs site     if the careers page is only marketing, one hop to the "search jobs" page
  4. Phenom        a Phenom front end's search-results page, which carries the apply URLs
  5. one posting   read robots.txt for a sitemap, open ONE job URL, read where Apply goes.
                   The Apply link is the reliable tell: the careers page often names no
                   system at all because a marketing front end sits over the vendor's one
  A company none of these places is recorded `unidentified` with what was tried, so the
  residue is a list for a browser pass, not a silent gap.

EVIDENCE IS RANKED. A vendor host in an Apply link beats one in another link, which
beats one merely mentioned in page data (an analytics tag or script URL names vendors
that are not the applicant system, and a vendor's own marketing host, a sandbox or an
internal tenant is never a tenant). A plain link to a tenant whose name does not match
the employer is filed with a note to confirm it.

POLITE BY CONSTRUCTION. Companies are different servers, so workers run in parallel,
but every HOST is limited to one request per --delay seconds; robots.txt is read first
for every host and its rules for this agent (else the generic ones) are honoured for
every path, including the target of a redirect (redirects are followed one explicit hop
at a time, never silently); a robots.txt that is refused or unreachable is treated as
closed; a host that answers 429 or 403 twice in a row is left alone for the rest of the
run; a vendor's own pages are never fetched (a vendor host is read as a link, not
visited); a certificate that will not verify is recorded and NEVER bypassed. The user
agent says what this is.

LIMIT. The careers link is followed only on the employer's own domain or a domain built
from the company's name (name plus careers/jobs/corporate words). A separate careers domain
with an unrelated name (an acronym, a brand) is not followed; give such an employer's
careers page in a `careers_url` column.

BOUNDARY. `--merge` writes employer names into a data folder. The public framework
folder is exempt from the employer-name leak scan because it holds only employers from
a published list, so this script REFUSES to merge into it without --public-list. Put
your own employers in a private folder of the same shape.

Usage:
  ats_identify.py <list.csv> --out <results.csv> [--workers 8] [--delay 1.5]
                  [--merge <data dir> --source <list name> [--public-list]]
  ats_identify.py -h | --help

  list.csv  columns: company, website   (a careers_url column, if present, skips step 1)
  --out     one row per company: what was found and at which step
  --merge   file identified rows into per-system CSVs under <data dir> (an existing
            employer is never overwritten; an unplaced one is promoted if a later run
            places it; errors are skipped). Each row gets how it was identified
            (identified_on, identified_by) and a line in the log; it gets no verdict,
            which ats_probe.py sets later.
  --workers 1-16 (default 8)   --delay seconds between requests to one host, at least 1.0
"""
import csv
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402

UA = "ai-job-search-kit-ats-identify/1.0 (anonymous read-only careers check; see the project README)"
MAX_WORKERS = 16
MIN_DELAY = 1.0
FIELDS = common.FIELDS
RESERVED_SOURCES = common.RESERVED_SOURCES
REQUIRED_IDS = {k: tuple(c for c in v if c != "host") for k, v in common.ADAPTER_IDS.items()}
ADAPTERS = set(common.ADAPTER_IDS)
CAREER_TEXT = re.compile(r"\b(careers?|jobs|join (?:us|our team)|work (?:with|for) us|employment|opportunities)\b", re.I)
CAREER_HREF = re.compile(r"(career|/jobs?\b|join-us|work-with-us|employment|opportunit)", re.I)
STOPWORDS = {"the", "and", "inc", "corp", "corporation", "company", "co", "group", "holdings", "holding",
             "motor", "motors", "united", "first", "american", "national", "general", "global", "texas", "mutual",
             "insurance", "airlines", "foods", "energy", "bank", "capital", "stores", "products",
             "financial", "health", "healthcare", "services", "international", "partners", "systems", "technologies"}
VENDOR_DOMAINS = ("myworkdayjobs.com", "myworkdaysite.com", "oraclecloud.com", "icims.com", "taleo.net",
                  "successfactors.com", "successfactors.eu", "brassring.com", "greenhouse.io", "lever.co",
                  "ashbyhq.com", "smartrecruiters.com", "paradox.ai", "avature.net", "jobvite.com",
                  "ultipro.com", "dayforcehcm.com", "adp.com", "bamboohr.com", "workable.com",
                  "eightfold.ai", "phenompeople.com", "radancy.net", "jibecdn.com")  # leak-scan: allow
GENERIC_LABELS = {"www", "static", "cdn", "assets", "app", "api", "info", "marketing", "support", "docs", "blog",
                  "community", "help", "status", "go", "learn", "resources", "events", "news", "careers", "career",
                  "talent", "developer", "developers", "partners", "login", "content", "media", "images", "files",
                  "js", "ssl", "connect", "mail", "my", "sso", "id"}
GENERIC_PATTERN = re.compile(r"(?:cdn|static|assets|img|images|media)\d*", re.I)
TENANT_FIRST = {"icims", "avature", "eightfold", "bamboohr", "workday", "taleo", "paradox"}   # tenant is the first host label
CORPORATE = ("corporation", "corp", "inc", "company", "co", "group", "holdings", "global", "usa", "us",
             "international", "financial", "enterprises", "worldwide", "online", "digital")
DOMAIN_AFFIX = ("careers", "career", "jobs", "job", "talent", "hiring", "recruiting", "recruit", "join", "work", "team", "hr")
NON_PRODUCTION = re.compile(r"(sandbox|internal|staging|preprod|[-.]uat\b|[-.]dev\b|[-.]test\b)", re.I)
STRONG = ("workday", "oracle", "icims", "taleo", "successfactors", "eightfold")  # leak-scan: allow
PHENOM_RX = re.compile(r"phenompeople", re.I)
HOST_LABELS = {"careers", "career", "jobs", "job", "talent", "apply", "join", "recruiting", "work"}
SEARCH_TEXT = re.compile(r"\b(search (?:all )?jobs?|view (?:all )?(?:open )?(?:jobs|positions|openings)|find (?:a |your )?(?:job|role|career)|job search|open (?:positions|roles|jobs)|see (?:all )?(?:jobs|openings)|explore (?:jobs|roles|careers)|browse jobs|apply now)\b", re.I)
SEARCH_HREF = re.compile(r"(search-?(?:all-)?jobs|job-?search|/jobs\b|find-?(?:a-)?job|open-?(?:positions|roles)|opportunit)", re.I)
JOB_URL = re.compile(r"/(?:job|jobs|jobdetail|requisition|position)s?/|job-?id=|/job-", re.I)

# (system, regex over a URL) in priority order; groups give the identifiers.
VENDORS = [
    ("workday", re.compile(r"https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Za-z]{2}/)?(?![a-z]{2}-[A-Za-z]{2}(?:/|$))(?!job/|wday/|login)([\w.%-]+)", re.I)),
    ("workday", re.compile(r"https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com(?:/|$)", re.I)),     # a tenant with no site in the link
    ("workday", re.compile(r"https?://(wd\d+)\.myworkdaysite\.com/(?:[a-z]{2}-[A-Za-z]{2}/)?recruiting/([\w-]+)/([\w.%-]+)", re.I)),
    ("oracle", re.compile(r"https?://([\w.-]+)/hcmUI/CandidateExperience/[a-z]{2}/sites/(\w+)", re.I)),  # leak-scan: allow
    ("oracle", re.compile(r"https?://([\w.-]+)/(?:[a-z]{2}/)?sites/(CX_?\d+\w*)", re.I)),  # leak-scan: allow
    ("oracle", re.compile(r"https?://([\w-]+(?:\.[\w-]+)*\.fa\.[\w.-]*oraclecloud\.com)/hcmUI/CandidateExperience", re.I)),  # leak-scan: allow
    ("eightfold", re.compile(r"https?://([\w-]+\.eightfold\.ai)/careers", re.I)),
    ("icims", re.compile(r"https?://([\w-]+)\.icims\.com", re.I)),
    ("taleo", re.compile(r"https?://([\w-]+\.taleo\.net)/careersection/([\w-]+)", re.I)),
    ("successfactors", re.compile(r"https?://(career\d*\.successfactors\.(?:com|eu))/[^\"'\s]*?company=(\w+)", re.I)),
    ("brassring", re.compile(r"https?://(sjobs\.brassring\.com)/TG[Nn]ewUI/Search/[Hh]ome/Home\w*\?partnerid=(\d+)&(?:amp;)?siteid=(\d+)", re.I)),
    ("greenhouse", re.compile(r"https?://(?:job-)?boards\.greenhouse\.io/([\w-]+)", re.I)),
    ("lever", re.compile(r"https?://jobs\.lever\.co/([\w-]+)", re.I)),
    ("ashby", re.compile(r"https?://jobs\.ashbyhq\.com/([\w.-]+)", re.I)),
    ("smartrecruiters", re.compile(r"https?://(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)", re.I)),
    ("paradox", re.compile(r"https?://([\w-]+\.paradox\.ai)/co/(\w+)", re.I)),
    ("avature", re.compile(r"https?://([\w-]+\.avature\.net)", re.I)),
    ("jobvite", re.compile(r"https?://jobs\.jobvite\.com/([\w-]+)", re.I)),
    ("ukg", re.compile(r"https?://(recruiting\d*\.ultipro\.com)/(\w+)/JobBoard/([\w-]+)", re.I)),
    ("dayforce", re.compile(r"https?://(jobs\.dayforcehcm\.com)/[\w-]+/(\w+)", re.I)),
    ("adp", re.compile(r"https?://((?:workforcenow|recruiting)\.adp\.com)/[^\"'\s]*?cid=([\w-]+)", re.I)),
    ("bamboohr", re.compile(r"https?://([\w-]+)\.bamboohr\.com/(?:careers|jobs)", re.I)),
    ("workable", re.compile(r"https?://apply\.workable\.com/([\w-]+)", re.I)),
    ("phenom", re.compile(r"https?://(?:cdn|assets|content-ir|pp-cdn|cdn-prod-static|cdn-bot)\.phenompeople\.com/(?:api/)?(\w+)", re.I)),
]
FRONT_ENDS = [("radancy", re.compile(r"radancy|tmp\.worldwide|tmpwebeng", re.I)),
              ("jibe", re.compile(r"jibecdn|talentplatform\.us", re.I)),
              ("phenom", re.compile(r"phenompeople", re.I)),
              ("coveo", re.compile(r"coveo", re.I))]
A_TAG = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.I | re.S)
HREF = re.compile(r'href\s*=\s*["\']([^"\']+)["\']', re.I)


class Politeness:
    """Per-host pacing, robots.txt, and a stop on a host that keeps refusing."""

    def __init__(self, delay):
        self.delay = max(delay, MIN_DELAY)
        self.lock = threading.Lock()
        self.next_ok = {}
        self.refusals = {}
        self.robots = {}
        self.robots_text = {}

    def wait(self, host):
        with self.lock:
            now = time.monotonic()
            at = max(self.next_ok.get(host, 0), now)
            self.next_ok[host] = at + self.delay
        time.sleep(max(0, at - now))

    def refused(self, host, status):
        with self.lock:
            n = self.refusals.get(host, 0) + 1 if status in (403, 429) else 0
            self.refusals[host] = n
        return n

    def dead(self, host):
        return self.refusals.get(host, 0) >= 2

    def allowed(self, url, fetch):
        p = urllib.parse.urlparse(url)
        host = p.netloc
        with self.lock:
            rp = self.robots.get(host)
        if rp is None:
            rp = urllib.robotparser.RobotFileParser()
            st, body, _ = fetch(f"{p.scheme}://{host}/robots.txt", polite=False)
            self.refused(host, st)
            if st == 200:
                rp.parse(body.splitlines())
                self.robots_text[host] = body
            elif st in (401, 403, 429) or st >= 500 or st in (0, -1):
                rp.parse(["User-agent: *", "Disallow: /"])   # refused or unreachable: assume closed, per RFC 9309
            else:
                rp.parse([])            # a 404 and the like: no robots.txt, nothing disallowed
            with self.lock:
                self.robots[host] = rp
        return rp.can_fetch(UA, url)       # an entry naming this agent wins over the generic one


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                    # a redirect is followed by fetch(), host by host, never silently


_OPENER = urllib.request.build_opener(_NoRedirect)


def http_get(url, timeout=25, accept="text/html,*/*"):
    """(status, text, final_url). 0 network error, -1 TLS certificate would not verify.
    A 3xx returns (status, Location header, url) so the caller can apply its own rules."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        with _OPENER.open(req, timeout=timeout) as r:
            return r.status, r.read(1_500_000).decode("utf8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return e.code, e.headers.get("Location", ""), url
        return e.code, "", url
    except Exception as e:
        return (-1 if "CERTIFICATE_VERIFY_FAILED" in str(e) else 0), str(e)[:100], url


class Identifier:
    def __init__(self, delay, getter=http_get):
        self.pol = Politeness(delay)
        self.getter = getter
        self.tried = threading.local()
        self.cache = {}

    def fetch(self, url, polite=True, hops=0):
        host = urllib.parse.urlparse(url).netloc
        if urllib.parse.urlparse(url).scheme not in ("http", "https"):
            return 997, "", url
        if self.pol.dead(host):
            self.tried.log.append(f"{host}=host-left-alone")
            return 429, "", url
        if any(host == d or host.endswith("." + d) for d in VENDOR_DOMAINS):
            self.tried.log.append(f"{host}=vendor-host-not-fetched")
            return 998, "", url          # a vendor's pages are evidence to read in a link, never a page to fetch
        if polite and url in self.cache:
            return self.cache[url]
        if polite:
            if not self.pol.allowed(url, self.fetch):
                self.tried.log.append(f"{host}{urllib.parse.urlparse(url).path[:30]}=robots-disallowed")
                return 999, "", url      # robots.txt disallows; recorded, not fetched
        self.pol.wait(host)
        st, body, final = self.getter(url)
        if polite:
            self.pol.refused(host, st)
        word = {0: "net-error", -1: "tls-error"}.get(st, str(st))
        self.tried.log.append(f"{host}{urllib.parse.urlparse(url).path[:30]}={word}")
        if 300 <= st < 400 and body and hops < 4:
            target = urllib.parse.urljoin(url, body)
            thost = urllib.parse.urlparse(target).netloc
            if any(thost == d or thost.endswith("." + d) for d in VENDOR_DOMAINS):
                self.tried.redirects.append(target)   # the employer's own host sends people to the vendor: evidence,
                                                      # whether it was a page or its robots.txt that was redirected
            # the target is a different request: it gets its own pacing, robots check and guard
            result = self.fetch(target, polite, hops + 1)
            if polite:
                self.cache[url] = result
            return result
        out = (st, body if st == 200 else "", final)
        if polite:
            self.cache[url] = out
        return out

    # -- evidence ---------------------------------------------------------
    @staticmethod
    def scan(html_text, base):
        """[(rank, system, ids, url)] where rank 0 = Apply link, 1 = other link, 2 = mention."""
        found = []
        seen = set()

        def add(rank, url):
            for system, rx in VENDORS:
                m = rx.search(url)
                if m and NON_PRODUCTION.search(m.group(0)):
                    return                # a sandbox or internal tenant is not the board candidates see
                first = urllib.parse.urlparse(m.group(0)).netloc.split(".")[0].lower() if m else ""
                if m and system in TENANT_FIRST and (first in GENERIC_LABELS or GENERIC_PATTERN.fullmatch(first)):
                    return                # the vendor's own marketing or asset host is not a tenant
                if m and system == "greenhouse" and m.group(1).lower() in ("embed", "jobs", "job_app"):
                    return                # an embed path, not a board
                if m and (system, m.group(0)) not in seen:
                    seen.add((system, m.group(0)))
                    found.append((rank, system, m.groups(), m.group(0)))
                    return
        for attrs, inner in A_TAG.findall(html_text):
            h = HREF.search(attrs)
            if not h:
                continue
            url = urllib.parse.urljoin(base, h.group(1).replace("&amp;", "&"))
            is_apply = bool(re.search(r"\bapply\b", re.sub(r"<[^>]+>", "", inner), re.I)) or "/apply" in url.lower()
            add(0 if is_apply else 1, url)
        for u in re.findall(r"https?://[^\s\"'<>\\]+", html_text):
            add(2, u.replace("&amp;", "&"))
        return sorted(found, key=lambda f: f[0])

    @staticmethod
    def shape(system, g):
        """(host, board_id, site) from a vendor match."""
        if system == "workday":
            if re.fullmatch(r"wd\d+", g[1]):            # tenant.wdN.myworkdayjobs.com/site
                return f"{g[0]}.{g[1]}.myworkdayjobs.com", g[0], (g[2] if len(g) > 2 else "")
            return f"{g[0]}.myworkdaysite.com", g[1], g[2]   # wdN.myworkdaysite.com/recruiting/tenant/site
        if system == "oracle":  # leak-scan: allow
            return g[0], (g[1] if len(g) > 1 else ""), ""      # a link without /sites/<code> names the host only
        if system == "eightfold":
            return g[0], "", ""
        if system == "icims":
            return f"{g[0]}.icims.com", g[0], ""
        if system in ("taleo", "successfactors", "ukg", "dayforce", "adp", "paradox"):
            return g[0], g[1] if len(g) > 1 else "", g[2] if len(g) > 2 else ""
        if system == "brassring":
            return g[0], g[1] if len(g) > 1 else "", g[2] if len(g) > 2 else ""
        if system in ("avature",):
            return g[0], "", ""
        if system == "phenom":
            return "", g[0], ""
        return {"greenhouse": "boards.greenhouse.io", "lever": "jobs.lever.co", "ashby": "jobs.ashbyhq.com",
                "smartrecruiters": "jobs.smartrecruiters.com", "jobvite": "jobs.jobvite.com",
                "workable": "apply.workable.com"}.get(system, f"{g[0]}.{system}.com"), g[0], ""

    # -- the ladder ---------------------------------------------------------
    @staticmethod
    def registrable(host):
        parts = host.lower().split(".")
        return ".".join(parts[-3:]) if len(parts) >= 3 and parts[-2] in ("co", "com", "org") else ".".join(parts[-2:])

    @staticmethod
    def tokens(company):
        """Name fragments a company's own domains tend to be built from: the first word
        (when distinctive), any long distinctive word, and the first two words run together."""
        raw = [w for w in re.findall(r"[a-z0-9]+", company.lower().replace("&", "")) if w != "the"]
        core = [w for w in raw if w not in STOPWORDS]
        toks = {w for w in core if len(w) >= 5}
        if raw and len(raw[0]) >= 4 and raw[0] not in STOPWORDS:
            toks.add(raw[0])
        if len(raw) >= 2:
            toks.add(raw[0] + raw[1])
        if len("".join(raw)) <= 4:                 # an acronym is its own name
            toks.add("".join(raw))
        toks.discard("")
        return toks

    @staticmethod
    def domain_matches(reg, toks):
        """True when a domain's name IS the company's name, optionally with careers-ish or
        corporate words around it: att.jobs, wellsfargojobs.com, allstatecorporation.com,
        but not motorola for 'motor' and not groups.example for 'ups'."""
        label = reg.split(".")[0].lower().replace("-", "")
        words = sorted(DOMAIN_AFFIX + CORPORATE, key=len, reverse=True)
        for t in toks:
            if label == t:
                return True
            for pre in [""] + words:                 # an optional leading word (join, jobs ...)
                if not label.startswith(pre + t):
                    continue
                rest = label[len(pre) + len(t):]
                while rest:                           # then a chain of trailing words (careers, corporation, usa ...)
                    for a in words:
                        if rest.startswith(a):
                            rest = rest[len(a):]
                            break
                    else:
                        break
                if not rest:
                    return True
        return False

    def links(self, body, base, text_rx, href_rx, own, toks=()):
        """Candidate links to FETCH, ranked. Only the company's own domain or a domain whose
        name carries a token of the company's name (a separate careers domain); never a
        stranger's site that merely says 'careers', and never a vendor's."""
        out = []
        for attrs, inner in A_TAG.findall(body):
            h = HREF.search(attrs)
            if not h or h.group(1).startswith(("#", "mailto:", "javascript:", "tel:")):
                continue
            url = urllib.parse.urljoin(base, h.group(1).replace("&amp;", "&"))
            host = urllib.parse.urlparse(url).netloc
            reg = self.registrable(host)
            base_name = reg.split(".")[0]
            mine = (reg == own or self.domain_matches(reg, toks)) and urllib.parse.urlparse(url).scheme in ("http", "https")
            vendor = any(rx.search(url) for _, rx in VENDORS)
            if not mine or vendor:
                continue                 # strangers and vendors are never fetched; vendor links are scanned as evidence
            text = re.sub(r"<[^>]+>", " ", inner)
            label = host.split(".")[0].lower()
            score = ((2 if text_rx.search(text) else 0) + (1 if href_rx.search(url) else 0) + (1 if vendor else 0)
                     + (3 if label in HOST_LABELS else 0))
            if score:
                out.append((score, url))
        out.sort(key=lambda x: -x[0])
        seen, ranked = set(), []
        for _, u in out:
            if u.split("#")[0] not in seen:
                seen.add(u.split("#")[0])
                ranked.append(u)
        return ranked

    def job_page(self, page_url, page_body):
        p = urllib.parse.urlparse(page_url)
        self.pol.allowed(page_url, self.fetch)                      # makes sure robots.txt was read once
        body = self.pol.robots_text.get(p.netloc, "")
        maps = re.findall(r"(?im)^sitemap:\s*(\S+)", body)
        for sm in maps[:2]:
            st, xml, _ = self.fetch(sm)
            locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml) if st == 200 else []
            if locs and all(".xml" in l for l in locs[:3]):
                child = next((l for l in locs if re.search("job", l, re.I)
                              and self.registrable(urllib.parse.urlparse(l).netloc) == self.registrable(p.netloc)), None)
                if not child:
                    continue
                st, xml, _ = self.fetch(child)
                locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml) if st == 200 else []
            own_reg = self.registrable(p.netloc)
            jobs = [l for l in locs if JOB_URL.search(l) and self.registrable(urllib.parse.urlparse(l).netloc) == own_reg]
            if jobs:
                st, jb, final = self.fetch(jobs[0])
                if st == 200:
                    return jb, final
        for u in re.findall(r'href="([^"]+)"', page_body):          # no sitemap: a job link on the page
            url = urllib.parse.urljoin(page_url, u.replace("&amp;", "&"))
            if JOB_URL.search(url) and urllib.parse.urlparse(url).netloc == p.netloc:
                st, jb, final = self.fetch(url)
                if st == 200:
                    return jb, final
        return None, ""

    def identify(self, company, website, careers_url=""):
        self.tried.log = []
        self.tried.redirects = []
        res = {"company": company, "website": website, "careers_url": careers_url, "ats": "", "host": "",
               "board_id": "", "site": "", "front_end": "", "evidence": "", "rung": "", "status": "unidentified",
               "tried": "", "found": []}
        try:
            if website and "://" not in website:
                website = "https://" + website.strip("/")
                res["website"] = website
            website = website.strip()
            if website and any(self.registrable(urllib.parse.urlparse(website if "://" in website else "https://" + website).netloc) == d
                               for d in VENDOR_DOMAINS):
                res.update(status="error", evidence="the employer's own site is on a vendor domain; identify by hand")
                return res
            if not website and not careers_url:
                res.update(status="error", evidence="no usable website or careers_url")
                return res
            own = self.registrable(urllib.parse.urlparse(website).netloc) if website else ""
            toks = self.tokens(company)
            home_hits = []
            starts = [careers_url] if careers_url else []
            if not starts:
                st, body, final = self.fetch(website) if website else (0, "", "")
                if st == 200:
                    for h in self.scan(body, final):
                        if h[0] < 2 and h[1] != "phenom":
                            home_hits.append((h, "homepage link"))
                    starts = self.links(body, final, CAREER_TEXT, CAREER_HREF, own, toks)[:2]
                if not starts and own:
                    starts = [f"https://careers.{own}", f"https://jobs.{own}"]
            pages, hard, weak, phenom = [], list(home_hits), [], None
            for u in ([] if home_hits else starts[:3]):     # a vendor link on the homepage already names the system
                st, body, final = self.fetch(u)
                if st != 200 or not body:
                    continue
                pages.append((final, body, "careers page"))
                if not res["careers_url"]:
                    res["careers_url"] = clean_url(final)
                for h in self.scan(body, final):
                    (hard if h[0] < 2 and h[1] != "phenom" else weak).append((h, "careers page"))
                if hard:
                    break
            if not hard and pages:                                   # one hop: the real jobs site
                url0, body0, _ = pages[0]
                hop = self.links(body0, url0, SEARCH_TEXT, SEARCH_HREF, own or "", toks)
                for u in [h for h in hop if h.split("#")[0] != url0.split("#")[0]][:2]:
                    st, body, final = self.fetch(u)
                    if st != 200 or not body:
                        continue
                    pages.append((final, body, "jobs page"))
                    for h in self.scan(body, final):
                        (hard if h[0] < 2 and h[1] != "phenom" else weak).append((h, "jobs page"))
                    if hard:
                        break
            if not hard and pages:                                   # Phenom: its search-results page carries the apply URLs
                for url0, body0, _ in pages[:3]:
                    if not PHENOM_RX.search(body0):
                        continue
                    pu = urllib.parse.urlparse(url0)
                    m = re.match(r"^(/[a-z]{2}/[a-z]{2}/)", pu.path)
                    st, body, final = self.fetch(f"{pu.scheme}://{pu.netloc}{m.group(1) if m else '/us/en/'}search-results")
                    if st == 200 and body:
                        for h in self.scan(body, final):
                            if h[1] != "phenom" and (h[0] < 2 or h[1] in STRONG):
                                hard.append((h, "Phenom search-results page"))
                    if hard:
                        break
            if not hard and pages:                                   # one posting: where does Apply go?
                for url0, body0, _ in reversed(pages[:3]):
                    jb, jurl = self.job_page(url0, body0)
                    if not jb:
                        continue
                    jhits = self.scan(jb, jurl)
                    linked = [h for h in jhits if h[0] < 2 and h[1] != "phenom"]
                    for h in jhits:
                        if h[1] == "phenom":
                            weak.append((h, "job page"))
                    if linked:
                        hard += [(h, "job page Apply link") for h in linked]
                    else:                                              # no link at all: a full tenant URL in the page data
                        hard += [(h, "job page mention") for h in jhits if h[0] == 2 and h[1] in STRONG
                                 and any(t in "".join(h[2]).lower() for t in toks)]
                    if hard:
                        break
            if not hard:                                              # an employer host that redirects to a vendor tenant
                for target in self.tried.redirects:
                    for h in self.scan(f'<a href="{target}">Apply</a>', target):
                        if h[1] != "phenom":
                            hard.append((h, "redirect to vendor"))
            phenom = next((h for h, _ in weak if h[1] == "phenom"), None)
            seen = []
            for h, rung in hard:
                if h[1] in [f["ats"] for f in seen]:
                    continue
                host, bid, site = self.shape(h[1], h[2])
                named = any(t in (host + bid + site).lower() for t in toks) if toks else False
                flag = "" if (named or rung == "job page Apply link") else "found by a link or redirect; the tenant name does not match the employer, confirm"
                if h[1] == "eightfold" and not bid and own:
                    bid = own                                        # the domain parameter is usually the employer's own
                seen.append({"ats": h[1], "host": host, "board_id": bid, "site": site, "rung": rung, "url": h[3], "flag": flag})
            res["found"] = seen
            if seen:
                f0 = seen[0]
                res.update(ats=f0["ats"], host=f0["host"], board_id=f0["board_id"], site=f0["site"], status="identified",
                           rung=f0["rung"], evidence=f"{f0['rung']}: {f0['url'][:100]}")
                if len(seen) > 1:
                    res["evidence"] += " | also: " + "; ".join(f"{f['ats']} {f['host']}" for f in seen[1:])
                careers_host = urllib.parse.urlparse(res["careers_url"] or "").netloc
                if f0["host"] and careers_host and f0["host"] != careers_host:
                    res["front_end"] = careers_host
            elif phenom:
                res.update(ats="phenom", status="weak", rung="page markers",
                           evidence="Phenom front end seen; the system behind it was not found")
            else:
                m = next((h for h, _ in weak if h[0] == 2), None)
                if m:
                    res.update(ats=m[1], status="weak", rung="mention only",
                               evidence=f"only mentioned in page source, not linked: {m[1]} {m[3][:80]}")
        except Exception as e:      # one odd company must not stop the run
            res["evidence"] = f"error {type(e).__name__}"
            res["status"] = "error"
        res["tried"] = " ".join(self.tried.log)[:900]
        return res


def trunc(text, n):
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " ..."


def clean_url(url):
    """Drop tracking parameters so a stored careers_url is the page, not the campaign."""
    p = urllib.parse.urlparse(url)
    q = [kv for kv in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not kv[0].lower().startswith("utm_")]
    return urllib.parse.urlunparse(p._replace(query=urllib.parse.urlencode(q), fragment=""))


def merge(results, outdir, source):
    """File results into the per-system CSVs. An employer already placed in a real
    system file is never overwritten (names compare case-insensitively); one that is only
    in unidentified.csv IS promoted when a later run identifies it. An error result is
    skipped, not filed. Only the files that change are rewritten, each via a temp file."""
    outdir = Path(outdir)
    with common.locked(outdir):
        return _merge(results, outdir, source)


def _merge(results, outdir, source):
    files, changed = {}, set()
    for f in outdir.glob("*.csv"):
        with open(f, newline="", encoding="utf-8-sig") as fh:
            files[f.stem] = list(csv.DictReader(fh))
    placed = {r["company"].lower() for st, rows in files.items() if st != "unidentified" for r in rows}
    unplaced = {r["company"].lower() for r in files.get("unidentified", [])}
    added, done, logged = 0, set(), []
    for r in results:
        key = r["company"].lower()
        if key in placed or key in done or r["status"] == "error":
            continue
        done.add(key)
        identified = r["status"] == "identified" and r["found"]
        if key in unplaced:
            if not identified:
                continue                   # already recorded as unplaced; nothing new to say
            files["unidentified"] = [x for x in files["unidentified"] if x["company"].lower() != key]
            changed.add("unidentified")
            # the waiting row ends here; the log is counted per employer and system, so a row
            # that was filed there by hand (an `identified` line) needs its ending recorded
            logged.append({"company": r["company"], "system": "unidentified", "host": "", "event": "superseded",
                           "by": "script", "detail": "placed by a later run of the script"})
        found = r["found"] if identified else [None]
        for f in found:
            system = f["ats"] if f else "unidentified"
            row = common.blank_row(
                company=r["company"], source=source, careers_url=r["careers_url"],
                host=f["host"] if f else "", board_id=f["board_id"] if f else "", site=f["site"] if f else "",
                front_end=r["front_end"] if f and f is found[0] else "",
                identified_on=common.today() if f else "", identified_by=f"script: {f['rung']}" if f else "",
                browserless="untested" if system in ADAPTERS else "unknown")
            logged.append({"company": r["company"], "system": system, "host": row["host"],
                           "event": "identified" if f else "recorded", "by": "script",
                           "detail": (f"{f['rung']}: {f['url'][:200]}" if f else f"not placed by script ({r['status']})")})
            missing = [k for k in REQUIRED_IDS.get(system, ()) if f and not row[k]]
            if f:
                row["method"] = trunc(f"identified {date.today().isoformat()} by script, {f['rung']}: {f['url'][:120]}", 300)
                notes = [f"Identified by script ({f['rung']}): {f['url'][:140]}."]
                if f["ats"] == "eightfold":
                    notes.append("board_id is the employer's domain, taken from its website; the probe confirms it.")
                if len(found) > 1:
                    notes.append("Employer links more than one system; one row per system. Check which applies to the roles wanted.")
                if f.get("flag"):
                    notes.append(f["flag"][0].upper() + f["flag"][1:] + ".")
                if missing:
                    row["browserless"] = "unknown"
                    notes.append(f"The {' and '.join(missing)} was not in the link; open the board once to read it before probing.")
                row["notes"] = trunc(" ".join(notes), 300)
            else:
                row["notes"] = trunc((f"{r['ats']} possibly (unconfirmed): {r['evidence']}; tried: {r['tried']}"
                                      if r["status"] == "weak" else f"not placed by script; tried: {r['tried']}"), 300)
            files.setdefault(system, []).append(row)
            changed.add(system)
            added += 1
    for system in changed:
        rows = files[system]
        rows.sort(key=lambda x: (x["company"].lower(), x.get("host", "")))
        common.write_rows(outdir / f"{system}.csv", rows)
    common.append_log(outdir, logged)
    return added


def main(argv):
    args = list(argv[1:])
    if any(a in ("-h", "--help") for a in args):
        print(__doc__)
        return 0
    opts = {"--out": None, "--workers": "8", "--delay": "1.5", "--merge": None, "--source": None}
    flags = {"--public-list": False}
    rest = []
    k = 0
    while k < len(args):
        a = args[k]
        name, eq, val = a.partition("=")
        if name in opts:
            if not eq:
                if k + 1 >= len(args) or args[k + 1].startswith("--"):
                    print(f"ats_identify: {name} needs a value")
                    return 2
                val = args[k + 1]
                k += 1
            opts[name] = val
        elif name in flags:
            flags[name] = True
        elif a.startswith("-"):
            print(f"ats_identify: unknown option {a}")
            return 2
        else:
            rest.append(a)
        k += 1
    if not rest or not opts["--out"]:
        print(__doc__)
        return 2
    try:
        workers, delay = int(opts["--workers"]), float(opts["--delay"])
    except ValueError:
        print("ats_identify: --workers and --delay must be numbers")
        return 2
    if not 1 <= workers <= MAX_WORKERS or delay < MIN_DELAY:
        print(f"ats_identify: --workers must be 1-{MAX_WORKERS} and --delay at least {MIN_DELAY}s")
        return 2
    root = Path(__file__).resolve().parent.parent.parent

    def in_public(path):
        """Inside this repository but not under private/ (which is its own, unpublished repo)."""
        rp = Path(path).resolve()
        inside = rp == root or root in rp.parents
        private = (root / "private") == rp or (root / "private") in rp.parents
        return inside and not private
    if in_public(opts["--out"]) and not flags["--public-list"]:
        print("ats_identify: refusing to write results inside the PUBLIC repository (outside private/).\n"
              "  A list of employers is one `git add` from public. Use a path under private/ (for example\n"
              "  private/temp/results.csv), or pass --public-list if this is a published list.")
        return 2
    if opts["--merge"]:
        if not opts["--source"]:
            print("ats_identify: --merge needs --source, the name of the list these employers came from")
            return 2
        if not re.fullmatch(r"[a-z0-9_]{1,40}", opts["--source"]) or opts["--source"] in RESERVED_SOURCES:
            print("ats_identify: --source must be lowercase letters, digits and underscores (it names a file), "
                  f"and not one of {sorted(RESERVED_SOURCES)}")
            return 2
        if in_public(opts["--merge"]) and not flags["--public-list"]:
            print("ats_identify: refusing to merge into the PUBLIC repository.\n"
                  "  framework/ats_boards/data is exempt from the employer-name leak scan and holds only employers\n"
                  "  from a published list. For your own employers, merge into a private folder of the same shape\n"
                  "  (it is created if missing). If this IS a published list, pass --public-list and name it with --source.")
            return 2
        mdir = Path(opts["--merge"])
        mdir.mkdir(parents=True, exist_ok=True)
        for f in mdir.glob("*.csv"):
            with open(f, newline="", encoding="utf-8-sig") as fh:
                head = next(csv.reader(fh), [])
            if head != list(FIELDS):
                print(f"ats_identify: {f} has a different header from the shape this script writes; fix or move it first")
                return 2
    with open(rest[0], newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        reader.fieldnames = [(n or "").strip().lower() for n in (reader.fieldnames or [])]
        if "company" not in reader.fieldnames:
            print("ats_identify: the list needs a `company` column (and a `website` column)")
            return 2
        todo = [(r["company"].strip(), (r.get("website") or "").strip(), (r.get("careers_url") or "").strip()) for r in reader]
    ident = Identifier(delay)
    results = []
    lock = threading.Lock()

    def work(item):
        r = ident.identify(*item)
        with lock:
            results.append(r)
            line = (f"{r['company']:<28} {r['status']:<12} {r['ats'] or '-':<14} {r['host'][:40]:<40} {r['evidence'][:70]}")
            try:
                print(line, flush=True)
            except UnicodeEncodeError:
                print(line.encode("ascii", "replace").decode(), flush=True)
    try:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(work, todo))
    finally:                       # an interrupt or a stray error still keeps every result so far
        results.sort(key=lambda r: r["company"].lower())
        cols = ["company", "status", "ats", "host", "board_id", "site", "front_end", "careers_url", "rung", "evidence", "tried"]
        with open(opts["--out"], "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore", lineterminator="\r\n")
            w.writeheader()
            w.writerows(results)
    n = sum(1 for r in results if r["status"] == "identified")
    weak = sum(1 for r in results if r["status"] == "weak")
    errs = sum(1 for r in results if r["status"] == "error")
    print(f"ats_identify: {n} of {len(results)} identified ({weak} weak, mention only; {errs} could not be tried); wrote {opts['--out']}")
    if opts["--merge"]:
        print(f"ats_identify: filed {merge(results, opts['--merge'], opts['--source'])} new row(s) into {opts['--merge']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
