#!/usr/bin/env python3
"""Offline tests for the ATS board map's scripts (identify, probe, mark, index, validate); run with `python3 -m unittest`, no network.

Every test feeds the code a stub in place of the network, so nothing here contacts
a server. The cases are the ways each script could go wrong in public: filing a
wrong system (a vendor's marketing host, a partner's board, a stranger's domain, a
script URL), being impolite (a vendor's pages, an unchecked redirect, a robots.txt
rule that names this agent), or claiming a board is searchable when it is not.
"""
import csv
import importlib.util
import io
import os
import contextlib
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "scripts"      # what is tested lives there


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if hasattr(mod, "time"):
        mod.time.sleep = lambda s: None
    return mod


ident = load("ats_identify")
probe = load("ats_probe")
common = ident.common
marker = load("ats_mark")
validator = load("validate_ats_boards")
indexer = load("build_ats_index")


def rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def stand_in_repo(case):
    """A temp folder takes the repository's place for the boundary guard (ats_common.REPO_ROOT),
    so a test of that guard can never write into the real tree: if the guard regresses, the
    stray files land in the temp folder. Restored when the test ends."""
    root = Path(tempfile.mkdtemp()).resolve()
    (root / "private").mkdir()
    (root / "framework" / "ats_boards" / "data" / "ats").mkdir(parents=True)
    real = common.REPO_ROOT
    common.REPO_ROOT = root
    case.addCleanup(setattr, common, "REPO_ROOT", real)
    return root


def run(name, site, pages):
    """Identify `name` against `pages` {url: (status, body)}; returns (result, urls requested)."""
    pages = dict(pages)
    for host in {ident.urllib.parse.urlparse(u).netloc for u in list(pages)}:
        pages.setdefault(f"https://{host}/robots.txt", (404, ""))
    calls = []

    def getter(url, **kw):
        calls.append(url)
        st, body = pages.get(url, (404, ""))
        return st, body, url
    return ident.Identifier(1.0, getter).identify(name, site), calls


HOME = {"https://acme.example.com": (200, '<a href="/careers">Careers</a>')}


class FalseIdentifications(unittest.TestCase):
    def test_vendor_marketing_host_is_not_a_tenant(self):
        r, _ = run("Acme", "https://acme.example.com",
                   {**HOME, "https://acme.example.com/careers": (200, '<a href="https://www.icims.com/">Powered by iCIMS</a>')})
        self.assertEqual(r["status"], "unidentified")

    def test_vendors_own_careers_page_is_not_a_board(self):
        r, _ = run("Acme", "https://acme.example.com",
                   {**HOME, "https://acme.example.com/careers": (200, '<a href="https://www.eightfold.ai/careers/">x</a>')})
        self.assertEqual(r["status"], "unidentified")

    def test_partner_board_is_filed_with_a_confirm_flag(self):
        r, _ = run("Acme Widgets", "https://acme.example.com",
                   {**HOME, "https://acme.example.com/careers": (200, '<a href="https://jobs.lever.co/othercorp">partner jobs</a>')})
        self.assertEqual(r["status"], "identified")
        self.assertIn("does not match", r["found"][0]["flag"])

    def test_posting_script_url_does_not_add_a_second_system(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, '<a href="/job/1">job</a>'),
                 "https://acme.example.com/job/1": (200, '<script src="https://static.icims.com/w.js"></script>'
                                                    '<a href="https://acme.wd5.myworkdayjobs.com/AcmeCareers/job/1/apply">Apply</a>')}
        r, _ = run("Acme", "https://acme.example.com", pages)
        self.assertEqual([f["ats"] for f in r["found"]], ["workday"])

    def test_analytics_only_posting_is_not_an_identification(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, '<a href="/job/1">job</a>'),
                 "https://acme.example.com/job/1": (200, '<script src="https://static.icims.com/w.js"></script>')}
        r, _ = run("Acme", "https://acme.example.com", pages)
        self.assertEqual(r["status"], "unidentified")

    def test_sandbox_and_internal_tenants_are_ignored(self):
        hits = ident.Identifier.scan('<a href="https://x-sandbox.eightfold.ai/careers">a</a>'
                                     '<a href="https://internal-x.icims.com/jobs">b</a>', "https://x")
        self.assertEqual(hits, [])


class DomainMatching(unittest.TestCase):
    def check(self, domain, company, expected):
        reg = ident.Identifier.registrable(domain)
        self.assertEqual(ident.Identifier.domain_matches(reg, ident.Identifier.tokens(company)), expected, (domain, company))

    def test_a_fragment_of_the_name_is_not_the_name(self):
        self.check("motorcorp.example", "Zenith Motor", False)
        self.check("groups.example", "UPS", False)
        self.check("careers.com", "AT&T", False)

    def test_the_name_with_careers_or_corporate_words_is_the_name(self):
        self.check("blueharborjobs.com", "Blue Harbor", True)
        self.check("northwindcorporation.com", "Northwind", True)
        self.check("att.jobs", "AT&T", True)
        self.check("joinnorthwind.com", "Northwind", True)

    def test_tokens_are_built_from_the_whole_name(self):
        self.assertIn("northharbor", ident.Identifier.tokens("North Harbor Financial"))


class Politeness(unittest.TestCase):
    def test_a_vendor_host_is_never_fetched(self):
        _, calls = run("Acme", "https://acme.example.com",
                       {**HOME, "https://acme.example.com/careers": (200, '<a href="https://acme.wd5.myworkdayjobs.com/Site">Jobs</a>')})
        self.assertFalse(any("myworkdayjobs" in c for c in calls))

    def test_a_rule_naming_this_agent_beats_the_generic_allow(self):
        pages = {"https://c.example.com/robots.txt": (200, "User-agent: ai-job-search-kit-ats-identify\nDisallow: /\n\nUser-agent: *\nAllow: /"),
                 "https://c.example.com": (200, "x")}
        _, calls = run("C", "https://c.example.com", pages)
        self.assertNotIn("https://c.example.com", calls)

    def test_an_unreachable_or_refused_robots_means_closed(self):
        for status in (403, 429, 503):
            pages = {"https://d.example.com/robots.txt": (status, ""), "https://d.example.com": (200, "x")}
            _, calls = run("D", "https://d.example.com", pages)
            self.assertNotIn("https://d.example.com", calls, status)

    def test_a_redirect_target_gets_its_own_robots_check(self):
        pages = {"https://b.example.com": (301, "https://careers.other.example/start"),
                 "https://careers.other.example/robots.txt": (200, "User-agent: *\nDisallow: /"),
                 "https://careers.other.example/start": (200, '<a href="https://b.wd1.myworkdayjobs.com/B">x</a>')}
        r, calls = run("B", "https://b.example.com", pages)
        self.assertNotIn("https://careers.other.example/start", calls)
        self.assertIn("https://careers.other.example/robots.txt", calls)

    def test_a_host_that_refuses_twice_is_left_alone(self):
        pol = ident.Politeness(1.0)
        pol.refused("h.example", 403)
        pol.refused("h.example", 429)
        self.assertTrue(pol.dead("h.example"))

    def test_a_vendor_link_on_the_homepage_names_the_system_without_a_fetch(self):
        r, calls = run("Albion", "https://albion.example.com", {
            "https://albion.example.com": (200, '<a href="https://eofd.fa.us6.oraclecloud.com/hcmUI/CandidateExperience/en/">Careers</a>')})  # leak-scan: allow
        self.assertEqual((r["ats"], r["rung"]), ("oracle", "homepage link"))  # leak-scan: allow
        self.assertFalse(any("oraclecloud" in c for c in calls))  # leak-scan: allow

    def test_an_employer_host_redirecting_to_a_vendor_is_evidence(self):
        pages = {"https://coke.example.com": (200, '<a href="/x">x</a>'),
                 "https://jobs.example.com/robots.txt": (302, "https://k.wd1.myworkdayjobs.com/en-US/k-careers")}
        r, calls = run("Kola", "https://coke.example.com", pages)
        self.assertEqual((r["ats"], r["rung"]), ("workday", "redirect to vendor"))
        self.assertFalse(any("myworkdayjobs" in c for c in calls))


class InputsAndMerge(unittest.TestCase):
    def test_a_website_without_a_scheme_is_usable_and_none_is_an_error(self):
        r, _ = run("Acme", "acme.example.com", {"https://acme.example.com": (200, '<a href="https://acme.wd5.myworkdayjobs.com/AcmeCareers">Careers</a>')})
        self.assertEqual(r["ats"], "workday")
        r, _ = run("Nobody", "", {})
        self.assertEqual(r["status"], "error")

    def test_merge_promotes_dedupes_and_skips_errors(self):
        d = tempfile.mkdtemp()
        base = {k: "" for k in ident.FIELDS}
        with open(d + "/unidentified.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ident.FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerow({**base, "company": "Promote Me", "source": "s"})
        with open(d + "/workday.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ident.FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerow({**base, "company": "Zed Co", "source": "s", "host": "z.wd1.myworkdayjobs.com"})
        found = [{"ats": "lever", "host": "jobs.lever.co", "board_id": "q", "site": "", "rung": "careers page", "url": "u", "flag": ""}]
        mk = lambda c, st: {"company": c, "status": st, "found": found if st == "identified" else [], "careers_url": "",
                            "front_end": "", "ats": "lever", "evidence": "", "tried": ""}
        before = os.path.getmtime(d + "/workday.csv")
        added = ident.merge([mk("Promote Me", "identified"), mk("zed co", "identified"), mk("Dup", "identified"),
                             mk("dup", "identified"), mk("Broken", "error")], d, "s")
        self.assertEqual(added, 2)
        self.assertEqual(sorted(r["company"] for r in rows(d + "/lever.csv")), ["Dup", "Promote Me"])
        self.assertEqual(rows(d + "/unidentified.csv"), [])
        self.assertEqual(os.path.getmtime(d + "/workday.csv"), before)

    def test_the_identification_evidence_is_kept_in_notes(self):
        d = tempfile.mkdtemp()
        found = [{"ats": "lever", "host": "jobs.lever.co", "board_id": "q", "site": "", "rung": "careers page",
                  "url": "https://jobs.lever.co/q", "flag": ""}]
        ident.merge([{"company": "Qco", "status": "identified", "found": found, "careers_url": "", "front_end": "",
                      "ats": "lever", "evidence": "", "tried": ""}], d, "s")
        self.assertIn("Identified by script (careers page): https://jobs.lever.co/q", rows(d + "/lever.csv")[0]["notes"])

    def test_a_source_name_must_be_a_safe_file_name(self):
        lst = tempfile.mkdtemp() + "/l.csv"
        with open(lst, "w") as fh:
            fh.write("company,website\n")
        for bad in ("../x", "Has Space", "identify_validation", "UPPER"):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ident.main(["x", lst, "--out", lst + ".o", "--merge", tempfile.mkdtemp(), "--source", bad])
            self.assertEqual(rc, 2, bad)

    def test_merging_into_the_public_framework_folder_is_refused(self):
        # a stand-in repository, and a list with no employer in it: were the guard to regress,
        # nothing is contacted and nothing can reach the real map
        root = stand_in_repo(self)
        target = root / "framework" / "ats_boards" / "data" / "ats"
        lst = tempfile.mkdtemp() + "/l.csv"
        with open(lst, "w") as fh:
            fh.write("company,website\n")
        for merge in (target, root / "private" / ".." / "framework" / "ats_boards" / "data" / "ats"):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ident.main(["x", lst, "--out", lst + ".out", "--merge", str(merge), "--source", "s"])
            self.assertEqual(rc, 2)
            self.assertIn("refusing to merge into the PUBLIC repository", buf.getvalue())
        self.assertEqual(list(target.iterdir()), [])
        self.assertFalse(os.path.exists(lst + ".out"))
        # the same folder under the stand-in's private/ is accepted, so the refusal above is the guard's
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", lst, "--out", lst + ".out", "--merge", str(root / "private" / "ats_boards"), "--source", "s"])
        self.assertEqual(rc, 0, buf.getvalue())


class ProbeNeverOverstates(unittest.TestCase):
    row = {"host": "a.example.com", "board_id": "t", "site": "s", "company": "X"}

    def stub(self, *answers):
        it = iter(answers)
        probe.call = lambda *a, **k: next(it)

    def test_no_fetchable_id_is_partial_not_yes(self):
        self.stub((200, '{"total": 5, "jobPostings": [{"title": "a"}]}', "u"))
        r = probe.probe_workday(self.row, 0)
        self.assertEqual((r.verdict, r.fetched), ("partial", "no"))

    def test_a_login_page_is_not_a_posting(self):
        self.stub((200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, "<html>login</html>", "u"))
        self.assertEqual(probe.probe_workday(self.row, 0).verdict, "partial")

    def test_search_plus_parsed_posting_is_yes(self):
        self.stub((200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, '{"jobPostingInfo": {"id": 1}}', "u"))
        self.assertEqual(probe.probe_workday(self.row, 0).verdict, "yes")

    def test_a_redirect_to_a_home_page_is_not_a_posting(self):
        self.stub((200, '{"hits": 3, "jobs": [{"job_path": "/en/jobs/1/x"}]}', "u"), (200, "<html>", "https://www.amazon.jobs/"))
        self.assertEqual(probe.probe_amazon({"host": "www.amazon.jobs"}, 0).verdict, "partial")

    def test_an_odd_response_shape_does_not_crash(self):
        for fn in (probe.probe_workday, probe.probe_eightfold, probe.probe_amazon):
            self.stub((200, "[]", "u"))
            self.assertEqual(fn(self.row, 0).verdict, "unknown")

    def test_a_failure_to_connect_changes_nothing_but_a_refusal_is_recorded(self):
        self.stub((503, "", "u"))
        self.assertTrue(probe.probe_workday(self.row, 0).transient)
        self.stub((403, "", "u"))
        self.assertEqual(probe.probe_workday(self.row, 0).verdict, "blocked")

    def test_a_certificate_failure_never_overwrites_a_verdict(self):
        d = tempfile.mkdtemp()
        path = Path(d) / "workday.csv"
        base = {"source": "s", "board_id": "t", "site": "s"}
        common.write_rows(path, [common.blank_row(**base, company="Good", host="a.example.com", browserless="yes", open_jobs="99",
                                                  job_fetch_ok="yes", last_checked="2026-11-01", method="old"),
                                 common.blank_row(**base, company="Fresh", host="b.example.com", browserless="untested")])
        probe.call = lambda *a, **k: (-1, "certificate verify failed", "u")
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, None, False, 1.0)
        got = {r["company"]: r for r in rows(path)}
        self.assertEqual((got["Good"]["browserless"], got["Good"]["last_checked"]), ("yes", "2026-11-01"))
        self.assertEqual(got["Fresh"]["browserless"], "unknown")


class RoundFourRegressions(unittest.TestCase):
    def test_a_vendors_non_www_hosts_are_not_tenants(self):
        for host in ("careers.icims.com", "talent.icims.com", "cdn1.icims.com", "developer.icims.com"):
            self.assertEqual(ident.Identifier.scan(f'<a href="https://{host}/jobs">x</a>', "https://x"), [], host)
        self.assertEqual(ident.Identifier.scan('<a href="https://boards.greenhouse.io/embed/job_app?for=acme">Apply</a>', "https://x"), [])

    def test_a_workday_locale_is_never_the_site(self):
        for url in ("https://acme.wd5.myworkdayjobs.com/en-US", "https://acme.wd5.myworkdayjobs.com/en-US/",
                    "https://acme.wd5.myworkdayjobs.com/en-US/login"):
            hit = ident.Identifier.scan(f'<a href="{url}">Apply</a>', "https://x")[0]
            self.assertEqual(ident.Identifier.shape(hit[1], hit[2])[2], "", url)
        hit = ident.Identifier.scan('<a href="https://acme.wd5.myworkdayjobs.com/en-US/AcmeCareers">x</a>', "https://x")[0]
        self.assertEqual(ident.Identifier.shape(hit[1], hit[2])[2], "AcmeCareers")

    def test_a_redirect_or_apply_link_to_a_stranger_tenant_is_flagged(self):
        pages = {"https://zeta.example.com": (200, '<a href="/careers">Careers</a>'),
                 "https://zeta.example.com/careers": (200, '<a href="https://jobs.lever.co/staffingfirm">Apply</a>')}
        r, _ = run("Zeta Works", "https://zeta.example.com", pages)
        self.assertIn("does not match", r["found"][0]["flag"])
        r, _ = run("Zeta Works", "https://zeta.example.com", {"https://zeta.example.com": (200, "x"),
                   "https://jobs.example.com/robots.txt": (302, "https://jobs.lever.co/staffingfirm")})
        self.assertIn("does not match", r["found"][0]["flag"])

    def test_a_tenant_mentioned_in_a_posting_must_carry_the_company_name(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, '<a href="/job/1">job</a>'),
                 "https://acme.example.com/job/1": (200, '{"u": "https://othername.wd5.myworkdayjobs.com/Site/job/1"}')}
        r, _ = run("Acme", "https://acme.example.com", pages)
        self.assertEqual(r["status"], "unidentified")

    def test_a_sitemap_job_url_on_a_stranger_host_is_not_fetched(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, "<p>no links</p>"),
                 "https://acme.example.com/robots.txt": (200, "Sitemap: https://acme.example.com/sm.xml"),
                 "https://acme.example.com/sm.xml": (200, "<urlset><url><loc>https://evil.example.org/job/5</loc></url></urlset>")}
        _, calls = run("Acme", "https://acme.example.com", pages)
        self.assertFalse(any("evil.example.org" in c and "robots" not in c for c in calls))

    def test_an_employer_on_a_vendor_domain_is_an_error_not_a_silent_miss(self):
        r, calls = run("Vendorco", "https://www.adp.com", {})
        self.assertEqual(r["status"], "error")
        self.assertEqual(calls, [])

    def test_missing_ids_seed_unknown_with_a_note(self):
        d = tempfile.mkdtemp()
        found = [{"ats": "oracle", "host": "x.fa.us6.oraclecloud.com", "board_id": "", "site": "", "rung": "homepage link",  # leak-scan: allow
                  "url": "u", "flag": ""}]
        res = [{"company": "Albion", "status": "identified", "found": found, "careers_url": "", "front_end": "", "ats": "oracle",  # leak-scan: allow
                "evidence": "", "tried": ""}]
        ident.merge(res, d, "s")
        row = rows(d + "/oracle.csv")[0]  # leak-scan: allow
        self.assertEqual(row["browserless"], "unknown")
        self.assertIn("open the board once", row["notes"])

    def test_list_gotchas_spaces_and_capitalised_headers(self):
        r, _ = run("Acme", "  https://acme.example.com  ",
                   {"https://acme.example.com": (200, '<a href="https://acme.wd5.myworkdayjobs.com/AcmeCareers">Careers</a>')})
        self.assertEqual(r["ats"], "workday")
        d = tempfile.mkdtemp()
        with open(d + "/bad.csv", "w") as fh:
            fh.write("name,url\nAcme,x\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", d + "/bad.csv", "--out", d + "/o.csv"])
        self.assertEqual(rc, 2)
        self.assertIn("company", buf.getvalue())

    def test_results_inside_the_public_repo_are_refused_and_not_written(self):
        root = stand_in_repo(self)                           # never the real tree: see stand_in_repo
        target = root / "results_should_not_exist.csv"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", "does-not-matter.csv", "--out", str(target)])
        self.assertEqual(rc, 2)
        self.assertFalse(target.exists())
        self.assertIn("PUBLIC", buf.getvalue())

    def test_a_missing_merge_folder_is_created_and_a_mismatched_header_refused(self):
        d = tempfile.mkdtemp()
        with open(d + "/l.csv", "w") as fh:
            fh.write("company,website\n")
        out = d + "/priv/out/o.csv"
        os.makedirs(d + "/priv/out")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = ident.main(["x", d + "/l.csv", "--out", out, "--merge", d + "/priv/new", "--source", "s"])
        self.assertEqual((rc, os.path.isdir(d + "/priv/new")), (0, True))
        os.makedirs(d + "/odd")
        with open(d + "/odd/workday.csv", "w") as fh:
            fh.write("company,extra\nA,b\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", d + "/l.csv", "--out", out, "--merge", d + "/odd", "--source", "s"])
        self.assertEqual(rc, 2)


class SourcesAndUncheckedRows(unittest.TestCase):
    def write(self, path, rows):
        common.write_rows(path, [common.blank_row(**r) for r in rows])

    def test_probe_only_unchecked_leaves_checked_rows_alone(self):
        d = tempfile.mkdtemp()
        path = Path(d) / "workday.csv"
        base = {"source": "s", "board_id": "t", "site": "s"}
        self.write(path, [{**base, "company": "Done", "host": "a.example.com", "browserless": "yes", "last_checked": "2026-11-01"},
                          {**base, "company": "New", "host": "b.example.com", "browserless": "untested"}])
        seen = []
        probe.call = lambda url, *a, **k: (seen.append(url) or (503, "", url))
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, None, False, 1.0, True)
        self.assertTrue(seen and all("b.example.com" in u for u in seen), seen)

    def test_a_hand_recorded_row_is_not_probed_unless_forced(self):
        d = tempfile.mkdtemp()
        path = Path(d) / "workday.csv"
        row = {"source": "s", "board_id": "t", "site": "s", "company": "Said No", "host": "a.example.com",
               "browserless": "blocked", "last_checked": "2026-11-24", "method": "recorded 2026-11-24 from the browser pass, not by the probe"}
        self.write(path, [row])
        seen = []
        probe.call = lambda url, *a, **k: (seen.append(url) or (503, "", url))
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, None, False, 1.0)
            probe.probe_file(path, "said no", False, 1.0)
        self.assertEqual(seen, [])
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, "said no", False, 1.0, False, True)
        self.assertTrue(seen)

    def test_one_overview_is_written_per_source(self):
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        self.write(d / "ats" / "workday.csv", [{"company": "A", "source": "list_one"}, {"company": "B", "source": "list_two"}])
        self.write(d / "ats" / "lever.csv", [{"company": "C", "source": "list_two"}])
        old = indexer.DATA
        indexer.DATA = d
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x"]), 0)
                self.assertEqual(indexer.main(["x", "--check"]), 0)
            self.assertEqual(sorted(p.name for p in d.glob("*.csv")), ["list_one.csv", "list_two.csv"])
            self.assertEqual([r["company"] for r in rows(d / "list_two.csv")], ["B", "C"])
            self.write(d / "ats" / "avature.csv", [{"company": "NoSource", "source": ""}])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x", "--check"]), 1)
            (d / "ats" / "avature.csv").unlink()
            self.write(d / "ats" / "avature.csv", [{"company": "BadName", "source": "../evil"}])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x"]), 2)
            self.assertFalse((d.parent / "evil.csv").exists())
            (d / "ats" / "avature.csv").unlink()
            (d / "list_one.csv").write_text("tampered")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x", "--check"]), 1)
        finally:
            indexer.DATA = old


def rebuild(root):
    """Regenerate the overviews of a fixture, so the only problem a test sees is the one it planted."""
    with contextlib.redirect_stdout(io.StringIO()):
        indexer.main(["x", str(root)])


def good_data(root):
    """A tiny valid map under root/: one probed board, one identified board, a log, the overviews."""
    ats = Path(root) / "ats"
    ats.mkdir(parents=True)
    common.write_rows(ats / "workday.csv", [common.blank_row(
        company="Acme", source="list_one", host="acme.wd5.myworkdayjobs.com", board_id="acme", site="Careers",
        board_status="live", status_on="2026-11-01", identified_on="2026-10-30", identified_by="script: careers page",
        browserless="yes", verdict_source="probe", open_jobs="12", job_fetch_ok="yes", last_checked="2026-11-01",
        method="workday cxs POST search + GET posting")])
    common.write_rows(ats / "lever.csv", [common.blank_row(
        company="Beta", source="list_one", host="jobs.lever.co", board_id="beta",
        identified_on="2026-10-30", identified_by="script: careers page", browserless="unknown")])
    common.append_log(ats, [{"date": "2026-10-30", "company": c, "system": s, "host": h, "event": "identified",
                             "by": "script", "detail": "careers page"}
                            for c, s, h in (("Acme", "workday", "acme.wd5.myworkdayjobs.com"), ("Beta", "lever", "jobs.lever.co"))])
    rebuild(root)
    return ats


def snapshot(root):
    """Every file under a fixture, by relative path, the lock aside: what 'nothing changed' is compared on."""
    root = Path(root)
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file() and p.name != ".lock"}


NOT_PROBED = dict(browserless="untested", verdict_source="", open_jobs="", job_fetch_ok="", last_checked="", method="",
                  board_status="unverified", status_on="")


class ValidatorCatchesBadRows(unittest.TestCase):
    """One planted fault per case, the overviews rebuilt after it, and the assertion on that
    check's OWN message: a test that only asked for 'some problem' passed on the stale overview
    alone, so removing the check it was named for went unnoticed."""

    def problems(self, root):
        return validator.validate(root)[0]

    def edit(self, ats, name, **changes):
        _, rows_ = common.read_rows(ats / name)
        rows_[0].update(changes)
        common.write_rows(ats / name, rows_)
        rebuild(ats.parent)

    def planted(self, name, change, expected, builds=True):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        self.edit(ats, name, **change)
        got = " | ".join(self.problems(d))
        self.assertIn(expected, got, (name, change))
        if builds:                                     # the stale-overview message must not be what made it fail
            self.assertNotIn("out of date", got, (name, change))

    def test_a_clean_map_passes(self):
        d = tempfile.mkdtemp()
        good_data(d)
        self.assertEqual(self.problems(d), [])

    def test_the_fixture_stays_clean_when_an_edit_changes_nothing(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        self.edit(ats, "workday.csv", notes="")
        self.assertEqual(self.problems(d), [])

    def test_each_way_a_yes_can_be_unearned(self):
        self.planted("workday.csv", dict(job_fetch_ok="no"), "`yes` without a fetch, a count and a check date")
        self.planted("workday.csv", dict(open_jobs=""), "`yes` without a fetch, a count and a check date")
        self.planted("workday.csv", dict(verdict_source="recorded"), "`yes` not written by the probe")
        self.planted("workday.csv", dict(board_status="unverified", status_on=""), "`yes` on a board that is unverified")
        self.planted("lever.csv", dict(browserless="yes", verdict_source="probe", open_jobs="3", job_fetch_ok="yes",
                                       last_checked="2026-11-01", method="x", board_status="live", status_on="2026-11-01"),
                     "`yes` in a system the probe has no adapter for")

    def test_each_vocabulary_is_checked(self):
        self.planted("workday.csv", dict(browserless="maybe"), "browserless 'maybe'")
        self.planted("workday.csv", dict(board_status="gone"), "board_status 'gone'")
        self.planted("workday.csv", dict(verdict_source="guess"), "verdict_source 'guess'")
        self.planted("workday.csv", dict(source="../evil"), "source '../evil' is not a valid list name", builds=False)

    def test_dates_must_be_real_and_past(self):
        self.planted("workday.csv", dict(last_checked="yesterday"), "last_checked 'yesterday' is not a real past date")
        self.planted("workday.csv", dict(last_checked="2099-01-01"), "last_checked '2099-01-01' is not a real past date")
        self.planted("workday.csv", dict(status_on="2026-13-45"), "status_on '2026-13-45' is not a real past date")
        self.planted("workday.csv", dict(status_on=""), "board_status live has no date")

    def test_identity_and_ids(self):
        self.planted("workday.csv", dict(identified_by=""), "no record of how it was identified")
        self.planted("workday.csv", dict(NOT_PROBED, site=""), "untested but the ids workday needs are missing")
        self.planted("lever.csv", dict(host="", board_id=""), "a board with neither host nor id")
        self.planted("lever.csv", dict(confirmed_on="2026-11-01"), "confirmed_on and confirmed_by must come together")
        self.planted("workday.csv", dict(front_end="acme.example.com/careers"), "front_end is not a bare host")
        self.planted("workday.csv", dict(host="acme.wd5.myworkdayjobs.com/x"), "host is not a bare host")
        self.planted("workday.csv", dict(host=" acme.wd5.myworkdayjobs.com"), "a cell has leading or trailing whitespace")
        self.planted("workday.csv", dict(careers_url="careers page of the employer"), "careers_url is not an http(s) URL")
        self.planted("workday.csv", dict(company="=Acme"), "the company is not one clean line")
        self.planted("workday.csv", dict(company=""), "a row has no company")

    def test_a_verdict_is_consistent_with_its_writer_and_its_board(self):
        self.planted("workday.csv", dict(board_status="retired"), "a retired board still carries a verdict")
        self.planted("workday.csv", dict(browserless="blocked", open_jobs="", job_fetch_ok=""),
                     "live, but the probe's last verdict is blocked")
        self.planted("lever.csv", dict(last_checked="2026-11-01"), "a check date with no verdict_source")
        self.planted("workday.csv", dict(method=""), "a verdict needs its date and method")
        self.planted("lever.csv", dict(browserless="blocked", verdict_source="recorded", last_checked="2026-11-01", method="looked"),
                     "a recorded verdict's method must say it was recorded")
        self.planted("lever.csv", dict(browserless="blocked"), "verdict blocked has no verdict_source")

    def test_nothing_personal_in_any_text_column(self):
        self.planted("workday.csv", dict(notes="write to jobs@acme.example.com"), "a contact address in notes")  # leak-scan: allow
        self.planted("workday.csv", dict(notes="I found none"), "first-person text in notes")
        self.planted("workday.csv", dict(notes="the posting lists $90 an hour"), "a currency amount in notes")  # leak-scan: allow
        self.planted("lever.csv", dict(identified_by="call 555-010-9999"), "a phone number in identified_by")  # leak-scan: allow
        self.planted("lever.csv", dict(confirmed_on="2026-11-01", confirmed_by="we checked it"), "first-person text in confirmed_by")
        self.planted("workday.csv", dict(method="my search found it"), "first-person text in method")
        self.planted("workday.csv", dict(careers_url="https://acme.example.com/?to=jobs@acme.example.com"),  # leak-scan: allow
                     "a contact address in careers_url")
        self.planted("lever.csv", dict(board_id="jobs@acme.example.com"), "a contact address in board_id")  # leak-scan: allow
        self.planted("workday.csv", dict(site="jobs@acme.example.com"), "a contact address in site")  # leak-scan: allow
        self.planted("lever.csv", dict(company="jobs@beta.example.com"), "a contact address in company")  # leak-scan: allow

    def test_duplicates_two_employers_and_two_sources(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        _, rows_ = common.read_rows(ats / "workday.csv")
        common.write_rows(ats / "workday.csv", rows_ + [dict(rows_[0])])
        rebuild(d)
        self.assertIn("Acme is listed twice for the same board", " | ".join(self.problems(d)))
        common.write_rows(ats / "workday.csv", rows_ + [dict(rows_[0], company="Acme Holdings")])
        rebuild(d)
        got = " | ".join(self.problems(d))
        self.assertIn("one board is filed under two employers", got)
        self.assertIn("Acme Holdings has no `identified` line in the log", got)
        common.write_rows(ats / "workday.csv", rows_)
        common.write_rows(ats / "icims.csv", [dict(rows_[0], host="acme.icims.com", site="", source="list_two", **{
            k: v for k, v in NOT_PROBED.items() if k != "browserless"}, browserless="unknown")])
        rebuild(d)
        self.assertIn("Acme: appears under two sources", " | ".join(self.problems(d)))

    def test_a_stale_overview_and_a_row_with_no_source_are_reported(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        _, rows_ = common.read_rows(ats / "lever.csv")
        common.write_rows(ats / "lever.csv", [dict(rows_[0], notes="changed after the build")])
        self.assertIn("list_one.csv: out of date; run build_ats_index.py", " | ".join(self.problems(d)))
        self.planted("lever.csv", dict(source=""), "source problem: lever: Beta")

    def test_the_shape_of_a_working_file(self):
        def damaged(change, expected):
            d = tempfile.mkdtemp()
            ats = good_data(d)
            change(ats)
            self.assertIn(expected, " | ".join(self.problems(d)))
        raw = lambda ats: (ats / "lever.csv").read_bytes()
        damaged(lambda ats: (ats / "lever.csv").write_bytes(b"\xef\xbb\xbf" + raw(ats)), "lever.csv: starts with a BOM")
        damaged(lambda ats: (ats / "lever.csv").write_bytes(raw(ats).replace(b"\r\n", b"\n")), "lever.csv: has a line ending that is not CRLF")
        damaged(lambda ats: (ats / "lever.csv").write_bytes(raw(ats) + b"Short,list_one\r\n"), "a ragged row (wrong number of cells)")
        damaged(lambda ats: (ats / "lever.csv").write_bytes(b"company,source\r\nBeta,list_one\r\n"), "lever.csv: columns differ from the shared shape")
        damaged(lambda ats: (ats / "lever.csv").rename(ats / "Lever Boards.csv"), "Lever Boards.csv: the file name is not a system name")

    def test_a_deleted_row_or_file_is_noticed_through_the_log(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        common.write_rows(ats / "lever.csv", [])
        self.assertTrue(any("lever.csv: the log says Beta has 1 row(s) here, but the file holds 0" in p for p in self.problems(d)))
        (ats / "lever.csv").unlink()
        self.assertTrue(any("a row is gone" in p for p in self.problems(d)))

    def test_the_log_is_counted_so_a_second_board_on_one_system_cannot_hide_a_deletion(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        marker.mark(ats, "workday", "Acme", "filed", "the careers page links a second site for campus roles", source="list_one",
                    to_host="acme.wd5.myworkdayjobs.com", to_board_id="acme", to_site="Campus")
        rebuild(d)
        self.assertEqual(self.problems(d), [])
        _, rows_ = common.read_rows(ats / "workday.csv")
        common.write_rows(ats / "workday.csv", rows_[:1])
        rebuild(d)
        self.assertIn("workday.csv: the log says Acme has 2 row(s) here, but the file holds 1", " | ".join(self.problems(d)))
        common.write_rows(ats / "workday.csv", rows_ + [dict(rows_[0], site="Interns")])
        rebuild(d)
        self.assertIn("workday.csv: Acme has 3 rows but the log accounts for 2", " | ".join(self.problems(d)))

    def test_a_row_deleted_after_a_move_within_one_system_is_noticed(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        marker.mark(ats, "workday", "Acme", "moved", "careers site now links a new tenant",
                    to_host="acme2.wd1.myworkdayjobs.com", to_board_id="acme2", to_site="Jobs")
        rebuild(d)
        self.assertEqual(self.problems(d), [])
        common.write_rows(ats / "workday.csv", [])
        rebuild(d)
        self.assertIn("workday.csv: the log says Acme has 1 row(s) here, but the file holds 0", " | ".join(self.problems(d)))

    def test_each_kind_of_damage_to_the_log(self):
        def logged(line, expected):
            d = tempfile.mkdtemp()
            good_data(d)
            with open(Path(d) / "log" / "observations.csv", "a", newline="") as fh:
                fh.write(line)
            self.assertIn(expected, " | ".join(self.problems(d)), line)
        logged("2026-11-01,Acme,workday,h,probed,nobody,x\r\n", "log line 4: unknown writer 'nobody'")
        logged("2026-11-01,Acme,workday,h,invented,probe,x\r\n", "log line 4: unknown event 'invented'")
        logged("2026-13-45,Acme,workday,h,probed,probe,x\r\n", "log line 4: bad date")
        logged("2099-01-01,Acme,workday,h,probed,probe,x\r\n", "log line 4: bad date")
        logged("2026-11-01,Acme,workday,h,probed,probe,we searched for it\r\n", "log line 4: first-person text in detail")
        logged("2026-11-01,Acme,workday,h,probed,probe,the posting lists $90 an hour\r\n", "log line 4: a currency amount in detail")  # leak-scan: allow
        logged("2026-11-01,,workday,h,probed,probe,x\r\n", "log line 4: no company")
        logged("2026-11-01,Acme,Not A System,h,probed,probe,x\r\n", "log line 4: 'Not A System' is not a system name")
        logged("2026-11-01,Acme,workday,h,probed\r\n", "log line 4: a ragged line (wrong number of cells)")
        logged("2026-11-01,Acme,workday,h,probed,probe,x\n", "log/observations.csv: has a line ending that is not CRLF")
        logged("2026-11-01,Gone Co,icims,h,identified,script,x\r\n", "icims.csv: the log says Gone Co has 1 row(s) here, but the file holds 0")

    def test_a_missing_log_or_changed_header_is_reported(self):
        d = tempfile.mkdtemp()
        good_data(d)
        log = Path(d) / "log" / "observations.csv"
        log.write_bytes(log.read_bytes().replace(b"date,company", b"when,company"))
        self.assertIn("log/observations.csv: columns differ from the shared shape", self.problems(d))
        log.unlink()
        self.assertIn("log/observations.csv is missing", self.problems(d))

    def test_a_tagline_quoted_from_a_site_is_not_first_person(self):
        for fine in ("Board titled 'Join Our Family of Companies'; hero reads 'We are hiring'",
                     "tenant my-applications on my.vendor.example", "hero reads 'We need you' and 'Meet our recruiters'",
                     "the board lists 1,200 postings; a Phase I trial role heads the list"):
            self.assertEqual(common.personal(fine), "", fine)

    def test_an_author_speaking_a_pay_figure_and_a_contact_are_caught(self):
        cases = {"I applied here last week and the portal answered": "first-person text",
                 "I noticed the portal redirects": "first-person text", "we noticed the portal redirects": "first-person text",
                 "the link came from my recruiter": "first-person text", "my contact there sent the link": "first-person text",
                 "the portal took my resume": "first-person text", "found while looking for a role for me": "first-person text",
                 "searched for 'staff role remote' and Apply led here": "first-person text",
                 "pay listed as $90 an hour": "a currency amount", "pay listed as €50 an hour": "a currency amount",  # leak-scan: allow
                 "pay listed as £40 an hour": "a currency amount"}  # leak-scan: allow
        for text, why in cases.items():
            self.assertEqual(common.personal(text), why, text)


class MarkingABoard(unittest.TestCase):
    """Every mark is followed by the validator: a tool that leaves an invalid map is a bug."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ats = good_data(self.d)

    def row(self, name="workday.csv", n=0):
        return common.read_rows(self.ats / name)[1][n]

    def log(self):
        return rows(Path(self.d) / "log" / "observations.csv")

    def valid(self):
        rebuild(self.d)
        self.assertEqual(validator.validate(self.d)[0], [])

    def refused(self, system, company, action, detail, **kw):
        before = snapshot(self.d)
        with self.assertRaises(ValueError, msg=str((system, company, action, detail, kw))) as caught:
            marker.mark(self.ats, system, company, action, detail, **kw)
        self.assertEqual(snapshot(self.d), before, (action, kw))
        return str(caught.exception)

    def test_a_retired_board_is_kept_cleared_of_its_verdict_and_skipped_by_the_probe(self):
        marker.mark(self.ats, "workday", "Acme", "retired", "search answers 404 and the site redirects to a vendor page")
        r = self.row()
        self.assertEqual((r["board_status"], r["company"], r["browserless"], r["verdict_source"]), ("retired", "Acme", "unknown", ""))
        self.assertIn("last verdict yes", self.log()[-1]["detail"])
        self.valid()
        seen = []
        probe.call = lambda url, *a, **k: (seen.append(url) or (503, "", url))
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(self.ats / "workday.csv", None, False, 1.0)
        self.assertEqual(seen, [])
        marker.mark(self.ats, "workday", "Acme", "live", "the board answers again")
        r = self.row()
        self.assertEqual((r["board_status"], r["browserless"], r["verdict_source"], r["last_checked"]), ("live", "untested", "", ""))
        self.assertEqual(self.log()[-1]["event"], "revived")
        self.valid()

    def test_live_only_undoes_a_retirement_and_starts_the_verdict_over(self):
        self.assertIn("not retired", self.refused("lever", "Beta", "live", "portal lists postings"))
        self.assertIn("not retired", self.refused("workday", "Acme", "live", "portal lists postings"))
        marker.mark(self.ats, "lever", "Beta", "retired", "the board answers 404")
        marker.mark(self.ats, "lever", "Beta", "live", "the board lists postings again")
        self.assertEqual((self.row("lever.csv")["board_status"], self.row("lever.csv")["browserless"]), ("live", "unknown"))
        self.valid()

    def test_a_verdict_cannot_be_recorded_on_a_retired_board(self):
        marker.mark(self.ats, "workday", "Acme", "retired", "search answers 404")
        self.assertIn("bring it back with `live` first", self.refused("workday", "Acme", "recorded", "the API answered 403", verdict="blocked"))
        self.valid()

    def test_a_forced_probe_that_revives_a_retired_board_says_so_in_the_log(self):
        marker.mark(self.ats, "workday", "Acme", "retired", "search answers 404")
        answers = iter([(200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, '{"jobPostingInfo": {"id": 1}}', "u")])
        probe.call = lambda *a, **k: next(answers)
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(self.ats / "workday.csv", "acme", False, 1.0, False, True)
        self.assertEqual(self.row()["board_status"], "live")
        self.assertIn("revived", [e["event"] for e in self.log()])
        self.valid()

    def test_a_forced_probe_of_a_retired_board_that_still_does_not_answer_writes_nothing(self):
        marker.mark(self.ats, "workday", "Acme", "retired", "search answers 404")
        for status in (404, 403, 400):
            before = snapshot(self.d)
            probe.call = lambda *a, **k: (status, "", "u")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                n = probe.probe_file(self.ats / "workday.csv", "acme", False, 1.0, False, True)
            self.assertEqual((n, snapshot(self.d)), (0, before), status)
            self.assertIn("retired and still does not answer", out.getvalue())
        self.valid()

    def test_a_live_board_that_stops_answering_becomes_unverified(self):
        for status, verdict in ((403, "blocked"), (400, "needs-browser"), (404, "unknown")):
            d = tempfile.mkdtemp()
            ats = good_data(d)
            probe.call = lambda *a, **k: (status, "", "u")
            with contextlib.redirect_stdout(io.StringIO()):
                probe.probe_file(ats / "workday.csv", None, False, 1.0)
            r = common.read_rows(ats / "workday.csv")[1][0]
            self.assertEqual((r["browserless"], r["verdict_source"], r["board_status"], r["status_on"]),
                             (verdict, "probe", "unverified", ""), status)
            rebuild(d)
            self.assertEqual(validator.validate(d)[0], [], status)
        for status in (503, 0, -1):                     # a bad minute, or a certificate: the board keeps `live`
            d = tempfile.mkdtemp()
            ats = good_data(d)
            before = snapshot(d)
            probe.call = lambda *a, **k: (status, "", "u")
            with contextlib.redirect_stdout(io.StringIO()):
                probe.probe_file(ats / "workday.csv", None, False, 1.0)
            self.assertEqual(snapshot(d), before, status)
        # a board a person saw working again has no check date yet; a certificate failure on
        # this machine is not a reason to call it unverified
        marker.mark(self.ats, "workday", "Acme", "retired", "search answers 404")
        marker.mark(self.ats, "workday", "Acme", "live", "the board lists postings again")
        before = snapshot(self.d)
        probe.call = lambda *a, **k: (-1, "certificate verify failed", "u")
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(self.ats / "workday.csv", None, False, 1.0)
        self.assertEqual(snapshot(self.d), before)

    def test_a_mark_made_while_a_probe_is_in_flight_wins(self):
        def racing(action, detail, **kw):
            """A stub for the network that makes one mark on the row while the probe is waiting for its answer."""
            answers = iter([(200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, '{"jobPostingInfo": {"id": 1}}', "u")])
            todo = [1]

            def call(*a, **k):
                if todo:
                    todo.pop()
                    marker.mark(self.ats, "workday", "Acme", action, detail, **kw)
                return next(answers)
            return call

        def run_probe(only=None, force=False):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                n = probe.probe_file(self.ats / "workday.csv", only, False, 1.0, False, force)
            return n, out.getvalue()
        # retired mid-run: the probe's `yes` must not bring it back
        probe.call = racing("retired", "search answers 404")
        n, out = run_probe()
        r = self.row()
        self.assertEqual((n, r["board_status"], r["browserless"], r["verdict_source"]), (0, "retired", "unknown", ""))
        self.assertEqual(self.log()[-1]["event"], "retired")
        self.assertIn("retired while it was being probed", out)
        self.valid()
        # the same race when that one row was forced by name: the probe was asked to look at this
        # board whatever its mark, it answers, so it is revived and the log says so
        marker.mark(self.ats, "workday", "Acme", "live", "the board answers again")
        probe.call = racing("retired", "search answers 404")
        n, out = run_probe("acme", True)
        self.assertEqual((n, self.row()["board_status"], self.row()["browserless"]), (1, "live", "yes"))
        self.assertEqual([e["event"] for e in self.log()][-3:], ["retired", "probed", "revived"])
        self.valid()
        # ids corrected mid-run: the answer was about the old ids and is dropped
        probe.call = racing("corrected", "the site name was misread", to_site="Jobs")
        n, out = run_probe()
        r = self.row()
        self.assertEqual((n, r["site"], r["browserless"], r["board_status"]), (0, "Jobs", "untested", "unverified"))
        self.assertIn("the row changed while it was being probed", out)
        self.valid()
        # a verdict recorded by hand mid-run is kept
        probe.call = racing("recorded", "the API answers 403 to a script", verdict="blocked")
        n, out = run_probe()
        self.assertEqual((n, self.row()["browserless"], self.row()["verdict_source"]), (0, "blocked", "recorded"))
        self.valid()

    def test_update_row_asks_its_guard_about_the_row_as_it_is_now(self):
        path = self.ats / "lever.csv"
        key = common.board_key(self.row("lever.csv"))
        seen = []
        self.assertFalse(common.update_row(path, key, {"notes": "x"}, lambda r: seen.append(r["company"]) or False))
        self.assertEqual((seen, self.row("lever.csv")["notes"]), (["Beta"], ""))
        self.assertTrue(common.update_row(path, key, {"notes": "x"}, lambda r: True))
        self.assertEqual(self.row("lever.csv")["notes"], "x")
        self.assertFalse(common.update_row(path, ("nobody", "", "", ""), {"notes": "y"}))

    def test_a_moved_board_keeps_its_history_and_loses_its_old_verdict(self):
        marker.mark(self.ats, "lever", "Beta", "confirmed", "board branding names the employer", by="browser")
        marker.mark(self.ats, "workday", "Acme", "moved", "careers site now links a new tenant",
                    to_host="acme2.wd1.myworkdayjobs.com", to_board_id="acme2", to_site="Jobs")
        r = self.row()
        self.assertEqual((r["host"], r["browserless"], r["verdict_source"], r["open_jobs"], r["board_status"]),
                         ("acme2.wd1.myworkdayjobs.com", "untested", "", "", "unverified"))
        moved, identified = self.log()[-2:]
        self.assertEqual((moved["event"], moved["host"]), ("moved", "acme.wd5.myworkdayjobs.com"))
        self.assertTrue(moved["detail"].startswith("was workday acme.wd5.myworkdayjobs.com acme Careers | "))
        self.assertEqual((identified["event"], identified["system"], identified["host"]),
                         ("identified", "workday", "acme2.wd1.myworkdayjobs.com"))
        self.valid()

    def test_a_board_can_move_to_another_system_and_both_files_stay_valid(self):
        # to a system that has NO adapter: the moved row's verdict starts as `unknown`
        self.assertNotIn("lever", common.ADAPTER_IDS)
        marker.mark(self.ats, "workday", "Acme", "moved", "Apply now leads to a different vendor", to_system="lever",
                    to_host="jobs.lever.co", to_board_id="acme")
        self.assertEqual(common.read_rows(self.ats / "workday.csv")[1], [])
        r = self.row("lever.csv")
        self.assertEqual((r["company"], r["browserless"], r["board_status"]), ("Acme", "unknown", "unverified"))
        self.assertEqual([(e["event"], e["system"]) for e in self.log()][-2:], [("moved", "workday"), ("identified", "lever")])
        self.valid()

    def test_filing_correcting_and_removing_by_hand(self):
        marker.mark(self.ats, "icims", "Gamma", "filed", "a posting's Apply link leads to this portal", by="browser",
                    source="list_one", to_host="careers-gamma.icims.com", to_board_id="careers-gamma",
                    careers_url="https://gamma.example.com/careers", front_end="gamma.example.com")
        r = self.row("icims.csv")
        self.assertEqual((r["identified_by"][:8], r["browserless"], r["front_end"]), ("browser:", "unknown", "gamma.example.com"))
        self.valid()
        marker.mark(self.ats, "icims", "Gamma", "confirmed", "the portal's branding names the employer", by="browser")
        marker.mark(self.ats, "icims", "Gamma", "corrected", "the portal name in the link was misread", to_board_id="jobs-gamma",
                    to_host="jobs-gamma.icims.com")
        r = self.row("icims.csv")
        # the confirmation was of the wrong ids and goes; how the board was found stays
        self.assertEqual((r["board_id"], r["confirmed_on"], r["confirmed_by"], r["identified_by"][:8]),
                         ("jobs-gamma", "", "", "browser:"))
        self.assertTrue(self.log()[-1]["detail"].startswith("was icims careers-gamma.icims.com careers-gamma | "))
        self.valid()
        marker.mark(self.ats, "icims", "Gamma", "removed", "the portal belongs to a different company of a similar name")
        self.assertEqual(common.read_rows(self.ats / "icims.csv")[1], [])
        self.assertEqual([e["event"] for e in self.log()][-4:], ["identified", "confirmed", "corrected", "removed"])
        self.valid()

    def test_an_employer_filed_as_unidentified_can_later_be_placed(self):
        marker.mark(self.ats, "unidentified", "Example Holdings", "filed", "the careers page names no vendor and Apply stays on the site",
                    source="list_one")
        self.assertEqual(self.row("unidentified.csv")["company"], "Example Holdings")
        self.valid()
        marker.mark(self.ats, "icims", "Example Holdings", "filed", "a posting's Apply link leads to this portal", by="browser",
                    source="list_one", to_host="careers-example.icims.com", to_board_id="careers-example")
        self.assertEqual(common.read_rows(self.ats / "unidentified.csv")[1], [])
        self.assertEqual([(e["event"], e["system"]) for e in self.log()][-3:],
                         [("identified", "unidentified"), ("identified", "icims"), ("superseded", "unidentified")])
        self.valid()

    def test_the_identifier_placing_a_hand_filed_unidentified_employer_leaves_a_valid_map(self):
        marker.mark(self.ats, "unidentified", "Example Holdings", "filed", "the careers page names no vendor", source="list_one")
        found = [{"ats": "lever", "host": "jobs.lever.co", "board_id": "exampleholdings", "site": "", "rung": "careers page",
                  "url": "https://jobs.lever.co/exampleholdings", "flag": ""}]
        ident.merge([{"company": "Example Holdings", "status": "identified", "found": found, "careers_url": "", "front_end": "",
                      "ats": "lever", "evidence": "", "tried": ""}], self.ats, "list_one")
        self.assertEqual(common.read_rows(self.ats / "unidentified.csv")[1], [])
        self.assertIn(("superseded", "unidentified"), [(e["event"], e["system"]) for e in self.log()])
        self.valid()

    def test_two_sites_on_one_host_are_two_rows_picked_by_site(self):
        marker.mark(self.ats, "workday", "Acme", "filed", "the careers page links a second site for campus roles", source="list_one",
                    to_host="acme.wd5.myworkdayjobs.com", to_board_id="acme", to_site="Campus")
        self.valid()
        self.assertIn("--host, --board-id and/or --site", self.refused("workday", "Acme", "retired", "the site is gone"))
        marker.mark(self.ats, "workday", "Acme", "retired", "the campus site is gone", site="Campus")
        self.assertEqual([r["board_status"] for r in common.read_rows(self.ats / "workday.csv")[1]], ["retired", "live"])
        self.valid()

    def test_two_boards_that_differ_only_in_board_id_are_picked_by_board_id(self):
        for n in ("one", "two"):
            marker.mark(self.ats, "eightfold", "Example Holdings", "filed", "the careers page links this board", source="list_one",
                        to_host="example.eightfold.ai", to_board_id=f"example-{n}.com")
        self.refused("eightfold", "Example Holdings", "confirmed", "branding names the employer", host="example.eightfold.ai")
        marker.mark(self.ats, "eightfold", "Example Holdings", "confirmed", "branding names the employer", board_id="example-two.com")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = marker.main(["x", str(self.ats), "eightfold", "Example Holdings", "retired", "--detail",
                              "the board answers 404", "--board-id=example-one.com"])
        self.assertEqual(rc, 0)
        got = {r["board_id"]: r["board_status"] for r in common.read_rows(self.ats / "eightfold.csv")[1]}
        self.assertEqual(got, {"example-one.com": "retired", "example-two.com": "unverified"})
        self.valid()

    def test_a_recorded_verdict_and_a_confirmation(self):
        marker.mark(self.ats, "lever", "Beta", "recorded", "the API answered 403 to a script", by="browser", verdict="blocked")
        r = self.row("lever.csv")
        self.assertEqual((r["browserless"], r["verdict_source"]), ("blocked", "recorded"))
        marker.mark(self.ats, "lever", "Beta", "confirmed", "board branding names the employer", by="browser")
        self.assertTrue(self.row("lever.csv")["confirmed_on"])
        self.assertEqual([e["event"] for e in self.log()][-2:], ["recorded", "confirmed"])
        self.valid()

    def test_bad_input_is_refused_and_changes_nothing(self):
        before = snapshot(self.d)
        bad = [dict(action="retired", detail=""), dict(action="retired", detail="   "),
               dict(action="retired", detail="I saw it was gone"), dict(action="retired", detail="we checked and our search found nothing"),
               dict(action="retired", detail="I noticed the portal redirects"), dict(action="retired", detail="the link came from my recruiter"),
               dict(action="retired", detail="the posting lists $90 an hour"),  # leak-scan: allow
               dict(action="retired", detail="ask jo@acme.example.com"),  # leak-scan: allow
               dict(action="retired", detail="call 555-010-9999"),  # leak-scan: allow
               dict(action="exploded", detail="x"), dict(action="moved", detail="x"),
               dict(action="moved", detail="x", to_system="../evil", to_host="h.example.com"),
               dict(action="moved", detail="x", to_system="none", to_host="h.example.com"),
               dict(action="moved", detail="x", to_system="New Vendor", to_host="h.example.com"),
               dict(action="moved", detail="same board", to_host="acme.wd5.myworkdayjobs.com", to_board_id="acme", to_site="Careers"),
               dict(action="moved", detail="no ids", to_host="x.wd1.myworkdayjobs.com"),
               dict(action="recorded", detail="x", verdict="yes"), dict(action="retired", detail="x", on="2026-13-45"),
               dict(action="retired", detail="x", on="2099-01-01"), dict(action="retired", detail="x", by="jo@acme.example.com"),  # leak-scan: allow
               dict(action="retired", detail="x", to_host="h.example.com"), dict(action="retired", detail="x", source="list_one"),
               dict(action="confirmed", detail="x", verdict="blocked"), dict(action="moved", detail="x", careers_url="https://a.example.com"),
               dict(action="filed", detail="x", source="../evil", to_host="h.example.com"),
               dict(action="filed", detail="dup", source="list_one", to_host="acme.wd5.myworkdayjobs.com", to_board_id="acme", to_site="Careers")]
        for kw in bad:
            kw = dict(kw)
            with self.assertRaises(ValueError, msg=str(kw)):
                marker.mark(self.ats, "workday", "Acme", kw.pop("action"), kw.pop("detail"), **kw)
        with self.assertRaises(ValueError):
            marker.mark(self.ats, "workday", "Nobody", "retired", "gone")
        with self.assertRaises(ValueError):
            marker.mark(self.ats, "../evil", "Acme", "retired", "gone")
        self.assertEqual(snapshot(self.d), before)
        self.assertFalse((Path(self.d) / "evil.csv").exists())
        for on in ("2026-13-45", "2099-01-01", "yesterday"):
            self.assertIn("--on must be a real date", self.refused("workday", "Acme", "retired", "search answers 404", on=on))

    def test_everything_a_filing_writes_is_checked_first(self):
        ok = dict(source="list_one", to_host="careers-example.icims.com", to_board_id="careers-example")
        file = lambda company="Example Holdings", system="icims", **kw: self.refused(
            system, company, "filed", "a posting's Apply link leads to this portal", **{**ok, **kw})
        for name in ("", "   ", " Example Holdings", "Example  Holdings", "Line\nBreak Co", "=cmd|' /C calc'!A0", "x" * 121,
                     "jo@acme.example.com"):  # leak-scan: allow
            self.assertIn("company name", file(company=name), repr(name))
        self.assertIn("--front-end is a bare host", file(front_end="https://a.example.com/x y"))
        self.assertIn("--front-end is a bare host", file(front_end="a.example.com/careers"))
        self.assertIn("--to-host is a bare host", file(to_host="https://careers-example.icims.com"))
        self.assertIn("--to-host is a bare host", file(to_host="careers-example.icims.com:443"))
        self.assertIn("--careers-url is an http(s) URL", file(careers_url="not a url"))
        self.assertIn("--careers-url is an http(s) URL", file(careers_url="https://a.example.com/x y"))
        self.assertIn("--careers-url holds a contact address", file(careers_url="https://a.example.com/?to=jo@acme.example.com"))  # leak-scan: allow
        self.assertIn("--to-board-id holds a contact address", file(to_board_id="jo@acme.example.com"))  # leak-scan: allow
        self.assertIn("--to-site holds first-person text", file(system="workday", to_host="ex.wd5.myworkdayjobs.com", to_site="I saw it"))
        # one employer, one source: Beta is already listed under list_one
        self.assertIn("already listed under source list_one", file(company="Beta", source="list_two"))
        # one board, one employer: for a filing, a move and a correction alike
        self.assertIn("already filed under Beta", file(system="lever", to_host="jobs.lever.co", to_board_id="beta"))
        marker.mark(self.ats, "lever", "Example Holdings", "filed", "the careers page links this board", source="list_one",
                    to_host="jobs.lever.co", to_board_id="exampleholdings")
        self.assertIn("already filed under Beta", self.refused("lever", "Example Holdings", "corrected", "the id was misread", to_board_id="BETA"))
        self.assertIn("already filed under Beta", self.refused("lever", "Example Holdings", "moved", "the careers page links another board",
                                                               to_host="jobs.lever.co", to_board_id="beta"))
        self.valid()

    def test_the_folder_must_be_a_folder_of_working_files(self):
        filing = dict(source="list_one", to_host="careers-example.icims.com", to_board_id="careers-example")
        missing = Path(self.d) / "nonexistent" / "ats"
        with self.assertRaises(ValueError):
            marker.mark(missing, "icims", "Example Holdings", "filed", "Apply link leads here", **filing)
        self.assertFalse(missing.parent.exists())
        with common.locked(missing):                   # the lock itself never creates a folder
            pass
        self.assertFalse(missing.parent.exists())
        # the data folder (what the validator takes) instead of data/ats: it holds the overviews,
        # and a row written there would also reach the real log
        before = snapshot(self.d)
        with self.assertRaises(ValueError) as caught:
            marker.mark(self.d, "icims", "Example Holdings", "filed", "Apply link leads here", **filing)
        self.assertIn("not the one above it", str(caught.exception))
        self.assertEqual(snapshot(self.d), before)
        marker.mark(self.ats, "icims", "Example Holdings", "filed", "Apply link leads here", **filing)
        self.valid()

    def test_a_long_detail_is_cut_cleanly_and_never_costs_the_log_its_facts(self):
        detail = "a" * 159 + " " + "b" * 400                        # the cut at 160 lands on the space
        marker.mark(self.ats, "lever", "Beta", "confirmed", detail, by="browser")
        self.assertEqual(self.row("lever.csv")["confirmed_by"], "browser: " + "a" * 159)
        self.valid()
        detail = "a" * 199 + " " + "b" * 400                        # and the one at 200
        marker.mark(self.ats, "lever", "Beta", "recorded", detail, verdict="blocked")
        self.assertTrue(self.row("lever.csv")["method"].endswith("a" * 199))
        self.valid()
        marker.mark(self.ats, "workday", "Acme", "retired", "c" * 480)
        self.assertTrue(self.log()[-1]["detail"].startswith("last verdict yes | ccc"))
        marker.mark(self.ats, "lever", "Beta", "removed", "d" * 480)
        self.assertTrue(self.log()[-1]["detail"].startswith("was lever jobs.lever.co beta | ddd"))
        self.assertEqual(common.clean_text("a" * 9 + " b", 10), "a" * 9)
        self.valid()

    def test_a_mark_is_all_or_nothing(self):
        before = snapshot(self.d)
        real_write, real_append = common.write_rows, common.append_log
        calls = []

        def second_write_fails(*a, **k):
            calls.append(a[0])
            if len(calls) == 2:
                raise OSError("disk full")
            return real_write(*a, **k)

        def append_fails(ats_dir, *a, **k):
            with open(common.log_path(ats_dir), "ab") as fh:        # half a line lands before the failure: the
                fh.write(b"2026-01-01,Half a line,")                # log has to be put back too, not only the rows
            raise OSError("disk full")
        try:
            common.write_rows = second_write_fails
            with self.assertRaises(OSError):                        # a cross-system move rewrites two files
                marker.mark(self.ats, "workday", "Acme", "moved", "Apply now leads to a different vendor", to_system="greenhouse",
                            to_host="boards.greenhouse.io", to_board_id="acme")
            self.assertEqual(len(calls), 2)
            common.write_rows = real_write
            self.assertEqual(snapshot(self.d), before)
            common.append_log = append_fails
            with self.assertRaises(OSError):
                marker.mark(self.ats, "workday", "Acme", "retired", "search answers 404")
            with self.assertRaises(OSError):                        # a first filing into a system with no file yet
                marker.mark(self.ats, "icims", "Example Holdings", "filed", "Apply link leads here", source="list_one",
                            to_host="careers-example.icims.com", to_board_id="careers-example")
        finally:
            common.write_rows, common.append_log = real_write, real_append
        self.assertEqual(snapshot(self.d), before)
        self.valid()

    def test_text_that_looks_like_a_formula_or_spans_lines_is_flattened(self):
        marker.mark(self.ats, "lever", "Beta", "confirmed", "=HYPERLINK(1)\nboard branding,\"quoted\" names the employer", by="browser")
        self.assertFalse(self.row("lever.csv")["confirmed_by"].startswith("browser: ="))
        self.assertNotIn("\n", self.log()[-1]["detail"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(marker.main(["x", str(self.ats), "lever", "Beta", "confirmed", "--detail", "--by"]), 2)
        self.valid()

    def test_marks_made_at_the_same_time_are_all_kept(self):
        import threading
        common.write_rows(self.ats / "lever.csv", [common.blank_row(company=f"Co{i}", source="list_one", host="jobs.lever.co",
                          board_id=f"co{i}", identified_on="2026-10-30", identified_by="script: careers page", browserless="unknown")
                          for i in range(8)])
        common.append_log(self.ats, [{"date": "2026-10-30", "company": f"Co{i}", "system": "lever", "host": "jobs.lever.co",
                                      "event": "identified", "by": "script", "detail": "x"} for i in range(8)])
        ts = [threading.Thread(target=marker.mark, args=(self.ats, "lever", f"Co{i}", "confirmed", "board branding names the employer"))
              for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sum(1 for r in common.read_rows(self.ats / "lever.csv")[1] if r["confirmed_on"]), 8)


class CommandLines(unittest.TestCase):
    """A tool that ignores what it does not understand acts on the real map or the network."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ats = good_data(self.d)

    def run_main(self, module, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = module.main(["x", *args])
        return rc, out.getvalue()

    def test_help_prints_the_usage_and_does_nothing_else(self):
        seen = []
        probe.call = lambda *a, **k: seen.append(a) or (503, "", "u")
        old = indexer.DATA
        indexer.DATA = Path(self.d)                    # so a builder that ignored --help would write HERE
        (Path(self.d) / "list_one.csv").unlink()
        before = snapshot(self.d)
        try:
            for module in (marker, probe, ident, indexer, validator):
                for flag in ("-h", "--help"):
                    for args in ([flag], [str(self.ats / "workday.csv"), flag]):
                        rc, out = self.run_main(module, *args)
                        self.assertEqual((rc, out.strip()), (0, module.__doc__.strip()), (module.__name__, args))
        finally:
            indexer.DATA = old
        self.assertEqual((seen, snapshot(self.d)), ([], before))

    def test_the_probe_refuses_what_it_does_not_know_and_takes_name_equals_value(self):
        seen = []
        probe.call = lambda *a, **k: seen.append(a) or (503, "", "u")
        marker.mark(self.ats, "workday", "Example Holdings", "filed", "the careers page links this site", source="list_one",
                    to_host="ex.wd5.myworkdayjobs.com", to_board_id="ex", to_site="Careers")
        path = str(self.ats / "workday.csv")
        for bad in (["--bogus"], ["--dry-runn"], ["--only"], ["--only="], ["--delay=fast"], ["--delay=0.1"], ["-x"]):
            rc, out = self.run_main(probe, path, *bad)
            self.assertEqual(rc, 2, bad)
        self.assertEqual(seen, [])
        rc, out = self.run_main(probe, path, "--only=Example Holdings", "--dry-run", "--delay=2")
        self.assertEqual((rc, out.strip()), (0, "would probe Example Holdings (workday ex.wd5.myworkdayjobs.com)"))
        rc, out = self.run_main(probe, path, "--dry-run")
        self.assertEqual(out.count("would probe"), 2)
        self.assertEqual(self.run_main(probe, str(self.ats / "eightfold.csv"), "--dry-run")[0], 2)      # no such file
        self.assertEqual(seen, [])

    def test_the_index_builder_takes_a_data_folder_and_refuses_anything_else(self):
        (Path(self.d) / "list_one.csv").write_text("stale")
        self.assertEqual(self.run_main(indexer, self.d, "--check")[0], 1)
        for bad in (["--bogus"], [self.d, "extra"], ["--chekc"], [str(self.ats)], [self.d + "/nowhere"]):
            self.assertEqual(self.run_main(indexer, *bad)[0], 2, bad)
        self.assertEqual((Path(self.d) / "list_one.csv").read_text(), "stale")
        self.assertEqual(self.run_main(indexer, self.d)[0], 0)
        self.assertEqual(self.run_main(indexer, "--check", self.d)[0], 0)
        self.assertEqual(self.run_main(validator, self.d)[0], 0)
        self.assertEqual(self.run_main(validator, str(self.ats))[0], 2)        # the ats/ folder is the marker's argument
        self.assertEqual(self.run_main(validator, "--bogus")[0], 2)


class TheLogIsAppendOnlyAndTheProbeLeavesIdentityAlone(unittest.TestCase):
    def test_a_probe_changes_only_verdict_columns_and_logs_a_changed_verdict(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        common.write_rows(ats / "workday.csv", [dict(common.read_rows(ats / "workday.csv")[1][0], browserless="untested",
                                                     verdict_source="", open_jobs="", job_fetch_ok="", last_checked="",
                                                     board_status="unverified", status_on="", notes="keep me")])
        before = common.read_rows(ats / "workday.csv")[1][0]
        answers = iter([(200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"),
                        (200, '{"jobPostingInfo": {"id": 1}}', "u")] * 2)
        probe.call = lambda *a, **k: next(answers)
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(ats / "workday.csv", None, False, 1.0)
        after = common.read_rows(ats / "workday.csv")[1][0]
        for k in common.IDENTITY + ("notes",):
            self.assertEqual(before[k], after[k], k)
        self.assertEqual((after["browserless"], after["verdict_source"], after["board_status"]), ("yes", "probe", "live"))
        log = rows(Path(d) / "log" / "observations.csv")
        self.assertEqual(log[-1]["event"], "probed")
        n = len(log)
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(ats / "workday.csv", None, False, 1.0)       # same verdict again: no new line
        self.assertEqual(len(rows(Path(d) / "log" / "observations.csv")), n)

    def test_the_identifier_files_identity_and_logs_it(self):
        d = tempfile.mkdtemp()
        found = [{"ats": "lever", "host": "jobs.lever.co", "board_id": "q", "site": "", "rung": "careers page",
                  "url": "https://jobs.lever.co/q", "flag": ""}]
        ident.merge([{"company": "Qco", "status": "identified", "found": found, "careers_url": "", "front_end": "",
                      "ats": "lever", "evidence": "", "tried": ""}], d + "/ats" if os.makedirs(d + "/ats") is None else d, "s")
        r = rows(d + "/ats/lever.csv")[0]
        self.assertEqual((r["identified_by"], r["board_status"], r["verdict_source"]), ("script: careers page", "unverified", ""))
        self.assertEqual(rows(d + "/log/observations.csv")[0]["event"], "identified")
        with self.assertRaises(ValueError):
            common.append_log(d + "/ats", [{"company": "Q", "system": "lever", "host": "", "event": "invented", "by": "x", "detail": ""}])


if __name__ == "__main__":
    unittest.main()
