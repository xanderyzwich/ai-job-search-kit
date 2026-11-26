"""The Workday adapter: one tenant's CXS search and posting fetch, and what that API is known to do.

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: framework/skills/ats/workday-cross-tenant.md (searchText, offset
paging, 20 a page; jobPostingInfo holds title, location, remoteType, postedOn and
jobDescription). The 2,000 reporting cap was seen by the probe and is in the map's README.
"""
from .base import NOT_FLAGGED, UNPROVEN, Adapter, seg, text


class Workday(Adapter):
    name, label = "workday", "workday"
    method = "workday cxs POST search + GET posting"
    fetch_miss = "fetch did not parse as a posting"
    key_field, key_default, key_example = "externalPath", "", "/job/x_1"
    probe_request = ("https://{host}/wday/cxs/{board_id}/{site}/jobs",
                     b'{"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}')
    search_doc = ("POST", "https://{host}/wday/cxs/{board_id}/{site}/jobs",
                  '{"appliedFacets":{},"limit":{limit},"offset":{offset},"searchText":"{query}"}', "page with `offset`")
    fetch_doc = "https://{host}/wday/cxs/{board_id}/{site}{externalPath}"
    ids = ("host", "board_id", "site")
    skill = "workday-cross-tenant.md"
    capabilities = {"keyword": "yes", "location_filter": UNPROVEN, "page_size": 20, "page_size_max": 20,
                    "count_cap": 2000, "paging": "offset", "max_offset": None, "min_delay": 1.0,
                    "min_delay_source": "default", "description": "jobPostingInfo.jobDescription",
                    "identity": NOT_FLAGGED}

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


ADAPTER = Workday()
