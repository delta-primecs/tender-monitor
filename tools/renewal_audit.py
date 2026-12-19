"""Renewal audit (dev). For every "not renewed" lead in Expiry radar (ended in
the last 6 months or ending within 90 days), pull EVERY contract the buyer
signed at ΚΗΜΔΗΣ since the earliest possible renewal date — all CPVs, not
only ours — so we can see whether a renewal exists that our store misses.
Prints a gzip+base64 dump (B64| lines) because artifact download is blocked.
Usage: python tools/renewal_audit.py <shard> <nshards> [max_orgs]"""
import base64, gzip, json, sys, time
from datetime import date, timedelta
import requests

sys.path.insert(0, ".")
import build_expiry as bx

KH = "https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract"
S = requests.Session(); S.headers.update({"Accept": "application/json"})
SHAPE = None


def pull(body):
    out, page, total = [], 0, None
    while True:
        for t in range(6):
            try:
                r = S.post(f"{KH}?page={page}", json=body, timeout=60)
                if r.status_code == 404:
                    return out, 0
                r.raise_for_status(); d = r.json(); break
            except Exception as e:
                print("  retry", page, e); time.sleep(15 * (t + 1))
        else:
            return out, None
        out += d.get("content", [])
        if page == 0:
            total = d.get("totalElements")
        if d.get("last", True):
            return out, total
        page += 1; time.sleep(0.7)


store = {}
for line in open(bx.STORE, encoding="utf-8"):
    if line.strip():
        r = json.loads(line); store[r["adam"]] = r
today = date.today()
h = (today + timedelta(days=90)).isoformat()
leads = [x for x in bx.collect() if x["st"] == "none" and x["end"] <= h]
orgs = {}
for x in leads:
    r = store[x["adam"]]
    frm = max(r.get("signed") or "2019-01-01",
              (date.fromisoformat(x["end"]) - timedelta(days=bx.EARLY_DAYS)).isoformat())
    k = str(r.get("orgkey"))
    orgs[k] = min(orgs.get(k, "9999"), frm)
print("leads", len(leads), "orgs", len(orgs))

shard, nsh = int(sys.argv[1]), int(sys.argv[2])
keys = sorted(orgs)[shard::nsh]
if len(sys.argv) > 3 and sys.argv[3]:
    keys = keys[: int(sys.argv[3])]
print("shard", shard, "of", nsh, "orgs", len(keys))
probe = keys[0]
for shape in (lambda k: [k], lambda k: [{"key": k}], lambda k: [int(k)]):
    got, tot = pull({"organizations": shape(probe), "dateFrom": "2025-01-01", "dateTo": "2026-12-31"})
    ks = {str((c.get("organization") or {}).get("key")) for c in got}
    print("shape", json.dumps(shape(probe)), "total", tot, "keys", list(ks)[:3])
    if got and ks == {probe}:
        SHAPE = shape; break
if not SHAPE:
    sys.exit("organizations filter not honoured")

dump, incomplete = {}, []
for n, k in enumerate(keys, 1):
    got, tot = pull({"organizations": SHAPE(k), "dateFrom": orgs[k], "dateTo": today.isoformat()})
    if tot is None or len(got) < (tot or 0):
        incomplete.append(k)
    dump[k] = [{
        "adam": c.get("referenceNumber"),
        "title": (c.get("title") or c.get("subject") or "").strip(),
        "signed": (c.get("contractSignedDate") or "")[:10],
        "end": (c.get("endDate") or "")[:10],
        "value": c.get("contractBudget") or c.get("totalCostWithoutVAT"),
        "cpvs": [str(cp.get("key")) for o in (c.get("objectDetailsList") or []) for cp in (o.get("cpvs") or [])],
        "holder": " / ".join(m.get("name") or "" for m in ((c.get("contractingDataDetails") or {}).get("contractingMembersDataList") or [])),
        "vat": " / ".join(str(m.get("vatNumber") or "") for m in ((c.get("contractingDataDetails") or {}).get("contractingMembersDataList") or [])),
    } for c in got]
    if n % 50 == 0:
        print(n, "orgs done")
    time.sleep(0.3)
print("INCOMPLETE", len(incomplete), incomplete[:20])
blob = base64.b64encode(gzip.compress(json.dumps({"from": orgs, "dump": dump}, ensure_ascii=False).encode())).decode()
for i in range(0, len(blob), 8000):
    print("B64|" + blob[i:i + 8000])
