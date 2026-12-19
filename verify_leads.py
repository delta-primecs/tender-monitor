"""
VERIFY "NOT RENEWED" LEADS — so nothing we send a buyer is wrong (19/12/2026).

Our store only holds contracts filed under OUR CPVs (+ a title safety net).
A renewal filed under some other CPV, or an award decided in Διαύγεια but not
yet registered at ΚΗΜΔΗΣ, would make Expiry radar say "δεν ανανεώθηκε" wrongly.
This step keeps an index of every public document that COULD be a renewal:

  KH  — ΚΗΜΔΗΣ contracts of ANY CPV whose title names one of our services.
        · global feed: all contracts nationally since the last run (no CPV filter)
        · per-buyer backfill: a lead's buyer, from the earliest possible renewal
          date up to where the global feed starts (seeded by the 19/12 audit)
  DV  — Διαύγεια decisions (ανάθεση, διακήρυξη, κατακύρωση, ανάληψη υποχρέωσης,
        αποφάσεις οργάνων) whose subject names one of our services.

Output: data/verify.json  { kh_global_since, kh_until, kh_org: {orgkey: since},
                            dv_since, dv_until, hits: [...] }
build_expiry.py reads it: a lead is "✓ Επαληθευμένο" only if the buyer is
covered from the earliest possible renewal date to today in BOTH sources and
nothing related was found.
Run:  python verify_leads.py   (network; part of the pipeline)
"""
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

import ingest_contracts as ing

OUT = "data/verify.json"
KH_URL = ing.CONTRACT_URL
DV_URL = "https://diavgeia.gov.gr/luminapi/opendata/search/advanced"
S = requests.Session(); S.headers.update({"Accept": "application/json"})

DV_SINCE = "2025-12-01"      # every lead's earliest renewal date is later than this
DV_TYPES = ["Δ.1", "Δ.2.1", "Δ.2.2", "Β.1.3", "2.4.7.1"]
DV_PHRASES = {
    "Εσωτερικός έλεγχος": ["εσωτερικού ελέγχου", "εσωτερικό έλεγχο", "εσωτερικού διαχειριστικού ελέγχου"],
    "Οικονομικός έλεγχος / Ορκωτοί": ["ορκωτού", "ορκωτών", "ορκωτό", "ορκωτούς",
                                       "ελέγχου οικονομικών καταστάσεων", "έλεγχο οικονομικών καταστάσεων",
                                       "τακτικού ελέγχου", "τακτικό έλεγχο"],
    "DPO / Προστασία δεδομένων": ["προσωπικών δεδομένων", "προστασίας δεδομένων", "DPO", "GDPR"],
    "Διαχείριση κινδύνων": ["διαχείρισης κινδύνων", "διαχείριση κινδύνων"],
    "Συμμόρφωση / Whistleblowing": ["κανονιστικής συμμόρφωσης", "αναφορών παραβάσεων", "whistleblowing"],
    "Χαρτογράφηση / Οργάνωση": ["χαρτογράφησης", "χαρτογράφηση"],
    "Κυβερνοασφάλεια": ["κυβερνοασφάλειας", "κυβερνοασφάλεια", "NIS2"],
    "Λογιστικές υπηρεσίες": ["λογιστικής υποστήριξης", "λογιστικών υπηρεσιών", "λογιστικές υπηρεσίες",
                             "λογιστή", "λογιστών", "λογιστικής παρακολούθησης"],
    "Φορολογικές υπηρεσίες": ["φορολογικής υποστήριξης", "φορολογικών υπηρεσιών", "φοροτεχνικ"],
    "Μισθοδοσία": ["μισθοδοσίας"],
    "Επιχειρηματική / οικονομική συμβουλευτική": ["επιχειρησιακού σχεδίου", "οικονομικού συμβούλου"],
}
PAY_TYPES = ["Β.2.1", "Β.2.2"]   # Διαύγεια payments: each names the payee ΑΦΜ
PAY_BUDGET_S = 25 * 60           # per run; buyers not reached stay "pending"
MAX_BACKFILL_ORGS = 250      # per run; the rest next run (each run is ~6 h apart)
KEEP_DAYS = 550


# ── does a title name this service? ─────────────────────────────────────────
# Strict on purpose: these titles come with ANY CPV (no CPV vouches for them),
# so the broad POSITIVE_KEYWORDS (fine for confirming a CPV-tagged contract)
# would flag plumbing as "εσωτερικ…". A service named outright by TITLE_DECIDES
# wins alone; the other services need one of these stems.
STRICT = {
    "Λογιστικές υπηρεσίες": ["λογιστικ υπηρεσ", "λογιστικ υποστηρ", "λογιστικ παρακολουθ",
                             "λογιστικ και φορολογ", "λογιστικ φοροτεχν", "λογιστ φοροτεχν",
                             "λογιστη", "λογιστων", "λογιστικων", "τηρησ βιβλι", "λογιστικ εργασ",
                             "λογιστικ καλυψ"],
    "Φορολογικές υπηρεσίες": ["φορολογικ", "φοροτεχν"],
    "Διαχείριση κινδύνων": ["διαχειρισ κινδυν", "διαχειριση κινδυν", "5013/2023", "μητρωο κινδυν"],
    "Χαρτογράφηση / Οργάνωση": ["χαρτογραφ", "καταγραφ διαδικασ", "εγχειριδι διαδικασ"],
    "Επιχειρηματική / οικονομική συμβουλευτική": ["επιχειρησιακ σχεδ", "επιχειρηματικ σχεδ", "οικονομικ συμβουλ"],
}
DROP_FROM_DECIDE = {"τακτικ ελεγχ", "ειδικ ελεγχ"}     # "τακτικός έλεγχος παιδικών χαρών"
_DEC = [(svc, [ing.re.compile(ing._pattern(k)) for k in kws if k not in DROP_FROM_DECIDE])
        for svc, kws in ing.TITLE_DECIDES]
_STR = {svc: [ing.re.compile(ing._pattern(k)) for k in kws] for svc, kws in STRICT.items()}


def services_of(title):
    t = ing._fold(title or "")
    if not t:
        return []
    for svc, rx in _DEC:
        if any(r.search(t) for r in rx) and not any(r.search(t) for r in ing._negs(svc)):
            return [svc]
    return [svc for svc, rx in _STR.items()
            if any(r.search(t) for r in rx) and not any(r.search(t) for r in ing._negs(svc))]


# ── ΚΗΜΔΗΣ ─────────────────────────────────────────────────────────────────
def kh_pull(body, label):
    out, page, total = [], 0, None
    while page <= 600:
        for t in range(6):
            try:
                r = S.post(f"{KH_URL}?page={page}", json=body, timeout=60)
                if r.status_code == 404:
                    return out, True
                r.raise_for_status(); d = r.json(); break
            except Exception as e:
                print(f"   retry {label} p{page}: {e}"); time.sleep(12 * (t + 1))
        else:
            return out, False
        out += d.get("content", [])
        if page == 0:
            total = d.get("totalElements")
        if d.get("last", True):
            return out, (total is None or len(out) >= total)
        page += 1; time.sleep(0.6)
    return out, False


_TOK = ing.re.compile(r"[^\W\d_]{4,}")
_STOP = {"συμβαση", "συμβασης", "παροχη", "παροχης", "υπηρεσιων", "υπηρεσιες", "υπηρεσια",
         "για", "την", "των", "του", "της", "και", "σχετικα", "αναθεση", "αναθεσης", "συμφωνητικο",
         "δημου", "ετους", "χρησης", "απευθειας"}


def tokens(t):
    return {w[:7] for w in _TOK.findall(ing._fold(t)) if w not in _STOP}


def similar(a, b):
    """Same contract renewed under a vague/unknown CPV usually keeps its title."""
    x, y = tokens(a), tokens(b)
    return len(x) >= 3 and len(y) >= 3 and len(x & y) / len(x | y) >= 0.6


def kh_hit(c, ctx=None):
    """A ΚΗΜΔΗΣ contract worth keeping: its title names one of our services,
    OR (for a buyer with open leads) it is with the SAME contractor ΑΦΜ as a
    lead, OR its title closely matches a lead's title."""
    title = (c.get("title") or c.get("subject") or "").strip()
    svcs = services_of(title)
    org = str((c.get("organization") or {}).get("key") or "")
    mem = (c.get("contractingDataDetails") or {}).get("contractingMembersDataList") or []
    vats = {str(m.get("vatNumber") or "").strip() for m in mem} - {""}
    why = []
    if ctx and org in ctx:
        if vats & ctx[org]["vats"]:
            why.append("vat")
        if any(similar(title, t) for t in ctx[org]["titles"]):
            why.append("sim")
    if not svcs and not why:
        return None
    h = {"src": "kh", "id": c.get("referenceNumber"), "org": org,
         "date": (c.get("contractSignedDate") or "")[:10], "title": title, "svcs": svcs,
         "holder": " / ".join(m.get("name") or "" for m in mem) or None,
         "vat": " / ".join(sorted(vats)) or None,
         "value": c.get("contractBudget") or c.get("totalCostWithoutVAT")}
    if why:
        h["why"] = why
    return h


# ── Διαύγεια ───────────────────────────────────────────────────────────────
def dv_pull(q, label):
    out, page = [], 0
    while page < 200:
        for t in range(6):
            try:
                r = S.get(DV_URL, params={"q": q, "size": 100, "page": page, "sort": "recent"}, timeout=60)
                if r.status_code == 400:
                    print("   400", label, r.text[:200]); return out, False
                r.raise_for_status(); d = r.json(); break
            except Exception as e:
                print(f"   retry {label} p{page}: {e}"); time.sleep(12 * (t + 1))
        else:
            return out, False
        got = d.get("decisions") or []
        out += got
        total = (d.get("info") or {}).get("total") or 0
        if not got or len(out) >= total:
            return out, True
        page += 1; time.sleep(0.5)
    return out, False


def dv_windows(a, b):
    """Διαύγεια answers at most ~6 months per query → 90-day windows."""
    cur, end, out = date.fromisoformat(a), date.fromisoformat(b), []
    while cur <= end:
        w = min(cur + timedelta(days=90), end)
        out.append((cur.isoformat(), w.isoformat())); cur = w + timedelta(days=1)
    return out


def dv_hit(d):
    title = (d.get("subject") or "").strip()
    svcs = services_of(title)
    if not svcs:
        return None
    ts = d.get("issueDate")
    day = datetime.fromtimestamp(ts / 1000, ZoneInfo("Europe/Athens")).date().isoformat() if ts else ""
    return {"src": "dv", "id": d.get("ada"), "org": str(d.get("organizationId") or ""),
            "date": day, "title": title, "svcs": svcs, "type": d.get("decisionTypeId")}


def dv_fetch(a, b):
    types = " OR ".join(f'decisionTypeUid:"{t}"' for t in DV_TYPES)
    hits, ok = [], True
    for svc, phrases in DV_PHRASES.items():
        subj = " OR ".join(f'subject:"{p}"' for p in phrases)
        for x, y in dv_windows(a, b):
            q = f'({types}) AND ({subj}) AND issueDate:[DT({x}T00:00:00) TO DT({y}T23:59:59)]'
            got, fine = dv_pull(q, f"DV {svc[:12]} {x}")
            ok &= fine
            hits += [h for h in map(dv_hit, got) if h]
        print(f"   DV {svc}: total hits so far {len(hits)}", flush=True)
    return hits, ok


# ── Διαύγεια payments after the end date ──────────────────────────────────
def pay_hits(org, a, b, vats):
    """Payments (Β.2.1/Β.2.2) of one buyer in [a, b] to any of `vats`.
    Διαύγεια cannot search by ΑΦΜ, so we read the buyer's payments and match
    the payee ΑΦΜ (extraFieldValues.sponsor[].sponsorAFMName.afm) here."""
    types = " OR ".join(f'decisionTypeUid:"{t}"' for t in PAY_TYPES)
    out, ok = [], True
    for x, y in dv_windows(a, b):
        q = f'organizationUid:"{org}" AND ({types}) AND issueDate:[DT({x}T00:00:00) TO DT({y}T23:59:59)]'
        got, fine = dv_pull(q, f"PAY {org} {x}")
        ok &= fine
        for d in got:
            sp = (d.get("extraFieldValues") or {}).get("sponsor") or []
            afms = {str(((s or {}).get("sponsorAFMName") or {}).get("afm") or "").strip() for s in sp} - {""}
            hit = afms & vats
            if not hit:
                continue
            ts = d.get("issueDate")
            amt = sum(float(((s or {}).get("expenseAmount") or {}).get("amount") or 0) for s in sp
                      if str(((s or {}).get("sponsorAFMName") or {}).get("afm") or "").strip() in hit)
            out.append({"src": "pay", "id": d.get("ada"), "org": org,
                        "date": datetime.fromtimestamp(ts / 1000, ZoneInfo("Europe/Athens")).date().isoformat() if ts else "",
                        "title": (d.get("subject") or "").strip(), "svcs": [], "vat": " / ".join(sorted(hit)),
                        "value": round(amt, 2) or None, "type": d.get("decisionTypeId")})
    return out, ok


# ── main ───────────────────────────────────────────────────────────────────
def load():
    if os.path.exists(OUT):
        return json.load(open(OUT, encoding="utf-8"))
    return {"kh_global_since": None, "kh_until": None, "kh_org": {},
            "dv_since": None, "dv_until": None, "hits": []}


def save(v):
    cut = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    seen, hits = set(), []
    for h in sorted(v["hits"], key=lambda h: (h["src"], h["id"] or "", h["date"])):
        k = (h["src"], h["id"])
        if k in seen or (h["date"] and h["date"] < cut):
            continue
        seen.add(k); hits.append(h)
    v["hits"] = hits
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)


def lead_needs():
    """orgkey → {lo: earliest renewal date needed, vats: lead contractors' ΑΦΜ,
    titles: lead titles}, for every current "not renewed" lead."""
    import build_expiry as bx
    store = {}
    for line in open(bx.STORE, encoding="utf-8"):
        if line.strip():
            r = json.loads(line); store[r["adam"]] = r
    ctx = {}
    for x in bx.collect(with_verify=False):
        if x["st"] != "none":
            continue
        r = store[x["adam"]]
        k = str(r.get("orgkey") or "")
        if not k:
            continue
        c = ctx.setdefault(k, {"lo": "9999", "vats": set(), "titles": [],
                               "pay_from": None, "pay_vats": set()})
        c["lo"] = min(c["lo"], x["lo"])
        c["vats"] |= set((r.get("holder_vat") or "").split(" / ")) - {""}
        if x["s"]:
            c["titles"].append(x["s"])
        if x["end"] < date.today().isoformat():          # ended: is it still being paid?
            v = set((r.get("holder_vat") or "").split(" / ")) - {""}
            if v:
                c["pay_vats"] |= v
                c["pay_from"] = min(c["pay_from"] or "9999", x["end"])
    return ctx


def main():
    v = load()
    today = date.today().isoformat()

    ctx = lead_needs()

    # 1 · ΚΗΜΔΗΣ global feed (all CPVs) since the last run
    start = (date.fromisoformat(v["kh_until"]) - timedelta(days=2)).isoformat() if v["kh_until"] \
        else (date.today() - timedelta(days=2)).isoformat()
    print(f"KH global {start} → {today}")
    cur, all_ok, n = date.fromisoformat(start), True, 0
    while cur.isoformat() <= today:
        d = cur.isoformat()
        got, ok = kh_pull({"dateFrom": d, "dateTo": d}, f"KH {d}")
        all_ok &= ok; n += len(got)
        v["hits"] += [h for h in (kh_hit(c, ctx) for c in got) if h]
        print(f"   {d}: {len(got)} contracts{'' if ok else ' (INCOMPLETE)'}", flush=True)
        cur += timedelta(days=1)
    if all_ok:
        v["kh_global_since"] = v["kh_global_since"] or start
        v["kh_until"] = today
    else:
        print("   KH global feed incomplete — coverage date NOT advanced")
    save(v)

    # 2 · per-buyer backfill up to where the global feed starts
    gs = v["kh_global_since"]
    todo = [(k, c["lo"]) for k, c in sorted(ctx.items(), key=lambda t: t[1]["lo"])
            if gs and c["lo"] < gs and (v["kh_org"].get(k) or "9999") > c["lo"]]
    print(f"KH backfill: {len(todo)} buyers need it (doing ≤{MAX_BACKFILL_ORGS})")
    for i, (k, lo) in enumerate(todo[:MAX_BACKFILL_ORGS], 1):
        try:
            body = {"organizations": [k], "dateFrom": lo, "dateTo": gs}
        except Exception:
            continue
        got, ok = kh_pull(body, f"KH org {k}")
        if ok:
            v["hits"] += [h for h in (kh_hit(c, ctx) for c in got) if h]
            v["kh_org"][k] = lo
        if i % 50 == 0:
            save(v); print(f"   {i} buyers done", flush=True)
        time.sleep(0.3)
    save(v)

    # 2b · payments to the same contractor after an ended contract's end date
    v.setdefault("pay_org", {})
    t0 = time.time()
    todo = [(k, c) for k, c in ctx.items() if c["pay_from"]]
    # never-checked buyers first, then the stalest
    todo.sort(key=lambda t: (v["pay_org"].get(t[0], {}).get("until") or "", t[1]["pay_from"]))
    print(f"PAY: {len(todo)} buyers with ended leads")
    done = 0
    for k, c in todo:
        if time.time() - t0 > PAY_BUDGET_S:
            print(f"   time budget reached after {done} buyers — the rest next run"); break
        cov = v["pay_org"].get(k) or {}
        if cov.get("since") and cov["since"] <= c["pay_from"] and cov.get("until") \
                and c["pay_vats"] <= set(cov.get("vats") or []):
            a = (date.fromisoformat(cov["until"]) - timedelta(days=30)).isoformat()   # late uploads
            since = cov["since"]
        else:
            a = since = c["pay_from"]
        got, ok = pay_hits(k, a, today, c["pay_vats"])
        v["hits"] += got
        if ok:
            v["pay_org"][k] = {"since": since, "until": today, "vats": sorted(c["pay_vats"])}
        done += 1
        if done % 50 == 0:
            save(v); print(f"   {done} buyers done", flush=True)
    save(v)

    # 3 · Διαύγεια (global, by subject phrase) since the last run
    # Διαύγεια filters on issueDate and some bodies upload weeks late → look back 30 days
    a = (date.fromisoformat(v["dv_until"]) - timedelta(days=30)).isoformat() if v["dv_until"] else DV_SINCE
    print(f"DV {a} → {today}")
    hits, ok = dv_fetch(a, today)
    v["hits"] += hits
    if ok:
        v["dv_since"] = v["dv_since"] or a
        v["dv_until"] = today
    else:
        print("   DV incomplete — coverage date NOT advanced")
    save(v)
    print(f"verify.json: {len(v['hits'])} hits · KH {v['kh_global_since']}→{v['kh_until']} "
          f"+{len(v['kh_org'])} buyers · DV {v['dv_since']}→{v['dv_until']}")


if __name__ == "__main__":
    sys.exit(main())
