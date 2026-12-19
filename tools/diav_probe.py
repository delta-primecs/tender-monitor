"""Dev probe: can Διαύγεια be searched by payee/contractor ΑΦΜ, and how do
'άσκηση δικαιώματος προαίρεσης' decisions look? (Actions only)"""
import json, requests
DV = "https://diavgeia.gov.gr/luminapi/opendata/search/advanced"
S = requests.Session(); S.headers.update({"Accept": "application/json"})
ORG, AFM = "6136", "094394659"
D = 'issueDate:[DT(2026-06-20T00:00:00) TO DT(2026-12-19T23:59:59)]'
def run(q, n=3, show_extra=False):
    r = S.get(DV, params={"q": q, "size": 5, "page": 0, "sort": "recent"}, timeout=60)
    d = r.json() if r.ok else {}
    print(r.status_code, (d.get("info") or {}).get("total"), "|", q[:160])
    if not r.ok: print("   ", r.text[:200])
    for x in (d.get("decisions") or [])[:n]:
        print("    ", x.get("decisionTypeId"), x.get("organizationId"), (x.get("subject") or "")[:110])
        if show_extra: print("       EXTRA", json.dumps(x.get("extraFieldValues"), ensure_ascii=False)[:600])
for q in [f'organizationUid:"{ORG}" AND {D} AND afm:"{AFM}"',
          f'organizationUid:"{ORG}" AND {D} AND receiverAfm:"{AFM}"',
          f'organizationUid:"{ORG}" AND {D} AND sponsorAfm:"{AFM}"',
          f'organizationUid:"{ORG}" AND {D} AND "{AFM}"',
          f'organizationUid:"{ORG}" AND {D} AND term:"{AFM}"',
          f'{D} AND afm:"{AFM}"']:
    try: run(q)
    except Exception as e: print("ERR", e)
print("--- payments of the org (to see the ΑΦΜ fields) ---")
run(f'organizationUid:"{ORG}" AND {D} AND (decisionTypeUid:"Β.2.1" OR decisionTypeUid:"Β.2.2")', 2, True)
print("--- option exercise decisions, nationally ---")
run(f'{D} AND subject:"δικαιώματος προαίρεσης"', 5, True)
run(f'{D} AND subject:"προαίρεσης"', 3)
