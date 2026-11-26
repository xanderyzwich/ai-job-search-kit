"""The Recruiting Cloud adapter (the map's `oracle`): the findReqs search and ById fetch, and what that API is known to do.  leak-scan: allow

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: framework/skills/ats/oracle-recruiting-cloud.md (the keyword  leak-scan: allow
finder term, limit/offset, pages of up to 200, rows stop at offset 10,000; the detail text is
ExternalDescriptionStr). No reporting cap on the total is recorded.
"""
import re

from .base import NOT_FLAGGED, UNPROVEN, Adapter, seg, text


class RecruitingCloud(Adapter):
    name, label = "oracle", "oracle"  # leak-scan: allow
    method = "oracle hcmRestApi findReqs + ById"  # leak-scan: allow
    fetch_miss = "fetch returned no posting"
    key_field, key_default, key_example = "Id", None, "77"
    probe_request = ("https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&"
                     "expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={board_id},limit=1", None)
    search_doc = ("GET", "https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&"
                         "expand=requisitionList.secondaryLocations&"
                         "finder=findReqs;siteNumber={board_id},limit={limit},offset={offset},keyword={query},"
                         "sortBy=POSTING_DATES_DESC", "",
                  "page with `offset`; leave `keyword` out for the whole board")
    fetch_doc = ('https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&'
                 'finder=ById;Id="{Id}",siteNumber={board_id}')
    ids = ("host", "board_id")
    skill = "oracle-recruiting-cloud.md"  # leak-scan: allow
    capabilities = {"keyword": "yes", "location_filter": UNPROVEN, "page_size": 25, "page_size_max": 200,
                    "count_cap": None, "paging": "offset", "max_offset": 10000, "min_delay": 1.0,
                    "min_delay_source": "default", "description": "items[0].ExternalDescriptionStr",
                    "identity": NOT_FLAGGED}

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


ADAPTER = RecruitingCloud()
