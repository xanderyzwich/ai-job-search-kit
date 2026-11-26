"""The Eightfold adapter: the PCSX search and position_details fetch, and what that API is known to do.

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: framework/skills/ats/eightfold.md (PCSX query and start, 10 a
page, 429s on bursts, about 2.5s spacing ran clean, which is this system's `min_delay`; it
names jobDescription on the PCSX detail). That the description sits under `data` is the
probe's own check of the response, not a recorded reading.
"""
from datetime import datetime, timezone

from .base import NOT_FLAGGED, UNPROVEN, Adapter, seg, text


class Eightfold(Adapter):
    name, label = "eightfold", "eightfold pcsx"
    method = "eightfold pcsx search + position_details"
    fetch_miss = "fetch did not parse as a posting"
    key_field, key_default, key_example = "id", None, "77"
    probe_request = ("https://{host}/api/pcsx/search?domain={board_id}&query=&start=0", None)
    min_delay_evidence = "2.5s spacing"
    search_doc = ("GET", "https://{host}/api/pcsx/search?domain={board_id}&query={query}&start={offset}", "",
                  "page with `start`")
    fetch_doc = "https://{host}/api/pcsx/position_details?position_id={id}&domain={board_id}"
    ids = ("host", "board_id")
    skill = "eightfold.md"
    capabilities = {"keyword": "yes", "location_filter": UNPROVEN, "page_size": 10, "page_size_max": 10,
                    "count_cap": None, "paging": "start", "max_offset": None, "min_delay": 2.5,
                    "min_delay_source": "skill", "description": "data.jobDescription",
                    "identity": NOT_FLAGGED}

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


ADAPTER = Eightfold()
