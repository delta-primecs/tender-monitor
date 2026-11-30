"""Dump EVERY contract ΚΗΜΔΗΣ has for one organisation (raw JSON), so the
store can be audited against the source. Runs in GitHub Actions.
Usage: python tools/org_audit.py <orgkey> [from_year]"""
import json, sys, time, requests
KH = "https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract"
S = requests.Session(); S.headers.update({"Accept": "application/json"})
org = sys.argv[1]; y0 = int(sys.argv[2]) if len(sys.argv) > 2 else 2019

def pull(body, label):
    out, page = [], 0
    while True:
        for t in range(4):
            try:
                r = S.post(f"{KH}?page={page}", json=body, timeout=60)
                if r.status_code == 404:          # ΚΗΜΔΗΣ answers 404 for "no results"
                    return out, 0
                if r.status_code == 400:
                    print("  400", label, r.text[:300]); return out, None
                r.raise_for_status(); d = r.json(); break
            except Exception as e:
                print("  retry", label, page, e); time.sleep(10 * (t + 1))
        else:
            print("  GAVE UP", label, page); return out, None
        out += d.get("content", [])
        if page == 0: total = d.get("totalElements")
        if d.get("last", True): return out, total
        page += 1; time.sleep(0.5)

allc = {}
for shape in ([org], [{"key": org}], [int(org)]):
    got, tot = pull({"organizations": shape, "dateFrom": "2025-01-01", "dateTo": "2025-12-31"}, "probe")
    keys = {str((c.get("organization") or {}).get("key")) for c in got}
    print("organizations shape", json.dumps(shape), "→ total", tot, "org keys", list(keys)[:5])
    if got and keys == {org}:
        break
else:
    sys.exit("organizations filter not honoured")
for y in range(y0, 2027):
    for a, b in ((f"{y}-01-01", f"{y}-06-30"), (f"{y}-07-01", f"{y}-12-31")):
        got, tot = pull({"organizations": shape, "dateFrom": a, "dateTo": b}, a)
        print(a, b, "got", len(got), "total", tot)
        for c in got: allc[c.get("referenceNumber")] = c
json.dump(list(allc.values()), open(f"org_{org}.json", "w"), ensure_ascii=False)
print("TOTAL", len(allc))
import base64, gzip
blob = base64.b64encode(gzip.compress(json.dumps(list(allc.values()), ensure_ascii=False).encode())).decode()
for i in range(0, len(blob), 8000):
    print("B64|" + blob[i:i + 8000])
