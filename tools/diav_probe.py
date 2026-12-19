"""Dev probe: which Διαύγεια advanced-search query forms work (Actions only)."""
import json, requests
DV = "https://diavgeia.gov.gr/luminapi/opendata/search/advanced"
S = requests.Session(); S.headers.update({"Accept": "application/json"})
ORG = "6136"
D = 'issueDate:[DT(2026-01-01T00:00:00) TO DT(2026-12-31T23:59:59)]'
for q in [f'organizationUid:"{ORG}"', f'organizationUid:"{ORG}" AND {D}',
          f'organizationUid:"{ORG}" AND {D} AND decisionTypeUid:"Δ.1"',
          f'organizationUid:"{ORG}" AND {D} AND subject:"ορκωτ*"',
          f'organizationUid:"{ORG}" AND {D} AND subject:ορκωτών',
          f'organizationUid:"{ORG}" AND {D} AND subject:"ορκωτών ελεγκτών"',
          f'organizationUid:"{ORG}" AND {D} AND term:"ορκωτών"',
          f'organizationUid:"{ORG}" AND {D} AND ορκωτών',
          f'organizationUid:"{ORG}" AND {D} AND subject:"λογιστ*"']:
    try:
        r = S.get(DV, params={"q": q, "size": 5, "page": 0, "sort": "recent"}, timeout=60)
        d = r.json() if r.ok else {}
        info = d.get("info") or {}
        decs = d.get("decisions") or []
        print(r.status_code, info.get("total"), "|", q)
        for x in decs[:3]:
            print("    ", x.get("decisionTypeId"), x.get("issueDate"), (x.get("subject") or "")[:110])
        if not r.ok: print("   ", r.text[:200])
    except Exception as e:
        print("ERR", q, e)
r = S.get(DV, params={"q": f'organizationUid:"{ORG}"', "size": 1}, timeout=60)
print(json.dumps(r.json(), ensure_ascii=False)[:1500])
