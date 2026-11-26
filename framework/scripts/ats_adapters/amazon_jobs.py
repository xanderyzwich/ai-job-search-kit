"""The amazon-jobs adapter: the search.json request and the posting page, and how little of that API is established.

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: only the probe's own one-row request; the 10,000 cap was seen by
the probe. Nothing else is recorded: the posting is an HTML page, no skill says what it
carries, and no paging parameter or keyword search is established.
"""
import re
import urllib.parse

from .base import NOT_FLAGGED, UNPROVEN, Adapter, Posting, call, seg, text


class AmazonJobs(Adapter):
    name, label = "amazon-jobs", "amazon-jobs"
    method = "amazon-jobs search.json + posting page"
    fetch_miss = "fetch landed on a different page"
    key_field, key_default, key_example = "job_path", "", "/en/jobs/1/x"
    probe_request = ("https://{host}/en/search.json?base_query=&result_limit=1", None)
    api_host = "www.amazon.jobs"     # one fixed site: a row needs no `host`, and one that has one is asked there
    search_doc = ("GET", "https://{host}/en/search.json?base_query={query}&result_limit={limit}", "",
                  "first page only: no paging parameter is proven")
    fetch_doc = "https://{host}{job_path}"
    ids = ()
    capabilities = {"keyword": UNPROVEN, "location_filter": UNPROVEN, "page_size": 25, "page_size_max": 25,
                    "count_cap": 10000, "paging": UNPROVEN, "max_offset": None, "min_delay": 1.0,
                    "min_delay_source": "default", "description": UNPROVEN,
                    "identity": NOT_FLAGGED}

    def host(self, row):
        return row["host"] or self.api_host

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


ADAPTER = AmazonJobs()
