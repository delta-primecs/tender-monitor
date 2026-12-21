"""Dev: where do NIS2 / cyber regulatory acts show up? Read-only.

1. Διαύγεια: find the bodies that publish on «κυβερνοασφάλεια / NIS2 / 5160»
   (organizationId + name), and whether the ΕΑΚ decision 37895 ΕΞ 2026 is there.
2. ΦΕΚ (Εθνικό Τυπογραφείο): test which search endpoints answer from a runner.
"""
import json
import requests

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
DV = "https://diavgeia.gov.gr/luminapi/opendata/search/advanced"


def dv(q, size=100):
    try:
        r = S.get(DV, params={"q": q, "size": size, "page": 0, "sort": "recent"}, timeout=60)
        print("  HTTP", r.status_code, q[:110])
        d = r.json()
        return d.get("decisions") or []
    except Exception as e:  # noqa: BLE001
        print("  ERR", e)
        return []


orgs = {}
for phrase in ["κυβερνοασφάλειας", "NIS2", "5160/2024", "σημαντικών περιστατικών",
               "Εθνική Αρχή Κυβερνοασφάλειας"]:
    q = f'subject:"{phrase}" AND issueDate:[DT(2025-06-01T00:00:00) TO DT(2026-12-21T23:59:59)]'
    for d in dv(q):
        k = d.get("organizationId")
        o = orgs.setdefault(k, {"n": 0, "ex": []})
        o["n"] += 1
        if len(o["ex"]) < 2:
            o["ex"].append([d.get("ada"), d.get("decisionTypeId"), (d.get("subject") or "")[:120]])
for k, v in sorted(orgs.items(), key=lambda x: -x[1]["n"])[:25]:
    try:
        name = S.get(f"https://diavgeia.gov.gr/luminapi/opendata/organizations/{k}", timeout=30).json().get("label")
    except Exception:  # noqa: BLE001
        name = "?"
    print("ORG", k, name, v["n"], json.dumps(v["ex"], ensure_ascii=False))

print("== 37895 on Διαύγεια?")
for d in dv('"37895" AND issueDate:[DT(2026-12-01T00:00:00) TO DT(2026-12-21T23:59:59)]'):
    print("  HIT", d.get("ada"), d.get("organizationId"), (d.get("subject") or "")[:120])
for d in dv('subject:"χαρακτηρισμού περιστατικού"'):
    print("  HIT2", d.get("ada"), d.get("organizationId"), d.get("decisionTypeId"), (d.get("subject") or "")[:120])

print("== ΦΕΚ endpoints")
for u in ["https://searchetv99.azurewebsites.net/api/search",
          "https://search.et.gr/el/search-legislation/",
          "https://www.et.gr/api/", "https://api.et.gr/",
          "https://search.et.gr/api/search/?legislationCatalogues=2&selectYear=2026&documentNumber=7601"]:
    try:
        r = S.get(u, timeout=30)
        print("  ", r.status_code, u, r.headers.get("content-type"), r.text[:160].replace("\n", " "))
    except Exception as e:  # noqa: BLE001
        print("  ERR", u, e)
try:
    r = S.post("https://searchetv99.azurewebsites.net/api/search",
               json={"selectYear": ["2026"], "documentNumber": "7601", "categoryIds": ["2"]}, timeout=30)
    print("  POST searchetv99", r.status_code, r.text[:400])
except Exception as e:  # noqa: BLE001
    print("  ERR post", e)
