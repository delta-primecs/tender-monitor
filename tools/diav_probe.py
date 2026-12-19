"""Dev probe: which Διαύγεια advanced-search query forms work (Actions only)."""
import json, requests
DV = "https://diavgeia.gov.gr/luminapi/opendata/search/advanced"
S = requests.Session(); S.headers.update({"Accept": "application/json"})
ORG = "6136"
D = 'issueDate:[DT(2026-06-20T00:00:00) TO DT(2026-12-19T23:59:59)]'
for q in [f'organizationUid:"{ORG}" AND {D} AND subject:"ορκωτών"',
          f'organizationUid:"{ORG}" AND {D} AND (subject:"ορκωτών ελεγκτών" OR subject:"ορκωτό ελεγκτή")',
          f'organizationUid:"{ORG}" AND {D} AND subject:"ορκωτό ελεγκτή"',
          f'organizationUid:"{ORG}" AND {D} AND subject:"ορκωτο ελεγκτη"',
          f'organizationUid:"{ORG}" AND {D} AND subject:"οικονομικών καταστάσεων"',
          f'organizationUid:"{ORG}" AND {D} AND subject:"οικονομικων καταστασεων"',
          f'organizationUid:"{ORG}" AND issueDate:[DT(2025-07-01T00:00:00) TO DT(2025-12-31T23:59:59)] AND subject:"οικονομικών καταστάσεων"',
          f'organizationUid:"99222005" AND {D} AND subject:"εσωτερικού ελέγχου"']:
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
