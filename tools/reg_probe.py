"""Dev: learn the ΦΕΚ search API used by search.et.gr. Read-only.

Downloads the search.et.gr page and its scripts, prints the code around the
search API calls (field names), then tries the API with likely bodies.
"""
import json
import re
import requests

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})
home = S.get("https://search.et.gr/el/search-legislation/", timeout=60).text
srcs = re.findall(r'<script[^>]+src="([^"]+)"', home)
print("scripts:", len(srcs))
for s in srcs:
    u = s if s.startswith("http") else "https://search.et.gr" + s
    try:
        js = S.get(u, timeout=60).text
    except Exception:  # noqa: BLE001
        continue
    for m in re.finditer(r"searchetv99|api/search|azurewebsites", js):
        print("JS", u[-70:], "::", js[max(0, m.start() - 600): m.start() + 900].replace("\n", " "))
        break
for m in re.finditer(r"searchetv99|azurewebsites|api/search", home):
    print("HTML ::", home[max(0, m.start() - 500): m.start() + 800].replace("\n", " "))

API = "https://searchetv99.azurewebsites.net/api/search"
bodies = [
    {"selectYear": ["2026"], "documentNumber": "7601"},
    {"selectYear": ["2026"], "selectIssue": ["2"], "documentNumber": "7601"},
    {"selectYear": ["2026"], "selectIssue": ["Β"], "documentNumber": "7601"},
    {"searchText": "Κυβερνοασφάλειας", "selectYear": ["2026"]},
    {"legislationCatalogues": "2", "selectYear": "2026", "documentNumber": "7601"},
]
for b in bodies:
    try:
        r = S.post(API, json=b, timeout=60)
        print("POST", json.dumps(b, ensure_ascii=False), "→", r.status_code, r.text[:500])
    except Exception as e:  # noqa: BLE001
        print("ERR", b, e)
