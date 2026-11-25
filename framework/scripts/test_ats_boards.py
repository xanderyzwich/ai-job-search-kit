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

HERE = Path(__file__).resolve().parent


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
        lst = tempfile.mkdtemp() + "/l.csv"
        with open(lst, "w") as fh:
            fh.write("company,website\nAcme,acme.example.com\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", lst, "--out", lst + ".out", "--merge", str(HERE.parent / "ats_boards" / "data" / "ats"), "--source", "s"])
        self.assertEqual(rc, 2)
        self.assertIn("refusing", buf.getvalue())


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
        root = HERE.parent.parent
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
    old = indexer.DATA
    indexer.DATA = Path(root)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            indexer.main(["x"])
    finally:
        indexer.DATA = old
    return ats


class ValidatorCatchesBadRows(unittest.TestCase):
    def problems(self, root):
        return validator.validate(root)[0]

    def edit(self, ats, name, **changes):
        _, rows_ = common.read_rows(ats / name)
        rows_[0].update(changes)
        common.write_rows(ats / name, rows_)

    def test_a_clean_map_passes(self):
        d = tempfile.mkdtemp()
        good_data(d)
        self.assertEqual(self.problems(d), [])

    def test_each_kind_of_damage_is_reported(self):
        cases = {
            "yes without a fetch": dict(job_fetch_ok="no"),
            "yes not from the probe": dict(verdict_source="recorded"),
            "yes on a retired board": dict(board_status="retired"),
            "bad vocabulary": dict(browserless="maybe"),
            "bad date": dict(last_checked="yesterday"),
            "no identification record": dict(identified_by=""),
            "contact address": dict(notes="write to jobs@acme.example.com"),  # leak-scan: allow
            "first person": dict(notes="I found none"),
            "front end with a path": dict(front_end="acme.example.com/careers"),
            "bad source": dict(source="../evil"),
        }
        for label, change in cases.items():
            d = tempfile.mkdtemp()
            ats = good_data(d)
            self.edit(ats, "workday.csv", **change)
            self.assertTrue(self.problems(d), label)

    def test_duplicates_stale_overviews_and_an_unlogged_board_are_reported(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        _, rows_ = common.read_rows(ats / "workday.csv")
        twin = dict(rows_[0], company="Acme Holdings")          # one board, two employers
        common.write_rows(ats / "workday.csv", rows_ + [twin])
        got = " | ".join(self.problems(d))
        self.assertIn("two employers", got)
        self.assertIn("out of date", got)
        self.assertIn("no `identified` line in the log", got)

    def test_a_deleted_row_or_file_is_noticed_through_the_log(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        common.write_rows(ats / "lever.csv", [])
        self.assertTrue(any("the row is gone" in p for p in self.problems(d)))
        (ats / "lever.csv").unlink()
        self.assertTrue(any("the row is gone" in p for p in self.problems(d)))

    def test_more_kinds_of_damage(self):
        cases = {
            "untested with ids missing": ("workday.csv", dict(browserless="untested", verdict_source="", open_jobs="", job_fetch_ok="",
                                                               last_checked="", method="", board_status="unverified", status_on="", site="")),
            "future date": ("workday.csv", dict(last_checked="2099-01-01")),
            "impossible date": ("workday.csv", dict(last_checked="2026-13-45")),
            "whitespace": ("workday.csv", dict(host=" acme.wd5.myworkdayjobs.com")),
            "retired with a verdict": ("workday.csv", dict(board_status="retired")),
            "check date with no source": ("lever.csv", dict(last_checked="2026-11-01")),
            "yes with no adapter": ("lever.csv", dict(browserless="yes", verdict_source="probe", open_jobs="3", job_fetch_ok="yes",
                                                      last_checked="2026-11-01", method="x", board_status="live", status_on="2026-11-01")),
            "recorded without saying so": ("lever.csv", dict(browserless="blocked", verdict_source="recorded", last_checked="2026-11-01", method="looked")),
            "phone in identified_by": ("lever.csv", dict(identified_by="call 555-010-9999")),  # leak-scan: allow
        }
        for label, (name, change) in cases.items():
            d = tempfile.mkdtemp()
            ats = good_data(d)
            self.edit(ats, name, **change)
            self.assertTrue(self.problems(d), label)
        d = tempfile.mkdtemp()
        ats = good_data(d)
        with open(Path(d) / "log" / "observations.csv", "a", newline="") as fh:
            fh.write("2026-11-01,Acme,workday,h,probed,nobody,we searched for it\r\n")
        got = " | ".join(self.problems(d))
        self.assertIn("unknown writer", got)
        self.assertIn("first-person", got)

    def test_a_tagline_quoted_from_a_site_is_not_first_person(self):
        self.assertEqual(common.personal("Board titled 'Join Our Family of Companies'; hero reads 'We are hiring'"), "")
        self.assertEqual(common.personal("tenant my-applications on my.vendor.example"), "")

    def test_a_missing_log_or_changed_header_is_reported(self):
        d = tempfile.mkdtemp()
        ats = good_data(d)
        (Path(d) / "log" / "observations.csv").unlink()
        self.assertIn("log/observations.csv is missing", self.problems(d))
        with open(ats / "lever.csv", "w", newline="") as fh:
            fh.write("company,source\r\nBeta,list_one\r\n")
        self.assertTrue(any("columns differ" in p for p in self.problems(d)))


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
        old = indexer.DATA
        indexer.DATA = Path(self.d)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                indexer.main(["x"])
        finally:
            indexer.DATA = old
        self.assertEqual(validator.validate(self.d)[0], [])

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
        self.assertEqual(self.row()["board_status"], "live")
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

    def test_a_moved_board_keeps_its_history_and_loses_its_old_verdict(self):
        marker.mark(self.ats, "workday", "Acme", "moved", "careers site now links a new tenant",
                    to_host="acme2.wd1.myworkdayjobs.com", to_board_id="acme2", to_site="Jobs")
        r = self.row()
        self.assertEqual((r["host"], r["browserless"], r["verdict_source"], r["open_jobs"], r["board_status"]),
                         ("acme2.wd1.myworkdayjobs.com", "untested", "", "", "unverified"))
        self.assertIn("was workday acme.wd5.myworkdayjobs.com", self.log()[-1]["detail"])
        self.valid()

    def test_a_board_can_move_to_another_system_and_both_files_stay_valid(self):
        marker.mark(self.ats, "workday", "Acme", "moved", "Apply now leads to a different vendor", to_system="greenhouse",
                    to_host="boards.greenhouse.io", to_board_id="acme")
        self.assertEqual(common.read_rows(self.ats / "workday.csv")[1], [])
        r = self.row("greenhouse.csv")
        self.assertEqual((r["company"], r["browserless"], r["board_status"]), ("Acme", "unknown", "unverified"))
        self.assertEqual([(e["event"], e["system"]) for e in self.log()][-2:], [("moved", "workday"), ("identified", "greenhouse")])
        self.valid()

    def test_filing_correcting_and_removing_by_hand(self):
        common.write_rows(self.ats / "unidentified.csv", [common.blank_row(company="Gamma", source="list_one", browserless="unknown")])
        marker.mark(self.ats, "icims", "Gamma", "filed", "a posting's Apply link leads to this portal", by="browser",
                    source="list_one", to_host="careers-gamma.icims.com", to_board_id="careers-gamma")
        self.assertEqual(common.read_rows(self.ats / "unidentified.csv")[1], [])
        r = self.row("icims.csv")
        self.assertEqual((r["identified_by"][:8], r["browserless"]), ("browser:", "unknown"))
        self.valid()
        marker.mark(self.ats, "icims", "Gamma", "corrected", "the portal name in the link was misread", to_board_id="jobs-gamma",
                    to_host="jobs-gamma.icims.com")
        self.assertEqual(self.row("icims.csv")["board_id"], "jobs-gamma")
        self.valid()
        marker.mark(self.ats, "icims", "Gamma", "removed", "the portal belongs to a different company of a similar name")
        self.assertEqual(common.read_rows(self.ats / "icims.csv")[1], [])
        self.assertEqual([e["event"] for e in self.log()][-3:], ["identified", "corrected", "removed"])
        self.valid()

    def test_two_sites_on_one_host_are_two_rows_picked_by_site(self):
        marker.mark(self.ats, "workday", "Acme", "filed", "the careers page links a second site for campus roles", source="list_one",
                    to_host="acme.wd5.myworkdayjobs.com", to_board_id="acme", to_site="Campus")
        self.valid()
        with self.assertRaises(ValueError):
            marker.mark(self.ats, "workday", "Acme", "retired", "the site is gone")
        marker.mark(self.ats, "workday", "Acme", "retired", "the campus site is gone", site="Campus")
        self.assertEqual([r["board_status"] for r in common.read_rows(self.ats / "workday.csv")[1]], ["retired", "live"])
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
        snap = lambda: {p.name: p.read_bytes() for p in sorted(Path(self.d).rglob("*.csv"))}
        before = snap()
        bad = [dict(action="retired", detail=""), dict(action="retired", detail="   "),
               dict(action="retired", detail="I saw it was gone"), dict(action="retired", detail="we checked and our search found nothing"),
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
        self.assertEqual(snap(), before)
        self.assertFalse((Path(self.d) / "evil.csv").exists())

    def test_text_that_looks_like_a_formula_or_spans_lines_is_flattened(self):
        marker.mark(self.ats, "lever", "Beta", "confirmed", "=HYPERLINK(1)\nboard branding,\"quoted\" names the employer", by="browser")
        self.assertFalse(self.row("lever.csv")["confirmed_by"].startswith("browser: ="))
        self.assertNotIn("\n", self.log()[-1]["detail"])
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
