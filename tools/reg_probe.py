"""Dev: ΦΕΚ API — list endpoints from the search.et.gr bundle, test text search
and per-document metadata. Read-only."""
import json
import re
import requests

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})
home = S.get("https://search.et.gr/el/search-legislation/", timeout=60).text
js = ""
for s in re.findall(r'<script[^>]+src="([^"]+main\.[^"]+\.js[^"]*)"', home):
    js = S.get(s if s.startswith("http") else "https://search.et.gr" + s, timeout=60).text
print("bundle", len(js))
urls = sorted(set(re.findall(r'url:"(/[^"]{2,60})"', js)))
print("ENDPOINTS", urls)
for k in ("searchText", "selectYear", "selectIssue", "documentNumber", "advancedSearch", "legislationCatalogues"):
    i = js.find(k)
    if i >= 0:
        print("CTX", k, "::", js[max(0, i - 300): i + 500])

API = "https://searchetv99.azurewebsites.net/api"


def post(path, body):
    try:
        r = S.post(API + path, json=body, timeout=60)
        return r.status_code, r.text[:700]
    except Exception as e:  # noqa: BLE001
        return "ERR", str(e)


def get(path):
    try:
        r = S.get(API + path, timeout=60)
        return r.status_code, r.text[:900]
    except Exception as e:  # noqa: BLE001
        return "ERR", str(e)


for p in ["/documententitybyid/810054", "/documentbyid/810054", "/search/810054",
          "/simplesearchbyid/810054", "/documententity/810054", "/tags/810054",
          "/timeline/810054/0"]:
    print("GET", p, get(p))
for u in urls[:40]:
    if "{" in u:
        continue
    print("TRY", u, post(u, {"selectYear": ["2026"], "documentNumber": "7601", "selectIssue": ["2"]})[:2])
for b in [{"searchText": "κυβερνοασφάλειας σημαντικών περιστατικών", "selectYear": ["2026"], "selectIssue": ["2"]},
          {"searchText": "Εθνικής Αρχής Κυβερνοασφάλειας", "selectYear": ["2026"], "selectIssue": ["2"],
           "selectDateFrom": "2026-12-10", "selectDateTo": "2026-12-20"}]:
    print("TEXT", json.dumps(b, ensure_ascii=False), post("/search", b))
