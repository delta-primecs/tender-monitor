"""Deep check of every 'Υποψήφιος πελάτης' (dev, Actions only).
Per buyer, since the earliest renewal date, ALL of:
  ΚΗΜΔΗΣ request (πρωτογενές/εγκεκριμένο αίτημα), notice (προκήρυξη/πρόσκληση),
  auction (απόφαση ανάθεσης/κατακύρωσης), contract — any CPV;
  Διαύγεια decisions of the buyer whose subject names the service.
Prints the related documents and a gzip+base64 dump of verify-style hits."""
import base64, gzip, json, sys, time
from datetime import date
import requests
sys.path.insert(0, ".")
import build_expiry as bx
import verify_leads as vl

KH = "https://cerpp.eprocurement.gov.gr/khmdhs-opendata"
S = requests.Session(); S.headers.update({"Accept": "application/json"})

def kh(ep, org, frm, to):
    out, page = [], 0
    while page < 40:
        for t in range(5):
            try:
                r = S.post(f"{KH}/{ep}?page={page}", json={"organizations": [org], "dateFrom": frm, "dateTo": to}, timeout=60)
                if r.status_code == 404: return out, True
                r.raise_for_status(); d = r.json(); break
            except Exception as e:
                print("   retry", ep, org, e); time.sleep(10 * (t + 1))
        else:
            return out, False
        out += d.get("content") or []
        if d.get("last", True): return out, True
        page += 1; time.sleep(0.5)
    return out, False

items = bx.collect()
only = sys.argv[1] if len(sys.argv) > 1 else None      # one buyer: python tools/cand_check.py 6179
cands = [x for x in items if (x["k"] == only and x["st"] == "none") if only] if only else [x for x in items if x.get("cand")]
today = date.today().isoformat()
hits, report = [], []
for x in cands:
    svc = x["cats"][0]; frm = min(x["lo"], today); found = []; ok = True
    for ep, src in (("request", "khreq"), ("notice", "khnot"), ("auction", "khawd"), ("contract", "kh")):
        got, fine = kh(ep, x["k"], frm, today); ok &= fine
        for c in got:
            title = (c.get("title") or "").strip(); ref = c.get("referenceNumber")
            if ref == x["adam"]: continue
            d = (c.get("signedDate") or c.get("contractSignedDate") or c.get("submissionDate") or "")[:10]
            if d and d <= (x.get("signed") or ""): continue
            if svc in vl.services_of(title) or vl.similar(x["s"], title):
                found.append({"src": src, "id": ref, "org": x["k"], "date": d, "title": title, "svcs": vl.services_of(title)})
    q = f'organizationUid:"{x["k"]}" AND (' + " OR ".join(f'subject:"{p}"' for p in vl.DV_PHRASES.get(svc, [])) + ")"
    for a, b in vl.dv_windows(frm, today):
        got, fine = vl.dv_pull(q + f" AND issueDate:[DT({a}T00:00:00) TO DT({b}T23:59:59)]", "DV " + x["k"]); ok &= fine
        for d in got:
            h = vl.dv_hit(d)
            if h and svc in h["svcs"] and h["date"] > (x.get("signed") or ""):
                found.append(h)
    hits += found
    report.append((x, found, ok))
    print(f"\n## {'FOUND' if found else ('OK' if ok else 'INCOMPLETE')} | {svc} | {x['org']} | υπογρ {x['signed']} λήξη {x['end']} | {x['s'][:70]}")
    for h in found[:5]:
        print(f"     {h['src']:6} {h['date']} {h['id']} | {h['title'][:100]}")
print("\nSUMMARY", sum(1 for _, f, _ in report if f), "with findings,", sum(1 for _, f, o in report if not f and o), "clean,", sum(1 for _, f, o in report if not f and not o), "incomplete")
blob = base64.b64encode(gzip.compress(json.dumps(hits, ensure_ascii=False).encode())).decode()
for i in range(0, len(blob), 8000): print("B64|" + blob[i:i + 8000])
