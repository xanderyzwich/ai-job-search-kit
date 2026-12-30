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

HERE = Path(__file__).resolve().parents[2] / "scripts"      # what is tested lives there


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

    GH_ROW = {"company": "Example Holdings", "host": "job-boards.example-vendor.test", "board_id": "exampleholdings", "site": ""}

    def gh_board(self, *titles):
        """A whole-board list in the shape the system's skill documents: every requisition in
        one response, each with a numeric id, a title, `location.name` and `updated_at`."""
        return json.dumps({"jobs": [{"id": 4000 + i, "title": t, "location": {"name": "Distributed"},
                                     "updated_at": "2026-01-02T00:00:00-05:00"} for i, t in enumerate(titles)]})

    def test_the_whole_board_system_search_and_fetch(self):
        a = adapters.ADAPTERS["greenhouse"]
        api = "https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000"
        call, seen = self.stub((200, self.gh_board("Example Alpha Lead", "Example Beta Analyst"), "u"),
                               (200, '{"id": 4000, "title": "Example Alpha Lead"}', api),
                               (200, '{"id": 9999}', api), (200, "{}", api))
        page = a.search(self.GH_ROW, "alpha", 40, call=call)
        # no term, no offset and no limit travel: the API takes none, and the API host is the system's, not the row's
        self.assertEqual(seen[0], ("https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs", None, "application/json"))
        self.assertEqual((page.status, page.total, page.count(), a.first_key(page)), (200, 2, 2, "4000"))
        self.assertEqual(page.listings[0], {
            "title": "Example Alpha Lead", "job_id": "4000", "location": "Distributed", "posted": "",
            "url": "https://job-boards.greenhouse.io/exampleholdings/jobs/4000", "fetch_key": "4000",
            "api_url": "https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000"})
        self.assertTrue(a.fetch(self.GH_ROW, page.listings[0], call=call).ok)
        self.assertEqual(seen[1][0], "https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000")
        self.assertFalse(a.fetch(self.GH_ROW, page.listings[0], call=call).ok)       # a 200 for another posting's id
        self.assertFalse(a.fetch(self.GH_ROW, page.listings[0], call=call).ok)       # a 200 with nothing in it
        # EVERY row gets the one public address the skill names, whatever host it carries (no host, another front
        # end, an employer's own domain): a URL is never built on a host the skill does not establish
        for host in ("", "boards.example-vendor.test", "careers.example.com", "not a host"):
            self.assertEqual(a.listing({**self.GH_ROW, "host": host}, {"id": 7, "title": "x"})["url"],
                             "https://job-boards.greenhouse.io/exampleholdings/jobs/7", host)
        self.assertTrue(any("job-boards.greenhouse.io/<token>/jobs/<id>" in n and "unproven" in n for n in a.notes))
        # the board id and the fetch key travel as ONE path segment each: neither can add a path or a query
        odd = {**self.GH_ROW, "board_id": "a/b?c"}
        self.assertEqual(a.request(odd)[0], "https://boards-api.greenhouse.io/v1/boards/a%2Fb%3Fc/jobs")
        self.assertEqual(a.fetch_url(odd, "7/../x"), "https://boards-api.greenhouse.io/v1/boards/a%2Fb%3Fc/jobs/7%2F..%2Fx")
        # a location that is not the object the skill describes is left blank, never read as text
        self.assertEqual([a.listing(self.GH_ROW, {"id": 7, "title": "x", "location": loc})["location"]
                          for loc in ("Somewhere", ["Somewhere"], None, {"name": "Distributed"})], ["", "", "", "Distributed"])
        self.assertEqual(a.listing(self.GH_ROW, {"id": "../x", "title": "x"})["fetch_key"], "")
        self.assertEqual([a.usable(k) for k in ("4000", "", None, "40/1", "x")], [True, False, False, False, False])
        # the description is `content` (the skill, observed 2026-11-30): HTML whose markup the API entity-escapes,
        # unescaped ONCE; a missing or non-text field gives "", never a wrong value, and a non-object is not the posting
        self.assertEqual(a.capabilities["description"], "content")
        said = a.describe({"id": 4000, "title": "Example Alpha Lead", "location": {"name": "Distributed"},
                           "updated_at": "2026-01-02T00:00:00-05:00",
                           "content": "&lt;p&gt;&lt;strong&gt;About Example&lt;/strong&gt; &amp;amp; more&lt;/p&gt;"})
        self.assertEqual(said, {"desc": "<p><strong>About Example</strong> &amp; more</p>", "title": "Example Alpha Lead",
                                "location": "Distributed", "remote": "", "posted": ""})       # updated_at is not a posting date
        self.assertEqual([a.describe({"id": 1, "content": c, "location": "x"})["desc"] for c in (None, 7, ["x"])], ["", "", ""])
        self.assertEqual(a.describe({"id": 1, "location": "Somewhere"})["location"], "")
        self.assertEqual([a.describe(d) for d in ([], "x", None)], [None, None, None])
        for odd in ('{"jobs": {"a": 1}}', "[]", '{"other": []}', '{"jobs": [1, 2'):                 # the last: a response cut short
            call, _ = self.stub((200, odd, "u"))
            page = a.search(self.GH_ROW, call=call)
            self.assertEqual((page.shape_ok, page.too_large), (False, False), odd)

    def test_the_posting_is_the_posting_only_with_its_own_id_from_the_api_host_over_https(self):
        a = adapters.ADAPTERS["greenhouse"]
        api = "https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000"
        cases = (('{"id": 4000, "title": "x"}', api, ""),
                 ('{"id": "4000"}', api, ""),
                 ('{"error": "not found"}', api, "carried no id"),                    # an error object at 200 is not a posting
                 ('{"id": null, "title": "x"}', api, "carried no id"),
                 ('{"id": 9999}', api, "another id"),
                 ("{}", api, "carried no id"),
                 ("[]", api, "did not return a JSON object"),
                 ('{"id": 4000}', "https://other.example.com/v1/boards/exampleholdings/jobs/4000", "did not end on the API host"),
                 ('{"id": 4000}', "http://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000", "did not end on the API host"),
                 ('{"id": 4000}', "u", "did not end on the API host"))
        for body, final, why in cases:
            call, _ = self.stub((200, body, final))
            post = a.fetch(self.GH_ROW, {"fetch_key": "4000"}, call=call)
            self.assertEqual((post.ok, why in post.why), (not why, True), (body, final, post.why))
        call, _ = self.stub((404, "", api))
        post = a.fetch(self.GH_ROW, {"fetch_key": "4000"}, call=call)
        self.assertEqual((post.ok, post.why), (False, ""))                              # the status already says it
        self.assertEqual([a.same_place(u) for u in (api, "https://BOARDS-API.greenhouse.io/x", "http://boards-api.greenhouse.io/x",
                                                    "https://boards-api.greenhouse.io.example.com/x", "", None)],
                         [True, True, False, False, False, False])
        # every other system keeps its own test of a posting; none is asked where the answer landed (Ashby, the other
        # system with one shared API host, holds its answers to that host too: its own test below)
        self.assertTrue(all(b.same_place("http://anywhere.example") for n, b in adapters.ADAPTERS.items()
                            if n not in ("greenhouse", "ashby")))

    AB_ROW = {"company": "Example Holdings", "host": "jobs.ashbyhq.com", "board_id": "example-holdings", "site": ""}
    AB_API = "https://api.ashbyhq.com/posting-api/job-board/example-holdings?includeCompensation=true"
    AB_IDS = ("0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d", "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e")

    def ab_board(self, *titles, workplace="Remote"):
        """A whole-board list in the shape the system's skill documents (observed 2026-11-20): an object whose
        `jobs` holds every posting, each with a UUID `id`, a title, `location` as a string, `workplaceType`,
        `isRemote`, `publishedAt`, `jobUrl` and `descriptionHtml` as plain HTML."""
        return json.dumps({"apiVersion": "1", "jobs": [
            {"id": self.AB_IDS[i], "title": t, "location": "Remote - Exampleland", "workplaceType": workplace,
             "isRemote": workplace in ("Remote", "Hybrid") if workplace else None, "isListed": True,
             "publishedAt": "2026-01-02T00:00:00.000+00:00", "secondaryLocations": [],
             "jobUrl": f"https://jobs.ashbyhq.com/example-holdings/{self.AB_IDS[i]}",
             "descriptionHtml": f"<p>About the {t} role &amp; more.</p>"} for i, t in enumerate(titles)]})

    def test_the_board_list_system_search_and_fetch(self):
        a = adapters.ADAPTERS["ashby"]
        board = self.ab_board("Example Alpha Lead", "Example Beta Analyst")
        call, seen = self.stub((200, board, self.AB_API), (200, board, self.AB_API), (200, board, self.AB_API))
        page = a.search(self.AB_ROW, "alpha", 40, call=call)
        # no term, no offset and no limit travel: the API takes none, and the API host is the system's, not the row's
        self.assertEqual(seen[0], (self.AB_API, None, "application/json"))
        self.assertEqual((page.status, page.total, page.count(), a.first_key(page)), (200, 2, 2, self.AB_IDS[0]))
        self.assertEqual(page.listings[0], {
            "title": "Example Alpha Lead", "job_id": self.AB_IDS[0], "location": "Remote - Exampleland", "posted": "",
            "url": f"https://jobs.ashbyhq.com/example-holdings/{self.AB_IDS[0]}", "fetch_key": self.AB_IDS[0],
            "api_url": self.AB_API})                    # the fetch IS the board list: no single-posting call is recorded
        # the fetch asks for the board list again and takes the posting with the id asked for, not the first one
        post = a.fetch(self.AB_ROW, page.listings[1], call=call)
        self.assertEqual((post.ok, post.data["title"], seen[1][0]), (True, "Example Beta Analyst", self.AB_API))
        # the description is `descriptionHtml`, plain HTML passed through unchanged; `remote` is `workplaceType`
        self.assertEqual(a.capabilities["description"], "descriptionHtml")
        self.assertEqual(a.describe(post.data), {"desc": "<p>About the Example Beta Analyst role &amp; more.</p>",
                                                  "title": "Example Beta Analyst", "location": "Remote - Exampleland",
                                                  "remote": "Remote", "posted": ""})   # publishedAt can be a republish date
        # a posting no longer on the list is not the posting, and says so; it is not called closed
        gone = a.fetch(self.AB_ROW, {"fetch_key": "2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e6f"}, call=call)
        self.assertEqual((gone.ok, gone.why), (False, a.fetch_miss))
        self.assertIn("no longer listed", gone.why)
        self.assertNotIn("closed", gone.why)
        # workplaceType null means unstated: blank, so the fetcher keeps the record's `unknown`; isRemote is NEVER read
        # (it is true on Hybrid postings too), so a Hybrid posting is `Hybrid` whatever isRemote says
        for workplace, want in (("Hybrid", "Hybrid"), ("OnSite", "OnSite"), (None, ""), (7, "")):
            item = json.loads(self.ab_board("x", workplace=workplace))["jobs"][0]
            self.assertEqual(a.describe(item)["remote"], want, workplace)
        self.assertEqual(a.describe({"workplaceType": None, "isRemote": True})["remote"], "")
        self.assertEqual([a.describe({"descriptionHtml": d})["desc"] for d in (None, 7, ["x"])], ["", "", ""])
        self.assertEqual([a.describe({"location": loc})["location"] for loc in ({"name": "x"}, ["x"], None)], ["", "", ""])
        self.assertEqual([a.describe(d) for d in ([], "x", None)], [None, None, None])
        # EVERY row gets the one public address the skill records, whatever host it carries
        for host in ("", "careers.example.com", "not a host"):
            self.assertEqual(a.listing({**self.AB_ROW, "host": host}, {"id": self.AB_IDS[0], "title": "x"})["url"],
                             f"https://jobs.ashbyhq.com/example-holdings/{self.AB_IDS[0]}", host)
        self.assertTrue(any("jobs.ashbyhq.com/<org>/<id>" in n and "unproven" in n for n in a.notes))
        # the posting's own jobUrl is used when it is exactly that form for this id: its org keeps the employer's own
        # letter case (a tracker copies that URL, and exact-URL dedup needs it); anything else falls back to the slug
        own = f"https://jobs.ashbyhq.com/Example-Holdings/{self.AB_IDS[0]}"
        slug = f"https://jobs.ashbyhq.com/example-holdings/{self.AB_IDS[0]}"
        for given, want in ((own, own), (own.replace("https:", "http:"), slug), (own + "?x=1", slug), (own + "/apply", slug),
                            (f"https://jobs.ashbyhq.com/Example-Holdings/{self.AB_IDS[1]}", slug),
                            (own.replace("jobs.ashbyhq.com", "jobs.ashbyhq.com.example.com"), slug),
                            (own.replace("jobs.ashbyhq.com", "jobs.ashbyhq.com:8443"), slug), (None, slug), (7, slug)):
            self.assertEqual(a.listing(self.AB_ROW, {"id": self.AB_IDS[0], "title": "x", "jobUrl": given})["url"], want, given)
        # the slug travels as ONE path segment: it cannot add a path or a query (a slug can hold a space)
        odd = {**self.AB_ROW, "board_id": "a/b?c d"}
        self.assertEqual(a.request(odd)[0], "https://api.ashbyhq.com/posting-api/job-board/a%2Fb%3Fc%20d?includeCompensation=true")
        self.assertEqual([a.usable(k) for k in (self.AB_IDS[0], self.AB_IDS[0].upper(), "", None, "4000", "../x",
                                                self.AB_IDS[0] + "/x")], [True, True, False, False, False, False, False])
        self.assertEqual(a.listing(self.AB_ROW, {"id": "4000", "title": "x"})["fetch_key"], "")
        for odd in ('{"jobs": {"a": 1}}', "[]", '{"other": []}', '{"jobs": [1, 2'):                 # the last: a response cut short
            call, _ = self.stub((200, odd, self.AB_API))
            page = a.search(self.AB_ROW, call=call)
            self.assertEqual((page.shape_ok, page.too_large), (False, False), odd)

    def test_an_ashby_posting_is_its_own_id_on_a_list_from_the_api_host_over_https(self):
        a = adapters.ADAPTERS["ashby"]
        key = self.AB_IDS[0]
        board = self.ab_board("Example Alpha Lead")
        cases = ((board, self.AB_API, ""),
                 (self.ab_board("Example Alpha Lead", "Example Beta Analyst"), self.AB_API, ""),
                 ('{"jobs": []}', self.AB_API, "no longer listed"),
                 ('{"jobs": [{"title": "no id"}]}', self.AB_API, "no longer listed"),
                 ('{"error": "not found"}', self.AB_API, "did not parse as the posting API's list"),
                 ("[]", self.AB_API, "did not parse as the posting API's list"),
                 (board, "https://other.example.com/posting-api/job-board/example-holdings", "did not end on the API host"),
                 (board, self.AB_API.replace("https:", "http:"), "did not end on the API host"),
                 (board, "u", "did not end on the API host"),
                 (adapters.Cut(board), self.AB_API, "too large to read in one response"))
        for body, final, why in cases:
            call, _ = self.stub((200, body, final))
            post = a.fetch(self.AB_ROW, {"fetch_key": key}, call=call)
            self.assertEqual((post.ok, why in post.why), (not why, True), (body[:40], final, post.why))
            if not why:
                self.assertEqual(post.data["id"], key)
        call, _ = self.stub((404, "", self.AB_API))
        post = a.fetch(self.AB_ROW, {"fetch_key": key}, call=call)
        self.assertEqual((post.ok, post.why, post.data), (False, "", None))           # the status already says it
        self.assertEqual([a.same_place(u) for u in (self.AB_API, "https://API.ashbyhq.com/x", "http://api.ashbyhq.com/x",
                                                    "https://api.ashbyhq.com.example.com/x", "https://jobs.ashbyhq.com/x", "", None)],
                         [True, True, False, False, False, False, False])
        # the harvester prints marks, not a probe, for a 404, and its words say a 404 is not proof the board closed
        self.assertIn("not proof the board closed", a.not_found)

    def test_local_keyword_matching_is_every_word_of_the_term_in_the_title(self):
        a = adapters.ADAPTERS["greenhouse"]
        title = "Example Alpha Lead, Gamma"
        for term, want in (("alpha", True), ("ALPHA lead", True), ("lead alpha", True), ("gamma leading", False),
                           ("beta", False), ("", True), ("alph", False), ("alpha beta", False), ("lea", False), ("gamma", True)):
            self.assertEqual(a.matches(title, term), want, term)
        self.assertFalse(a.matches(None, "alpha"))
        # BY WHOLE WORD: a term is never found inside a longer word, and the boundaries know other alphabets
        for title, term, want in (("Alphabet Tools Clerk", "alpha", False), ("Alpha, Tools", "alpha", True),
                                  ("Example C++ Clerk", "c++", True), ("Example Cobalt Clerk", "c", False),
                                  ("Beispiel Pr\u00fcfer (m/w/d)", "pr\u00dcfer", True), ("Beispiel Pr\u00fcferin", "pr\u00fcfer", False),
                                  ("\u4f8b\u3048 Alpha", "alpha", True), ("Co-Lead Example", "lead", True), ("Leads Example", "lead", False)):
            self.assertEqual(a.matches(title, term), want, (title, term))
        for doc in (harvest.__doc__, (HERE.parent / "ats_boards" / "README.md").read_text(encoding="utf-8"),
                    (HERE.parent / "skills" / "ats-board-sweep.md").read_text(encoding="utf-8")):
            self.assertIn("whole word", " ".join(doc.lower().split()))

    def test_a_refusal_or_an_odd_shape_is_a_page_with_nothing_in_it(self):
        for name, a in adapters.ADAPTERS.items():
            call, _ = self.stub((403, "", "u"), (200, "[]", "u"))
            self.assertEqual((a.search(ROW, call=call).status, a.search(ROW, call=call).shape_ok), (403, False), name)

    def test_the_probes_empty_one_row_request_is_what_it_always_sent(self):
        # each module DECLARES the one-row request its verdicts were earned with (`probe_request`);
        # the request it builds must be that one, for every registered system
        row = {"host": "h.example.com", "board_id": "b", "site": "s"}
        for name, a in adapters.ADAPTERS.items():
            url, body = a.probe_request
            self.assertEqual(a.request(row, limit=1), (adapters.fill(url, **row), json.loads(body) if body else None), name)
            self.assertTrue(url.startswith("https://"), name)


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

    def same_host_through_the_recorder(self):
        """Send the `same_host` opener's requests to the recording urlopen too."""
        class Opener:
            def open(inner, req, **kw):
                return adapters.urllib.request.urlopen(req, **kw)
        real, adapters.base._SAME_HOST = adapters.base._SAME_HOST, Opener()
        self.addCleanup(setattr, adapters.base, "_SAME_HOST", real)

    def test_a_body_over_the_read_limit_comes_back_marked_and_is_never_read_past_the_limit(self):
        asked = []

        class Big:
            status = 200

            def __init__(self, size):
                self.size = size

            def read(self, n=None):
                asked.append(n)
                return (b"x" * self.size)[:n]

            def geturl(self):
                return "https://h.example.com/x"

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False
        limit = adapters.READ_LIMIT
        self.assertEqual(limit, 3_000_000)
        for size, cut in ((limit + 5_000, True), (limit + 1, True), (limit, False), (10, False)):
            self.record([Big(size)])
            status, body, final = adapters.call("https://h.example.com/x")
            # ONE read, of the limit and one byte: enough to know the body was longer, and no more of it
            self.assertEqual((status, asked.pop(), asked), (200, limit + 1, []), size)
            self.assertEqual((isinstance(body, adapters.Cut), len(body)), (cut, min(size, limit)), size)
        # every adapter turns a cut body into a page with nothing in it that SAYS it was too large, and a cut posting is no posting
        for name, a in adapters.ADAPTERS.items():
            page = a.search(ROW, call=lambda url, body=None, accept="": (200, adapters.Cut('{"total": 1'), url))
            self.assertEqual((page.too_large, page.shape_ok, page.listings), (True, False, []), name)
        post = adapters.ADAPTERS["workday"].fetch(ROW, {"fetch_key": "/job/x_1"}, call=lambda url: (200, adapters.Cut("{"), url))
        self.assertEqual((post.ok, post.why), (False, "the posting is too large to read in one response"))

    def test_the_probes_one_row_request_is_byte_for_byte_what_it_always_sent(self):
        # THE PROBE is run here, not the adapter alone: it must ask for ONE row, and the bytes of
        # the body (key order included) are the ones the map's verdicts were earned with
        # What each system's verdicts were earned with is DECLARED in its module (`probe_request`:
        # the URL template and the body's bytes), so a new system brings its own line and this
        # test needs none. Changing a declared request is a decision to re-probe that system.
        row = {"company": "Example Holdings", "host": "h.example.com", "board_id": "b", "site": "s"}
        real, probe.call = probe.call, adapters.call
        self.addCleanup(setattr, probe, "call", real)
        for name, a in adapters.ADAPTERS.items():
            self.assertEqual(len(a.probe_request), 2, name)
            want = (adapters.fill(a.probe_request[0], host="h.example.com", board_id="b", site="s"), a.probe_request[1])
            sent = self.record()                           # every answer is `{}`: a search with nothing to fetch
            probe.probe_system(name, row, 0)
            self.assertEqual(len(sent), 1, name)
            url, body, headers, kw = sent[0]
            self.assertEqual((url, body), want, name)
            self.assertEqual((headers["user-agent"], headers["accept"]), (adapters.UA, "application/json"), name)
            self.assertEqual(headers.get("content-type"), "application/json" if body else None, name)
        # the oldest of them, written out once, so the declared form itself is seen to be a real request
        self.assertEqual(adapters.ADAPTERS["workday"].probe_request,
                         ("https://{host}/wday/cxs/{board_id}/{site}/jobs", b'{"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}'))

    def test_one_user_agent_a_browsers_defined_once(self):
        jds = load("fetch_jds")
        self.assertEqual(adapters.UA, jds.UA)                    # the string fetch_jds.py sends, read from that script
        self.assertIn("Mozilla/5.0", adapters.UA)
        self.assertEqual(adapters.UA_CLASS, "browser UA")
        fetch = load("ats_fetch_postings")
        for module in (harvest, fetch):
            self.assertFalse(hasattr(module, "UA"), module.__name__)        # no script keeps a user agent of its own
        self.assertIs(probe.UA, adapters.UA)
        # the literal exists in ONE file; the map tools and the package only refer to it
        sources = sorted((HERE / "ats_adapters").glob("*.py")) + [HERE / f"{s}.py" for s in ("ats_harvest", "ats_fetch_postings", "ats_probe")]
        for script in sources:
            text = script.read_text(encoding="utf-8")
            self.assertNotIn("Mozilla", text, script.name)
            self.assertEqual(text.count('"User-Agent"'), 1 if script.name == "base.py" else 0, script.name)
        # and what goes out on the wire is that one, for a harvest request and a posting fetch alike
        self.same_host_through_the_recorder()
        for module in (harvest, fetch):
            sent = self.record()
            load(module.__name__).call("https://h.example.com/x")
            self.assertEqual([h["user-agent"] for _, _, h, _ in sent], [adapters.UA], module.__name__)

    def test_a_refused_request_is_never_sent_again_and_no_header_changes(self):
        # 401 and 403 come back on the FIRST answer whatever `tries` says: nothing is re-sent, so
        # nothing can be re-sent with another user agent
        for code in (401, 403):
            for same_host in (False, True):
                sent = self.record([self.err(code)])
                if same_host:
                    self.same_host_through_the_recorder()
                self.assertEqual(adapters.call("https://h.example.com/x", tries=3, same_host=same_host)[0], code)
                self.assertEqual(len(sent), 1, (code, same_host))
        # the one thing that IS asked again is a 429, after its wait, and with the very same headers
        sent = self.record([self.err(429, {"Retry-After": "9"})])
        self.assertEqual(adapters.call("https://h.example.com/x", {"a": 1}, tries=2)[0], 200)
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0][2], sent[1][2])
        self.assertEqual(sent[0][2]["user-agent"], adapters.UA)
        # the probe records a refusal after ONE request and does not fetch
        asked = []
        real, probe.call = probe.call, lambda url, *a, **k: asked.append(url) or (403, "", url)
        self.addCleanup(setattr, probe, "call", real)
        for name in adapters.ADAPTERS:
            del asked[:]
            res = probe.probe_system(name, {"host": "h.example.com", "board_id": "b", "site": "s"}, 0)
            self.assertEqual((res.verdict, len(asked)), ("blocked", 1), name)

    def test_tls_verification_is_never_switched_off(self):
        sent = self.record()
        adapters.call("https://h.example.com/x")
        self.assertEqual(sent[0][3], {"timeout": 30})         # no `context`: the default, verifying one
        self.assertNotIn("ssl", vars(adapters))
        self.assertNotIn("ssl", vars(adapters.base))
        sources = sorted((HERE / "ats_adapters").glob("*.py")) + [HERE / f"{s}.py" for s in ("ats_harvest", "ats_fetch_postings", "ats_probe")]
        self.assertEqual(len(sources), len(adapters.SYSTEM_MODULES) + 5)   # every module of the package is really being read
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
        self.assertEqual(adapters.CAPS, {name: (cap["count_cap"],) for name, cap in adapters.CAPABILITIES.items() if cap["count_cap"]})
        self.assertTrue(adapters.CAPS)                           # some system does have a reporting cap, so the table is not empty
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
            if adapters.CAPABILITIES[name]["paging"] in (adapters.UNPROVEN, adapters.WHOLE_BOARD):
                self.assertNotIn("40", url, name)                 # an unproven paging parameter is never sent, nor one that does not exist
            if adapters.CAPABILITIES[name]["keyword"] == adapters.LOCAL:
                self.assertNotIn("example", url, name)            # a system with no keyword search is never sent the term
            self.assertEqual(adapters.fill(url_doc, **values), url, name)
            self.assertEqual(verb, "POST" if body is not None else "GET", name)
            if body_doc:
                self.assertEqual(json.loads(adapters.fill(body_doc, **values)), body, name)
            key = a.key_example                                   # each module gives a key shaped as its own are
            self.assertTrue(a.usable(key), name)
            self.assertEqual(adapters.fill(a.fetch_doc, **values, **{a.key_field: key}), a.fetch_url(row, key), name)

    def test_nothing_unestablished_is_claimed(self):
        for name, cap in adapters.CAPABILITIES.items():
            self.assertEqual(cap["location_filter"], adapters.UNPROVEN, name)   # no server-side location parameter is proven
            self.assertIn(cap["keyword"], ("yes", adapters.UNPROVEN, adapters.LOCAL), name)
            self.assertGreaterEqual(cap["min_delay"], 1.0, name)
            a = adapters.ADAPTERS[name]
            # a pace is called recorded only where the system's skill records one, in the words the
            # module quotes; the rest is the tools' floor
            self.assertIn(cap["min_delay_source"], ("skill", "default"), name)
            if cap["min_delay_source"] == "skill":
                self.assertTrue(a.skill and a.min_delay_evidence, name)
                self.assertIn(a.min_delay_evidence, (HERE.parent / "skills" / "ats" / a.skill).read_text(encoding="utf-8"), name)
            else:
                self.assertEqual((cap["min_delay"], a.min_delay_evidence), (harvest.MIN_DELAY, ""), name)
            # a whole-board system has nothing to page and no page size; any other has a size
            self.assertEqual(cap["paging"] == adapters.WHOLE_BOARD, cap["page_size"] is None, name)
            # a description is claimed only where the adapter also reads one, and the other way round
            self.assertEqual(cap["description"] == adapters.UNPROVEN, type(a).describe is adapters.Adapter.describe, name)
            if not a.skill:                                       # no skill: nothing can have been recorded
                self.assertEqual(cap["description"], adapters.UNPROVEN, name)
        self.assertIn("skill", {c["min_delay_source"] for c in adapters.CAPABILITIES.values()})    # the rule above is exercised

    def test_a_system_with_its_own_api_host_needs_none_from_the_row_and_says_what_that_costs(self):
        readme = " ".join(self.readme.split())
        for name, a in adapters.ADAPTERS.items():
            bad = {"host": "10.0.0.1", "board_id": "b", "site": "s"}
            self.assertEqual(bool(a.host_problem(bad)), not a.api_host, name)
            self.assertEqual(a.host_problem({"host": "h.example.com", "board_id": "b", "site": "s"}), "", name)
            if a.api_host:
                self.assertTrue(adapters.valid_host(a.api_host), name)
                self.assertNotIn("host", a.ids, name)             # it does not also require the row's host
            for note in a.notes:                                  # each caution is in the map's README, word for word
                self.assertIn(note, readme, name)
        self.assertTrue(any(a.api_host and "host" not in a.ids and a.ids for a in adapters.ADAPTERS.values()))
        # no script special-cases a system by name for this any more
        for script in ("ats_harvest", "ats_fetch_postings", "ats_probe"):
            source = (HERE / f"{script}.py").read_text(encoding="utf-8")
            self.assertIsNone(re.search(r'[!=]= "amazon-jobs"', source), script)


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
                "min_delay", "min_delay_source", "description", "identity"}
        for name, a in adapters.ADAPTERS.items():
            self.assertIs(adapters.CAPABILITIES[name], a.capabilities, name)   # one dict, so the harvester and the adapter agree
            self.assertIs(a.cap, a.capabilities, name)
            self.assertEqual(set(a.capabilities), keys, name)
            # identity is flagged `by-eye` exactly where the module also makes the probe show titles to a reader
            self.assertIn(a.capabilities["identity"], (adapters.BY_EYE, adapters.NOT_FLAGGED), name)
            self.assertEqual(a.capabilities["identity"] == adapters.BY_EYE, type(a).method_note is not adapters.Adapter.method_note, name)
            self.assertLessEqual(set(a.notes_cover), {"keyword", "api_host"}, name)
            self.assertLessEqual(set(a.ids), {"host", "board_id", "site"}, name)
            self.assertEqual(adapters.ADAPTER_IDS[name], tuple(a.ids), name)
        # the ids are declared in the package and READ by ats_common: one object, and what it always held
        self.assertIs(common.ADAPTER_IDS, adapters.ADAPTER_IDS)
        self.assertEqual(common.ADAPTER_IDS, {a.name: tuple(a.ids) for a in adapters.ADAPTERS.values()})
        # the tables keep the registry's order, which is the order the README lists the systems in
        self.assertEqual(list(adapters.ADAPTERS), [sys.modules[f"ats_adapters.{m}"].ADAPTER.name for m in adapters.SYSTEM_MODULES])
        rows = [self.readme.index(adapters.readme_system_row(name)) for name in adapters.ADAPTERS]
        self.assertEqual(rows, sorted(rows))
        self.assertEqual(set(probe.ADAPTERS), set(adapters.ADAPTERS))        # the probe needs no wrapper per system
        # the three shapes of ids a system can need are all present, so the scripts' handling of each is exercised
        self.assertLessEqual({("host", "board_id", "site"), ("host", "board_id"), ()}, set(adapters.ADAPTER_IDS.values()))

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
            if a.skill:                                          # and the skill points back at its module
                skill = (HERE.parent / "skills" / "ats" / a.skill).read_text(encoding="utf-8")
                self.assertIn(f"framework/scripts/ats_adapters/{module}.py", skill, name)
        self.assertIn("", {a.skill for a in adapters.ADAPTERS.values()})     # a system with no skill yet is a tested case
        # the README's list of systems that have NO adapter names none that has one
        listed = re.search(r"has no adapter yet \(([^)]*)\)", self.readme)
        self.assertTrue(listed)
        self.assertFalse(set(re.findall(r"`([a-z0-9-]+)`", listed.group(1))) & set(adapters.ADAPTERS))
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
        rc, out = self.go("--company", "Example Holdings", system="lever")
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("no adapter", out)
        for name in adapters.ADAPTERS:                            # the refusal lists what CAN be searched, from the registry
            self.assertIn(name, out)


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
        rc, out = self.go("--company", "Example Holdings", system="amazon-jobs", respond=lambda url, body: (200, jobs, url))
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"]), (1, 25))
        self.assertIn("first page only", e["truncated"][0])
        self.assertIn("keyword search is unproven", e["notes"][0])
        # its description is unproven too, so the closing line does not send these postings to a fetcher that cannot read them
        self.assertEqual(adapters.CAPABILITIES["amazon-jobs"]["description"], adapters.UNPROVEN)
        self.assertIn("ats_fetch_postings.py fetches none of these", out)
        self.assertIn("fallback_urls.json", out)
        self.assertNotIn("then fetch the survivors' postings with", out)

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
        # A REFUSAL IS RECORDED, NOT RE-ASKED: the next step is the mark that writes it into the map, and no probe
        issue = rep["board_issues"][0]
        self.assertNotIn("recheck", issue)
        self.assertEqual(issue["then"], f"python3 framework/scripts/ats_mark.py {self.data}/ats workday 'Example Holdings' recorded "
                                        "--verdict blocked --detail 'search refused (HTTP 403) to a script'")
        self.assertEqual(marker_parse(issue["then"]), ("workday", "Example Holdings", "recorded"))
        self.assertIn("STOPPED", out)
        said = out[out.index("BOARD ISSUES"):]
        self.assertNotIn("ats_probe.py", said[:said.index("--oldest will not choose")])
        self.assertIn(f"      1. {issue['then']}", said)

    def test_a_missing_board_is_a_board_issue_with_the_commands_and_nothing_is_marked(self):
        for status in (404, 410):
            self.out = self.priv / f"out{status}"
            rc, out = self.go("--company", "Example Holdings", respond=lambda url, body: (status, "", url))
            rep = self.report()
            issue = rep["board_issues"][0]
            self.assertEqual((rc, len(self.calls), issue["kind"]), (1, 1, "gone"))             # exit 1: no board answered
            self.assertEqual(issue["recheck"], f"python3 framework/scripts/ats_probe.py {self.data}/ats/workday.csv --only 'Example Holdings'")
            self.assertEqual(issue["then"], f"python3 framework/scripts/ats_mark.py {self.data}/ats workday 'Example Holdings' retired "
                                            f"--detail 'search answers HTTP {status}'")
            self.assertIn("nothing was marked", out)
            self.assertIn("next: NO BOARD ANSWERED, so there is nothing to dedup or fetch", out)
            self.assertNotIn("next: dedup harvest.json", out)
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
            self.assertEqual((len(self.calls), e["kept"]), (2, 0), status)                      # one try per term, then stop
            # no stop is silent: a board issue with its kind, a plain sentence, and no probe and no mark to run
            issue, = rep["board_issues"]
            self.assertEqual((issue["kind"], "recheck" in issue), ("failed", False), status)
            self.assertIn("two transient failures in a row", issue["seen"])
            self.assertIn("nothing to mark and no probe", issue["then"])
            self.assertIn("two transient failures in a row", e["stopped"])
            self.assertIn("nothing changed", e["notes"][0])
            said = {0: "network error", 503: "HTTP 503", -1: "TLS certificate did not verify (verification is never disabled)"}[status]
            self.assertIn(f"example query: {said} on page 1", e["notes"][0])
            # a board that never answered was TRIED, not swept: the attempt is stamped and the sweep is not
            row = csv_rows(self.notes)[0]
            self.assertEqual((e["outcome"], row["last_attempted"], row["last_outcome"], row["last_swept"], row["listings_seen"]),
                             ("failed", TODAY, "failed", "", ""))
            self.notes.unlink()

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
        issue, = self.report()["board_issues"]                            # the stop is reported, with nothing to probe or mark
        self.assertEqual((issue["kind"], "recheck" in issue), ("throttled", False))
        self.assertIn("do not run against example.wd5.myworkdayjobs.com again today", issue["then"])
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

    def test_the_request_is_one_try_with_the_one_user_agent_and_no_cross_host_redirect(self):
        seen = {}

        def fake(url, body, accept, tries, info, same_host, **more):
            seen.update(tries=tries, more=more, same_host=same_host, info=info is harvest_again.ASKED)
            return 200, "{}", url
        harvest_again = load("ats_harvest")
        real, adapters.call = adapters.call, fake
        try:
            harvest_again.call("https://h.example.com/x")
        finally:
            adapters.call = real
        # one try (the run counts a 429 itself), no user agent of its own (so the package's one is
        # sent, whatever happened earlier in the run), no redirect to another host followed
        self.assertEqual(seen, {"tries": 1, "more": {}, "same_host": True, "info": True})

    def test_a_refusal_is_asked_once_in_the_whole_run_whatever_follows(self):
        # the board refuses; the run goes on to other boards; nothing ever goes back to the refuser
        self.terms.write_text("example query\nsecond query\nthird query\n")
        refused = []

        def respond(url, body):
            if "example.wd5" in url:
                refused.append(url)
                return 403, "", url
            return wd_paged(1)(url, body)
        self.go("--company", "Example Holdings", "--company", "Second Example", respond=respond)
        self.assertEqual(len(refused), 1)
        self.assertEqual(self.report()["employers"][0]["outcome"], "refused")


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

    def test_a_word_in_both_level_lists_is_reported_and_still_dropped(self):
        self.profile.write_text("role_criteria:\n  level_avoid_words: [Apprentice]\n  level_stretch_words: [apprentice, Lead]\n"
                                "constraints:\n  excluded_employers: [Excluded Example]\n")
        self.terms.write_text("example query\n")
        self.go("--company", "Example Holdings", respond=self.titles(("Example Engineer", "Remote"), ("Apprentice Example Engineer", "Remote")))
        rep = self.report()
        self.assertEqual(rep["employers"][0]["dropped_level"], 1)
        self.assertTrue(any("both hold apprentice" in n for n in rep["drop_rules"]["notes"]))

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
                               "last_attempted": TODAY, "last_outcome": "answered", "vocab_on": "", "updated_on": TODAY})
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
        self.assertEqual(sorted(harvest.NOTES_WRITES), ["last_attempted", "last_outcome", "last_swept", "listings_kept", "listings_seen",
                                                        "sweep_id", "updated_on", "vocab_on"])
        self.assertEqual(harvest.OUTCOMES, ("answered", "refused", "gone", "unusable", "failed"))
        self.assertEqual(harvest.NEEDS_RECHECK, ("refused", "gone", "unusable"))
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

    def test_each_board_is_stamped_as_it_finishes_and_one_that_never_answered_is_stamped_as_tried_only(self):
        def respond(url, body):
            if "second.wd1" in url:
                self.assertEqual(csv_rows(self.notes)[0]["listings_seen"], "3")      # the first board is already stamped
                return 503, "", url
            return wd_paged(3)(url, body)
        self.go("--company", "Example Holdings", "--company", "Second Example", "--notes", str(self.notes), "--sweep-id", "s9",
                respond=respond)
        first, second = csv_rows(self.notes)
        self.assertEqual((first["company"], first["last_swept"], first["last_attempted"], first["last_outcome"], first["sweep_id"]),
                         ("Example Holdings", TODAY, TODAY, "answered", "s9"))
        # tried and failed: the attempt and its outcome, and NOTHING that says it was swept
        self.assertEqual((second["company"], second["last_swept"], second["sweep_id"], second["listings_seen"],
                          second["last_attempted"], second["last_outcome"], second["updated_on"]),
                         ("Second Example", "", "", "", TODAY, "failed", TODAY))
        self.assertEqual(self.report()["notes_stamped"], 2)

    def test_two_rows_for_one_board_or_a_column_named_twice_are_refused_before_any_request(self):
        row = {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
               "site": "Careers", "terms": "board term", "quirks": "kept by hand"}
        other = {**row, "company": "Second Example", "host": "second.wd1.myworkdayjobs.com", "board_id": "second"}
        # the same board twice (any case, and another system's row between them does not hide it)
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [row, {**row, "system": "eightfold"}, other,
                                                               {**row, "company": "EXAMPLE HOLDINGS", "terms": "", "last_swept": "2026-01-05"}])
        raw = self.notes.read_bytes()
        for args in (["--company", "Example Holdings"], ["--oldest", "1"], ["--company", "Second Example", "--dry-run"]):
            rc, out = self.go(*args, "--notes", str(self.notes), respond=wd_paged(2))
            self.assertEqual((rc, self.calls, self.notes.read_bytes()), (2, [], raw), args)
            self.assertIn("has two rows for one board (EXAMPLE HOLDINGS, workday, host example.wd5.myworkdayjobs.com, board_id example, "
                          "site Careers): the records ending on lines 2 and 5", out)
            self.assertIn("Nothing was asked and nothing was rewritten", out)
        self.assertFalse(self.out.exists())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = harvest.main(["x", "workday", "--list", "--data", str(self.data), "--notes", str(self.notes)])
        self.assertEqual(rc, 2)
        self.assertIn("two rows for one board", out.getvalue())
        # a quoted cell with a line break moves the LINE a record ends on, and the message still names it
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [{**other, "quirks": "two\nlines"}, row, row])
        rc, out = self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(2))
        self.assertIn("the records ending on lines 4 and 5", out)
        # a header that names a column twice: a rewrite would put ONE value in both, so a hand-kept cell would be lost
        header = ",".join(harvest.NOTES_FIELDS).replace("quirks,", "quirks,quirks,")
        self.notes.write_text(header + "\r\nExample Holdings,workday,example.wd5.myworkdayjobs.com,example,Careers,,,first,second,"
                              + "," * (len(harvest.NOTES_FIELDS) - 9) + "\r\n")
        raw = self.notes.read_bytes()
        rc, out = self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(2))
        self.assertEqual((rc, self.calls, self.notes.read_bytes()), (2, [], raw))
        self.assertIn("names the column 'quirks' more than once in its header (line 1)", out)
        # an ordinary file with two DIFFERENT boards of one employer is not a duplicate
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [row, {**row, "site": "Campus"}, {**row, "system": "eightfold"}])
        self.assertEqual(self.go("--company", "Example Holdings", "--notes", str(self.notes), "--dry-run")[0], 0)

    def test_a_boards_turn_is_the_later_of_its_two_dates_and_an_unreadable_check_date_waits(self):
        day = lambda n: (date.today() - timedelta(days=n)).isoformat()                      # noqa: E731
        turn = lambda **cells: harvest.last_turn(cells)                                     # noqa: E731
        # swept long ago and tried (and failed) yesterday: the turn is YESTERDAY, the later of the two
        self.assertEqual(turn(last_swept=day(40), last_attempted=day(1), last_outcome="failed"), date.fromisoformat(day(1)))
        self.assertEqual(turn(last_swept=day(1), last_attempted=day(40), last_outcome="failed"), date.fromisoformat(day(1)))
        # an answered attempt later than the sweep is a vocabulary pass: no turn; one ON the day of the sweep is the sweep
        self.assertEqual(turn(last_swept=day(40), last_attempted=day(1), last_outcome="answered"), date.fromisoformat(day(40)))
        self.assertEqual(turn(last_swept=day(3), last_attempted=day(3), last_outcome="answered"), date.fromisoformat(day(3)))
        self.assertIsNone(turn(last_swept="", last_attempted=day(1), last_outcome="answered"))
        self.assertIsNone(turn())
        # a held board whose map row has no readable check date has not been re-checked: it waits
        held = {"last_attempted": day(2), "last_outcome": "refused"}
        self.assertEqual([harvest.waiting_on_recheck({"last_checked": c}, held) for c in ("", "soon", None, day(2), day(1))],
                         [True, True, True, True, False])
        self.assertEqual([harvest.waiting_on_recheck({"last_checked": ""}, {"last_attempted": day(2), "last_outcome": o})
                          for o in ("refused", "gone", "unusable", "failed", "answered", "")], [True, True, True, False, False, False])
        self.assertFalse(harvest.waiting_on_recheck({"last_checked": ""}, {"last_attempted": "", "last_outcome": "refused"}))
        self.assertEqual(harvest.held_text(held), f"a check made on or before {day(2)} does not count; eligible after a probe dated "
                                                  f"{day(1)} or later, or name it with --company")

    def test_every_outcome_is_stamped_and_a_failed_attempt_keeps_the_last_sweeps_figures(self):
        base = {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
                "site": "Careers", "last_swept": "2026-01-05", "sweep_id": "old-sweep", "listings_seen": "41", "listings_kept": "6",
                "terms": "board term"}
        cases = ((403, "refused"), (401, "refused"), (404, "gone"), (410, "gone"), (400, "unusable"), (418, "unusable"),
                 (503, "failed"), (0, "failed"), (429, "failed"))
        for n, (status, outcome) in enumerate(cases):
            harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [base])
            self.out = self.priv / f"outcome{n}"
            self.go("--company", "Example Holdings", "--notes", str(self.notes), "--sweep-id", "new-sweep",
                    respond=lambda url, body: (status, "", url))
            row = csv_rows(self.notes)[0]
            self.assertEqual((row["last_attempted"], row["last_outcome"]), (TODAY, outcome), status)
            self.assertEqual((row["last_swept"], row["sweep_id"], row["listings_seen"], row["listings_kept"], row["terms"]),
                             ("2026-01-05", "old-sweep", "41", "6", "board term"), status)
            self.assertEqual(self.report()["employers"][0]["outcome"], outcome)
            # EVERY stop is a board issue: none is silent, whatever the outcome
            self.assertEqual(len(self.report()["board_issues"]), 1, status)
        # a redirect elsewhere; a shape that is not the system's; a response longer than the read limit
        odd = (("https://other.vendor.example/x", wd_page(1, 0, 1), "gone", "redirected"),
               ("u", "[]", "unusable", "unexpected"),
               ("u", adapters.Cut('{"total": 1, "jobPostings": ['), "unusable", "too-large"))
        for n, (final, body, outcome, kind) in enumerate(odd):
            harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [base])
            self.out = self.priv / f"outcome-odd{n}"
            rc, out = self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=lambda url, b: (200, body, final))
            self.assertEqual(csv_rows(self.notes)[0]["last_outcome"], outcome)
            issue, = self.report()["board_issues"]
            self.assertEqual((issue["kind"], rc), (kind, 1))
            self.assertIn(f"[{kind}]: {issue['seen']}", out)
        # too large is SAID, in those words, and never called a wrong shape
        self.assertIn("too large to read in one response", issue["seen"])
        self.assertIn("too large to read in one response", self.report()["employers"][0]["stopped"])
        self.assertNotIn("unexpected shape", json.dumps(self.report()))
        self.assertIn("records the row as `partial`", issue["then"])
        self.assertIn("ats_probe.py", issue["recheck"])

    def test_a_board_that_answered_and_then_refused_is_swept_and_waits_for_the_probe(self):
        answers = iter([None])                                    # the first term answers; the second is refused

        def respond(url, body):
            return wd_paged(2)(url, body) if next(answers, 0) is None else (403, "", url)
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=respond)
        e = self.report()["employers"][0]
        row = csv_rows(self.notes)[0]
        self.assertEqual((e["kept"], e["outcome"], row["last_swept"], row["listings_seen"], row["last_outcome"]),
                         (2, "refused", TODAY, "2", "refused"))
        self.out = self.priv / "out2"
        dry = self.go("--oldest", "5", "--notes", str(self.notes), "--dry-run")[1]
        self.assertIn("WAITING ON A RE-CHECK: 1 board(s)", dry)
        self.assertNotIn("would search Example Holdings", dry)

    def test_a_board_whose_host_was_stopped_earlier_was_not_tried_and_is_not_stamped(self):
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows.insert(1, {**rows[0], "company": "Example Holdings Campus", "site": "Campus"})
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        self.go("--company", "Example Holdings", "--company", "Example Holdings Campus", "--notes", str(self.notes),
                respond=lambda url, body: (403, "", url))
        self.assertEqual([(r["company"], r["last_outcome"]) for r in csv_rows(self.notes)], [("Example Holdings", "refused")])
        self.assertEqual(self.report()["notes_stamped"], 1)
        self.assertEqual([e["outcome"] for e in self.report()["employers"]], ["refused", "not tried"])

    def test_a_notes_file_with_the_older_header_is_read_and_upgraded_by_the_first_stamp(self):
        old = [c for c in harvest.NOTES_FIELDS if c not in harvest.NOTES_ADDED]
        self.assertEqual(old, ["company", "system", "host", "board_id", "site", "terms", "location_filter", "quirks",
                               "last_swept", "sweep_id", "listings_seen", "listings_kept", "updated_on"])
        kept = {"company": "Second Example", "system": "workday", "host": "second.wd1.myworkdayjobs.com", "board_id": "second",
                "site": "Careers", "terms": "board term", "quirks": "a quirk, kept", "last_swept": "2026-01-05", "listings_seen": "4",
                "updated_on": "2026-01-05"}
        harvest.write_notes(self.notes, old, [kept])
        before = snapshot(self.root)
        rc, out = self.go("--company", "Example Holdings", "--notes", str(self.notes), "--dry-run")
        self.assertEqual((rc, snapshot(self.root)), (0, before))                  # a dry run reads it and leaves it as it is
        self.assertIn("its header predates some columns: a real run adds them", out)
        rc, out = self.run_list_with(str(self.notes))
        self.assertEqual((rc, snapshot(self.root)), (0, before))
        self.assertIn("2026-01-05 | 4 | Second Example", out)
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(2))
        self.assertEqual(self.notes.read_bytes().split(b"\r\n")[0].decode(), ",".join(harvest.NOTES_FIELDS))
        first, second = csv_rows(self.notes)
        self.assertEqual({k: v for k, v in first.items() if v}, kept)             # every cell it had, and blanks for the new columns
        self.assertEqual((second["company"], second["last_attempted"], second["last_outcome"]), ("Example Holdings", TODAY, "answered"))
        # the same upgrade on its own (what a migration runs), and it is a no-op the second time
        harvest.write_notes(self.notes, old + ["a_column_of_their_own"], [{**kept, "a_column_of_their_own": "kept too"}])
        self.assertTrue(harvest.upgrade_notes(self.notes))
        self.assertEqual(self.notes.read_bytes().split(b"\r\n")[0].decode(),
                         ",".join(old[:-1] + list(harvest.NOTES_ADDED) + ["updated_on", "a_column_of_their_own"]))
        self.assertEqual(csv_rows(self.notes)[0]["a_column_of_their_own"], "kept too")
        self.assertFalse(harvest.upgrade_notes(self.notes))
        self.assertFalse(harvest.upgrade_notes(self.priv / "absent.csv"))
        self.assertFalse((self.priv / "absent.csv").exists())
        # a header that lacks an ORIGINAL column is still refused
        self.notes.write_text(",".join(c for c in old if c != "terms") + "\r\n")
        self.calls.clear()
        self.out = self.priv / "out-bad"
        self.assertEqual((self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(1))[0], self.calls), (2, []))

    def run_list_with(self, notes):
        harvest.call = lambda *a, **k: self.calls.append(a) or (503, "", "u")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = harvest.main(["x", "workday", "--list", "--data", str(self.data), "--notes", notes])
        return rc, out.getvalue()

    def test_every_run_reads_and_stamps_the_default_notes_unless_told_not_to(self):
        default = self.priv / "data" / "ats_boards" / "board_notes.csv"
        harvest.write_notes(default, harvest.NOTES_FIELDS, [
            {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
             "site": "Careers", "terms": "board term one|board term two", "location_filter": "Remote"}])
        # a run that NAMES its employers and gives no --notes: the board's own terms and filter apply, and it is stamped
        dry = self.go("--company", "Example Holdings", "--dry-run")[1]
        self.assertIn("2 term(s) from its notes row", dry)
        self.assertIn(f"notes: {default} is read", dry)
        self.assertIn("a real run stamps every board it tries there", dry)
        self.go("--company", "Example Holdings", respond=wd_paged(2))
        e = self.report()["employers"][0]
        self.assertEqual((e["queries_run"], e["terms_from"], self.report()["notes_file"]),
                         (["board term one", "board term two"], "notes", str(default)))
        self.assertEqual((csv_rows(default)[0]["last_swept"], csv_rows(default)[0]["terms"]), (TODAY, "board term one|board term two"))
        # --notes gives another path, and the default is then neither read nor written
        stamp = default.read_bytes()
        self.out = self.priv / "out-other"
        self.go("--company", "Example Holdings", "--notes", str(self.notes), respond=wd_paged(2))
        self.assertEqual((self.report()["employers"][0]["terms_from"], default.read_bytes()), ("terms file", stamp))
        self.assertEqual(len(csv_rows(self.notes)), 1)
        # --no-notes: nothing read, nothing stamped, and the plan says so
        self.notes.unlink()
        for n, dry in enumerate((["--dry-run"], [])):
            self.out = self.priv / f"out-none{n}"
            rc, out = self.go("--company", "Example Holdings", "--no-notes", *dry, respond=wd_paged(2))
            self.assertEqual(rc, 0)
            self.assertIn("notes: none (--no-notes): no board's own terms or location filter is applied", out)
            self.assertIn("2 term(s) from the terms file", out)
            self.assertEqual((default.read_bytes(), self.notes.exists()), (stamp, False))
        self.assertEqual((self.report()["notes_file"], self.report()["notes_stamped"]), ("", 0))
        self.calls.clear()
        rc, out = self.go("--company", "Example Holdings", "--no-notes", "--notes", str(self.notes), respond=wd_paged(1))
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("not both", out)

    def test_a_date_that_cannot_be_read_is_never_and_the_plan_warns(self):
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
             "site": "Careers", "last_swept": "11/02/2026", "last_attempted": "last week", "last_outcome": "refused", "listings_seen": "9"}])
        for args in (["--company", "Example Holdings"], ["--oldest", "1"]):
            rc, out = self.go(*args, "--notes", str(self.notes), "--dry-run")
            self.assertEqual(rc, 0)
            self.assertIn("WARNING: the notes row for Example Holdings has a `last_swept` that is not a date ('11/02/2026'): it is read as never", out)
            self.assertIn("WARNING: the notes row for Example Holdings has a `last_attempted` that is not a date ('last week')", out)
            self.assertEqual(out.count("WARNING"), 2)
        self.assertIn("1. Example Holdings (example.wd5.myworkdayjobs.com, site Careers): last swept never", out)   # read as never: chosen first
        rc, out = self.run_list_with(str(self.notes))
        self.assertIn("never (unreadable last_swept '11/02/2026') |  | Example Holdings", out)
        self.assertIn("| (unreadable last_attempted 'last week') | ", out)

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
        fine = ("Phase I completed listings head the board", "search redirects to me.example.com",
                "search redirects to me-careers.example.com", "the employer's board lists the recruiters' page",
                "hero reads 'We are hiring'", 'the board is titled "Join our team"', "the applications tab leads to the sign-in page",
                "the empty state says no jobs were found")
        for text in fine:
            self.assertEqual(common.personal(text), "", text)
        # QUOTED TEXT IS CHECKED LIKE ANY OTHER: quotation marks of any kind switch nothing off, so a
        # sentence cannot be carried into the append-only log by wrapping it in them
        for quoted in ("nav label 'My applications' leads to the sign-in page", 'the list page is titled "My list"',
                       "tab reads 'My interviews'", "hero reads 'We believe in people'", "empty state reads 'We found 0 jobs'",
                       'empty state reads "We could not find any jobs"', '"I applied here last week and the portal answered"',
                       "'the link came from my recruiter'", "\u201cI noticed the portal redirects\u201d",
                       "\u2018we found the board had moved\u2019", 'a 5" banner says I applied and a 7" one does not',
                       'the note said "my tracker has this board"'):
            self.assertEqual(common.personal(quoted), "first-person text", quoted)
        self.assertFalse(hasattr(common, "QUOTED"))
        for doc in ((HERE / "ats_mark.py").read_text(encoding="utf-8"), (HERE.parent / "ats_boards" / "README.md").read_text(encoding="utf-8")):
            self.assertIn("checked like any other", " ".join(doc.lower().split()))
        self.assertEqual(common.personal("https://careers.example.com/jobs/555-123-4567", kind="id"), "")  # leak-scan: allow
        caught = {"it was sent to me": "first-person text", "sent it to me.": "first-person text",
                  "I 'applied' here last week": "first-person text", "My recruiter sent the link": "first-person text",
                  "I completed the form and it answered": "first-person text", "we found the board had moved": "first-person text",
                  "call 555-123-4567": "a phone number", "the label reads 'write to someone@example.com'": "a contact address",
                  "careers page https://careers.example.com/jobs/555-123-4567": "a phone number"}  # leak-scan: allow
        for text, why in caught.items():
            self.assertEqual(common.personal(text), why, text)
        # a contraction is first person with either apostrophe: a word processor writes the typographic one
        for text in ("I\u2019ve seen the board answer", "I\u2019m told the portal moved", "we\u2019re told it moved", "We've checked the board",
                     "we\u2019ve seen it", "I\u2019d say it is gone", "we'll see it again"):
            self.assertEqual(common.personal(text), "first-person text", text)
        for text in ("the employer\u2019s board lists the recruiters\u2019 page", "the board\u2019s list is empty", "the site says owe're fine"):
            self.assertEqual(common.personal(text), "", text)


class VocabularyPass(Fixture):
    """--vocab: one page per vocabulary word, what the board reported for each, and nothing kept or written as terms."""

    def setUp(self):
        super().setUp()
        self.words = self.priv / "words.txt"
        self.words.write_text("# neutral words: the real ones are an instance's own\nalpha\nbeta\n\nalpha\n")
        self.totals = {"alpha": 41, "beta": 3}

    def respond(self, url, body):
        total = self.totals[body["searchText"]]
        return 200, wd_page(total, 0, min(20, total), title=f"Example {body['searchText'].title()} Role"), url

    def vocab(self, *args, respond=None):
        return self.go("--vocab", "--vocab-terms", str(self.words), *args, terms=False, respond=respond or self.respond)

    def vocab_report(self):
        return json.loads((self.out / "vocab_report.json").read_text())

    def test_one_page_per_word_the_reported_total_and_the_titles_on_that_page(self):
        rc, out = self.vocab("--company", "Example Holdings", "--notes", str(self.notes), "--sweep-id", "workday-map-2026-01-05")
        self.assertEqual(rc, 0)
        self.assertEqual([(b["searchText"], b["offset"]) for _, b in self.calls], [("alpha", 0), ("beta", 0)])     # ONE page each
        rep = self.vocab_report()
        board = rep["employers"][0]
        self.assertEqual([(w["word"], w["total"], len(w["titles"])) for w in board["words"]], [("alpha", 41, 20), ("beta", 3, 3)])
        self.assertEqual(board["words"][1]["titles"], ["Example Beta Role 0", "Example Beta Role 1", "Example Beta Role 2"])
        self.assertEqual((rep["pull"], rep["words"], rep["complete"], rep["request_ceiling"], board["requests"], board["outcome"]),
                         ("vocabulary", ["alpha", "beta"], True, 3, 2, "answered"))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["vocab_report.json"])      # no harvest was written
        for line in ("alpha                             41  20", "beta                               3  3", "one page per word",
                     "at most 3 request(s) in all", "no board's `terms` is written"):
            self.assertIn(line, out)
        # the notes: the vocabulary date and the attempt, and NOT a sweep; `terms` is a person's to write
        row = csv_rows(self.notes)[0]
        self.assertEqual((row["vocab_on"], row["last_attempted"], row["last_outcome"], row["last_swept"], row["sweep_id"],
                          row["listings_seen"], row["terms"]), (TODAY, TODAY, "answered", "", "", "", ""))
        # it took no turn: the harvest that follows still finds the board at the head of the order
        dry = self.go("--oldest", "1", "--notes", str(self.notes), "--dry-run")[1]
        self.assertIn("1. Example Holdings (example.wd5.myworkdayjobs.com, site Careers): last swept never", dry)
        # and a second pass on the same board says it was already read
        self.out = self.priv / "out2"
        self.assertIn(f"its vocabulary was already read on {TODAY}: once per board is the rule",
                      self.vocab("--company", "Example Holdings", "--notes", str(self.notes), "--dry-run")[1])

    def test_a_boards_own_terms_are_neither_asked_nor_changed(self):
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            {"company": "Example Holdings", "system": "workday", "host": "example.wd5.myworkdayjobs.com", "board_id": "example",
             "site": "Careers", "terms": "board term", "location_filter": "Nowhere", "last_swept": "2026-01-05", "listings_seen": "9"}])
        rc, out = self.vocab("--company", "Example Holdings", "--notes", str(self.notes))
        self.assertEqual([b["searchText"] for _, b in self.calls], ["alpha", "beta"])
        self.assertNotIn("location filter of", out)                 # the plan does not claim a filter the pass never applies
        row = csv_rows(self.notes)[0]
        self.assertEqual((row["terms"], row["location_filter"], row["last_swept"], row["listings_seen"], row["vocab_on"]),
                         ("board term", "Nowhere", "2026-01-05", "9", TODAY))
        self.assertEqual(len(self.vocab_report()["employers"][0]["words"][0]["titles"]), 20)     # no location filter either

    def test_the_words_come_from_a_private_file_and_the_script_holds_none(self):
        default = self.priv / "data" / "ats_boards" / "vocab.txt"
        rc, out = self.go("--vocab", "--company", "Example Holdings", terms=False, respond=self.respond)      # no file, no --vocab-terms
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("does not exist", out)
        self.assertIn("this script holds none", out)
        default.parent.mkdir(parents=True)
        default.write_text("# only comments\n")
        rc, out = self.go("--vocab", "--company", "Example Holdings", terms=False, respond=self.respond)
        self.assertEqual((rc, self.calls), (2, []))
        default.write_text("beta\n")
        rc, out = self.go("--vocab", "--company", "Example Holdings", terms=False, respond=self.respond)
        self.assertEqual((rc, [b["searchText"] for _, b in self.calls]), (0, ["beta"]))
        self.assertEqual(harvest.default_vocab(), default)
        # a word list is one person's search too: never read from a public path
        self.calls.clear()
        self.out = self.priv / "out2"
        public = self.root / "framework" / "ats_boards" / "words.txt"
        rc, out = self.go("--vocab", "--vocab-terms", str(public), "--company", "Example Holdings", terms=False, respond=self.respond)
        self.assertEqual((rc, self.calls, public.exists()), (2, [], False))
        self.assertIn("PUBLIC", out)

    def test_what_the_pass_does_not_take_and_what_it_leaves_alone(self):
        for bad in (["--terms", str(self.terms)], ["--all"], ["--max-pages", "3"]):
            rc, out = self.vocab("--company", "Example Holdings", *bad)
            self.assertEqual((rc, self.calls), (2, []), bad)
        rc, out = self.go("--company", "Example Holdings", "--vocab-terms", str(self.words), respond=self.respond)   # the word list, no --vocab
        self.assertEqual((rc, self.calls), (2, []))
        self.assertFalse(self.out.exists())
        before = snapshot(self.root)
        rc, out = self.vocab("--company", "Example Holdings", "--company", "Excluded Example Group", "--dry-run")
        self.assertEqual((rc, self.calls, snapshot(self.root)), (0, [], before))
        for line in ("vocabulary pass, 1 board(s) to search, 1 skipped", "word: alpha", "word: beta", "2 vocabulary word(s), at most 3 request(s)",
                     "a real run stamps every board it tries there (`last_attempted`, `last_outcome` and, when the board answers, `vocab_on`)"):
            self.assertIn(line, out)
        # an excluded employer is never contacted, in this mode as in a harvest
        self.vocab("--company", "Example Holdings", "--company", "Excluded Example Group")
        self.assertTrue(self.calls and all("example.wd5" in u for u, _ in self.calls))
        self.assertEqual(self.vocab_report()["totals"]["excluded_employers"], 1)
        # one pass, one folder; a folder that holds a harvest is fine (the first sweep's own folder)
        self.calls.clear()
        self.assertEqual((self.vocab("--company", "Example Holdings")[0], self.calls), (2, []))
        self.out = self.priv / "sweep"
        self.go("--company", "Example Holdings", respond=wd_paged(1))
        self.assertEqual(self.vocab("--company", "Example Holdings")[0], 0)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()),
                         ["harvest.json", "harvest_dropped.json", "harvest_report.json", "vocab_report.json"])

    def test_a_pass_that_only_failed_stamps_nothing_so_the_board_keeps_its_turn(self):
        default = self.priv / "data" / "ats_boards" / "board_notes.csv"
        self.terms.write_text("example query\n")

        def respond(url, body):                                   # the first board times out; the others answer
            return (0, "", url) if "example.wd5" in url else self.respond(url, body)
        rc, out = self.vocab("--oldest", "2", respond=respond)
        rep = self.vocab_report()
        self.assertEqual([(e["company"], e["outcome"]) for e in rep["employers"]], [("Example Holdings", "failed"), ("Second Example", "answered")])
        # the failed board has NO row at all: no attempt date that would move it to the back of the order
        self.assertEqual([(r["company"], r["vocab_on"], r["last_attempted"]) for r in csv_rows(default)], [("Second Example", TODAY, TODAY)])
        self.assertEqual(rep["notes_stamped"], 1)
        self.assertIn("the vocabulary pass failed here and stamped nothing, so the board keeps its place in the order", out)
        self.assertEqual([i["kind"] for i in rep["board_issues"]], ["failed"])                 # and it is not silent
        # the harvest that follows chooses the SAME two boards, the failed one still first
        self.out = self.priv / "out-harvest"
        dry = self.go("--oldest", "2", "--dry-run")[1]
        self.assertEqual(re.findall(r"^    \d+\. (.+?) \(", dry, re.M), ["Example Holdings", "Second Example"])
        # a refusal in a vocabulary pass IS stamped (the board is then held), and a pass in which no board answered exits 1
        self.out = self.priv / "out-refused"
        rc, out = self.vocab("--company", "Example Holdings", respond=lambda url, body: (403, "", url))
        self.assertEqual((rc, [r["last_outcome"] for r in csv_rows(default) if r["company"] == "Example Holdings"]), (1, ["refused"]))
        self.assertIn("next: NO BOARD ANSWERED, so there is nothing to read", out)

    def test_the_words_file_drops_a_repeat_in_another_case_and_says_what_a_line_of_several_words_does(self):
        self.words.write_text("alpha\nALPHA\nAlpha  \nbeta\nalpha beta\nAlpha   Beta\n")
        self.totals["alpha beta"] = 2
        rc, dry = self.vocab("--company", "Example Holdings", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("vocabulary: 3 word(s) from", dry)
        self.assertIn("NOTE: 3 line(s) of the vocabulary file repeat an earlier word in another case and were left out", dry)
        self.assertIn("NOTE: 1 line(s) of the vocabulary file hold more than one word", dry)
        self.assertEqual(re.findall(r"^      word: (.+)$", dry, re.M), ["alpha", "beta", "alpha beta"])
        self.assertEqual(harvest.read_words(self.words), (["alpha", "beta", "alpha beta"], 3, 1))
        self.words.write_text("alpha\nbeta\n")
        self.assertNotIn("NOTE: ", self.vocab("--company", "Example Holdings", "--dry-run")[1].replace("NOTE: role_criteria", ""))

    def test_the_default_word_list_goes_through_the_boundary_guard(self):
        # an instance whose private/ is a link into the public tree: the DEFAULT vocabulary path is then public
        root = Path(tempfile.mkdtemp()).resolve()
        (root / "framework" / "inside" / "data" / "ats_boards").mkdir(parents=True)
        os.symlink(root / "framework" / "inside", root / "private")
        (root / "private" / "data" / "ats_boards" / "vocab.txt").write_text("alpha\n")
        outside = Path(tempfile.mkdtemp()).resolve()
        real = common.REPO_ROOT
        common.REPO_ROOT = root
        self.addCleanup(setattr, common, "REPO_ROOT", real)
        self.assertTrue(common.in_public_repo(harvest.default_vocab()))
        harvest.call = lambda *a, **k: self.calls.append(a) or (200, wd_page(1, 0, 1), a[0])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = harvest.main(["x", "workday", "--vocab", "--data", str(self.data), "--profile", str(self.profile),
                               "--out", str(outside / "out"), "--company", "Example Holdings", "--no-notes"])
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("refusing the vocabulary file", buf.getvalue())
        self.assertFalse((outside / "out").exists())

    def test_the_stated_ceiling_is_true_and_a_refusal_is_asked_once(self):
        first = {"done": False}

        def throttled_once(url, body):
            if not first["done"]:
                first["done"] = True
                return 429, "", url
            return self.respond(url, body)
        rc, out = self.vocab("--company", "Example Holdings", "--company", "Second Example", "--notes", str(self.notes), respond=throttled_once)
        ceiling = int(re.search(r"at most (\d+) request\(s\) in all", out).group(1))
        self.assertEqual((ceiling, self.vocab_report()["request_ceiling"], len(self.calls)), (6, 6, 5))     # 2 boards x (2 words + the re-ask)
        self.assertEqual(self.vocab_report()["totals"]["requests"], 5)
        # a refusal: one request, no word read, the attempt stamped, and no vocabulary date
        self.calls.clear()
        self.out = self.priv / "out2"
        self.notes.unlink()
        rc, out = self.vocab("--company", "Example Holdings", "--notes", str(self.notes), respond=lambda url, body: (403, "", url))
        rep = self.vocab_report()
        self.assertEqual((len(self.calls), rep["employers"][0]["words"], rep["employers"][0]["outcome"], [i["kind"] for i in rep["board_issues"]]),
                         (1, [], "refused", ["refused"]))
        row = csv_rows(self.notes)[0]
        self.assertEqual((row["vocab_on"], row["last_outcome"], row["last_swept"]), ("", "refused", ""))
        # a total at the system's reporting cap is said to be a floor; a transient failure costs that word only
        self.calls.clear()
        self.out = self.priv / "out3"
        self.totals = {"alpha": 2000, "beta": 3}
        answers = iter([None, (503, "", "u")])
        self.vocab("--company", "Example Holdings", respond=lambda url, body: next(answers, None) or self.respond(url, body))
        words = self.vocab_report()["employers"][0]["words"]
        self.assertIn("floor", words[0]["note"])
        self.assertEqual((words[1]["total"], words[1]["titles"]), (None, []))


class AWholeBoardSystem(Fixture):
    """A system whose API returns the whole board in one request and has no keyword search: one pull, terms matched here."""
    TITLES = ("Example Alpha Lead", "Example Beta Analyst", "Alpha Beta Clerk", "Example Gamma Clerk", "Apprentice Alpha Lead")

    def setUp(self):
        super().setUp()
        live = dict(source="list_one", site="", browserless="yes", verdict_source="probe", job_fetch_ok="yes", board_status="live",
                    status_on=TODAY, last_checked=TODAY)
        common.write_rows(self.data / "ats" / "greenhouse.csv", [
            common.blank_row(**{**live, "company": "Example Holdings", "host": "job-boards.example-vendor.test", "board_id": "exampleholdings"}),
            common.blank_row(**{**live, "company": "Second Example", "host": "", "board_id": "secondexample"}),
            common.blank_row(**{**live, "company": "Third Example", "host": "job-boards.example-vendor.test", "board_id": "thirdexample"})])
        self.terms.write_text("alpha\nbeta\nalpha lead\ndelta\n")
        self.cap = adapters.CAPABILITIES["greenhouse"]

    def board(self, url, body=None):
        return 200, json.dumps({"jobs": [{"id": 4000 + i, "title": t, "location": {"name": "Distributed"}}
                                         for i, t in enumerate(self.TITLES)]}), url

    def gh(self, *args, respond=None, **kw):
        return self.go(*args, system="greenhouse", respond=respond or self.board, **kw)

    def test_the_capabilities_say_what_the_scripts_then_do(self):
        self.assertEqual((self.cap["keyword"], self.cap["paging"], self.cap["page_size"], self.cap["description"]),
                         (adapters.LOCAL, adapters.WHOLE_BOARD, None, "content"))
        self.assertEqual((adapters.ADAPTERS["greenhouse"].ids, adapters.ADAPTERS["greenhouse"].api_host), (("board_id",), "boards-api.greenhouse.io"))

    def test_one_request_per_board_whatever_the_number_of_terms(self):
        dry = self.gh("--company", "Example Holdings", "--company", "Second Example", "--max-pages", "9", "--dry-run")[1]
        self.assertEqual(self.calls, [])
        for line in ("one request per board, whatever the number of terms; at most 4 request(s) in all",
                     "NOTE: the API has no keyword search: the board is pulled once per run and each term is matched against the titles "
                     "by WHOLE WORD",
                     "NOTE: every employer's board is asked on ONE shared API host, so a refusal (401/403) or a second 429 from it stops "
                     "the run for every remaining board of this system",
                     "would search Example Holdings (greenhouse job-boards.example-vendor.test, board_id exampleholdings): 4 term(s) from "
                     "the terms file, at most 2 request(s)",
                     "would search Second Example (greenhouse no host, board_id secondexample)"):
            self.assertIn(line, dry)
        # each caution is printed ONCE: the generated line is left out where the module's own note states it
        self.assertEqual((dry.count("shared API host"), dry.count("no keyword search"), dry.count("asked on boards-api")), (1, 1, 0))
        notes = [line for line in dry.splitlines() if line.startswith("  NOTE: ")]
        self.assertEqual(len(notes), len(set(notes)))
        self.assertEqual(adapters.ADAPTERS["greenhouse"].notes_cover, ("keyword", "api_host"))
        # a system that declares a shared host and no note of its own still gets the generated caution
        self.assertIn("every board of this system is asked on www.amazon.jobs", " ".join(harvest.capability_notes("amazon-jobs", False)))
        rc, out = self.gh("--company", "Example Holdings", "--company", "Second Example", "--max-pages", "9")
        self.assertEqual(rc, 0)
        self.assertEqual([u for u, _ in self.calls], ["https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs",
                                                      "https://boards-api.greenhouse.io/v1/boards/secondexample/jobs"])
        self.assertTrue(all(body is None for _, body in self.calls))                 # a GET with no term in it
        rep = self.report()
        e = rep["employers"][0]
        # alpha finds three titles (one is dropped by the level word), beta one more and one already seen,
        # "alpha lead" two already seen, and delta nothing: a duplicate is counted, never kept twice
        self.assertEqual((e["requests"], e["pages"], e["queries_run"], e["board_total"]), (1, 1, ["alpha", "beta", "alpha lead", "delta"], 5))
        self.assertEqual((e["listings_seen"], e["dropped_level"], e["kept"], e["duplicates"], e["truncated"]), (4, 1, 3, 3, []))
        mine = [r for r in self.records() if r["company"] == "Example Holdings"]
        self.assertEqual([(r["title"], r["query"], r["job_id"]) for r in mine],
                         [("Example Alpha Lead", "alpha", "4000"), ("Alpha Beta Clerk", "alpha", "4002"), ("Example Beta Analyst", "beta", "4001")])
        self.assertEqual((mine[0]["url"], mine[0]["api_url"], mine[0]["fetch_key"], mine[0]["posted"]),
                         ("https://job-boards.greenhouse.io/exampleholdings/jobs/4000",
                          "https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000", "4000", ""))
        self.assertEqual((rep["request_ceiling"], rep["totals"]["requests"], rep["totals"]["screened"]), (4, 2, 8))
        # `screened` here is listings that MATCHED A TERM, not the boards: the report and the run both say so,
        # the boards' own size is beside it, and a whole-board system reports no page limit it never used
        self.assertEqual((rep["totals"]["board_total"], rep["max_pages"]), (10, None))
        self.assertIn("listings whose title matched a term", rep["screened_means"])
        self.assertIn("8 listing(s) matched a term (screened; the boards hold 10 in all)", out)
        self.assertNotIn("Example Gamma Clerk", json.dumps(self.records()))          # no term's words are in that title
        # the description is established (`content`), so the closing line sends the postings to the fetcher itself
        self.assertIn("then fetch the survivors' postings with framework/scripts/ats_fetch_postings.py", out)
        self.assertNotIn("fetches none of these", out)
        self.assertNotIn("fallback_urls.json", out)

    def test_a_boards_own_terms_and_all_are_one_request_too(self):
        default = self.priv / "data" / "ats_boards" / "board_notes.csv"
        harvest.write_notes(default, harvest.NOTES_FIELDS, [
            {"company": "Example Holdings", "system": "greenhouse", "host": "job-boards.example-vendor.test", "board_id": "exampleholdings",
             "site": "", "terms": "gamma|beta clerk"}])
        self.gh("--company", "Example Holdings")
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["terms_from"], e["kept"]), (1, "notes", 2))
        self.assertEqual(csv_rows(default)[0]["last_swept"], TODAY)
        self.calls.clear()
        self.out = self.priv / "out-all"
        rc, out = self.gh("--company", "Example Holdings", "--all", terms=False)
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["listings_seen"], e["kept"], e["dropped_level"], e["notes"]), (1, 5, 4, 1, []))
        self.assertEqual(self.report()["screened_means"], "listings the searches returned, before any drop")     # --all: every listing
        self.assertIn("5 listing(s) seen (screened)", out)

    def test_the_ceiling_holds_and_a_refusal_on_the_shared_host_ends_the_run_for_the_rest(self):
        first = {"done": False}

        def throttled_once(url, body=None):
            if not first["done"]:
                first["done"] = True
                return 429, "", url
            return self.board(url)
        self.gh("--company", "Example Holdings", "--company", "Second Example", respond=throttled_once)
        rep = self.report()
        self.assertEqual((len(self.calls), rep["request_ceiling"], [e["requests"] for e in rep["employers"]]), (3, 4, [2, 1]))
        # one board refuses: the API host is every board's, so the two after it are NOT asked, and are not stamped
        self.calls.clear()
        self.out = self.priv / "out2"
        rc, out = self.gh("--company", "Example Holdings", "--company", "Second Example", "--company", "Third Example",
                          "--notes", str(self.notes), respond=lambda url, body=None: (403, "", url))
        rep = self.report()
        self.assertEqual((len(self.calls), [e["requests"] for e in rep["employers"]]), (1, [1, 0, 0]))
        self.assertEqual({e["stopped"] for e in rep["employers"][1:]}, {"not asked: this host refused a search (HTTP 403) earlier in this run"})
        self.assertEqual([(r["company"], r["last_outcome"]) for r in csv_rows(self.notes)], [("Example Holdings", "refused")])
        self.assertEqual(rep["notes_stamped"], 1)
        # a response that is not the system's (or was cut short by its size) is never read in part
        self.calls.clear()
        self.out = self.priv / "out3"
        self.gh("--company", "Second Example", respond=lambda url, body=None: (200, '{"jobs": [{"id": 1, "title": "Example"', url))
        e = self.report()["employers"][0]
        self.assertEqual((len(self.calls), e["kept"], e["outcome"]), (1, 0, "unusable"))
        self.assertIn("unexpected shape", e["stopped"])
        self.assertEqual([i["kind"] for i in self.report()["board_issues"]], ["unexpected"])

    def test_429s_are_counted_per_host_so_a_shared_host_stops_at_its_second(self):
        waits = []
        harvest.time.sleep = waits.append
        self.addCleanup(setattr, harvest.time, "sleep", lambda s: None)
        turn = {"n": 0}

        def respond(url, body=None):                              # every board's FIRST ask draws a 429; its re-ask answers
            turn["n"] += 1
            return (429, "", url) if turn["n"] in (1, 3) else self.board(url)
        rc, out = self.gh("--company", "Example Holdings", "--company", "Second Example", "--company", "Third Example",
                          "--notes", str(self.notes), respond=respond)
        rep = self.report()
        # board one: 429, thirty seconds, asked again, answered. Board two: the HOST's second 429: no wait, no re-ask,
        # and board three is not asked at all. Counted per board this was three waits and six requests
        self.assertEqual(([u.rsplit("/", 2)[1] for u, _ in self.calls], waits.count(30)), (["exampleholdings"] * 2 + ["secondexample"], 1))
        self.assertEqual([(e["requests"], e["outcome"]) for e in rep["employers"]], [(2, "answered"), (1, "failed"), (0, "not tried")])
        self.assertIn("a second 429 in this run from this host", rep["employers"][1]["stopped"])
        self.assertEqual(rep["employers"][2]["stopped"], "not asked: this host answered 429 and was left alone earlier in this run")
        self.assertLessEqual(rep["totals"]["requests"], rep["request_ceiling"])
        self.assertEqual([(i["company"], i["kind"]) for i in rep["board_issues"]], [("Second Example", "throttled")])
        self.assertIn("do not run against boards-api.greenhouse.io again today", rep["board_issues"][0]["then"])
        self.assertEqual([(r["company"], r["last_outcome"]) for r in csv_rows(self.notes)],
                         [("Example Holdings", "answered"), ("Second Example", "failed")])
        self.assertEqual(rc, 0)

    def test_a_404_here_is_a_wrong_token_or_a_move_and_is_marked_not_probed(self):
        rc, out = self.gh("--company", "Example Holdings", "--notes", str(self.notes), respond=lambda url, body=None: (404, "", url))
        issue, = self.report()["board_issues"]
        self.assertEqual((rc, issue["kind"], "recheck" in issue, csv_rows(self.notes)[0]["last_outcome"]), (1, "gone", False, "gone"))
        self.assertIn("a 404 is a wrong board token or an employer that moved to another system", issue["seen"])
        e = self.report()["employers"][0]                           # a board that did not answer ran no term and has no size
        self.assertEqual((e["queries_run"], "board_total" in e), ([], False))
        self.assertEqual(marker_parse(issue["then"]), ("greenhouse", "Example Holdings", "retired"))
        self.assertIn("corrected", issue["or"])
        self.assertIn("moved", issue["or"])
        said = out[out.index("BOARD ISSUES"):]
        self.assertNotIn("ats_probe.py", said)
        # and the held board's line in the next plan gives the marks, not a probe command
        self.out = self.priv / "out2"
        dry = self.gh("--oldest", "3", "--notes", str(self.notes), "--dry-run")[1]
        waiting = dry[dry.index("WAITING ON A RE-CHECK"):dry.index("would search")]
        self.assertIn("Example Holdings (job-boards.example-vendor.test, board_id exampleholdings): gone on", waiting)
        self.assertIn("correct, move or retire it with ats_mark.py", waiting)
        self.assertNotIn("ats_probe.py", waiting)
        # the shared front-end host tells no two boards apart: the board id is on the choice lines and in --list
        self.assertIn("1. Second Example (no host, board_id secondexample): last swept never", dry)
        self.assertIn("2. Third Example (job-boards.example-vendor.test, board_id thirdexample): last swept never", dry)

    def test_a_response_over_the_read_limit_is_said_to_be_too_large_and_is_never_read_in_part(self):
        body = adapters.Cut('{"jobs": [{"id": 1, "title": "Example Alpha Lead"}')
        rc, out = self.gh("--company", "Example Holdings", "--notes", str(self.notes), respond=lambda url, b=None: (200, body, url))
        e, (issue,) = self.report()["employers"][0], self.report()["board_issues"]
        self.assertEqual((rc, len(self.calls), e["kept"], e["outcome"], issue["kind"]), (1, 1, 0, "unusable", "too-large"))
        self.assertIn(f"too large to read in one response (more than {adapters.READ_LIMIT:,} bytes); none of it was read", issue["seen"])
        self.assertIn("ats_probe.py", issue["recheck"])
        self.assertIn("`partial`", issue["then"])
        self.assertNotIn("unexpected shape", out)
        self.assertEqual(csv_rows(self.notes)[0]["last_outcome"], "unusable")
        # held like a refusal: the rule does not choose it again before a later-dated probe
        self.out = self.priv / "out2"
        dry = self.gh("--oldest", "1", "--notes", str(self.notes), "--dry-run")[1]
        self.assertIn("1. Second Example", dry)
        self.assertIn(f"Example Holdings (job-boards.example-vendor.test, board_id exampleholdings): unusable on {TODAY}", dry)

    def test_identity_that_no_code_can_prove_is_marked_and_noted_and_holds_nothing_back(self):
        fields, rows = common.read_rows(self.data / "ats" / "greenhouse.csv")
        rows[1].update(confirmed_on=TODAY, confirmed_by="sample titles compared")
        common.write_rows(self.data / "ats" / "greenhouse.csv", rows)
        self.assertEqual(self.cap["identity"], adapters.BY_EYE)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = harvest.main(["x", "greenhouse", "--list", "--data", str(self.data), "--no-notes"])
        listed = out.getvalue()
        self.assertEqual((rc, listed.count("(identity not confirmed)")), (0, 2))
        self.assertIn("company | host | board_id | site |", listed)
        self.assertIn("| Second Example |  | secondexample |  |", listed)
        self.assertNotIn("| Second Example |  | secondexample |  | " + TODAY + " |  |  |    (identity", listed)
        self.assertIn("NOTE: 2 row(s) are marked `identity not confirmed`", listed)
        self.assertIn("ats_mark.py ... confirmed", listed)
        # a plan that includes such a row prints ONE note, names them, and goes ahead
        rc, dry = self.gh("--company", "Example Holdings", "--company", "Second Example", "--company", "Third Example", "--dry-run")
        self.assertEqual((rc, dry.count("have no `confirmed_on`")), (0, 1))
        self.assertIn("NOTE: 2 board(s) in this plan have no `confirmed_on` (Example Holdings, Third Example)", dry)
        self.assertIn("A warning only: the run goes ahead", dry)
        rc, out = self.gh("--company", "Example Holdings")
        self.assertEqual((rc, len(self.calls)), (0, 1))
        self.assertNotIn("have no `confirmed_on`", self.gh("--company", "Second Example", "--dry-run")[1])
        # a system that flags nothing prints neither
        rc, wd = self.go("--company", "Example Holdings", "--dry-run")
        self.assertNotIn("confirmed_on", wd)

    def test_oldest_on_a_system_nothing_has_probed_says_why_as_list_does(self):
        fields, rows = common.read_rows(self.data / "ats" / "greenhouse.csv")
        for r in rows:
            r.update(browserless="unknown", board_status="unverified", status_on="", last_checked="", verdict_source="", job_fetch_ok="")
        common.write_rows(self.data / "ats" / "greenhouse.csv", rows)
        rc, out = self.gh("--oldest", "3", "--dry-run")
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn("nothing a script can search yet. The 3 row(s) of greenhouse here are (browserless / board_status): 3 unknown / "
                      "unverified.", out)
        self.assertIn(f"python3 framework/scripts/ats_probe.py {self.data}/ats/greenhouse.csv --only-unchecked", out)
        self.assertIn("python3 framework/scripts/build_ats_index.py", out)
        # a row the probe HAS checked and could not place is never sent back to the probe: the table must not lead in a circle
        for r in rows:
            r.update(last_checked=TODAY, verdict_source="probe", method="greenhouse boards-api search HTTP 404; browser UA")
        common.write_rows(self.data / "ats" / "greenhouse.csv", rows)
        rc, out = self.gh("--company", "Example Holdings", "--dry-run")
        self.assertEqual(rc, 2)
        self.assertIn(f"next: do NOT probe it again as it stands: the probe checked it on {TODAY} and wrote: greenhouse boards-api "
                      "search HTTP 404; browser UA. on this system a 404 is a wrong board token", out)
        self.assertNotIn("ats_probe.py", out)
        rc, listed = self.gh("--oldest", "3", "--dry-run")
        self.assertIn("Every row here has already been checked, so --only-unchecked would probe none", listed)
        self.assertNotIn("ats_probe.py", listed)

    def test_the_vocabulary_of_a_whole_board_is_counted_locally_from_one_request(self):
        words = self.priv / "words.txt"
        words.write_text("alpha\nbeta\ndelta\nexample\n")
        dry = self.gh("--vocab", "--vocab-terms", str(words), "--company", "Example Holdings", "--dry-run", terms=False)[1]
        self.assertIn("one request per board, whatever the number of words; at most 2 request(s) in all", dry)
        self.assertIn("each term is matched against the titles by WHOLE WORD", dry)
        rc, out = self.gh("--vocab", "--vocab-terms", str(words), "--company", "Example Holdings", "--notes", str(self.notes), terms=False)
        self.assertEqual((rc, len(self.calls), self.calls[0]), (0, 1, ("https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs", None)))
        board = json.loads((self.out / "vocab_report.json").read_text())["employers"][0]
        self.assertEqual((board["counted"], board["board_total"], board["requests"]), ("locally", 5, 1))
        # level words are not applied here: the title a harvest would drop is counted with the rest
        self.assertEqual([(w["word"], w["total"]) for w in board["words"]], [("alpha", 3), ("beta", 2), ("delta", 0), ("example", 3)])
        self.assertIn("Apprentice Alpha Lead", board["words"][0]["titles"])
        self.assertEqual(board["words"][1]["titles"], ["Example Beta Analyst", "Alpha Beta Clerk"])
        self.assertIn("counted locally, 5 listing(s) on the board", out)
        # the whole board is in hand, so the titles NO word matched are listed too: they show what the list lacks
        self.assertEqual((board["unmatched_total"], board["unmatched_titles"]), (0, []))
        self.TITLES += ("Member of Example Staff", "Zeta Operative")
        words.write_text("alpha\nbeta\ndelta\n")
        self.calls.clear()
        self.out = self.priv / "out-unmatched"
        rc, out = self.gh("--vocab", "--vocab-terms", str(words), "--company", "Example Holdings", "--no-notes", terms=False)
        board = json.loads((self.out / "vocab_report.json").read_text())["employers"][0]
        self.assertEqual((board["unmatched_total"], board["unmatched_titles"], len(self.calls)),
                         (3, ["Example Gamma Clerk", "Member of Example Staff", "Zeta Operative"], 1))
        self.assertRegex(out, r"\(matched no word\)\s+3  3   \(in the report as `unmatched_titles`")
        self.TITLES = self.TITLES[:5]
        words.write_text("alpha\nbeta\ndelta\nexample\n")
        row = csv_rows(self.notes)[0]
        self.assertEqual((row["vocab_on"], row["last_swept"], row["terms"]), (TODAY, "", ""))
        # no more than a page's worth of titles is kept per word however large the board
        self.TITLES = tuple(f"Example Alpha Role {i}" for i in range(60))
        self.calls.clear()
        self.out = self.priv / "out2"
        self.gh("--vocab", "--vocab-terms", str(words), "--company", "Example Holdings", terms=False)
        word = json.loads((self.out / "vocab_report.json").read_text())["employers"][0]["words"][0]
        self.assertEqual((word["total"], len(word["titles"]), harvest.VOCAB_TITLES), (60, 25, 25))


class ProbingAWholeBoardSystem(unittest.TestCase):
    """The probe on a system with a shared API host: the verdict logic, the sample titles, and the user-agent marker."""
    ROW = {"company": "Example Holdings", "host": "job-boards.example-vendor.test", "board_id": "exampleholdings", "site": ""}
    BOARD = json.dumps({"jobs": [{"id": 4000 + i, "title": f"Example Role {i}", "location": {"name": "Distributed"}} for i in range(7)]})

    def answers(self, *answers):
        asked, it = [], iter(answers)

        def call(url, body=None, accept="application/json"):
            asked.append(url)
            answer = next(it)
            probe.ASKED["retry_after"] = answer[3] if len(answer) > 3 else None          # as ats_adapters.call fills it
            status, body, final = answer[:3]
            return status, body, url if final == "u" else final       # "u": the request ended where it was sent
        real, probe.call = probe.call, call
        self.addCleanup(setattr, probe, "call", real)
        return asked

    def folder(self, *rows):
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        path = d / "ats" / "greenhouse.csv"
        filed = dict(source="list_one", host="job-boards.example-vendor.test", site="", browserless="unknown", identified_on=TODAY,
                     identified_by="vendor-scoped web search", method="identified " + TODAY + " (vendor-scoped web search)")
        common.write_rows(path, [common.blank_row(**{**filed, **row}) for row in rows])
        return path

    def run_probe(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = probe.main(["x", *[str(a) for a in args]])
        return rc, out.getvalue()

    def test_a_board_list_system_is_probed_with_one_request(self):
        # Ashby: the search's answer IS the list a posting is fetched from, so the probe sends ONE request per row
        # and picks the posting from that answer by id; the one request is still the declared probe_request
        a = adapters.ADAPTERS["ashby"]
        row = {"company": "Example Holdings", "host": "jobs.ashbyhq.com", "board_id": "example-holdings", "site": ""}
        ids = [f"0a1b2c3d-4e5f-4a6b-8c7d-{i:012d}" for i in range(7)]
        board = json.dumps({"apiVersion": "1", "jobs": [{"id": j, "title": f"Example Role {i}", "location": "Remote",
                                                         "descriptionHtml": "<p>x</p>"} for i, j in enumerate(ids)]})
        url = adapters.fill(a.probe_request[0], **row)
        asked = self.answers((200, board, "u"))
        res = probe.probe_system("ashby", row, 0)
        self.assertEqual(asked, [url])                                       # one request, the declared one
        self.assertEqual((res.verdict, res.total, res.fetched), ("yes", 7, "yes"))
        self.assertEqual(res.sample, [f"Example Role {i}" for i in range(5)])
        self.assertIn("a 200 does not prove the slug is this employer's", res.method)
        # a first result whose id is not usable: partial, still one request
        asked = self.answers((200, json.dumps({"jobs": [{"id": "not-a-uuid", "title": "x"}]}), "u"))
        res = probe.probe_system("ashby", row, 0)
        self.assertEqual((asked, res.verdict), ([url], "partial"))
        # a search that landed off the API host is not an answer, and nothing is held or asked again
        asked = self.answers((200, board, "https://elsewhere.example.com/x"))
        res = probe.probe_system("ashby", row, 0)
        self.assertEqual((asked, res.verdict), ([url], "unknown"))
        # `remember` holds only a readable list answered by the API host; anything else is left for `fetch` to ask
        for page in (adapters.Page(200, url), adapters.Page(200, "https://elsewhere.example.com/x", True, 1, [{}]),
                     adapters.Page(200, url, too_large=True), adapters.Page(404, url)):
            memo = {}
            a.remember(memo, row, page)
            self.assertEqual(memo, {})
        self.assertIn("board_fetch", probe.__doc__)

    def test_the_verdicts(self):
        asked = self.answers((200, self.BOARD, "u"), (200, '{"id": 4000, "title": "Example Role 0"}', "u"))
        res = probe.probe_system("greenhouse", self.ROW, 0)
        self.assertEqual((res.verdict, res.total, res.fetched), ("yes", 7, "yes"))
        self.assertEqual(asked, ["https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs",
                                 "https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000"])
        # identity is not something a 200 proves: the method says how many titles were shown, and the run shows them
        self.assertEqual(res.method, "greenhouse boards-api list + posting; 5 sample title(s) shown to the run; "
                                     "a 200 does not prove the token is this employer's")
        self.assertEqual(res.sample, [f"Example Role {i}" for i in range(5)])
        for answers, verdict, fetched, said in (
                (((200, self.BOARD, "u"), (404, "", "u")), "partial", "no", "fetch HTTP 404"),
                (((200, self.BOARD, "u"), (200, '{"id": 1}', "u")), "partial", "no", "the posting carried another id than the one asked for"),
                # an error object at 200 has no id: it cannot be told from the posting, so it is never `yes`
                (((200, self.BOARD, "u"), (200, '{"error": "nothing here"}', "u")), "partial", "no", "the posting carried no id"),
                (((200, self.BOARD, "u"), (200, '{"id": null}', "u")), "partial", "no", "the posting carried no id"),
                (((200, self.BOARD, "u"), (200, "[4000]", "u")), "partial", "no", "did not return a JSON object"),
                # an answer counts only from the host that was asked, over https: the fetch, and the list too
                (((200, self.BOARD, "u"), (200, '{"id": 4000}', "https://other.example.com/jobs/4000")), "partial", "no",
                 "the posting fetch did not end on the API host over https"),
                (((200, self.BOARD, "u"), (200, '{"id": 4000}', "http://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/4000")),
                 "partial", "no", "the posting fetch did not end on the API host over https"),
                (((200, self.BOARD, "https://careers.example.com/all"),), "unknown", "", "did not end on boards-api.greenhouse.io over https"),
                (((200, self.BOARD, "http://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs"),), "unknown", "", "not an answer"),
                # a board too large for one response ANSWERS but cannot be read whole: partial, said in those words
                (((200, adapters.Cut(self.BOARD[:40]), "u"),), "partial", "no", "too large to read in one response"),
                (((200, '{"jobs": []}', "u"),), "partial", "no", "no fetchable id in the search result"),
                (((200, '{"jobs": [{"title": "Example"}]}', "u"),), "partial", "no", "no fetchable id in the search result"),
                (((200, '{"positions": []}', "u"),), "unknown", "", "unexpected shape"),
                (((404, "", "u"),), "unknown", "", "search HTTP 404"),
                (((403, "", "u"),), "blocked", "", "search refused (HTTP 403)")):
            asked = self.answers(*answers)
            res = probe.probe_system("greenhouse", self.ROW, 0)
            self.assertEqual((res.verdict, res.fetched, len(asked)), (verdict, fetched, len(answers)), said)
            self.assertIn(said, res.method)
        self.answers((503, "", "u"))
        self.assertTrue(probe.probe_system("greenhouse", self.ROW, 0).transient)
        # the too-large verdict keeps the board `live` and names no shape: no table sends such a row back to the probe
        path = self.folder({"company": "Example Holdings", "board_id": "exampleholdings"})
        self.answers((200, adapters.Cut(self.BOARD[:40]), "u"))
        rc, out = self.run_probe(path)
        row = common.read_rows(path)[1][0]
        self.assertEqual((rc, row["browserless"], row["board_status"], row["job_fetch_ok"], row["open_jobs"]), (0, "partial", "live", "no", ""))
        self.assertIn(f"too large to read in one response (more than {adapters.READ_LIMIT:,} bytes): none of it was read; browser UA", row["method"])
        self.assertNotIn("unexpected shape", row["method"])

    def test_a_refusal_stops_the_shared_host_for_the_rest_of_the_run_and_the_rows_left_are_unchanged(self):
        path = self.folder(*({"company": f"Example {n}", "board_id": f"example{n}"} for n in ("One", "Two", "Three", "Four")))
        before = common.read_rows(path)[1]
        asked = self.answers((403, "", "u"))
        rc, out = self.run_probe(path, "--only-unchecked")
        rows = common.read_rows(path)[1]
        # ONE request: the host said no, so the three rows still to come are not asked and keep every cell they had
        self.assertEqual((rc, asked), (0, ["https://boards-api.greenhouse.io/v1/boards/exampleOne/jobs"]))
        self.assertEqual((rows[0]["browserless"], rows[1:]), ("blocked", before[1:]))
        self.assertEqual(out.count("not asked     boards-api.greenhouse.io refused a search (HTTP 403) earlier in this run"), 3)
        self.assertIn("STOPPED boards-api.greenhouse.io: it refused a search (HTTP 403)", out)
        self.assertIn("NOT ASKED (3), left exactly as they were: Example Two (greenhouse, board_id exampleTwo); Example Three", out)
        # a refused POSTING FETCH stops the host too (the row itself is partial: its search answered)
        path = self.folder({"company": "Example One", "board_id": "exampleOne"}, {"company": "Example Two", "board_id": "exampleTwo"})
        asked = self.answers((200, self.BOARD, "u"), (401, "", "u"))
        rc, out = self.run_probe(path)
        rows = common.read_rows(path)[1]
        self.assertEqual((len(asked), rows[0]["browserless"], rows[1]["browserless"], rows[1]["last_checked"]), (2, "partial", "unknown", ""))
        self.assertIn("refused a posting fetch (HTTP 401)", out)
        # the stop is the RUN's, not the file's: a second file on the same host is not asked either
        one, two = (self.folder({"company": "Example One", "board_id": "exampleOne"}) for _ in range(2))
        asked = self.answers((403, "", "u"))
        rc, out = self.run_probe(one, two)
        self.assertEqual((len(asked), common.read_rows(two)[1][0]["browserless"]), (1, "unknown"))
        # a system whose boards each have a host of their own is stopped a host at a time, not all at once
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        wd = d / "ats" / "workday.csv"
        common.write_rows(wd, [common.blank_row(company=f"Example {n}", source="list_one", host=f"{n}.wd5.myworkdayjobs.com",
                                                board_id="t", site="Careers", browserless="untested") for n in ("one", "two")])
        asked = self.answers((403, "", "u"), (403, "", "u"))
        self.run_probe(wd)
        self.assertEqual(len(asked), 2)

    def test_two_429s_from_the_shared_host_stop_it_for_the_rest_of_the_run(self):
        waits = []
        probe.time.sleep = waits.append
        self.addCleanup(setattr, probe.time, "sleep", lambda s: None)
        path = self.folder(*({"company": f"Example {n}", "board_id": f"example{n}"} for n in ("One", "Two", "Three", "Four")))
        before = common.read_rows(path)[1]
        # row one: a 429, waited out once, then its list and its posting. Row two: the host's SECOND 429
        asked = self.answers((429, "", "u"), (200, self.BOARD, "u"), (200, '{"id": 4000}', "u"), (429, "", "u"))
        rc, out = self.run_probe(path, "--delay", "1")
        rows = common.read_rows(path)[1]
        self.assertEqual((rc, len(asked), waits.count(30)), (0, 4, 1))            # one wait, one re-ask, and never a third 429
        self.assertEqual((rows[0]["browserless"], rows[1:]), ("yes", before[1:]))  # the 429 row and the two after it: unchanged
        self.assertIn("Example Two                  greenhouse  unchanged     greenhouse boards-api search HTTP 429 (a second 429 in this run "
                      "from this host", out)
        self.assertEqual(out.count("not asked     boards-api.greenhouse.io answered 429 and was left alone earlier in this run"), 2)
        self.assertIn("NOT ASKED (2), left exactly as they were: Example Three (greenhouse, board_id exampleThree); Example Four", out)
        # a 429 that asks for longer than a run waits stops the host at once, with no wait
        waits.clear()
        path = self.folder({"company": "Example One", "board_id": "exampleOne"}, {"company": "Example Two", "board_id": "exampleTwo"})
        asked = self.answers((429, "", "u", 900))
        rc, out = self.run_probe(path)
        self.assertEqual((len(asked), [w for w in waits if w >= 30]), (1, []))
        self.assertIn("a 429 asked for a wait of 900s", out)
        # the probe's one HTTP function hands a 429 back at once (the run counts it) and never varies the user agent
        seen, fresh = {}, load("ats_probe")                    # the module as the file defines it: `call` not replaced
        real = adapters.call
        adapters.call = lambda *a, **kw: seen.update(kw) or (200, "{}", "u")
        self.addCleanup(setattr, adapters, "call", real)
        self.assertEqual(fresh.call("https://h.example.com/x")[0], 200)
        self.assertEqual((seen.get("tries"), "ua" in seen, seen.get("info") is fresh.ASKED), (1, False, True))

    def test_the_run_ends_with_the_rebuild_command_and_shows_which_host_it_asks(self):
        path = self.folder({"company": "Example One", "board_id": "exampleOne"})
        asked = self.answers()
        rc, out = self.run_probe(path, "--dry-run")
        # the host that will be ASKED, and the board id that tells the rows of a shared host apart
        self.assertEqual((rc, out.strip(), asked), (0, "would probe Example One (greenhouse boards-api.greenhouse.io, board_id exampleOne)", []))
        self.assertNotIn("build_ats_index", out)                               # a dry run changed nothing
        asked = self.answers((200, self.BOARD, "u"), (200, '{"id": 4000}', "u"))
        rc, out = self.run_probe(path)
        # the overview is generated from this file: the run's CLOSING line is the command that rebuilds it
        self.assertEqual(out.strip().splitlines()[-1],
                         f"ats_probe: the overview is stale until it is rebuilt: python3 framework/scripts/build_ats_index.py {path.parent.parent}")
        # identity: the titles are shown, and the command that RECORDS a match is printed with them
        self.assertIn(f"if they are this employer's, record it (nothing else can): python3 framework/scripts/ats_mark.py {path.parent} "
                      'greenhouse \'Example One\' confirmed --detail "sample titles match the employer"', out)
        # the map's own folder needs no argument
        real = common.DATA
        common.DATA = path.parent.parent
        self.addCleanup(setattr, common, "DATA", real)
        asked = self.answers((200, self.BOARD, "u"), (200, '{"id": 4000}', "u"))
        rc, out = self.run_probe(path)
        self.assertTrue(out.strip().endswith("python3 framework/scripts/build_ats_index.py"), out)
        self.assertNotIn("confirmed --detail", self.confirmed_then_probed(path))

    def confirmed_then_probed(self, path):
        fields, rows = common.read_rows(path)
        rows[0].update(confirmed_on=TODAY, confirmed_by="sample titles compared")
        common.write_rows(path, rows)
        self.answers((200, self.BOARD, "u"), (200, '{"id": 4000}', "u"))
        return self.run_probe(path)[1]

    def test_a_row_filed_as_unknown_is_picked_up_and_every_verdict_names_the_user_agent(self):
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        path = d / "ats" / "greenhouse.csv"
        # as the rows of a system look when it had no adapter at the time they were filed
        filed = dict(source="list_one", browserless="unknown", identified_on=TODAY, identified_by="vendor-scoped web search",
                     method="identified " + TODAY + " (vendor-scoped web search)")
        common.write_rows(path, [common.blank_row(**{**filed, **self.ROW}),
                                 # a row with NO host: this system's API host is its own, so the row needs none
                                 common.blank_row(**{**filed, "company": "Second Example", "host": "", "board_id": "secondexample"})])
        asked = self.answers((200, self.BOARD, "u"), (200, '{"id": 4000}', "u"), (403, "", "u"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(probe.probe_file(path, None, False, 1.0, True), 2)             # --only-unchecked
        self.assertEqual(len(asked), 3)
        first, second = common.read_rows(path)[1]
        self.assertEqual((first["browserless"], first["board_status"], first["open_jobs"], first["job_fetch_ok"], first["verdict_source"]),
                         ("yes", "live", "7", "yes", "probe"))
        self.assertTrue(first["method"].endswith("a 200 does not prove the token is this employer's; browser UA"), first["method"])
        self.assertEqual((second["browserless"], second["board_status"]), ("blocked", "unverified"))
        self.assertEqual(second["method"], "greenhouse boards-api search refused (HTTP 403); browser UA")
        self.assertEqual((first["identified_by"], first["host"]), ("vendor-scoped web search", "job-boards.example-vendor.test"))   # identity untouched
        said = out.getvalue()
        self.assertIn("sample titles, to compare with the employer by eye (a 200 is not identity): Example Role 0 | Example Role 1", said)
        self.assertEqual(said.count("sample titles, to compare"), 1)                           # only where a search answered
        # a system whose adapter raises no such caution prints no sample and adds nothing but the marker
        wd = d / "ats" / "workday.csv"
        common.write_rows(wd, [common.blank_row(company="Example Holdings", source="list_one", host="example.wd5.myworkdayjobs.com",
                                                board_id="example", site="Careers", browserless="untested")])
        self.answers((200, '{"total": 2000, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, '{"jobPostingInfo": {"id": 1}}', "u"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            probe.probe_file(wd, None, False, 1.0)
        self.assertEqual(common.read_rows(wd)[1][0]["method"], "workday cxs POST search + GET posting; browser UA "
                                                              "(total 2000 is the API's reporting cap; real count is higher)")
        self.assertNotIn("sample titles", out.getvalue())

    def test_only_takes_the_selectors_the_marker_takes_and_a_name_that_matches_nothing_is_an_error(self):
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        path = d / "ats" / "workday.csv"
        row = dict(source="list_one", host="example.wd5.myworkdayjobs.com", board_id="example", browserless="untested")
        common.write_rows(path, [common.blank_row(company="Example Holdings", site="Careers", **row),
                                 common.blank_row(company="Example Holdings", site="Campus", **row),
                                 common.blank_row(company="Second Example", site="Careers", **{**row, "host": "second.wd1.myworkdayjobs.com"})])
        asked = self.answers()

        def run(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = probe.main(["x", str(path), "--dry-run", *args])
            return rc, out.getvalue()
        rc, out = run("--only", "example holdings")
        self.assertEqual((rc, out.splitlines()), (0, ["would probe Example Holdings (workday example.wd5.myworkdayjobs.com, board_id example, site Careers)",
                                                      "would probe Example Holdings (workday example.wd5.myworkdayjobs.com, board_id example, site Campus)"]))
        rc, out = run("--only", "Example Holdings", "--site", "campus", "--host", "example.wd5.myworkdayjobs.com", "--board-id=example")
        self.assertEqual((rc, out.count("would probe"), "site Campus" in out), (0, 1, True))
        self.assertEqual(run("--only", "Second Example")[1].strip(), "would probe Second Example (workday second.wd1.myworkdayjobs.com)")
        for args, said in ((["--only", "Nobody Known"], "no row named 'Nobody Known' in"),
                           (["--only", "Example Holdings", "--site", "Elsewhere"], "no row named 'Example Holdings' with site 'Elsewhere' in"),
                           (["--site", "Campus"], "they need --only")):
            rc, out = run(*args)
            self.assertEqual(rc, 2, args)
            self.assertIn(said, out)
            self.assertNotIn("would probe", out)
        self.assertEqual(asked, [])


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
        self.assertIn("would search Example Holdings (workday example.wd5.myworkdayjobs.com, site Careers): 2 term(s) from the terms file, at most 9 request(s)", out)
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
        self.assertIn("Old Check Co | old.wd1.myworkdayjobs.com | Careers | " + OLD + " |  |  |    (not checked within 30 days", out)
        for name in ("Refusing Co", "Partial Co", "Retired Works"):
            self.assertNotIn(name, out)
        self.assertIn("4 row(s)", out)
        # the closing line does not promise the top N: it says what a rule leaves out and that no probe comes first
        for said in ("Left out of that count: excluded employers, rows with incomplete ids", "boards waiting on a re-check",
                     "the dry run prints the real choice", "the harvest's first search of a board is the check"):
            self.assertIn(said, out)
        self.assertNotIn("probe the picks today", out)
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

    def test_a_row_checked_within_the_limit_is_not_sent_to_the_probe_first(self):
        # the probe is not a per-sweep step: the harvest's first search is the check. Only a row
        # past --max-age-days comes with a probe command
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows[1]["last_checked"] = (date.today() - timedelta(days=29)).isoformat()
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        rc, out = self.go("--company", "Example Holdings", "--company", "Second Example", "--company", "Old Check Co", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("would search Second Example", out)
        self.assertEqual(out.count("ats_probe.py"), 1)                            # the one stale row's, and no other
        self.assertIn("--only 'Old Check Co'", out)
        self.assertNotIn("probe step", out)
        self.assertNotIn("last checked", out)

    def test_the_plan_names_the_board_when_an_employer_has_two(self):
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        rows.append({**rows[0], "site": "Campus"})
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        rc, out = self.go("--company", "Example Holdings", "--dry-run")
        lines = [l for l in out.splitlines() if "would search" in l]
        self.assertEqual(len(lines), len(set(lines)), lines)                       # two boards, two DIFFERENT lines
        self.assertIn("would search Example Holdings (workday example.wd5.myworkdayjobs.com, board_id example, site Careers)", out)
        self.assertIn("would search Example Holdings (workday example.wd5.myworkdayjobs.com, board_id example, site Campus)", out)
        # and a board issue's probe re-check names that ONE board, with the selectors the probe takes
        self.go("--company", "Example Holdings", respond=lambda url, body: (404, "", url) if "/Campus/" in url else wd_paged(1)(url, body))
        recheck = self.report()["board_issues"][0]["recheck"]
        self.assertTrue(recheck.endswith("--only 'Example Holdings' --host example.wd5.myworkdayjobs.com --board-id example --site Campus"), recheck)

    def test_the_default_notes_path_goes_through_the_boundary_guard(self):
        # an instance whose private/ is a link into the public tree: the DEFAULT notes path is then
        # a public path, and neither a run nor --list may read or write it
        root = Path(tempfile.mkdtemp()).resolve()
        (root / "framework" / "inside").mkdir(parents=True)
        os.symlink(root / "framework" / "inside", root / "private")
        outside = Path(tempfile.mkdtemp()).resolve()
        (outside / "terms.txt").write_text("example query\n")
        real = common.REPO_ROOT
        common.REPO_ROOT = root
        self.addCleanup(setattr, common, "REPO_ROOT", real)
        self.assertTrue(common.in_public_repo(harvest.default_notes()))
        harvest.call = lambda *a, **k: self.calls.append(a) or (200, wd_page(1, 0, 1), a[0])
        for argv in (["x", "workday", "--data", str(self.data), "--profile", str(self.profile), "--out", str(outside / "out"),
                      "--terms", str(outside / "terms.txt"), "--oldest", "1"],
                     ["x", "workday", "--data", str(self.data), "--profile", str(self.profile), "--out", str(outside / "out"),
                      "--terms", str(outside / "terms.txt"), "--company", "Example Holdings"],
                     ["x", "workday", "--data", str(self.data), "--list"]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = harvest.main(argv)
            self.assertEqual((rc, self.calls), (2, []), argv)
            self.assertIn("PUBLIC", buf.getvalue())
        self.assertEqual([p.name for p in (root / "framework").rglob("*") if p.is_file()], [])    # no notes file, no .lock
        self.assertFalse((outside / "out").exists())
        # --no-notes is the way to run such an instance: nothing of the notes is touched
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = harvest.main(["x", "workday", "--data", str(self.data), "--profile", str(self.profile), "--out", str(outside / "out"),
                               "--terms", str(outside / "terms.txt"), "--company", "Example Holdings", "--no-notes"])
        self.assertEqual(rc, 0)
        self.assertEqual([p.name for p in (root / "framework").rglob("*") if p.is_file()], [])

    def test_the_printed_mark_records_the_refusal_without_a_second_request_and_the_board_is_then_left_alone(self):
        import shlex
        mark = load("ats_mark")
        self.go("--company", "Example Holdings", respond=lambda url, body: (403, "", url))
        self.assertEqual(len(self.calls), 1)
        command = self.report()["board_issues"][0]["then"]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = mark.main(shlex.split(command)[1:])                    # the line as printed, run as a shell would
        self.assertEqual(rc, 0, out.getvalue())
        row = common.read_rows(self.data / "ats" / "workday.csv")[1][0]
        self.assertEqual((row["browserless"], row["verdict_source"], row["job_fetch_ok"]), ("blocked", "recorded", ""))
        self.assertIn("search refused (HTTP 403) to a script", row["method"])
        self.assertEqual(len(self.calls), 1)                               # recording asked nobody
        # the row has left the searchable set: it is not waiting, not chosen, and a run that names it is told to leave it
        self.out = self.priv / "out2"
        dry = self.go("--oldest", "5", "--dry-run")[1]
        self.assertNotIn("WAITING ON A RE-CHECK", dry)
        self.assertNotIn("Example Holdings", dry)
        rc, named = self.go("--company", "Example Holdings", "--dry-run")
        self.assertEqual(rc, 2)
        self.assertIn("leave it: the board refused a script, and a refusal is never retried or worked around", named)
        self.assertNotIn("ats_probe.py", named)
        # the probe leaves a recorded verdict alone unless that one row is forced by name
        asked = []
        real, probe.call = probe.call, lambda url, body=None, accept="": asked.append(url) or (200, "{}", url)
        self.addCleanup(setattr, probe, "call", real)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            probe.main(["x", str(self.data / "ats" / "workday.csv"), "--only", "Example Holdings"])
        self.assertEqual(asked, [])
        self.assertIn("skipped: recorded by hand (blocked); use --only with --force to probe it", said.getvalue())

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
        return re.findall(r"^    \d+\. (.+?) \(.*?\): last swept ([^\s;]+)(?:; last tried .*)?$", out, re.M)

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
                    ["--oldest", "2.5"], ["--oldest", "all"], ["--oldest", "3", "--oldest", "4"],
                    ["--oldest", "\u0663"], ["--oldest", "\uff13"], ["--oldest", "+3"]):     # a three in another script is not a count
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
        self.assertIn(f"would have been chosen first: Old Check Co (last turn never): python3 framework/scripts/ats_probe.py "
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

    def test_the_rule_moves_on_because_every_board_it_tries_is_stamped(self):
        # no --notes: the rule reads and stamps the instance's own notes file, under private/
        dry = self.go("--oldest", "1", "--dry-run")[1]
        self.assertIn(f"notes: {self.default_notes()} (no such file yet: every board is never-swept, and a real run "
                      "creates it) is read", dry)
        self.assertIn("a real run stamps every board it tries there", dry)        # the confirmation step says where a real run writes
        self.assertFalse(self.default_notes().exists())
        rc, out = self.go("--oldest", "1", "--sweep-id", "workday-map-2026-01-05", respond=wd_paged(3))
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings"])
        self.assertIn("every board tried is stamped there", out)
        self.assertEqual([(r["company"], r["last_swept"], r["sweep_id"], r["last_outcome"]) for r in csv_rows(self.default_notes())],
                         [("Example Holdings", TODAY, "workday-map-2026-01-05", "answered")])
        self.out = self.priv / "out2"
        rc, out = self.go("--oldest", "1", respond=wd_paged(3))
        self.assertEqual(self.chosen(out), [("Second Example", "never")])
        self.out = self.priv / "out3"
        rc, out = self.go("--oldest", "2", "--dry-run")
        self.assertEqual(self.chosen(out), [("Example Holdings", TODAY), ("Second Example", TODAY)])

    def test_a_board_that_failed_takes_its_turn_again_and_one_that_refused_or_was_gone_waits_for_the_probe(self):
        self.add_rows({"company": "Gone Example", "host": "gone.wd1.myworkdayjobs.com"},
                      {"company": "Alpha Refusing Example", "host": "alpharefusing.wd1.myworkdayjobs.com"})
        self.terms.write_text("example query\n")

        def respond(url, body):
            if "alpharefusing." in url:
                return 403, "", url
            if "gone." in url:
                return 404, "", url
            if "example.wd5" in url:
                return 503, "", url
            return wd_paged(2)(url, body)
        # run 1: by name the first three are the refusing board, the failing board (one 503 ends its one term) and the gone board
        rc, out = self.go("--oldest", "3", respond=respond)
        self.assertEqual([c for c, _ in self.chosen(out)], ["Alpha Refusing Example", "Example Holdings", "Gone Example"])
        self.assertIn("--oldest will not choose a board that refused, was gone or was unusable again until a probe dated AFTER "
                      "today has checked it", out)
        notes = {r["company"]: r for r in csv_rows(self.default_notes())}
        self.assertEqual({c: (r["last_outcome"], r["last_attempted"], r["last_swept"]) for c, r in notes.items()},
                         {"Alpha Refusing Example": ("refused", TODAY, ""), "Example Holdings": ("failed", TODAY, ""),
                          "Gone Example": ("gone", TODAY, "")})
        # run 2: the refusing and the gone board are NOT asked again; the never-tried board comes first and the
        # board that only failed is eligible again, behind it (its turn was today)
        self.calls.clear()
        self.out = self.priv / "out2"
        dry = self.go("--oldest", "3", "--dry-run")[1]
        self.assertEqual(self.chosen(dry), [("Second Example", "never"), ("Example Holdings", "never")])
        self.assertIn("Example Holdings (example.wd5.myworkdayjobs.com, site Careers): last swept never; last tried "
                      f"{TODAY}: failed", dry)
        self.assertIn("(only 2 could be chosen)", dry)
        self.assertIn("WAITING ON A RE-CHECK: 2 board(s) that refused, were gone or were unusable when last tried", dry)
        probe_it = f"python3 framework/scripts/ats_probe.py {self.data}/ats/workday.csv --only "
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        # the date rule is stated IN DATES on the line of each held board: a check made today does not count
        rule = f"a check made on or before {TODAY} does not count; eligible after a probe dated {tomorrow} or later, or name it with --company"
        self.assertIn(f"Alpha Refusing Example (alpharefusing.wd1.myworkdayjobs.com, site Careers): refused on {TODAY}, "
                      f"last_checked {TODAY}: {rule}", dry)
        self.assertIn(f"Gone Example (gone.wd1.myworkdayjobs.com, site Careers): gone on {TODAY}, last_checked {TODAY}: {rule}", dry)
        self.assertIn(f"          {probe_it}'Gone Example'", dry)
        # a refused board is given the mark that records the refusal, and NO probe command
        self.assertIn(f"          python3 framework/scripts/ats_mark.py {self.data}/ats workday 'Alpha Refusing Example' recorded "
                      "--verdict blocked --detail 'search refused to a script'", dry)
        self.assertNotIn(f"{probe_it}'Alpha Refusing Example'", dry)
        rc, out = self.go("--oldest", "3", respond=respond)
        self.assertEqual(self.report()["selection"]["waiting_on_recheck"], 2)
        self.assertFalse([u for u, _ in self.calls if "alpharefusing." in u or "gone." in u], self.calls)
        # --list shows them where they stand, marked
        rc, listed = self.run_list()
        self.assertIn(f"| {TODAY} | refused   (waiting on a re-check: --oldest will not choose it; a check made on or before {TODAY} "
                      "does not count", listed)
        # a probe re-check on the day of the attempt is not LATER than it: still waiting. A later one releases the board
        fields, rows = common.read_rows(self.data / "ats" / "workday.csv")
        notes_rows = csv_rows(self.default_notes())
        for r in notes_rows:
            if r["last_outcome"] in ("refused", "gone"):
                r["last_attempted"] = (date.today() - timedelta(days=2)).isoformat()
        harvest.write_notes(self.default_notes(), harvest.NOTES_FIELDS, notes_rows)
        for r in rows:
            if r["company"] == "Gone Example":
                r["last_checked"] = (date.today() - timedelta(days=1)).isoformat()      # re-checked the day after the attempt
            if r["company"] == "Alpha Refusing Example":
                r["last_checked"] = (date.today() - timedelta(days=2)).isoformat()      # checked on the day of the attempt only
        common.write_rows(self.data / "ats" / "workday.csv", rows)
        self.out = self.priv / "out3"
        dry = self.go("--oldest", "5", "--dry-run")[1]
        self.assertEqual([c for c, _ in self.chosen(dry)], ["Gone Example", "Example Holdings", "Second Example"])
        self.assertIn("WAITING ON A RE-CHECK: 1 board(s)", dry)
        # the owner naming a waiting board is the owner's explicit choice: it is searched, and the plan is not
        # silent about what that overrides (in the dry run, and again in the real run before its first request)
        two_ago = (date.today() - timedelta(days=2)).isoformat()
        warning = (f"WARNING: Alpha Refusing Example (workday alpharefusing.wd1.myworkdayjobs.com, site Careers) was refused when last "
                   f"tried, on {two_ago}, and no probe dated after that has checked it (last_checked {two_ago}): naming it asks that "
                   "board again")
        rc, out = self.go("--company", "Alpha Refusing Example", "--company", "Gone Example", "--dry-run")
        self.assertEqual((rc, out.count("WARNING:")), (0, 1))                 # the re-checked board is named without a warning
        self.assertIn("would search Alpha Refusing Example", out)
        self.assertIn(warning, out)
        self.calls.clear()
        self.out = self.priv / "out4"
        rc, out = self.go("--company", "Alpha Refusing Example", respond=lambda url, body: wd_paged(1)(url, body))
        self.assertEqual((rc, len(self.calls)), (0, 1))
        self.assertIn(warning, out)

    def test_a_held_board_of_an_employer_with_two_boards_is_named_alone_and_a_first_sweep_is_told_about_vocabulary(self):
        self.add_rows({"company": "Example Holdings", "host": "example.wd5.myworkdayjobs.com", "board_id": "example", "site": "Campus"})
        two_ago = (date.today() - timedelta(days=2)).isoformat()
        harvest.write_notes(self.default_notes(), harvest.NOTES_FIELDS, [
            self.note("Example Holdings", "example.wd5.myworkdayjobs.com", board_id="example", site="Campus",
                      last_attempted=TODAY, last_outcome="unusable"),
            self.note("Second Example", "second.wd1.myworkdayjobs.com", board_id="second", vocab_on=two_ago)])
        dry = self.go("--oldest", "5", "--dry-run")[1]
        # the ONE board that is held, not every board the employer has: the other one is not waiting and must not be re-asked
        self.assertIn(f"          python3 framework/scripts/ats_probe.py {self.data}/ats/workday.csv --only 'Example Holdings' "
                      "--host example.wd5.myworkdayjobs.com --board-id example --site Campus\n", dry)
        self.assertIn(f"Example Holdings (example.wd5.myworkdayjobs.com, site Campus): unusable on {TODAY}", dry)
        self.assertEqual(dry.count("--only 'Example Holdings'"), 1)
        self.assertEqual([c for c, _ in self.chosen(dry)], ["Example Holdings", "Second Example"])
        # a board never swept and with no vocabulary pass on record is told so; one whose vocabulary was read is not
        first, second = dry[dry.index("would search Example Holdings"):].split("would search Second Example")
        self.assertIn("never swept and no vocabulary pass on record: a first sweep reads the board's vocabulary first (--vocab)", first)
        self.assertNotIn("no vocabulary pass on record", second)

    def test_ties_go_by_company_name_and_then_by_the_boards_own_ids(self):
        # the hosts sort the OPPOSITE way to the names, and the file holds them in neither order
        self.add_rows({"company": "Beta Tie Example", "host": "aaa.wd1.myworkdayjobs.com"},
                      {"company": "Alpha Tie Example", "host": "zzz.wd1.myworkdayjobs.com"},
                      # one employer, one host, one tenant, two sites, and the later site in the file first
                      {"company": "Alpha Tie Example", "host": "zzz.wd1.myworkdayjobs.com", "site": "Zeta"},
                      {"company": "Alpha Tie Example", "host": "zzz.wd1.myworkdayjobs.com", "site": "Alumni"})
        same = "2026-01-02"
        harvest.write_notes(self.notes, harvest.NOTES_FIELDS, [
            self.note("Example Holdings", "example.wd5.myworkdayjobs.com", board_id="example", last_swept="2026-01-09"),
            self.note("Second Example", "second.wd1.myworkdayjobs.com", board_id="second", last_swept="2026-01-09"),
            self.note("Beta Tie Example", "aaa.wd1.myworkdayjobs.com", last_swept=same),
            self.note("Alpha Tie Example", "zzz.wd1.myworkdayjobs.com", last_swept=same),
            self.note("Alpha Tie Example", "zzz.wd1.myworkdayjobs.com", site="Zeta", last_swept=same),
            self.note("Alpha Tie Example", "zzz.wd1.myworkdayjobs.com", site="Alumni", last_swept=same)])
        rc, out = self.go("--oldest", "4", "--notes", str(self.notes), "--dry-run")
        picked = re.findall(r"^    \d+\. (.+?) \((\S+?), site (\w+)\): last swept", out, re.M)
        self.assertEqual(picked, [("Alpha Tie Example", "zzz.wd1.myworkdayjobs.com", "Alumni"),
                                  ("Alpha Tie Example", "zzz.wd1.myworkdayjobs.com", "Careers"),
                                  ("Alpha Tie Example", "zzz.wd1.myworkdayjobs.com", "Zeta"),
                                  ("Beta Tie Example", "aaa.wd1.myworkdayjobs.com", "Careers")])
        rc, listed = self.run_list("--notes", str(self.notes))
        lines = [l.strip().split(" | ") for l in listed.splitlines() if l.strip().startswith(same)]
        self.assertEqual([(l[2], l[4]) for l in lines], [(c, s) for c, _, s in picked])

    def test_a_row_that_is_not_live_or_lacks_an_id_is_never_a_candidate_and_uses_up_no_place(self):
        # both sort FIRST by name, so a rule that let either in would choose it
        self.add_rows({"company": "Aaa Unverified Example", "host": "unverified.wd1.myworkdayjobs.com", "board_status": "unverified",
                       "status_on": ""},
                      {"company": "Aab No Site Example", "host": "nosite.wd1.myworkdayjobs.com", "site": ""})
        rc, listed = self.run_list()
        self.assertNotIn("Aaa Unverified Example", listed)        # --list is rows with yes AND live
        self.assertIn("5 row(s)", listed)
        rc, out = self.go("--oldest", "2", "--dry-run")
        self.assertEqual([c for c, _ in self.chosen(out)], ["Example Holdings", "Second Example"])
        self.assertNotIn("(only", out)                            # both places went to boards that can be searched
        self.assertIn("NOT CONSIDERED: 1 searchable row(s) with incomplete ids or a host that is not a host name; "
                      "correct them with ats_mark.py (corrected), then probe them", out)
        self.assertIn("2 could have been chosen", out)
        self.assertNotIn("Unverified Example", out)
        self.assertNotIn("skipped Aa", out)                       # nothing the rule chose was then skipped
        rc, out = self.go("--oldest", "2", respond=wd_paged(1))
        sel = self.report()["selection"]
        self.assertEqual((sel["unusable_not_considered"], sel["searchable_after_exclusions"], [c["company"] for c in sel["chosen"]]),
                         (1, 2, ["Example Holdings", "Second Example"]))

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
