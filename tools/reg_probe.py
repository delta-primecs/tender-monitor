"""Dev: ΦΕΚ API — find the request field names and a document's title. Read-only."""
import json
import re
import requests

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})
home = S.get("https://search.et.gr/el/search-legislation/", timeout=60).text
js = ""
for s in re.findall(r'<script[^>]+src="([^"]+main\.[^"]+\.js[^"]*)"', home):
    js = S.get(s if s.startswith("http") else "https://search.et.gr" + s, timeout=60).text
keys = sorted(set(re.findall(r'["\'](select[A-Z]\w+|search[A-Z]\w+|dateFrom\w*|dateTo\w*|text\w*|legislation\w+)["\']', js)))
print("KEYS", keys)
for k in ("searchbydate:", "simpleSearch:", "search:{", "searchlegislation:", "storageAccount", "containerBlobFek"):
    i = js.find(k)
    if i >= 0:
        print("CTX", k, "::", js[max(0, i - 200): i + 700])
for name in ("advancedSearch", "selectYear"):
    for m in list(re.finditer(name, js))[:6]:
        print("USE", name, "::", js[max(0, m.start() - 250): m.start() + 250])

API = "https://searchetv99.azurewebsites.net/api"
r = S.get(API + "/documententitybyid/810054", timeout=60)
d = json.loads(r.json()["data"])
print("DOC", json.dumps(d, ensure_ascii=False)[:3000])
