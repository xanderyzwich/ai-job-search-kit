#!/usr/bin/env python3
"""Offline tests for the ATS adapters and the sweep harvester (the ats_adapters package, ats_harvest.py); run with `python3 -m unittest`, no network.

Every test replaces the one HTTP function with a stub, so nothing here contacts a server.
The employers are fictional and the search terms are neutral on purpose: this file is public.
EVERY TEST RUNS AGAINST A TEMP FOLDER STANDING IN FOR THE REPOSITORY (`stand_in_repo` points
ats_common.REPO_ROOT at it), so when a boundary guard regresses the stray files land in that
temp folder and never in the real tree.
The cases are the ways a harvest could go wrong: searching a board the map does not vouch
for, being impolite, writing to the public map, leaving one person's search terms or results
in a public path, or reporting a capped total as an inventory.
"""
import contextlib
import csv
import importlib.util
import io
import json
import os
import re
import ssl
import sys
import tempfile
import urllib.error
import unittest
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if hasattr(mod, "time"):
        mod.time.sleep = lambda s: None
    return mod


harvest = load("ats_harvest")
probe = load("ats_probe")
adapters = harvest.adapters
common = harvest.common
TODAY = date.today().isoformat()
OLD = (date.today() - timedelta(days=90)).isoformat()
ROW = {"company": "Example Holdings", "host": "example.wd5.myworkdayjobs.com", "board_id": "example", "site": "Careers"}


def wd_page(total, start, n, title="Example Engineer"):
    """A Workday-shaped search response: n results starting at `start` of `total`."""
    return json.dumps({"total": total, "jobPostings": [
        {"title": f"{title} {i}", "externalPath": f"/job/Remote/Example-Engineer-{i}_R-{1000 + i}",
         "locationsText": "Remote, Exampleland", "postedOn": "Posted Today"} for i in range(start, start + n)]})


def wd_paged(total, size=20):
    """A responder that serves a Workday board of `total` postings, a page at a time."""
    def respond(url, body):
        start = body["offset"]
        return 200, wd_page(total, start, max(0, min(size, total - start))), url
    return respond


def csv_rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def stand_in_repo(case):
    """A temp folder takes the repository's place for the boundary guard: <root>/private is the
    private half, everything else under <root> is 'public'. Restored when the test ends."""
    root = Path(tempfile.mkdtemp()).resolve()
    (root / "private").mkdir()
    (root / "framework" / "ats_boards").mkdir(parents=True)
    real = common.REPO_ROOT
    common.REPO_ROOT = root
    case.addCleanup(setattr, common, "REPO_ROOT", real)
    return root


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(Path(root).rglob("*")) if p.is_file()}


class Fixture(unittest.TestCase):
    """A copy of the map's shape in a temp folder, a private folder beside it, and a stub network."""

    def setUp(self):
        self.root = stand_in_repo(self)
        self.data = self.root / "data"
        (self.data / "ats").mkdir(parents=True)
        self.priv = self.root / "private"
        self.out = self.priv / "out"
        harvest.ASKED.clear()
        self.addCleanup(harvest.ASKED.clear)
        live = dict(source="list_one", board_id="t", site="Careers", browserless="yes", verdict_source="probe",
                    job_fetch_ok="yes", board_status="live", status_on=TODAY, last_checked=TODAY)
        common.write_rows(self.data / "ats" / "workday.csv", [
            common.blank_row(**{**live, "company": "Example Holdings", "host": "example.wd5.myworkdayjobs.com", "board_id": "example"}),
            common.blank_row(**{**live, "company": "Second Example", "host": "second.wd1.myworkdayjobs.com", "board_id": "second"}),
            common.blank_row(**{**live, "company": "Excluded Example Group", "host": "excluded.wd1.myworkdayjobs.com"}),
            common.blank_row(**{**live, "company": "Old Check Co", "host": "old.wd1.myworkdayjobs.com", "last_checked": OLD}),
            common.blank_row(company="Refusing Co", source="list_one", host="refusing.wd1.myworkdayjobs.com", board_id="t", site="Careers",
                             browserless="blocked", verdict_source="probe", last_checked=TODAY),
            common.blank_row(company="Partial Co", source="list_one", host="partial.wd1.myworkdayjobs.com", board_id="t", site="Careers",
                             browserless="partial", verdict_source="probe", board_status="live", status_on=TODAY, last_checked=TODAY),
            common.blank_row(company="Retired Works", source="list_one", host="retired.wd1.myworkdayjobs.com", board_id="t", site="Careers",
                             browserless="untested", board_status="retired", status_on=TODAY)])
        common.write_rows(self.data / "ats" / "eightfold.csv", [
            common.blank_row(**{**live, "company": "Example Holdings", "host": "careers.example.com", "board_id": "example.com", "site": ""})])
        self.terms = self.priv / "terms.txt"
        self.terms.write_text("# a comment\nexample query\n\nsecond query\n")
        self.profile = self.priv / "profile.yml"
        self.profile.write_text("role_criteria:\n  level_avoid_words: [Apprentice]\n"
                                "constraints:\n  excluded_employers: [Excluded Example]\n")
        self.notes = self.priv / "board_notes.csv"
        self.calls = []

    def go(self, *args, respond=None, system="workday", terms=True, profile=True):
        """Run the harvester's main with a stubbed network; returns (exit code, printed text)."""
        def stub(url, body=None, accept="application/json"):
            self.calls.append((url, body))
            answer = respond(url, body) if respond else (503, "", url)
            harvest.ASKED["retry_after"] = answer[3] if len(answer) > 3 else None     # as ats_adapters.call fills it
            return answer[:3]
        harvest.call = stub
        argv = ["x", system, "--data", str(self.data), "--out", str(self.out)]
        if terms:
            argv += ["--terms", str(self.terms)]
        if profile:
            argv += ["--profile", str(self.profile)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = harvest.main(argv + list(args))
        return rc, out.getvalue()

    def report(self):
        return json.loads((self.out / "harvest_report.json").read_text())

    def records(self):
        return json.loads((self.out / "harvest.json").read_text())


class AdaptersReadEachSystem(unittest.TestCase):
    def stub(self, *answers):
        it = iter(answers)
        seen = []

        def call(url, body=None, accept="application/json"):
            seen.append((url, body, accept))
            return next(it)
        return call, seen

    def test_workday_search_and_fetch(self):
        call, seen = self.stub((200, wd_page(41, 20, 2), "u"), (200, '{"jobPostingInfo": {"title": "x"}}', "u"))
        a = adapters.ADAPTERS["workday"]
        page = a.search(ROW, "example query", 20, call=call)
        self.assertEqual((page.status, page.total, page.count()), (200, 41, 2))
        self.assertEqual(seen[0], ("https://example.wd5.myworkdayjobs.com/wday/cxs/example/Careers/jobs",
                                   {"appliedFacets": {}, "limit": 20, "offset": 20, "searchText": "example query"}, "application/json"))
        first = page.listings[0]
        self.assertEqual(first, {"title": "Example Engineer 20", "job_id": "R-1020",
                                 "url": "https://example.wd5.myworkdayjobs.com/Careers/job/Remote/Example-Engineer-20_R-1020",
                                 "location": "Remote, Exampleland", "posted": "Posted Today",
                                 "fetch_key": "/job/Remote/Example-Engineer-20_R-1020",
                                 "api_url": "https://example.wd5.myworkdayjobs.com/wday/cxs/example/Careers/job/Remote/Example-Engineer-20_R-1020"})
        self.assertTrue(a.fetch(ROW, first, call=call).ok)
        self.assertEqual(seen[1][0], first["api_url"])

    def test_the_second_system_search_and_fetch(self):
        row = {"company": "Example Holdings", "host": "example.fa.us2.oraclecloud.com", "board_id": "CX_1001", "site": ""}  # leak-scan: allow
        body = json.dumps({"items": [{"TotalJobsCount": 3, "requisitionList": [
            {"Id": "210001", "Title": "Example Analyst", "PostedDate": "2026-11-20", "PrimaryLocation": "Example City, EX"}, "junk"]}]})
        call, seen = self.stub((200, body, "u"), (200, '{"items": [{"Id": "210001"}]}', "u"), (200, '{"items": []}', "u"))
        a = adapters.ADAPTERS["oracle"]  # leak-scan: allow
        page = a.search(row, "example", 25, call=call)
        self.assertIn("finder=findReqs;siteNumber=CX_1001,limit=25,offset=25,keyword=example,sortBy=POSTING_DATES_DESC", seen[0][0])
        self.assertIn("expand=requisitionList.secondaryLocations", seen[0][0])
        self.assertEqual((page.total, page.count(), len(page.listings)), (3, 2, 1))       # the odd item is skipped, not fatal
        got = page.listings[0]
        self.assertEqual((got["title"], got["job_id"], got["location"], got["posted"]),
                         ("Example Analyst", "210001", "Example City, EX", "2026-11-20"))
        self.assertEqual(got["url"], "https://example.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/210001")  # leak-scan: allow
        self.assertTrue(a.fetch(row, got, call=call).ok)
        self.assertIn('finder=ById;Id="210001",siteNumber=CX_1001', seen[1][0])
        self.assertFalse(a.fetch(row, got, call=call).ok)                                 # a 200 with no posting in it
        self.assertTrue(a.query_problem("one, two"))
        self.assertEqual(a.query_problem("example query"), "")

    def test_eightfold_search_and_fetch(self):
        row = {"company": "Example Holdings", "host": "careers.example.com", "board_id": "example.com", "site": ""}
        body = json.dumps({"data": {"count": 12, "positions": [
            {"id": 7001, "displayJobId": "EX-42", "name": "Example Developer", "locations": ["Example City", "Remote"],
             "postedTs": 1795000000, "positionUrl": "/careers/job/7001"}]}})
        call, seen = self.stub((200, body, "u"), (200, '{"data": {"jobDescription": "<p>x</p>"}}', "u"))
        a = adapters.ADAPTERS["eightfold"]
        page = a.search(row, "example query", 10, call=call)
        self.assertEqual(seen[0][0], "https://careers.example.com/api/pcsx/search?domain=example.com&query=example%20query&start=10")
        got = page.listings[0]
        self.assertEqual((page.total, got["title"], got["job_id"], got["fetch_key"], got["location"]),
                         (12, "Example Developer", "EX-42", "7001", "Example City; Remote"))
        self.assertEqual(got["url"], "https://careers.example.com/careers/job/7001")
        self.assertRegex(got["posted"], r"^\d{4}-\d\d-\d\d$")
        self.assertTrue(a.fetch(row, got, call=call).ok)
        self.assertEqual(seen[1][0], "https://careers.example.com/api/pcsx/position_details?position_id=7001&domain=example.com")

    def test_amazon_jobs_search_and_fetch(self):
        row = {"company": "Example Holdings", "host": "", "board_id": "", "site": ""}
        body = json.dumps({"hits": 10000, "jobs": [{"job_path": "/en/jobs/55/example-role", "title": "Example Role"}]})
        call, seen = self.stub((200, body, "u"), (200, "<html>", "https://www.amazon.jobs/en/jobs/55/example-role"),
                               (200, "<html>", "https://www.amazon.jobs/"))
        a = adapters.ADAPTERS["amazon-jobs"]
        page = a.search(row, "example", call=call)
        self.assertEqual(seen[0][0], "https://www.amazon.jobs/en/search.json?base_query=example&result_limit=25")
        got = page.listings[0]
        self.assertEqual((page.total, got["job_id"], got["title"], got["url"]),
                         (10000, "55", "Example Role", "https://www.amazon.jobs/en/jobs/55/example-role"))
        self.assertTrue(a.fetch(row, got, call=call).ok)
        self.assertEqual(seen[1][2], "text/html")
        self.assertFalse(a.fetch(row, got, call=call).ok)                                 # a redirect to the home page

    def test_a_refusal_or_an_odd_shape_is_a_page_with_nothing_in_it(self):
        for name, a in adapters.ADAPTERS.items():
            call, _ = self.stub((403, "", "u"), (200, "[]", "u"))
            self.assertEqual((a.search(ROW, call=call).status, a.search(ROW, call=call).shape_ok), (403, False), name)

    def test_the_probes_empty_one_row_request_is_what_it_always_sent(self):
        want = {"workday": ("https://h.example.com/wday/cxs/b/s/jobs", {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}),
                "oracle": ("https://h.example.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&"  # leak-scan: allow
                           "expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber=b,limit=1", None),
                "eightfold": ("https://h.example.com/api/pcsx/search?domain=b&query=&start=0", None),
                "amazon-jobs": ("https://h.example.com/en/search.json?base_query=&result_limit=1", None)}
        row = {"host": "h.example.com", "board_id": "b", "site": "s"}
        for name, a in adapters.ADAPTERS.items():
            self.assertEqual(a.request(row, limit=1), want[name], name)


class FakeResponse:
    def __init__(self, status=200, body="{}", url="https://h.example.com/x"):
        self.status, self.body, self.url = status, body, url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        return self.body.encode()

    def geturl(self):
        return self.url


class TheWire(unittest.TestCase):
    """What actually leaves the machine: checked at urlopen, below every adapter and both callers."""

    def record(self, answers=None):
        """Replace urlopen; returns the list every request is appended to as (url, body bytes, headers, kwargs)."""
        sent, answers = [], iter(answers or [])

        def urlopen(req, **kw):
            sent.append((req.full_url, req.data, {k.lower(): v for k, v in req.header_items()}, kw))
            got = next(answers, None) or FakeResponse()
            if isinstance(got, Exception):
                raise got
            return got
        real = adapters.urllib.request.urlopen
        adapters.urllib.request.urlopen = urlopen
        self.addCleanup(setattr, adapters.urllib.request, "urlopen", real)
        return sent

    def test_the_probes_one_row_request_is_byte_for_byte_what_it_always_sent(self):
        # THE PROBE is run here, not the adapter alone: it must ask for ONE row, and the bytes of
        # the body (key order included) are the ones the map's verdicts were earned with
        want = {"workday": ("https://h.example.com/wday/cxs/b/s/jobs",
                            b'{"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}'),
                "oracle": ("https://h.example.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&"  # leak-scan: allow
                           "expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber=b,limit=1", None),
                "eightfold": ("https://h.example.com/api/pcsx/search?domain=b&query=&start=0", None),
                "amazon-jobs": ("https://h.example.com/en/search.json?base_query=&result_limit=1", None)}
        row = {"company": "Example Holdings", "host": "h.example.com", "board_id": "b", "site": "s"}
        real, probe.call = probe.call, adapters.call
        self.addCleanup(setattr, probe, "call", real)
        self.assertEqual(set(want), set(adapters.ADAPTERS))
        for name in adapters.ADAPTERS:
            sent = self.record()                           # every answer is `{}`: a search with nothing to fetch
            probe.probe_system(name, row, 0)
            self.assertEqual(len(sent), 1, name)
            url, body, headers, kw = sent[0]
            self.assertEqual((url, body), want[name], name)
            self.assertEqual((headers["user-agent"], headers["accept"]), (adapters.UA, "application/json"), name)
            self.assertEqual(headers.get("content-type"), "application/json" if body else None, name)

    def test_tls_verification_is_never_switched_off(self):
        sent = self.record()
        adapters.call("https://h.example.com/x")
        self.assertEqual(sent[0][3], {"timeout": 30})         # no `context`: the default, verifying one
        self.assertNotIn("ssl", vars(adapters))
        self.assertNotIn("ssl", vars(adapters.base))
        sources = sorted((HERE / "ats_adapters").glob("*.py")) + [HERE / f"{s}.py" for s in ("ats_harvest", "ats_fetch_postings", "ats_probe")]
        self.assertGreaterEqual(len(sources), 9)                 # the package's modules are really being read
        for script in sources:
            source = script.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"import ssl|_create_unverified|CERT_NONE|check_hostname\s*=\s*False", source), script.name)
        https = [h for h in adapters.base._SAME_HOST.handlers if type(h).__name__ == "HTTPSHandler"]
        self.assertEqual(len(https), 1)
        context = getattr(https[0], "_context", None)
        if context is not None:
            self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))
        seen = []

        class Opener:
            def open(self, req, **kw):
                seen.append(kw)
                return FakeResponse()
        real, adapters.base._SAME_HOST = adapters.base._SAME_HOST, Opener()
        self.addCleanup(setattr, adapters.base, "_SAME_HOST", real)
        self.assertEqual(adapters.call("https://h.example.com/x", same_host=True)[0], 200)
        self.assertEqual(seen, [{"timeout": 30}])

    def err(self, code, headers=None, url="https://h.example.com/x"):
        return urllib.error.HTTPError(url, code, "x", headers or {}, io.BytesIO(b""))

    def test_a_429_is_never_retried_sooner_than_it_asked(self):
        waits = []
        adapters.time.sleep = waits.append
        self.addCleanup(setattr, adapters.time, "sleep", lambda s: None)
        info = {}
        sent = self.record([self.err(429, {"Retry-After": "90"})])
        self.assertEqual(adapters.call("https://h.example.com/x", tries=2, info=info)[0], 200)
        self.assertEqual((waits, len(sent)), ([90], 2))        # 90, not a 60 that would be sooner than asked
        del waits[:]
        sent = self.record([self.err(429)])
        self.assertEqual(adapters.call("https://h.example.com/x", tries=2)[0], 200)
        self.assertEqual(waits, [8])                           # no header: the backoff, never at once
        del waits[:]
        sent = self.record([self.err(429, {"Retry-After": "300"})])
        self.assertEqual(adapters.call("https://h.example.com/x", tries=3, info=info)[0], 429)
        self.assertEqual((waits, len(sent), info["retry_after"]), ([], 1, 300))     # more than a run waits: handed back
        sent = self.record([self.err(429, {"Retry-After": "45"})])
        self.assertEqual(adapters.call("https://h.example.com/x", tries=1, info=info)[0], 429)
        self.assertEqual((waits, len(sent), info["retry_after"]), ([], 1, 45))      # tries=1 never waits; the caller does
        adapters.call("https://h.example.com/x", info=info)
        self.assertIsNone(info["retry_after"])
        self.assertEqual(adapters.retry_after({"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}), 0)
        self.assertIsNone(adapters.retry_after({"Retry-After": "soon"}))

    def test_an_error_reports_where_it_came_from(self):
        self.record([self.err(404, url="https://elsewhere.example.com/y")])
        self.assertEqual(adapters.call("https://h.example.com/x")[::2], (404, "https://elsewhere.example.com/y"))
        self.record([self.err(404, url=None)])
        self.assertEqual(adapters.call("https://h.example.com/x")[::2], (404, "https://h.example.com/x"))

    def test_a_redirect_to_another_host_is_not_followed_by_the_harvesters_call(self):
        handler = adapters._SameHost()
        req = adapters.urllib.request.Request("https://h.example.com/a", headers={"User-Agent": "x"})
        self.assertIsNone(handler.redirect_request(req, None, 302, "Found", {}, "https://other.example.com/a"))
        self.assertIsNone(handler.redirect_request(req, None, 302, "Found", {}, "http://h.example.com/a"))
        self.assertEqual(handler.redirect_request(req, None, 302, "Found", {}, "https://H.example.com/b").full_url,
                         "https://H.example.com/b")

        class Opener:
            def open(inner, req, **kw):
                raise self.err(302, {"Location": "https://other.example.com/moved"})
        real, adapters.base._SAME_HOST = adapters.base._SAME_HOST, Opener()
        self.addCleanup(setattr, adapters.base, "_SAME_HOST", real)
        self.assertEqual(adapters.call("https://h.example.com/x", same_host=True),
                         (302, "", "https://other.example.com/moved"))

    def test_only_a_real_host_name_is_a_host(self):
        for good in ("h.example.com", "example.wd5.myworkdayjobs.com"):
            self.assertTrue(adapters.valid_host(good), good)
        for bad in ("10.0.0.1", "localhost", "h.example.com/x", "h.example.com:8443", "user@h.example.com", "", "h example.com"):  # leak-scan: allow
            self.assertFalse(adapters.valid_host(bad), bad)

    def test_the_probe_pauses_between_its_search_and_its_fetch(self):
        waits = []
        probe.time.sleep = waits.append
        self.addCleanup(setattr, probe.time, "sleep", lambda s: None)
        answers = iter([(200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, '{"jobPostingInfo": {"id": 1}}', "u")])
        real, probe.call = probe.call, lambda *a, **k: next(answers)
        self.addCleanup(setattr, probe, "call", real)
        self.assertEqual(probe.probe_system("workday", {"host": "h.example.com", "board_id": "b", "site": "s"}, 7).verdict, "yes")
        self.assertEqual(waits, [7])

    def test_the_probe_is_held_to_each_systems_own_floor(self):
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        path = d / "ats" / "eightfold.csv"
        common.write_rows(path, [common.blank_row(company="Example Holdings", source="list_one", host="careers.example.com",
                                                  board_id="example.com", browserless="untested")])
        waits = []
        probe.time.sleep = waits.append
        self.addCleanup(setattr, probe.time, "sleep", lambda s: None)
        answers = iter([(200, '{"data": {"count": 4, "positions": [{"id": 7}]}}', "u"), (200, '{"data": {"jobDescription": "x"}}', "u")])
        real, probe.call = probe.call, lambda *a, **k: next(answers)
        self.addCleanup(setattr, probe, "call", real)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(probe.probe_file(path, None, False, 1.5), 1)      # 1.5 is the probe's default --delay
        floor = adapters.CAPABILITIES["eightfold"]["min_delay"]
        self.assertEqual((floor, waits), (2.5, [2.5, 2.5]))
        self.assertIn("pace raised from 1.5s to this system's floor of 2.5s", out.getvalue())
        self.assertFalse((d / "ats" / ".lock").read_text())                    # the log line was appended under the folder lock


class OneDefinition(unittest.TestCase):
    """The caps, the request table and the capability table exist once, in the ats_adapters package."""
    readme = (HERE.parent / "ats_boards" / "README.md").read_text(encoding="utf-8")

    def test_the_probe_uses_the_adapters_caps_and_systems(self):
        self.assertIs(probe.CAPS, adapters.CAPS)
        self.assertEqual(adapters.CAPS, {"workday": (2000,), "amazon-jobs": (10000,)})
        self.assertEqual(set(adapters.ADAPTERS), set(common.ADAPTER_IDS))
        self.assertEqual(set(adapters.CAPABILITIES), set(common.ADAPTER_IDS))

    def test_the_readme_tables_are_the_ones_the_module_renders(self):
        for name in adapters.ADAPTERS:
            self.assertIn(adapters.readme_request_row(name), self.readme, name)
            self.assertIn(adapters.readme_capability_row(name), self.readme, name)
        self.assertNotIn(adapters.readme_capability_row("workday").replace("2,000", "9,999"), self.readme)

    def test_the_documented_request_is_the_request_that_is_sent(self):
        row = {"host": "h.example.com", "board_id": "b", "site": "s"}
        for name, a in adapters.ADAPTERS.items():
            verb, url_doc, body_doc, _ = a.search_doc
            url, body = a.request(row, "example", 40)
            values = dict(host="h.example.com", board_id="b", site="s", query="example", offset=40, limit=a.cap["page_size"])
            if adapters.CAPABILITIES[name]["paging"] == adapters.UNPROVEN:
                self.assertNotIn("40", url, name)                 # an unproven paging parameter is never sent
            self.assertEqual(adapters.fill(url_doc, **values), url, name)
            self.assertEqual(verb, "POST" if body is not None else "GET", name)
            if body_doc:
                self.assertEqual(json.loads(adapters.fill(body_doc, **values)), body, name)
            key = "/job/x_1" if name == "workday" else "/en/jobs/1/x" if name == "amazon-jobs" else "77"
            self.assertEqual(adapters.fill(a.fetch_doc, **values, **{a.key_field: key}), a.fetch_url(row, key), name)

    def test_nothing_unestablished_is_claimed(self):
        for name, cap in adapters.CAPABILITIES.items():
            self.assertEqual(cap["location_filter"], adapters.UNPROVEN, name)   # no server-side location parameter is proven
            self.assertIn(cap["keyword"], ("yes", adapters.UNPROVEN), name)
            self.assertGreaterEqual(cap["min_delay"], 1.0, name)
            # a pace is called recorded only where a skill records one; the rest is the tools' floor
            self.assertEqual(cap["min_delay_source"], "skill" if name == "eightfold" else "default", name)
            if cap["min_delay_source"] == "default":
                self.assertEqual(cap["min_delay"], harvest.MIN_DELAY, name)
        self.assertIn("2.5s spacing", (HERE.parent / "skills" / "ats" / "eightfold.md").read_text(encoding="utf-8"))
        self.assertEqual(adapters.CAPABILITIES["amazon-jobs"]["description"], adapters.UNPROVEN)


class OneModulePerSystem(unittest.TestCase):
    """The adapter package: a system is one module, registered once, and everything else is read from it."""
    package = HERE / "ats_adapters"
    readme = (HERE.parent / "ats_boards" / "README.md").read_text(encoding="utf-8")

    def test_every_module_in_the_package_is_registered_and_nothing_else_is(self):
        on_disk = {p.stem for p in self.package.glob("*.py")} - {"__init__", "base"}
        self.assertEqual(on_disk, set(adapters.SYSTEM_MODULES))            # a module nobody registered is dead code
        self.assertEqual(len(adapters.SYSTEM_MODULES), len(set(adapters.SYSTEM_MODULES)))
        self.assertEqual(len(adapters.ADAPTERS), len(adapters.SYSTEM_MODULES))
        for module in adapters.SYSTEM_MODULES:
            a = sys.modules[f"ats_adapters.{module}"].ADAPTER
            self.assertIs(adapters.ADAPTERS[a.name], a, module)
            self.assertIsInstance(a, adapters.Adapter, module)
            self.assertEqual(type(a).__module__, f"ats_adapters.{module}", module)   # the class lives in its own module
            self.assertRegex(a.name, r"^[a-z0-9][a-z0-9-]*$", module)                 # the working file's name

    def test_every_registered_system_declares_its_capabilities_and_its_ids(self):
        keys = {"keyword", "location_filter", "page_size", "page_size_max", "count_cap", "paging", "max_offset",
                "min_delay", "min_delay_source", "description"}
        for name, a in adapters.ADAPTERS.items():
            self.assertIs(adapters.CAPABILITIES[name], a.capabilities, name)   # one dict, so the harvester and the adapter agree
            self.assertIs(a.cap, a.capabilities, name)
            self.assertEqual(set(a.capabilities), keys, name)
            self.assertLessEqual(set(a.ids), {"host", "board_id", "site"}, name)
            self.assertEqual(adapters.ADAPTER_IDS[name], tuple(a.ids), name)
        # the ids are declared in the package and READ by ats_common: one object, and what it always held
        self.assertIs(common.ADAPTER_IDS, adapters.ADAPTER_IDS)
        self.assertEqual(common.ADAPTER_IDS, {"workday": ("host", "board_id", "site"), "oracle": ("host", "board_id"),  # leak-scan: allow
                                              "eightfold": ("host", "board_id"), "amazon-jobs": ()})
        self.assertEqual(list(adapters.ADAPTERS), ["workday", "oracle", "eightfold", "amazon-jobs"])  # leak-scan: allow
        self.assertEqual(set(probe.ADAPTERS), set(adapters.ADAPTERS))        # the probe needs no wrapper per system

    def test_the_package_never_imports_the_module_that_reads_it(self):
        for path in sorted(self.package.glob("*.py")):
            self.assertIsNone(re.search(r"^\s*(?:import|from)\s+ats_common\b", path.read_text(encoding="utf-8"), re.M), path.name)

    def test_every_registered_system_has_its_readme_rows_its_module_and_its_skill(self):
        for name, a in adapters.ADAPTERS.items():
            for row in (adapters.readme_request_row(name), adapters.readme_capability_row(name), adapters.readme_system_row(name)):
                self.assertIn(row, self.readme, name)
            module = type(a).__module__.rsplit(".", 1)[-1]
            self.assertIn(f"](../scripts/ats_adapters/{module}.py)", adapters.readme_system_row(name), name)
            self.assertTrue((self.package / f"{module}.py").is_file(), name)
            if a.skill:                                          # a skill that is named must be there, in the one folder
                self.assertTrue((HERE.parent / "skills" / "ats" / a.skill).is_file(), name)
                self.assertIn(f"](../skills/ats/{a.skill})", adapters.readme_system_row(name), name)
            else:
                self.assertIn("none written yet", adapters.readme_system_row(name), name)
        self.assertEqual({a.skill for a in adapters.ADAPTERS.values()},
                         {"workday-cross-tenant.md", "oracle-recruiting-cloud.md", "eightfold.md", ""})  # leak-scan: allow
        # no per-vendor skill is left in the folder for job boards
        self.assertFalse([p.name for p in (HERE.parent / "skills" / "boards").glob("*.md") if p.name in
                          {a.skill for a in adapters.ADAPTERS.values()}])


class WhichRowsAreSearched(Fixture):
    def test_only_yes_live_fresh_rows_and_the_rest_say_why(self):
        rc, out = self.go("--company", "Example Holdings", "--company", "refusing co", "--company", "Partial Co",
                          "--company", "Retired Works", "--company", "Old Check Co", "--company", "Nobody Known",
                          "--company", "Excluded Example Group", respond=wd_paged(3))
        self.assertEqual(rc, 0)
        rep = self.report()
        self.assertEqual([e["company"] for e in rep["employers"]], ["Example Holdings"])
        why = {s["company"]: s for s in rep["skipped"]}
        probe_it = "python3 framework/scripts/ats_probe.py {}/ats/workday.csv --only '{}'"
        self.assertEqual(why["Refusing Co"]["reason"], "board_status is unverified, not live (browserless is blocked)")
        self.assertIn("leave it: the board refused a script", why["Refusing Co"]["next"])
        self.assertNotIn("recheck", why["Refusing Co"])          # a refusal is never sent the probe again
        self.assertIn("browserless is partial, not yes", why["Partial Co"]["reason"])
        self.assertIn("a posting could not be fetched", why["Partial Co"]["next"])
        self.assertEqual(why["Partial Co"]["recheck"], probe_it.format(self.data, "Partial Co"))
        self.assertIn("board_status is retired, not live", why["Retired Works"]["reason"])
        self.assertIn("leave it: someone saw this board gone", why["Retired Works"]["next"])
        self.assertIn("90 days old", why["Old Check Co"]["reason"])
        self.assertIn("re-verify it first", why["Old Check Co"]["next"])
        self.assertEqual(why["Old Check Co"]["recheck"], probe_it.format(self.data, "Old Check Co"))
        for line in ("next: leave it: the board refused a script", "next: re-verify it first", probe_it.format(self.data, "Partial Co")):
            self.assertIn(line, out)
        self.assertIn("excluded employer", why["Excluded Example Group"]["reason"])
        self.assertEqual((rep["not_in_map"], rep["totals"]["excluded_employers"]), (["Nobody Known"], 1))
        self.assertTrue(all("example.wd5" in url for url, _ in self.calls), self.calls)
        self.assertIn("not in the map for workday: 'Nobody Known'", out)

    def test_a_longer_max_age_lets_an_older_row_through(self):
        self.go("--company", "Old Check Co", "--max-age-days", "120", respond=wd_paged(1))
        self.assertEqual([e["company"] for e in self.report()["employers"]], ["Old Check Co"])

    def test_an_employers_file_and_a_system_without_an_adapter(self):
        picks = self.priv / "picks.txt"
        picks.write_text("# the picks\nexample holdings\nSecond Example\nexample holdings\n")
        rc, _ = self.go("--employers", str(picks), respond=wd_paged(1))
        self.assertEqual([e["company"] for e in self.report()["employers"]], ["Example Holdings", "Second Example"])
        self.calls.clear()
        rc, out = self.go("--company", "Example Holdings", system="greenhouse")
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("no adapter", out)


class PagingAndCounts(Fixture):
    def test_paging_stops_at_max_pages_and_says_so(self):
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", "--max-pages", "3", respond=wd_paged(500))
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["requests"], e["pages"], e["listings_seen"]), (3, 3, 3, 60))
        self.assertEqual([b["offset"] for _, b in self.calls], [0, 20, 40])
        self.assertIn("stopped at --max-pages 3 with 60 of 500", e["truncated"][0])

    def test_paging_stops_at_the_end_of_the_results(self):
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", respond=wd_paged(45))
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"], e["truncated"]), (3, 45, []))
        self.calls.clear()
        self.out = self.priv / "out2"
        self.go("--company", "Example Holdings", respond=lambda url, body: (200, '{"total": null, "jobPostings": []}', url))
        self.assertEqual(len(self.calls), 1)                      # an empty page ends the term at once

    def test_a_total_at_the_cap_is_reported_as_a_floor(self):
        self.terms.write_text("example query\n")
        rc, out = self.go("--company", "Example Holdings", "--max-pages", "1", respond=wd_paged(2000))
        e = self.report()["employers"][0]
        self.assertIn("total 2000 is the API's reporting cap, so it is a floor", e["floors"][0])
        self.assertIn("is a floor", out)
        self.out = self.priv / "out2"
        self.go("--company", "Example Holdings", "--max-pages", "1", respond=wd_paged(1999))
        self.assertEqual(self.report()["employers"][0]["floors"], [])

    def test_listings_are_deduplicated_within_a_run(self):
        self.go("--company", "Example Holdings", respond=wd_paged(5))    # two terms, the same five postings each
        e = self.report()["employers"][0]
        self.assertEqual((e["queries_run"], e["listings_seen"], e["duplicates"], e["kept"]),
                         (["example query", "second query"], 5, 5, 5))
        got = self.records()
        self.assertEqual(len({r["job_id"] for r in got}), 5)
        self.assertEqual({r["query"] for r in got}, {"example query"})
        self.assertEqual(sorted(got[0]), sorted(harvest.RECORD_FIELDS))
        self.assertEqual((got[0]["company"], got[0]["system"], got[0]["host"]), ("Example Holdings", "workday", "example.wd5.myworkdayjobs.com"))
        self.assertEqual(self.report()["totals"]["screened"], 5)

    def test_an_unproven_paging_parameter_means_the_first_page_only(self):
        common.write_rows(self.data / "ats" / "amazon-jobs.csv", [common.blank_row(
            company="Example Holdings", source="list_one", host="www.amazon.jobs", browserless="yes", verdict_source="probe",
            job_fetch_ok="yes", board_status="live", status_on=TODAY, last_checked=TODAY)])
        jobs = json.dumps({"hits": 400, "jobs": [{"job_path": f"/en/jobs/{i}/x", "title": "Example"} for i in range(25)]})
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", system="amazon-jobs", respond=lambda url, body: (200, jobs, url))
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"]), (1, 25))
        self.assertIn("first page only", e["truncated"][0])
        self.assertIn("keyword search is unproven", e["notes"][0])

    def test_a_system_with_its_own_floor_is_paced_at_it(self):
        body = json.dumps({"data": {"count": 1, "positions": [{"id": 1, "name": "Example"}]}})
        rc, out = self.go("--company", "Example Holdings", system="eightfold", respond=lambda url, b: (200, body, url))
        self.assertEqual(self.report()["delay"], 2.5)
        self.assertIn("one request every 2.5s", out)


class Politeness(Fixture):
    def setUp(self):
        super().setUp()
        self.map_before = snapshot(self.data)

    def tearDown(self):
        self.assertEqual(snapshot(self.data), self.map_before, "the harvester wrote to the map")
        self.assertFalse((self.data / "log").exists(), "the harvester wrote a log")

    def test_a_refusal_stops_that_board_and_is_not_retried(self):
        def respond(url, body):
            return (403, "", url) if "example.wd5" in url else wd_paged(2)(url, body)
        rc, out = self.go("--company", "Example Holdings", "--company", "Second Example", respond=respond)
        rep = self.report()
        first, second = rep["employers"]
        self.assertEqual((first["requests"], first["kept"]), (1, 0))             # one request, both terms abandoned
        self.assertIn("refused (HTTP 403)", first["stopped"])
        self.assertEqual((second["stopped"], second["kept"]), ("", 2))
        self.assertEqual([i["kind"] for i in rep["board_issues"]], ["refused"])
        self.assertIn("--only 'Example Holdings'", rep["board_issues"][0]["recheck"])
        self.assertIn("STOPPED", out)

    def test_a_missing_board_is_a_board_issue_with_the_commands_and_nothing_is_marked(self):
        for status in (404, 410):
            self.out = self.priv / f"out{status}"
            rc, out = self.go("--company", "Example Holdings", respond=lambda url, body: (status, "", url))
            rep = self.report()
            issue = rep["board_issues"][0]
            self.assertEqual((rc, len(self.calls), issue["kind"]), (0, 1, "gone"))
            self.assertEqual(issue["recheck"], f"python3 framework/scripts/ats_probe.py {self.data}/ats/workday.csv --only 'Example Holdings'")
            self.assertEqual(issue["then"], f"python3 framework/scripts/ats_mark.py {self.data}/ats workday 'Example Holdings' retired "
                                            f"--detail 'search answers HTTP {status}'")
            self.assertIn("nothing was marked", out)
            self.assertEqual(self.records(), [])
            self.calls.clear()

    def test_the_mark_command_names_the_board_when_the_employer_has_two(self):
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows.append({**rows[0], "site": "Campus"})
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        self.map_before = snapshot(self.data)
        self.go("--company", "Example Holdings", respond=lambda url, body: (404, "", url) if "/Campus/" in url else wd_paged(1)(url, body))
        rep = self.report()
        self.assertEqual(len(rep["employers"]), 2)
        self.assertTrue(rep["board_issues"][0]["then"].endswith("--host example.wd5.myworkdayjobs.com --board-id example --site Campus"))
        check = marker_parse(rep["board_issues"][0]["then"])
        self.assertEqual(check, ("workday", "Example Holdings", "retired"))

    def test_a_search_redirected_to_another_host_is_a_board_issue(self):
        self.go("--company", "Example Holdings",
                respond=lambda url, body: (200, wd_page(3, 0, 3), "https://community.vendor.example/moved"))
        rep = self.report()
        issue = rep["board_issues"][0]
        self.assertEqual((issue["kind"], issue["seen"], len(self.calls)), ("redirected", "search is redirected to community.vendor.example", 1))
        self.assertIn("retired --detail 'search redirects to community.vendor.example'", issue["then"])
        # the line is pasted into a shell: no comment, no backtick, nothing after the command
        self.assertEqual(marker_parse(issue["then"]), ("workday", "Example Holdings", "retired"))
        self.assertIsNone(re.search(r"[#`<>]", issue["then"]), issue["then"])
        self.assertIn("mark it moved instead of retired", issue["or"])
        self.assertIn("not followed", rep["employers"][0]["stopped"])
        self.assertEqual((self.records(), rep["employers"][0]["listings_seen"]), ([], 0))

    def test_a_transient_failure_changes_nothing_and_two_in_a_row_stop_the_board(self):
        for status in (0, 503, -1):
            self.out = self.priv / f"out{status}"
            self.calls.clear()
            self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=lambda url, body: (status, "", url))
            rep = self.report()
            e = rep["employers"][0]
            self.assertEqual((len(self.calls), rep["board_issues"], e["kept"]), (2, [], 0), status)   # one try per term, then stop
            self.assertIn("two transient failures in a row", e["stopped"])
            self.assertIn("nothing changed", e["notes"][0])
            said = {0: "network error", 503: "HTTP 503", -1: "TLS certificate did not verify (verification is never disabled)"}[status]
            self.assertIn(f"example query: {said} on page 1", e["notes"][0])
            self.assertFalse(self.notes.exists())                 # a board that never answered was not swept

    def test_one_bad_minute_costs_one_term_not_the_board(self):
        answers = iter([(503, "", "u")])
        self.go("--company", "Example Holdings", respond=lambda url, body: next(answers, None) or wd_paged(2)(url, body))
        e = self.report()["employers"][0]
        self.assertEqual((e["stopped"], e["kept"], len(self.calls)), ("", 2, 2))

    def test_a_429_is_waited_out_once_and_a_second_stops_the_board(self):
        waits = []
        harvest.time.sleep = waits.append
        self.addCleanup(setattr, harvest.time, "sleep", lambda s: None)
        self.go("--company", "Example Holdings", "--company", "Second Example",
                respond=lambda url, body: (429, "", url) if "example.wd5" in url else wd_paged(1)(url, body))
        first, second = self.report()["employers"]
        self.assertEqual((first["requests"], second["kept"]), (2, 1))
        self.assertIn("a second 429 in this run", first["stopped"])
        self.assertEqual((harvest.WAIT_429, waits[0]), (30, 30))          # no Retry-After: thirty seconds, then one re-ask
        self.assertEqual(self.report()["board_issues"], [])
        self.out = self.priv / "out2"
        self.calls.clear()
        answers = iter([(429, "", "u")])
        self.go("--company", "Example Holdings", respond=lambda url, body: next(answers, None) or wd_paged(1)(url, body))
        e = self.report()["employers"][0]
        self.assertEqual((e["stopped"], e["kept"], e["requests"]), ("", 1, 3))
        self.assertIn("a 429 on page 1 was waited out for 30s", e["notes"][0])

    def test_a_429_is_waited_for_as_long_as_it_asks_and_not_at_all_past_two_minutes(self):
        for asked, waited in ((45, 45), (5, 30), (120, 120)):              # never sooner than asked, never under thirty
            waits = []
            harvest.time.sleep = waits.append
            self.addCleanup(setattr, harvest.time, "sleep", lambda s: None)
            self.out = self.priv / f"out{asked}"
            self.calls.clear()
            answers = iter([(429, "", "u", asked)])
            self.terms.write_text("example query\n")
            self.go("--company", "Example Holdings", "--delay", "2", respond=lambda url, body: next(answers, None) or wd_paged(1)(url, body))
            self.assertEqual((waits, len(self.calls)), ([waited, 2.0], 2), asked)
        self.out = self.priv / "out300"
        self.calls.clear()
        del waits[:]
        self.go("--company", "Example Holdings", "--company", "Second Example", "--delay", "2",
                respond=lambda url, body: (429, "", url, 300) if "example.wd5" in url else wd_paged(1)(url, body))
        first, second = self.report()["employers"]
        self.assertEqual((first["requests"], 300 in waits, second["kept"]), (1, False, 1))      # asked once, never again
        self.assertIn("a 429 asked for a wait of 300s, more than the 120s a run waits", first["stopped"])

    def test_two_429s_in_a_run_stop_the_board_even_when_pages_answer_in_between(self):
        turn = {"n": 0}

        def respond(url, body):                                   # 429, 200, 429, 200, ... for as long as it is asked
            turn["n"] += 1
            return (429, "", url) if turn["n"] % 2 else wd_paged(500)(url, body)
        rc, out = self.go("--company", "Example Holdings", "--max-pages", "3", respond=respond)
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["requests"], e["pages"]), (3, 3, 1))      # 429, the re-ask, then the second 429
        self.assertIn("a second 429 in this run", e["stopped"])

    def test_the_stated_request_ceiling_is_a_true_upper_bound(self):
        first = {"done": False}

        def throttled_once(url, body):                            # one 429, then a full page for ever
            if not first["done"]:
                first["done"] = True
                return 429, "", url
            return wd_paged(10 ** 6)(url, body)
        for args, respond in ((["--max-pages", "3"], throttled_once), (["--max-pages", "2"], wd_paged(10 ** 6)),
                              (["--max-pages", "4"], lambda url, body: (429, "", url))):
            first["done"] = False
            self.calls.clear()
            self.out = self.priv / f"ceiling{args[1]}"
            dry = self.go("--company", "Example Holdings", "--company", "Second Example", *args, "--dry-run", respond=respond)[1]
            rc, out = self.go("--company", "Example Holdings", "--company", "Second Example", *args, respond=respond)
            ceiling = int(re.search(r"at most (\d+) request\(s\) in all", out).group(1))
            self.assertIn(f"at most {ceiling} request(s) in all", dry)
            self.assertEqual(self.calls and len(self.calls), self.report()["totals"]["requests"])
            self.assertLessEqual(len(self.calls), ceiling, args)
            self.assertEqual(self.report()["request_ceiling"], ceiling)
            for line in re.findall(r"search (.+?) \(workday .+ at most (\d+) request", out):
                made = [e["requests"] for e in self.report()["employers"] if e["company"] == line[0]][0]
                self.assertLessEqual(made, int(line[1]), line)
        # the first case reaches the ceiling for its board exactly: 2 terms x 3 pages + the one re-ask
        first["done"] = False
        self.calls.clear()
        self.out = self.priv / "ceiling-exact"
        self.go("--company", "Example Holdings", "--max-pages", "3", respond=throttled_once)
        self.assertEqual((len(self.calls), self.report()["request_ceiling"]), (7, 7))

    def test_a_refusal_stops_the_host_for_the_rest_of_the_run(self):
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows.insert(1, {**rows[0], "company": "Example Holdings Campus", "site": "Campus"})
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        self.map_before = snapshot(self.data)
        for status in (403, 401):
            self.calls.clear()
            self.out = self.priv / f"host{status}"
            self.go("--company", "Example Holdings", "--company", "Example Holdings Campus", "--company", "Second Example",
                    respond=lambda url, body: (status, "", url) if "example.wd5" in url else wd_paged(1)(url, body))
            first, same_host, other = self.report()["employers"]
            self.assertEqual((first["requests"], same_host["requests"], other["kept"]), (1, 0, 1))
            self.assertEqual(same_host["stopped"], f"not asked: this host refused a search (HTTP {status}) earlier in this run")
            self.assertEqual(sum("example.wd5" in url for url, _ in self.calls), 1)

    def test_every_request_is_followed_by_the_pause_and_a_fast_pace_is_refused(self):
        waits = []
        harvest.time.sleep = waits.append
        try:
            self.terms.write_text("example query\n")
            self.go("--company", "Example Holdings", "--delay", "2", respond=wd_paged(45))
            self.assertEqual(waits, [2.0, 2.0, 2.0])
        finally:
            harvest.time.sleep = lambda s: None
        self.calls.clear()
        self.out = self.priv / "out2"
        for bad in (["--delay", "0.5"], ["--delay", "fast"], ["--delay", "nan"], ["--delay", "inf"], ["--delay", "1e400"],
                    ["--delay", "-inf"], ["--delay", "3601"], ["--delay", "0"], ["--delay", "-2"], ["--max-pages", "0"], ["--max-pages", "51"], ["--max-age-days", "-1"]):
            rc, _ = self.go("--company", "Example Holdings", *bad, respond=wd_paged(1))
            self.assertEqual((rc, self.calls), (2, []), bad)

    def test_the_request_carries_an_identifying_agent_and_never_a_browsers(self):
        self.assertIn("ai-job-search-kit-ats-harvest", harvest.UA)
        self.assertNotIn("Mozilla", harvest.UA)
        seen = {}

        def fake(url, body, accept, tries, ua, info, same_host):
            seen.update(tries=tries, ua=ua, same_host=same_host, info=info is harvest_again.ASKED)
            return 200, "{}", url
        harvest_again = load("ats_harvest")
        real, adapters.call = adapters.call, fake
        try:
            harvest_again.call("https://h.example.com/x")
        finally:
            adapters.call = real
        # one try (the run counts a 429 itself), its own agent, no redirect to another host followed
        self.assertEqual(seen, {"tries": 1, "ua": harvest.UA, "same_host": True, "info": True})


def marker_parse(command):
    """(system, company, action) of an ats_mark.py command line, read the way a shell would."""
    import shlex
    parts = shlex.split(command)
    assert parts[:2] == ["python3", "framework/scripts/ats_mark.py"], parts
    return parts[3], parts[4], parts[5]


class DropsAndTerms(Fixture):
    def titles(self, *titles):
        body = json.dumps({"total": len(titles), "jobPostings": [
            {"title": t, "externalPath": f"/job/x/role_R-{i}", "locationsText": loc} for i, (t, loc) in enumerate(titles)]})
        return lambda url, b: (200, body, url)

    def test_level_words_are_dropped_before_anything_else_and_counted(self):
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", respond=self.titles(
            ("Example Engineer", "Remote"), ("Apprentice Example Engineer", "Remote"), ("Example apprentice, Platform", "Remote"),
            ("Apprenticeship Program Lead", "Remote")))
        rep = self.report()
        e = rep["employers"][0]
        self.assertEqual((e["listings_seen"], e["dropped_level"], e["kept"]), (4, 2, 2))
        self.assertEqual(sorted(r["title"] for r in self.records()), ["Apprenticeship Program Lead", "Example Engineer"])
        dropped = json.loads((self.out / "harvest_dropped.json").read_text())
        self.assertEqual({d["dropped"] for d in dropped}, {"level word in the title"})
        self.assertEqual(rep["drop_rules"], {"level_words": 1, "excluded_employers": 1, "notes": []})
        self.assertNotIn("Apprentice", json.dumps(rep["drop_rules"]))

    def test_an_excluded_employer_is_never_contacted(self):
        rc, out = self.go("--company", "Excluded Example Group", respond=wd_paged(3))
        self.assertEqual((rc, self.calls), (2, []))               # nothing left to search: refused, nothing written
        self.assertIn("excluded employer", out)
        self.assertFalse(self.out.exists())
        self.go("--company", "Excluded Example Group", "--company", "Example Holdings", respond=wd_paged(3))
        self.assertEqual(self.report()["totals"]["excluded_employers"], 1)
        self.assertTrue(all("example.wd5" in url for url, _ in self.calls))

    def test_a_missing_profile_means_no_drops_and_says_so_and_a_broken_one_is_refused(self):
        # the DEFAULT profile being absent is an instance without one: no rules, and the run says so
        real, harvest.ROOT = harvest.ROOT, self.root
        self.addCleanup(setattr, harvest, "ROOT", real)
        self.profile.unlink()
        rc, out = self.go("--company", "Example Holdings", profile=False, respond=self.titles(("Apprentice Engineer", "Remote")))
        self.assertEqual((rc, self.report()["employers"][0]["kept"]), (0, 1))
        self.assertIn("no level or excluded-employer drops were applied", out)
        # the same default path, present: its rules are applied
        self.profile.write_text("role_criteria:\n  level_avoid_words: [Apprentice]\n")
        self.out = self.priv / "out-default"
        self.go("--company", "Example Holdings", profile=False, respond=self.titles(("Apprentice Engineer", "Remote")))
        self.assertEqual(self.report()["employers"][0]["dropped_level"], 1)
        self.out = self.priv / "out2"
        self.profile.write_text("role_criteria:\n  level_avoid: a sentence for a reader\n")
        rc, out = self.go("--company", "Example Holdings", respond=self.titles(("Apprentice Engineer", "Remote")))
        self.assertIn("level_avoid_words is not set", out)
        self.assertIn("excluded_employers is not set", " ".join(self.report()["drop_rules"]["notes"]))
        self.calls.clear()
        for broken in ("role_criteria: [unclosed\n", "- a list\n", "role_criteria:\n  level_avoid_words: {a: b}\n",
                       "role_criteria:\n  level_avoid_words: [Apprentice, no]\n",       # YAML reads a bare no as False
                       "role_criteria:\n  level_avoid_words: [on]\n", "constraints:\n  excluded_employers: [3, Example]\n",
                       "constraints:\n  excluded_employers: [1.5]\n"):
            self.profile.write_text(broken)
            self.out = self.priv / "out3"
            rc, out = self.go("--company", "Example Holdings", respond=wd_paged(1))
            self.assertEqual((rc, self.calls), (2, []), broken)
        self.profile.write_text('role_criteria:\n  level_avoid_words: ["no", Apprentice]\n')      # quoted, it is a word
        self.assertEqual(self.go("--company", "Example Holdings", "--dry-run")[0], 0)

    def test_a_profile_path_that_was_typed_and_is_not_there_is_refused(self):
        for dry in ([], ["--dry-run"]):
            rc, out = self.go("--company", "Example Holdings", "--profile", str(self.priv / "profil.yml"), *dry,
                              profile=False, respond=wd_paged(1))
            self.assertEqual((rc, self.calls), (2, []))
            self.assertIn("--profile", out)
            self.assertIn("does not exist", out)
        self.assertFalse(self.out.exists())

    def test_a_level_word_is_a_whole_word_in_any_alphabet(self):
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", respond=self.titles(
            ("Apprentice\u00e9 Engineer", "Remote"), ("apprentice Engineer", "Remote"), ("Pre-Apprentice Engineer", "Remote")))
        e = self.report()["employers"][0]
        self.assertEqual((e["dropped_level"], e["kept"]), (2, 1))                  # the accented word is another word
        dropped = json.loads((self.out / "harvest_dropped.json").read_text())
        self.assertEqual({d["matched"].lower() for d in dropped}, {"apprentice"})

    def test_two_positions_under_one_requisition_number_are_each_judged_by_place(self):
        row = {"company": "Example Holdings", "host": "careers.example.com", "board_id": "example.com", "site": ""}
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [{**row, "system": "eightfold", "location_filter": "Example City"}])
        body = json.dumps({"data": {"count": 3, "positions": [
            {"id": 1, "displayJobId": "EX-42", "name": "Example Developer", "location": "Elsewhere"},
            {"id": 2, "displayJobId": "EX-42", "name": "Example Developer", "location": "Example City"},
            {"id": 3, "displayJobId": "EX-42", "name": "Example Developer", "location": "Example City"}]}})
        self.go("--company", "Example Holdings", "--notes", str(self.notes), system="eightfold", respond=lambda url, b: (200, body, url))
        e = self.report()["employers"][0]
        # two terms return the same three rows: the one in the wrong place is dropped ONCE, the first in the
        # right place is kept, and its twin there is a duplicate of it
        self.assertEqual((e["dropped_location"], e["kept"], e["listings_seen"], e["duplicates"]), (1, 1, 2, 4))
        self.assertEqual([(r["job_id"], r["location"], r["fetch_key"]) for r in self.records()], [("EX-42", "Example City", "2")])

    def test_a_boards_own_terms_replace_the_terms_file(self):
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            {"company": "example holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
             "site": "Careers", "terms": "board term one | board term two"},
            {"company": "Second Example", "system": "eightfold", "host": "second.wd1.myworkdayjobs.com", "board_id": "second",
             "site": "Careers", "terms": "another system's term"}])
        self.go("--company", "Example Holdings", "--company", "Second Example", "--notes", str(self.notes), respond=wd_paged(1))
        first, second = self.report()["employers"]
        self.assertEqual((first["queries_run"], first["terms_from"]), (["board term one", "board term two"], "notes"))
        self.assertEqual((second["queries_run"], second["terms_from"]), (["example query", "second query"], "terms file"))
        self.assertEqual([b["searchText"] for _, b in self.calls], ["board term one", "board term two", "example query", "second query"])

    def test_a_location_filter_keeps_matching_listings_and_those_with_no_location(self):
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
             "site": "Careers", "location_filter": "remote|Example City"}])
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=self.titles(
            ("A", "Remote, Exampleland"), ("B", "example city"), ("C", "Elsewhere"), ("D", "")))
        e = self.report()["employers"][0]
        self.assertEqual((e["kept"], e["dropped_location"], e["location_unknown"]), (3, 1, 1))
        self.assertEqual(sorted(r["title"] for r in self.records()), ["A", "B", "D"])

    def test_an_empty_terms_set_is_refused_and_a_whole_board_needs_all(self):
        self.terms.write_text("# nothing but comments\n\n")
        rc, out = self.go("--company", "Example Holdings", respond=wd_paged(1))
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("--all", out)
        rc, out = self.go("--company", "Example Holdings", terms=False, respond=wd_paged(1))
        self.assertEqual((rc, self.calls), (2, []))
        rc, out = self.go("--company", "Example Holdings", "--all", respond=wd_paged(1))        # --all AND --terms
        self.assertEqual((rc, self.calls), (2, []))
        rc, out = self.go("--company", "Example Holdings", "--all", "--max-pages", "2", terms=False, respond=wd_paged(500))
        e = self.report()["employers"][0]
        self.assertEqual((rc, [b["searchText"] for _, b in self.calls], e["terms_from"], e["pages"]), (0, ["", ""], "--all", 2))
        self.assertIn("lower bound", e["notes"][0])

    def test_a_term_a_system_cannot_carry_is_refused_before_any_request(self):
        common.write_rows(self.data / "ats" / "oracle.csv", [common.blank_row(  # leak-scan: allow
            company="Example Holdings", source="list_one", host="example.fa.example.com", board_id="CX_1", browserless="yes",
            verdict_source="probe", job_fetch_ok="yes", board_status="live", status_on=TODAY, last_checked=TODAY)])
        self.terms.write_text("one, two\n")
        rc, out = self.go("--company", "Example Holdings", system="oracle")  # leak-scan: allow
        self.assertEqual((rc, self.calls), (2, []))
        self.terms.write_text("x" * 121 + "\n")
        self.assertEqual(self.go("--company", "Example Holdings")[0], 2)


class NotesWriteBack(Fixture):
    def test_a_missing_row_is_created_and_an_existing_one_keeps_its_other_columns(self):
        rc, _ = self.go("--company", "Example Holdings", "--notes", str(self.notes), "--sweep-id", "workday-map-2026-01-05", respond=wd_paged(3))
        raw = self.notes.read_bytes()
        self.assertEqual(raw.count(b"\r\n"), 2)
        self.assertEqual(raw.split(b"\r\n")[0].decode(), ",".join(harvest.NOTES_FIELDS))
        row = csv_rows(self.notes)[0]
        self.assertEqual(row, {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com",
                               "board_id": "example", "site": "Careers", "terms": "", "location_filter": "", "quirks": "",
                               "last_swept": TODAY, "sweep_id": "workday-map-2026-01-05", "listings_seen": "3", "listings_kept": "",
                               "updated_on": TODAY})
        rows = csv_rows(self.notes)
        rows[0].update(terms="board term", location_filter="Remote|Example City", quirks="a quirk, with a comma\nand a second line",
                       listings_kept="2", last_swept="2026-01-01", updated_on="2026-01-01")
        # the SAME ids under another system, and FIRST in the file: it must be neither read nor stamped
        other = {**rows[0], "system": "eightfold", "terms": "another system's term", "location_filter": "Nowhere",
                 "quirks": "another system's row", "listings_kept": "9"}
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [other, rows[0]])
        self.out = self.priv / "out2"
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(7))
        untouched, first = csv_rows(self.notes)
        self.assertEqual(untouched, other)
        self.assertEqual(self.report()["employers"][0]["queries_run"], ["board term"])
        self.assertEqual((first["terms"], first["location_filter"], first["quirks"]),
                         ("board term", "Remote|Example City", "a quirk, with a comma\nand a second line"))
        # a new stamp with no --sweep-id: the old id and the old kept figure described the sweep before, so both go
        self.assertEqual((first["sweep_id"], first["listings_kept"]), ("", ""))
        self.assertEqual((first["last_swept"], first["listings_seen"], first["updated_on"]), (TODAY, "7", TODAY))
        self.assertEqual(sorted(harvest.NOTES_WRITES), ["last_swept", "listings_kept", "listings_seen", "sweep_id", "updated_on"])
        self.assertEqual([p.name for p in self.priv.glob("*.tmp")], [])
        self.assertEqual(self.report()["notes_stamped"], 1)

    def test_an_edit_made_to_the_notes_while_the_run_is_in_flight_is_kept(self):
        base = {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
                "site": "Careers", "quirks": "before"}
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [base, {**base, "company": "Second Example", "host": "second.wd1.myworkdayjobs.com",
                                                                    "board_id": "second"}])
        edited = {"done": False}

        def respond(url, body):
            if not edited["done"]:                               # while the first board is being asked: a person edits two
                edited["done"] = True                            # columns, and another system's harvest stamps its own row
                rows = csv_rows(self.notes)
                rows[0].update(quirks="edited while the run was in flight", terms="a term added meanwhile")
                rows.append({**base, "system": "eightfold", "host": "careers.example.com", "last_swept": TODAY, "sweep_id": "eightfold-map-x",
                             "listings_seen": "4"})
                harvest.write_notes(self.notes, harvest.NOTES_FIELDS, rows)
            return wd_paged(2)(url, body)
        self.go("--company", "Example Holdings", "--company", "Second Example", "--notes", str(self.notes), "--sweep-id", "s1", respond=respond)
        first, second, other = csv_rows(self.notes)
        self.assertEqual((first["quirks"], first["terms"], first["sweep_id"], first["listings_seen"]),
                         ("edited while the run was in flight", "a term added meanwhile", "s1", "2"))
        self.assertEqual((second["sweep_id"], second["quirks"]), ("s1", "before"))
        self.assertEqual((other["system"], other["sweep_id"], other["listings_seen"]), ("eightfold", "eightfold-map-x", "4"))
        self.assertTrue((self.priv / ".lock").exists())           # each stamp was made under the notes folder's lock

    def test_each_board_is_stamped_as_it_finishes_and_one_that_never_answered_is_not(self):
        def respond(url, body):
            if "second.wd1" in url:
                self.assertEqual(csv_rows(self.notes)[0]["listings_seen"], "3")      # the first board is already stamped
                return 503, "", url
            return wd_paged(3)(url, body)
        self.go("--company", "Example Holdings", "--company", "Second Example", "--notes", str(self.notes), respond=respond)
        self.assertEqual([r["company"] for r in csv_rows(self.notes)], ["Example Holdings"])

    def test_a_notes_file_with_other_columns_is_refused_before_any_request(self):
        self.notes.write_text("company,terms\r\nExample Holdings,x\r\n")
        rc, out = self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(1))
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("CONTRACT", out)
        self.assertEqual(self.go("--company", "Example Holdings", "--sweep-id", "bad id!", respond=wd_paged(1))[0], 2)

    def test_a_ragged_notes_row_is_refused_and_a_byte_order_mark_is_kept(self):
        head = ",".join(harvest.NOTES_FIELDS)
        for ragged in ("Example Holdings,workday\r\n", "Example Holdings,workday,h,b,s,,,,,,,,,one cell too many\r\n"):
            self.notes.write_text(head + "\r\n" + ragged)
            before = self.notes.read_bytes()
            rc, out = self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(1))
            self.assertEqual((rc, self.calls, self.notes.read_bytes()), (2, [], before))
            self.assertIn("ragged row", out)
        self.notes.write_bytes(b"\xef\xbb\xbf" + head.encode() + b"\r\n")
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(1))
        self.assertTrue(self.notes.read_bytes().startswith(b"\xef\xbb\xbf" + head.encode()))
        self.assertEqual(len(csv_rows(self.notes)), 1)


class WrittenAsItGoes(Fixture):
    def test_an_interrupt_keeps_every_board_that_finished(self):
        def respond(url, body):
            if "second.wd1" in url:
                raise KeyboardInterrupt
            return wd_paged(3)(url, body)
        with self.assertRaises(KeyboardInterrupt):
            self.go("--company", "Example Holdings", "--company", "Second Example", "--notes", str(self.notes), respond=respond)
        rep = self.report()
        self.assertEqual((rep["complete"], rep["boards_planned"], rep["boards_done"], rep["totals"]["kept"]), (False, 2, 1, 3))
        self.assertEqual(len(self.records()), 3)
        self.assertEqual(json.loads((self.out / "harvest_dropped.json").read_text()), [])
        self.assertEqual(csv_rows(self.notes)[0]["listings_seen"], "3")
        self.assertEqual([p.name for p in self.out.glob("*.tmp")], [])
        rc, out = self.go("--company", "Example Holdings", respond=wd_paged(1))          # the folder is spent, and says why
        self.assertEqual(rc, 2)
        self.assertIn("complete: false", out)

    def test_a_finished_run_says_it_is_complete(self):
        self.go("--company", "Example Holdings", "--company", "Second Example", respond=wd_paged(1))
        rep = self.report()
        self.assertEqual((rep["complete"], rep["boards_planned"], rep["boards_done"]), (True, 2, 2))

    def test_a_run_with_nothing_to_search_exits_2_writes_nothing_and_leaves_the_folder_usable(self):
        for names in (["--company", "Nobody Known"], ["--company", "Old Check Co", "--company", "Retired Works"]):
            for dry in ([], ["--dry-run"]):
                rc, out = self.go(*names, "--notes", str(self.notes), *dry, respond=wd_paged(1))
                self.assertEqual((rc, self.calls), (2, []), names)
                self.assertIn("nothing to search", out)
                self.assertFalse(self.out.exists())
                self.assertFalse(self.notes.exists())
        rc, _ = self.go("--company", "Example Holdings", respond=wd_paged(1))            # the same --out, now with a real pick
        self.assertEqual((rc, len(self.records())), (0, 1))

    def test_screened_is_every_listing_seen_before_any_drop(self):
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
             "site": "Careers", "location_filter": "Remote"}])
        body = json.dumps({"total": 3, "jobPostings": [
            {"title": t, "externalPath": f"/job/x/role_R-{i}", "locationsText": loc}
            for i, (t, loc) in enumerate((("Example Engineer", "Remote"), ("Apprentice Engineer", "Remote"), ("Example Analyst", "Elsewhere")))]})
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=lambda url, b: (200, body, url))
        totals = self.report()["totals"]
        self.assertEqual((totals["screened"], totals["listings_seen"], totals["kept"], totals["dropped_level"], totals["dropped_location"]),
                         (3, 3, 1, 1, 1))

    def test_a_record_carries_the_harvest_row_of_the_agent_contract(self):
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", respond=wd_paged(1))
        got = self.records()[0]
        self.assertEqual(list(got), list(harvest.RECORD_FIELDS))
        self.assertEqual(harvest.RECORD_FIELDS[:8], ("company", "role", "url", "comp", "location", "remote", "posted", "live"))
        contract = (HERE.parent / "skills" / "agent-contracts.md").read_text(encoding="utf-8")
        self.assertIn('{ "rows": [ {company, role, url, comp, location, remote, posted, live} ]', contract)
        self.assertEqual((got["role"], got["title"], got["comp"], got["remote"], got["live"]),
                         ("Example Engineer 0", "Example Engineer 0", "", "unknown", "unknown"))
        self.assertEqual((got["board_id"], got["site"], got["fetch_key"]), ("example", "Careers", "/job/Remote/Example-Engineer-0_R-1000"))


class TheEndOfTheResults(Fixture):
    def setUp(self):
        super().setUp()
        self.terms.write_text("example query\n")

    def test_a_total_that_vanishes_after_the_first_page_does_not_end_the_pull(self):
        def respond(url, body):                                   # 95 rows; only the first page says so
            start = body["offset"]
            page = json.loads(wd_page(95, start, max(0, min(20, 95 - start))))
            if start:
                page["total"] = 0
            return 200, json.dumps(page), url
        self.go("--company", "Example Holdings", "--max-pages", "10", respond=respond)
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"], e["truncated"]), (5, 95, []))      # read to the short last page
        self.out = self.priv / "out2"
        self.calls.clear()
        self.go("--company", "Example Holdings", "--max-pages", "2", respond=respond)
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"]), (2, 40))
        self.assertIn("stopped at --max-pages 2 with 40 of 95 rows read", e["truncated"][0])      # and never silently

    def test_a_total_is_not_the_end_and_a_short_page_is(self):
        self.go("--company", "Example Holdings", respond=wd_paged(40))       # two full pages: only an empty third page ends it
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"], e["truncated"]), (3, 40, []))
        self.out = self.priv / "out2"
        self.calls.clear()
        self.go("--company", "Example Holdings", respond=lambda url, body: (200, wd_page(400, body["offset"], 5), url))
        e = self.report()["employers"][0]
        self.assertEqual(len(self.calls), 1)                                 # a short page ends the term
        self.assertIn("the results ended at 5 row(s) though the board reported 400", e["truncated"][0])

    def test_rows_stop_at_a_systems_offset_limit(self):
        cap = adapters.CAPABILITIES["workday"]
        self.addCleanup(cap.__setitem__, "max_offset", cap["max_offset"])
        cap["max_offset"] = 40
        self.go("--company", "Example Holdings", "--max-pages", "9", respond=wd_paged(500))
        e = self.report()["employers"][0]
        self.assertEqual(len(self.calls), 2)
        self.assertIn("rows stop at offset 40 on this system", e["truncated"][0])

    def test_a_redirect_the_http_layer_refused_is_the_board_issue(self):
        for status, final, saw in ((302, "https://other.vendor.example/moved", "search is redirected to other.vendor.example"),
                                   (301, "http://example.wd5.myworkdayjobs.com/x", "search is redirected to plain http on the same host"),
                                   (200, "http://example.wd5.myworkdayjobs.com/x", "search is redirected to plain http on the same host")):
            self.out = self.priv / f"redir{status}{len(final)}"
            self.calls.clear()
            self.go("--company", "Example Holdings", respond=lambda url, body: (status, wd_page(3, 0, 3) if status == 200 else "", final))
            rep = self.report()
            self.assertEqual((len(self.calls), [i["kind"] for i in rep["board_issues"]], rep["board_issues"][0]["seen"]),
                             (1, ["redirected"], saw))
            self.assertEqual(self.records(), [])


class WhatTheToolWritesForAPublicFile(Fixture):
    def test_every_detail_the_harvester_generates_passes_the_personal_text_check(self):
        hosts = ("me.example.com", "me-careers.example.com", "my.vendor.example", "community.vendor.example",
                 "we.example.com", "jobs-555-123-4567.example.com", "i.example.com")  # leak-scan: allow
        details = []
        for n, host in enumerate(hosts):
            self.out = self.priv / f"detail{n}"
            self.go("--company", "Example Holdings", respond=lambda url, body: (200, wd_page(1, 0, 1), f"https://{host}/x"))
            details.append(self.report()["board_issues"][0]["then"])
        for status in (404, 410):
            self.out = self.priv / f"detail{status}"
            self.go("--company", "Example Holdings", respond=lambda url, body: (status, "", url))
            details.append(self.report()["board_issues"][0]["then"])
        import shlex
        for command in details:
            parts = shlex.split(command)
            detail = parts[parts.index("--detail") + 1]
            self.assertEqual(common.personal(detail), "", detail)
        self.assertIn("--detail 'search redirects to me.example.com'", details[0])
        self.assertIn("--detail 'search redirects to another host'", details[5])      # a host shaped like a phone number
        self.assertEqual(harvest.public_detail("pay is $90 an hour", "x"), "x")  # leak-scan: allow

    def test_site_facts_are_not_mistaken_for_an_author_and_an_author_still_is(self):
        fine = ("nav label 'My applications' leads to the sign-in page", 'the list page is titled "My list"', "tab reads 'My interviews'",
                "hero reads 'We believe in people' and 'We think big'", "empty state reads 'We found 0 jobs'",
                'empty state reads "We could not find any jobs"', "Phase I completed listings head the board",
                "search redirects to me.example.com", "search redirects to me-careers.example.com",
                "the employer's board lists the recruiters' page")
        for text in fine:
            self.assertEqual(common.personal(text), "", text)
        self.assertEqual(common.personal("https://careers.example.com/jobs/555-123-4567", kind="id"), "")  # leak-scan: allow
        caught = {"it was sent to me": "first-person text", "sent it to me.": "first-person text",
                  "I 'applied' here last week": "first-person text", "My recruiter sent the link": "first-person text",
                  "I completed the form and it answered": "first-person text", "we found the board had moved": "first-person text",
                  "call 555-123-4567": "a phone number", "the label reads 'write to someone@example.com'": "a contact address",
                  "careers page https://careers.example.com/jobs/555-123-4567": "a phone number"}  # leak-scan: allow
        for text, why in caught.items():
            self.assertEqual(common.personal(text), why, text)


class TheBoundaryAndTheCommandLine(Fixture):
    def test_paths_inside_the_public_repository_are_refused(self):
        # `self.root` stands in for the repository (stand_in_repo): were the guard to regress, the
        # files would land in that temp folder, never in the real tree
        public = self.root / "framework" / "ats_boards"
        link = self.priv / "looks_private"
        os.symlink(public, link)
        targets = [public / "should_not_exist", self.root / "should_not_exist",          # in the public half
                   link / "should_not_exist",                                            # through a symlink kept under private/
                   self.priv / ".." / "framework" / "ats_boards" / "should_not_exist"]   # through .. out of private/
        for target in targets:
            for name in ("--out", "--terms", "--notes", "--employers"):
                args = ["--company", "Example Holdings", name, str(target)]
                if name in ("--out", "--terms"):                  # the fixture already passes these: replace, do not repeat
                    argv = ["x", "workday", "--data", str(self.data), "--profile", str(self.profile),
                            "--out", str(target if name == "--out" else self.out),
                            "--terms", str(target if name == "--terms" else self.terms), "--company", "Example Holdings"]
                    harvest.call = lambda *a, **k: self.calls.append(a) or (503, "", "u")
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        rc = harvest.main(argv)
                    out = buf.getvalue()
                else:
                    rc, out = self.go(*args, respond=wd_paged(1))
                self.assertEqual((rc, self.calls), (2, []), (name, target))
                self.assertIn("PUBLIC", out, name)
                self.assertFalse(target.exists(), name)
        self.assertEqual(sorted(p.name for p in public.iterdir()), [])
        self.assertTrue(common.in_public_repo(self.root / "framework" / "scripts" / "x.csv"))
        self.assertTrue(common.in_public_repo(self.root))
        self.assertTrue(common.in_public_repo(self.root / "results.json"))
        self.assertFalse(common.in_public_repo(self.priv / "temp" / "x"))
        self.assertFalse(common.in_public_repo(self.priv))
        # only the repository's own private/ is private: a folder of that name deeper in the public half is not
        self.assertTrue(common.in_public_repo(self.root / "framework" / "private" / "x"))
        self.assertFalse(common.in_public_repo(Path(tempfile.mkdtemp()) / "x"))           # outside the repository altogether
        # the real root is what the scripts use when no test stands in for it
        self.assertEqual(Path(common.__file__).resolve().parent.parent.parent, HERE.parent.parent)

    def test_a_dry_run_makes_no_request_and_writes_nothing(self):
        before = snapshot(self.root)
        rc, out = self.go("--company", "Example Holdings", "--company", "Old Check Co", "--company", "Nobody Known",
                          "--notes", str(self.notes), "--dry-run", "--max-pages", "4", respond=wd_paged(3))
        self.assertEqual((rc, self.calls, snapshot(self.root)), (0, [], before))
        self.assertIn("would search Example Holdings (workday example.wd5.myworkdayjobs.com): 2 term(s) from the terms file, at most 9 request(s)", out)
        self.assertIn("term: example query", out)
        self.assertIn("at most 9 request(s) in all", out)       # 2 terms x 4 pages, and the one re-ask a 429 can cost
        self.assertIn("skipped Old Check Co", out)
        self.assertIn("--only 'Old Check Co'", out)
        self.assertIn("'Nobody Known'", out)
        self.assertIn("no request was made", out)

    def test_help_prints_the_usage_and_unknown_options_are_refused(self):
        for flag in ("-h", "--help"):
            for args in ([flag], ["--company", "Example Holdings", flag]):
                rc, out = self.go(*args, respond=wd_paged(1))
                self.assertEqual((rc, out.strip()), (0, harvest.__doc__.strip()))
        for bad in (["--bogus"], ["--dry-runn"], ["-x"], ["--company"], ["--company="], ["--out", "elsewhere"], ["extra"]):
            rc, out = self.go("--company", "Example Holdings", *bad, respond=wd_paged(1))
            self.assertEqual(rc, 2, bad)
        rc, out = self.go(respond=wd_paged(1))                    # no employer named
        self.assertEqual(rc, 2)
        self.assertIn("owner picks", out)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.out.exists())

    def test_a_folder_that_already_holds_a_harvest_is_refused(self):
        self.go("--company", "Example Holdings", respond=wd_paged(1))
        first = (self.out / "harvest.json").read_bytes()
        self.calls.clear()
        rc, out = self.go("--company", "Example Holdings", respond=wd_paged(4))
        self.assertEqual((rc, self.calls, (self.out / "harvest.json").read_bytes()), (2, [], first))

    def test_rows_that_must_not_be_asked_are_skipped_with_what_to_do(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        live = dict(source="list_one", board_id="t", site="Careers", browserless="yes", verdict_source="probe",
                    job_fetch_ok="yes", board_status="live", status_on=TODAY, last_checked=TODAY)
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows += [common.blank_row(**{**live, "company": "Undated Co", "host": "undated.wd1.myworkdayjobs.com", "last_checked": ""}),
                 common.blank_row(**{**live, "company": "Future Co", "host": "future.wd1.myworkdayjobs.com", "last_checked": tomorrow}),
                 common.blank_row(**{**live, "company": "No Site Co", "host": "nosite.wd1.myworkdayjobs.com", "site": ""}),
                 common.blank_row(**{**live, "company": "Address Co", "host": "10.0.0.1"}),
                 common.blank_row(**{**live, "company": "Path Co", "host": "h.example.com/x"})]
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        names = ("Undated Co", "Future Co", "No Site Co", "Address Co", "Path Co")
        rc, out = self.go(*[x for n in names for x in ("--company", n)], "--company", "Example Holdings", respond=wd_paged(1))
        rep = self.report()
        why = {s["company"]: s for s in rep["skipped"]}
        self.assertEqual(([e["company"] for e in rep["employers"]], sorted(why)), (["Example Holdings"], sorted(names)))
        self.assertTrue(all("example.wd5" in url for url, _ in self.calls), self.calls)
        self.assertIn("has no usable date", why["Undated Co"]["reason"])
        self.assertIn("has no usable date", why["Future Co"]["reason"])
        self.assertIn("--only 'Future Co'", why["Future Co"]["recheck"])
        self.assertEqual(why["No Site Co"]["reason"], "no site recorded")
        self.assertIn("ats_mark.py (corrected)", why["No Site Co"]["next"])
        self.assertEqual((why["Address Co"]["reason"], why["Path Co"]["reason"]), ("host is not a plain hostname",) * 2)

    def test_list_prints_the_candidates_and_asks_nobody(self):
        before = snapshot(self.root)
        rc, out = self.run_list("--data", str(self.data))
        self.assertEqual((rc, self.calls, snapshot(self.root)), (0, [], before))
        for name in ("Example Holdings | example.wd5.myworkdayjobs.com | Careers | " + TODAY, "Second Example", "Excluded Example Group"):
            self.assertIn(name, out)
        self.assertIn("Old Check Co | old.wd1.myworkdayjobs.com | Careers | " + OLD + " |    (not checked within 30 days", out)
        for name in ("Refusing Co", "Partial Co", "Retired Works"):
            self.assertNotIn(name, out)
        self.assertIn("4 row(s)", out)
        self.assertEqual(self.run_list("--data", str(self.data), "--out", str(self.out))[0], 2)
        self.assertEqual(self.run_list("--data", str(self.data), "--company", "Example Holdings")[0], 2)

    def run_list(self, *args):
        harvest.call = lambda *a, **k: self.calls.append(a) or (503, "", "u")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = harvest.main(["x", "workday", "--list", *args])
        return rc, out.getvalue()

    def test_the_plan_for_a_system_with_unproven_paging_says_what_will_really_happen(self):
        common.write_rows(self.data / "ats" / "amazon-jobs.csv", [common.blank_row(
            company="Example Holdings", source="list_one", host="www.amazon.jobs", browserless="yes", verdict_source="probe",
            job_fetch_ok="yes", board_status="live", status_on=TODAY, last_checked=TODAY)])
        rc, out = self.go("--company", "Example Holdings", "--max-pages", "5", "--dry-run", system="amazon-jobs")
        self.assertEqual((rc, self.calls), (0, []))
        self.assertIn("at most 1 page(s) per term; at most 3 request(s) in all", out)      # 2 terms x 1 page + the re-ask
        self.assertIn("NOTE: keyword search is unproven for this system", out)
        self.assertIn("NOTE: no paging parameter is proven for this system: the first page of each term only", out)
        jobs = json.dumps({"hits": 400, "jobs": [{"job_path": f"/en/jobs/{i}/x", "title": "Example"} for i in range(25)]})
        self.go("--company", "Example Holdings", "--max-pages", "5", system="amazon-jobs", respond=lambda url, body: (200, jobs, url))
        self.assertLessEqual(len(self.calls), 3)

    def test_a_pick_not_checked_today_comes_with_the_sweeps_probe_command(self):
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows[1]["last_checked"] = (date.today() - timedelta(days=3)).isoformat()
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        rc, out = self.go("--company", "Example Holdings", "--company", "Second Example", "--dry-run")
        self.assertIn(f"last checked 3 day(s) ago; the sweep's probe step for it is: python3 framework/scripts/ats_probe.py "
                      f"{self.data}/ats/workday.csv --only 'Second Example'", out)
        self.assertEqual(out.count("the sweep's probe step"), 1)

    def test_name_equals_value_works(self):
        rc, _ = self.go("--company=Example Holdings", "--max-pages=1", "--delay=2", respond=wd_paged(1))
        self.assertEqual((rc, self.report()["max_pages"]), (0, 1))


class ChoosingByLastSweep(Fixture):
    """--list sorted by last sweep, --oldest N and --source: the owner choosing by rule, never every row."""
    LIVE = dict(source="list_one", board_id="t", site="Careers", browserless="yes", verdict_source="probe",
                job_fetch_ok="yes", board_status="live", status_on=TODAY, last_checked=TODAY)

    def add_rows(self, *rows):
        fields, old = common.read_rows(self.data / "ats" / "workday.csv")
        common.write_rows(self.data / "ats" / "workday.csv", old + [common.blank_row(**{**self.LIVE, **r}) for r in rows])

    def note(self, company, host, board_id="t", site="Careers", system="workday", **more):
        return {**{f: "" for f in harvest.NOTES_FIELDS}, "company": company, "system": system, "host": host,
                "board_id": board_id, "site": site, **more}

    def run_list(self, *args):
        harvest.call = lambda *a, **k: self.calls.append(a) or (503, "", "u")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = harvest.main(["x", "workday", "--list", "--data", str(self.data), *args])
        return rc, out.getvalue()

    def chosen(self, out):
        return re.findall(r"^    \d+\. (.+?) \(.*\): last swept (\S+)$", out, re.M)

    def default_notes(self):
        return self.priv / "data" / "ats_boards" / "board_notes.csv"

    def test_never_swept_comes_first_then_the_oldest_and_ties_go_by_name(self):
        self.add_rows({"company": "Gamma Example", "host": "gamma.wd1.myworkdayjobs.com"},
                      {"company": "Beta Example", "host": "beta.wd1.myworkdayjobs.com"},
                      {"company": "Alpha Example", "host": "alpha.wd1.myworkdayjobs.com"})
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            self.note("Second Example", "second.wd1.myworkdayjobs.com", board_id="second", last_swept="2026-01-05", listings_seen="12"),
            self.note("Gamma Example", "gamma.wd1.myworkdayjobs.com", last_swept="2026-01-02", listings_seen="4"),
            self.note("Beta Example", "beta.wd1.myworkdayjobs.com", last_swept="2026-01-02", listings_seen="7"),
            self.note("Alpha Example", "alpha.wd1.myworkdayjobs.com", last_swept="", listings_seen="99", terms="example query"),  # a row, never swept
            # the same ids under ANOTHER system say nothing about this one
            self.note("Example Holdings", "example.wd5.myworkdayjobs.com", board_id="example", system="eightfold", last_swept="2026-01-09")])
        before = snapshot(self.root)
        rc, out = self.go("--oldest", "3", "--notes", str(self.notes), "--dry-run", respond=wd_paged(3))
        self.assertEqual((rc, self.calls, snapshot(self.root)), (0, [], before))
        # no notes row and a blank last_swept are both NEVER, and never sorts by name; then the oldest date
        self.assertEqual(self.chosen(out), [("Alpha Example", "never"), ("Example Holdings", "never"), ("Beta Example", "2026-01-02")])
        self.assertIn("chosen by rule, --oldest 3:", out)
        self.assertIn("would search Beta Example", out)
        self.assertNotIn("would search Gamma Example", out)
        rc, out = self.go("--oldest", "5", "--notes", str(self.notes), "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)],
                         ["Alpha Example", "Example Holdings", "Beta Example", "Gamma Example", "Second Example"])
        # --list is the same order, with each board's own figures, and the stale row in its place (never swept)
        rc, out = self.run_list("--notes", str(self.notes))
        lines = [l.strip() for l in out.splitlines() if " | " in l][1:]
        self.assertEqual([l.split(" | ")[2] for l in lines], ["Alpha Example", "Example Holdings", "Excluded Example Group", "Old Check Co",
                                                             "Beta Example", "Gamma Example", "Second Example"])
        self.assertEqual([l.split(" | ")[:2] for l in lines][-3:], [["2026-01-02", "7"], ["2026-01-02", "4"], ["2026-01-05", "12"]])
        self.assertEqual(lines[0].split(" | ")[:2], ["never", ""])           # a figure beside no sweep date describes nothing
        self.assertEqual((rc, self.calls, snapshot(self.root)), (0, [], before))

    def test_a_date_that_is_not_a_date_is_never(self):
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            self.note("Example Holdings", "example.wd5.myworkdayjobs.com", board_id="example", last_swept="2026-01-05"),
            self.note("Second Example", "second.wd1.myworkdayjobs.com", board_id="second", last_swept="last week")])
        rc, out = self.go("--oldest", "1", "--notes", str(self.notes), "--dry-run")
        self.assertEqual(self.chosen(out), [("Second Example", "never")])

    def test_the_count_is_required_and_bounded_and_the_rule_excludes_naming(self):
        for bad in (["--oldest"], ["--oldest", "--dry-run"], ["--oldest="], ["--oldest", "0"], ["--oldest", "51"], ["--oldest", "-1"],
                    ["--oldest", "2.5"], ["--oldest", "all"], ["--oldest", "3", "--oldest", "4"]):
            rc, out = self.go(*bad, "--notes", str(self.notes), respond=wd_paged(1))
            self.assertEqual((rc, self.calls), (2, []), bad)
            self.assertFalse(self.out.exists(), bad)
        self.assertIn("--oldest needs a value", self.go("--oldest", "--dry-run")[1])           # no default: a bare --oldest is refused
        self.assertIn("from 1 to 50", self.go("--oldest", "51")[1])
        employers = self.priv / "employers.txt"
        employers.write_text("Example Holdings\n")
        for naming in (["--company", "Example Holdings"], ["--employers", str(employers)]):
            rc, out = self.go("--oldest", "2", *naming, respond=wd_paged(1))
            self.assertEqual((rc, self.calls), (2, []), naming)
            self.assertIn("not both", out)
        self.assertEqual(self.go("--oldest", "50", "--notes", str(self.notes), "--dry-run")[0], 0)   # the top of the range is allowed
        self.assertEqual(self.go("--oldest", "1", "--notes", str(self.notes), "--dry-run")[0], 0)
        self.assertEqual(self.run_list("--oldest", "2")[0], 2)                                       # --list lists; it does not choose
        self.assertEqual(self.calls, [])

    def test_an_excluded_employer_is_left_out_before_counting(self):
        # by name the three fresh boards are Example Holdings, Excluded Example Group, Second Example
        rc, out = self.go("--oldest", "2", "--notes", str(self.notes), "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings", "Second Example"])
        self.assertIn("2 could have been chosen, 1 excluded employer(s) left out before counting", out)
        self.assertNotIn("would search Excluded Example Group", out)
        rc, out = self.go("--oldest", "2", "--notes", str(self.notes), respond=wd_paged(3))
        rep = self.report()
        self.assertEqual([e["company"] for e in rep["employers"]], ["Example Holdings", "Second Example"])
        self.assertEqual((rep["selection"]["excluded_before_counting"], rep["totals"]["excluded_employers"]), (1, 1))
        self.assertFalse([u for u, _ in self.calls if "excluded." in u])
        # without the rule in the profile the same board takes its place in the count
        self.profile.write_text("role_criteria:\n  level_avoid_words: [Apprentice]\n")
        self.out = self.priv / "out2"
        self.notes.unlink()
        rc, out = self.go("--oldest", "2", "--notes", str(self.notes), "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings", "Excluded Example Group"])

    def test_a_stale_board_is_not_chosen_and_the_plan_says_how_to_refresh_it(self):
        rc, out = self.go("--oldest", "4", "--notes", str(self.notes), "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings", "Second Example"])
        self.assertIn("(only 2 could be chosen)", out)
        self.assertIn("NOT CONSIDERED: 1 searchable board(s) whose last_checked is past --max-age-days 30", out)
        self.assertIn(f"python3 framework/scripts/ats_probe.py {self.data}/ats/workday.csv ", out)
        self.assertIn(f"would have been chosen first: Old Check Co (last swept never): python3 framework/scripts/ats_probe.py "
                      f"{self.data}/ats/workday.csv --only 'Old Check Co'", out)
        self.assertNotIn("would search Old Check Co", out)
        self.assertEqual(self.calls, [])
        # a stale board that would NOT have been chosen anyway is counted and not named
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [self.note("Old Check Co", "old.wd1.myworkdayjobs.com", last_swept="2026-01-05")])
        rc, out = self.go("--oldest", "1", "--notes", str(self.notes), "--dry-run")
        self.assertIn("NOT CONSIDERED: 1 searchable board(s)", out)
        self.assertNotIn("would have been chosen first", out)
        # a longer limit lets it in, and then nothing is left out
        rc, out = self.go("--oldest", "4", "--notes", str(self.notes), "--max-age-days", "365", "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings", "Second Example", "Old Check Co"])
        self.assertNotIn("NOT CONSIDERED", out)
        # a board a script may not search is never a candidate, whatever its dates
        for name in ("Refusing Co", "Partial Co", "Retired Works"):
            self.assertNotIn(name, out)

    def test_a_source_narrows_the_list_and_the_rule_and_an_unknown_one_is_refused(self):
        self.add_rows({"company": "Other List Co", "host": "other.wd1.myworkdayjobs.com", "source": "list_two"},
                      {"company": "Another Listed Co", "host": "another.wd1.myworkdayjobs.com", "source": "list_two"})
        rc, out = self.go("--oldest", "5", "--source", "list_two", "--notes", str(self.notes), "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)], ["Another Listed Co", "Other List Co"])
        self.assertIn("--oldest 5 --source list_two", out)
        rc, out = self.run_list("--source", "list_two")
        self.assertEqual((rc, out.count(".myworkdayjobs.com")), (0, 2))
        self.assertIn("source list_two", out)
        self.assertNotIn("Example Holdings", out)
        for run in (lambda: self.go("--oldest", "2", "--source", "list_nine", respond=wd_paged(1)), lambda: self.run_list("--source", "list_nine")):
            rc, out = run()
            self.assertEqual((rc, self.calls), (2, []))
            self.assertIn("'list_nine'", out)
            self.assertIn("are: list_one, list_two", out)
        rc, out = self.go("--company", "Example Holdings", "--source", "list_one", respond=wd_paged(1))   # a named run has no use for it
        self.assertEqual((rc, self.calls), (2, []))
        self.assertFalse(self.out.exists())

    def test_two_boards_of_one_employer_on_one_system_are_kept_apart(self):
        self.add_rows({"company": "Example Holdings", "host": "example.wd5.myworkdayjobs.com", "board_id": "example", "site": "Campus"})
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            self.note("Example Holdings", "example.wd5.myworkdayjobs.com", board_id="example", site="Careers",
                      last_swept="2026-01-05", listings_seen="5", quirks="the first board"),
            self.note("Second Example", "second.wd1.myworkdayjobs.com", board_id="second", last_swept="2026-01-06")])
        rc, out = self.run_list("--notes", str(self.notes))
        self.assertIn("never |  | Example Holdings | example.wd5.myworkdayjobs.com | Campus", out)
        self.assertIn("2026-01-05 | 5 | Example Holdings | example.wd5.myworkdayjobs.com | Careers", out)
        # matched on company alone, the swept board's date would have hidden the one never swept
        rc, out = self.go("--oldest", "1", "--notes", str(self.notes), respond=wd_paged(2))
        self.assertEqual(rc, 0)
        self.assertIn("1. Example Holdings (example.wd5.myworkdayjobs.com, site Campus): last swept never", out)
        self.assertTrue(self.calls and all("/example/Campus/" in u for u, _ in self.calls), self.calls)   # the employer's other board was not pulled in
        self.assertEqual([(e["company"], e["site"]) for e in self.report()["employers"]], [("Example Holdings", "Campus")])
        by_site = {r["site"]: r for r in csv_rows(self.notes) if r["company"] == "Example Holdings"}
        self.assertEqual((by_site["Careers"]["last_swept"], by_site["Careers"]["listings_seen"], by_site["Careers"]["quirks"]),
                         ("2026-01-05", "5", "the first board"))
        self.assertEqual((by_site["Campus"]["last_swept"], by_site["Campus"]["listings_seen"]), (TODAY, "2"))
        self.assertEqual(self.report()["selection"]["chosen"], [{"company": "Example Holdings", "host": "example.wd5.myworkdayjobs.com",
                                                                 "board_id": "example", "site": "Campus", "last_swept": ""}])

    def test_list_works_with_no_notes_file_and_asks_nobody(self):
        before = snapshot(self.root)
        self.assertFalse(self.default_notes().exists())
        for args in ((), ("--notes", str(self.notes))):
            rc, out = self.run_list(*args)
            self.assertEqual((rc, self.calls, snapshot(self.root)), (0, [], before), args)
            self.assertIn("no such file yet: every board is never-swept", out)
            lines = [l.strip() for l in out.splitlines() if " | " in l][1:]
            self.assertEqual(len(lines), 4)
            self.assertTrue(all(l.startswith("never |  | ") for l in lines), lines)
            self.assertEqual([l.split(" | ")[2] for l in lines], sorted(l.split(" | ")[2] for l in lines))
        # the notes of --list are one person's search too: not read from a public path
        rc, out = self.run_list("--notes", str(self.root / "framework" / "ats_boards" / "notes.csv"))
        self.assertEqual(rc, 2)
        self.assertIn("PUBLIC", out)

    def test_the_choice_is_printed_before_any_request_and_the_ceiling_holds(self):
        printed_first = []

        def respond(url, body):
            printed_first.append("chosen by rule, --oldest 2" in sys.stdout.getvalue() and "2. Second Example" in sys.stdout.getvalue())
            return wd_paged(10 ** 6)(url, body)
        dry = self.go("--oldest", "2", "--max-pages", "3", "--dry-run", respond=respond)[1]
        self.assertEqual((self.calls, printed_first, self.default_notes().exists()), ([], [], False))
        rc, out = self.go("--oldest", "2", "--max-pages", "3", respond=respond)
        self.assertEqual(rc, 0)
        self.assertTrue(printed_first and all(printed_first))
        self.assertEqual(self.chosen(dry), self.chosen(out))             # the dry run showed what the real run then did
        ceiling = int(re.search(r"at most (\d+) request\(s\) in all", out).group(1))
        self.assertIn(f"at most {ceiling} request(s) in all", dry)
        self.assertEqual((ceiling, self.report()["request_ceiling"]), (14, 14))    # 2 boards x (2 terms x 3 pages + the one re-ask)
        self.assertLessEqual(len(self.calls), ceiling)
        self.assertEqual(len(self.calls), self.report()["totals"]["requests"])

    def test_the_rule_moves_on_because_each_board_that_answers_is_stamped(self):
        # no --notes: the rule reads and stamps the instance's own notes file, under private/
        rc, out = self.go("--oldest", "1", "--sweep-id", "workday-map-2026-01-05", respond=wd_paged(3))
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings"])
        self.assertIn("each board that answers is stamped there", out)
        self.assertEqual([(r["company"], r["last_swept"], r["sweep_id"]) for r in csv_rows(self.default_notes())],
                         [("Example Holdings", TODAY, "workday-map-2026-01-05")])
        self.out = self.priv / "out2"
        rc, out = self.go("--oldest", "1", respond=wd_paged(3))
        self.assertEqual(self.chosen(out), [("Second Example", "never")])
        self.out = self.priv / "out3"
        rc, out = self.go("--oldest", "2", "--dry-run")
        self.assertEqual(self.chosen(out), [("Example Holdings", TODAY), ("Second Example", TODAY)])
        # a board that did not answer is not stamped, so it is still first next time
        self.default_notes().unlink()
        self.out = self.priv / "out4"
        self.go("--oldest", "1", respond=lambda url, body: (503, "", url))
        self.assertFalse(self.default_notes().exists())
        # and a run that NAMES its employers still touches no notes unless it is given some
        self.out = self.priv / "out5"
        self.go("--company", "Example Holdings", respond=wd_paged(1))
        self.assertFalse(self.default_notes().exists())

    def test_nothing_to_choose_exits_2_and_writes_nothing(self):
        self.add_rows({"company": "Other List Co", "host": "other.wd1.myworkdayjobs.com", "source": "list_two", "last_checked": OLD})
        rc, out = self.go("--oldest", "3", "--source", "list_two", respond=wd_paged(1))
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("the rule chose no board a script may search today", out)
        self.assertIn("would have been chosen first: Other List Co", out)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.default_notes().exists())


if __name__ == "__main__":
    unittest.main()
