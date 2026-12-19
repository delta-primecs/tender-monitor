"""Dev probe: why was ΨΡΚ54691ΗΡ-ΠΚΓ (Δημ. Γηροκομείο Χανίων, ανάθεση εσωτ. ελέγχου) missed?
And which ΚΗΜΔΗΣ opendata endpoint holds award decisions (ΑΔΑΜ ..AWRD..)?"""
import json, requests, sys
sys.path.insert(0, ".")
import verify_leads as vl
S = requests.Session(); S.headers.update({"Accept": "application/json"})
for ada in ["ΨΡΚ54691ΗΡ-ΠΚΓ", "Ψ6Μ34691ΗΡ-Ψ9Μ"]:
    r = S.get(f"https://diavgeia.gov.gr/luminapi/opendata/decisions/{ada}", timeout=60)
    print(ada, r.status_code)
    if r.ok:
        d = r.json()
        print("  ", {k: d.get(k) for k in ("subject", "decisionTypeId", "organizationId", "issueDate", "publishTimestamp", "submissionTimestamp", "unitIds")})
        print("   services_of:", vl.services_of(d.get("subject") or ""))
        org = d.get("organizationId")
        q = f'organizationUid:"{org}" AND subject:"εσωτερικού ελέγχου"'
        r2 = S.get(vl.DV_URL, params={"q": q, "size": 5}, timeout=60)
        print("   org search", r2.status_code, (r2.json().get("info") or {}).get("total") if r2.ok else r2.text[:200])
        r3 = S.get(f"https://diavgeia.gov.gr/luminapi/opendata/organizations/{org}", timeout=60)
        if r3.ok: print("   ORG", json.dumps(r3.json(), ensure_ascii=False)[:500])
KH = "https://cerpp.eprocurement.gov.gr/khmdhs-opendata"
for ep in ["award", "auction", "notice", "request", "decision", "contract"]:
    try:
        r = S.post(f"{KH}/{ep}?page=0", json={"dateFrom": "2026-12-14", "dateTo": "2026-12-16", "organizations": ["99219999"]}, timeout=60)
        txt = r.text[:300].replace("\n", " ")
        print("KH", ep, r.status_code, txt)
    except Exception as e:
        print("KH", ep, "ERR", e)
for ep in ["award", "auction", "notice", "request"]:
    r = S.post(f"{KH}/{ep}?page=0", json={"dateFrom": "2026-12-14", "dateTo": "2026-12-16"}, timeout=60)
    try:
        d = r.json(); c = d.get("content") or []
        print("KH-all", ep, r.status_code, d.get("totalElements"), json.dumps(c[0], ensure_ascii=False)[:700] if c else "")
    except Exception:
        print("KH-all", ep, r.status_code, r.text[:200])
