"""
EXPIRY RADAR — contracts that end soon (or ended in the last ~6 months), each
with its renewal status: renewed by the same contractor (ΑΦΜ), by another,
extended by an amendment, or not renewed. Replaced the What changed page (19/12/2026).

Rebuilt on the SAME contract store as ORGS / Contractors (data/contracts.jsonl),
so every page gives the same answer. Was: its own live ΚΗΜΔΗΣ crawl (~18 min
per run, its own logic). Now: seconds, no network.

Categories = our service lines. Contracts whose title contradicts the CPV
(subject_check == "mismatch") and republications are left out.

Run:  python build_expiry.py
"""

import json
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

STORE = "data/contracts.jsonl"
OUT = os.environ.get("EXPIRY_OUT", "docs/expiry_old.html")   # 21/12/2026: v2 (build_expiry2.py) is docs/expiry.html
FORWARD_LIMIT_DAYS = 760   # ~25 months of future expiries

SERVICE_ORDER = [
    "Εσωτερικός έλεγχος", "Οικονομικός έλεγχος / Ορκωτοί", "DPO / Προστασία δεδομένων",
    "Διαχείριση κινδύνων", "Συμμόρφωση / Whistleblowing", "Χαρτογράφηση / Οργάνωση",
    "Κυβερνοασφάλεια", "Λογιστικές υπηρεσίες", "Φορολογικές υπηρεσίες", "Μισθοδοσία",
    "Επιχειρηματική / οικονομική συμβουλευτική",
]


import re as _re
# A contract whose own title says it is an amendment / extension is not a lead:
# the original's cycle matters, not this paper (Κορυδαλλός «ΤΡΟΠΟΠ ΤΗΣ 6765/2025…»).
_AMEND_T = _re.compile(r"τροποπ|παρατασ|επεκτασ|προσθετ πραξ|συμπληρωματικ")

# ── NIS2 study (20/12/2026) ─────────────────────────────────────────────────
# A contract is "NIS2 work" if its (folded) title names the law, the directive,
# the ΥΑΣΠΕ role or the national framework. «κυβερνοασφάλεια» alone is not
# enough (firewalls, licences).
_NIS2 = _re.compile(r"\bnis ?2\b|\bnis\b|5160|υασπε|2022/2555|1689/2025|υπευθυν ασφαλει")
POP = "data/population_2021.json"      # ΕΛΣΤΑΤ census 2021, permanent population
NIS2_SINCE = "2025-01-01"             # any cyber contract since → not "χωρίς σύμβαση"
# ΚΗΜΔΗΣ name → ΕΛΣΤΑΤ name, where they differ (after accent/space folding)
_DIMOS_ALIAS = {
    "ΔΗΜΟΣ ΝΑΟΥΣΑΣ": "ΔΗΜΟΣ ΗΡΩΙΚΗΣ ΠΟΛΕΩΣ ΝΑΟΥΣΑΣ",
    "ΔΗΜΟΣ ΚΑΣΟΥ": "ΔΗΜΟΣ ΗΡΩΙΚΗΣ ΝΗΣΟΥ ΚΑΣΟΥ",
    "ΔΗΜΟΣ ΨΑΡΩΝ": "ΔΗΜΟΣ ΗΡΩΙΚΗΣ ΝΗΣΟΥ ΨΑΡΩΝ",
    "ΔΗΜΟΣ ΑΛΙΑΡΤΟΥ": "ΔΗΜΟΣ ΑΛΙΑΡΤΟΥ - ΘΕΣΠΙΕΩΝ",
    "ΔΗΜΟΣ ΣΤΥΛΙΔΑΣ": "ΔΗΜΟΣ ΣΤΥΛΙΔΟΣ",
    "ΔΗΜΟΣ ΠΕΤΡΟΥΠΟΛΗΣ": "ΔΗΜΟΣ ΠΕΤΡΟΥΠΟΛΕΩΣ",
    "ΔΗΜΟΣ ΗΛΙΟΥΠΟΛΗΣ": "ΔΗΜΟΣ ΗΛΙΟΥΠΟΛΕΩΣ",
    "ΔΗΜΟΣ ΜΕΤΑΜΟΡΦΩΣΗΣ": "ΔΗΜΟΣ ΜΕΤΑΜΟΡΦΩΣΕΩΣ",
    "ΔΗΜΟΣ ΝΕΑΣ ΦΙΛΑΔΕΛΦΕΙΑΣ - ΝΕΑΣ ΧΑΛΚΗΔΟΝΑΣ": "ΔΗΜΟΣ ΝΕΑΣ ΦΙΛΑΔΕΛΦΕΙΑΣ - ΝΕΑΣ ΧΑΛΚΗΔΟΝΟΣ",
    "ΔΗΜΟΣ ΝΙΚΑΙΑΣ - ΑΓΙΟΥ Ι. ΡΕΝΤΗ": "ΔΗΜΟΣ ΝΙΚΑΙΑΣ - ΑΓΙΟΥ ΙΩΑΝΝΗ ΡΕΝΤΗ",
    "ΔΗΜΟΣ ΣΑΛΑΜΙΝΑΣ": "ΔΗΜΟΣ ΣΑΛΑΜΙΝΟΣ",
    "ΔΗΜΟΣ ΝΑΞΟΥ ΚΑΙ ΜΙΚΡΩΝ ΚΥΚΛΑΔΩΝ": "ΔΗΜΟΣ ΝΑΞΟΥ ΚΑΙ ΜΙΚΡΩΝ ΚΥΚΛΑΔΩΝ",
    "ΔΗΜΟΣ ΔΙΣΤΟΜΟΥ - ΑΡΑΧΟΒΑΣ - ΑΝΤΙΚΥΡΑΣ": "ΔΗΜΟΣ ΔΙΣΤΟΜΟΥ - ΑΡΑΧΟΒΑΣ - ΑΝΤΙΚΥΡΑΣ",
    "ΔΗΜΟΣ ΕΛΕΥΘΕΡΙΟΥ ΚΟΡΔΕΛΙΟΥ ΕΥΟΣΜΟΥ": "ΔΗΜΟΣ ΚΟΡΔΕΛΙΟΥ - ΕΥΟΣΜΟΥ",
    "ΔΗΜΟΣ ΚΑΛΑΜΠΑΚΑΣ": "ΔΗΜΟΣ ΜΕΤΕΩΡΩΝ",
}
_pop = None


def _dkey(name):
    import unicodedata
    t = unicodedata.normalize("NFD", (name or "").upper().replace("A", "Α").replace("&", " ΚΑΙ "))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = " ".join(t.replace("-", " - ").split())
    return t


def dimos_info(org):
    """ΚΗΜΔΗΣ name of a Δήμος → {"pop", "gen", "nomos", "net"} (ΕΛΣΤΑΤ 2021), or None.
    nomos = header line of the study («ΝΟΜΟΣ ΦΘΙΩΤΙΔΑΣ»); Attica, Cyclades,
    Dodecanese and split island units map to their old prefecture."""
    global _pop
    if _pop is None:
        _pop = {}
        if os.path.exists(POP):
            for k, v in json.load(open(POP, encoding="utf-8")).items():
                _pop[_dkey(k)] = dict(v, id=k)
    k = _dkey(org)
    v = _pop.get(_dkey(_DIMOS_ALIAS.get(k, k)))
    if not v:
        return None
    p = v["pop"]
    net = 14000 if p <= 10000 else 20000 if p <= 25000 else 28890
    return {"id": v["id"], "pop": p, "gen": v["gen"], "nomos": v["nomos"], "net": net}


def is_nis2(r):
    import ingest_contracts as ing
    return bool(_NIS2.search(ing._fold(r.get("subject") or "")))


def nis2_free():
    """Δήμοι with no cyber/NIS2 contract since NIS2_SINCE in the whole store
    (every service, title-checked or not — conservative), with population
    tier. Old cyber contracts are shown for context."""
    from collections import defaultdict
    by = defaultdict(list)
    with open(STORE, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if (r.get("org") or "").startswith("ΔΗΜΟΣ ") and r.get("orgkey"):
                    by[str(r["orgkey"])].append(r)
    seen, out, taken = {}, [], 0
    for k, rs in by.items():
        org = max(rs, key=lambda r: r.get("signed") or "")["org"]
        info = dimos_info(org)
        if not info:
            continue
        cyber = [r for r in rs if r.get("service") == "Κυβερνοασφάλεια" or is_nis2(r)]
        recent = [r for r in cyber if (r.get("signed") or "") >= NIS2_SINCE or not r.get("signed")]
        key = info["id"]
        if recent or key in seen:
            taken += bool(recent)
            if recent and key in seen:        # same Δήμος under another ΚΗΜΔΗΣ code
                out = [o for o in out if o["id"] != key]
            seen[key] = True
            continue
        seen[key] = True
        last = max(cyber, key=lambda r: r.get("signed") or "") if cyber else None
        out.append({"k": k, "org": org, "region": rs[0].get("region"), **info,
                    "n": len(rs),
                    "old": [last.get("signed"), (last.get("subject") or "")[:140], last.get("holder")] if last else None})
    out.sort(key=lambda o: (-o["pop"]))
    return out, taken
_prior = {}
GRACE_DAYS = 60     # renewals are often registered weeks after the old end date
PAST_DAYS = 182        # also show contracts that ended in the last ~6 months
EARLY_DAYS = 180       # a successor signed more than this before the old end is
                       # a parallel contract, not a renewal


def _ok(r):
    return not (r.get("superseded_by") or r.get("excluded") or r.get("dup")
                or r.get("subject_check") == "mismatch")


_ADAM_RE = __import__("re").compile(r"\d{2}SYMV\d{9}")


def _successor(it, group, g_of):
    """Earliest later contract of the same buyer for the same service, signed
    no earlier than EARLY_DAYS before this one ends.
    Amendments (τροποποίηση / παράταση) count only when they are about THIS
    contract: they cite its ΑΔΑΜ, or cite no ΑΔΑΜ and are with the same
    contractor. An amendment of some other contract is ignored.
    A real new contract is preferred over an amendment.
    Returns (record, is_amendment) or (None, False)."""
    lo = (date.fromisoformat(it["end"]) - timedelta(days=EARLY_DAYS)).isoformat()
    best = []
    for r in group:
        if r["adam"] == it["adam"]:
            continue
        sg = r.get("signed") or ""
        if not (sg > (it.get("signed") or "") and sg >= lo):
            continue
        cited = set(_ADAM_RE.findall(r.get("subject") or ""))
        amend = bool(r.get("amendment")) or bool(cited)
        if amend:
            if it["adam"] in cited:
                pass
            elif not cited and g_of.get(r["adam"]) and g_of.get(r["adam"]) == g_of.get(it["adam"]):
                pass
            else:
                continue
        best.append((amend, sg, r))
    if not best:
        return None, False
    best.sort(key=lambda t: (t[0], t[1]))
    return best[0][2], best[0][0]


def collect(with_verify=True):
    from collections import defaultdict
    from build_contractors import assign_groups
    today = date.today()
    lo = (today - timedelta(days=PAST_DAYS)).isoformat()
    hi = (today + timedelta(days=FORWARD_LIMIT_DAYS)).isoformat()
    rows = []
    with open(STORE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                if _ok(r):
                    rows.append(r)
    # One contractor = one ΑΦΜ (same grouping as the Contractors page).
    named = [{"holder": r["holder"], "vat": (r.get("holder_vat") or "").split(" / ")[0] or None, "_r": r}
             for r in rows if r.get("holder")]
    assign_groups(named)
    g_of = {n["_r"]["adam"]: n["g"] for n in named}
    global _prior
    _prior = defaultdict(int)
    for r in rows:
        _prior[(str(r.get("orgkey") or ""), r.get("service"))] += 1
    groups = defaultdict(list)
    for r in rows:
        groups[(r.get("orgkey") or r.get("org"), r.get("service"))].append(r)

    items = []
    for r in rows:
        end = (r.get("end") or "")[:10]
        if not end or not (lo <= end <= hi):
            continue
        lo_d = max(r.get("signed") or "",
                   (date.fromisoformat(end) - timedelta(days=EARLY_DAYS)).isoformat())
        it = {
            "lo": lo_d,
            "org_k": str(r.get("orgkey") or ""),
            "tc": r.get("subject_check") == "confirmed" and not r.get("amendment")
                  and not _AMEND_T.search(__import__("ingest_contracts")._fold(r.get("subject") or "")),
            "_vat": sorted(set((r.get("holder_vat") or "").split(" / ")) - {""}),
            "s": r.get("subject") or "",
            "adam": r.get("adam"),
            "end": end,
            "signed": r.get("signed"),
            "amount": r.get("value"),
            "org": r.get("org"),
            "region": r.get("region"),
            "holder": r.get("holder"),
            "cats": [r.get("service")] if r.get("service") else [],
        }
        nx, amend = _successor(it, groups[(r.get("orgkey") or r.get("org"), r.get("service"))], g_of)
        if not nx:
            it["st"] = "none"
        else:
            same = bool(g_of.get(r["adam"])) and g_of.get(r["adam"]) == g_of.get(nx["adam"])
            it["st"] = "amend" if amend else ("same" if same else "other")
            it["nx"] = {"adam": nx["adam"], "signed": nx.get("signed"), "end": nx.get("end"),
                        "amount": nx.get("value"), "holder": nx.get("holder"),
                        "s": nx.get("subject") or ""}
        # «Ετοίμασε μελέτη» (19/12/2026): internal audit of a Δήμος — give the
        # page what the study request needs (history of this service at the buyer).
        if r.get("service") == "Εσωτερικός έλεγχος" and (r.get("org") or "").startswith("ΔΗΜΟΣ "):
            it["study"] = True
            g = sorted(groups[(r.get("orgkey") or r.get("org"), r.get("service"))], key=lambda x: x.get("signed") or "")
            it["ih"] = [[x.get("signed"), x.get("end"), x.get("value"), x.get("holder"), x["adam"]] for x in g][-6:]
            it["tx"] = os.path.exists(os.path.join("docs", "contracts", r["adam"] + ".html"))
        # «Μελέτη NIS2» (20/12/2026): an expiring NIS2 contract of a Δήμος.
        if (r.get("org") or "").startswith("ΔΗΜΟΣ ") and is_nis2(r):
            info = dimos_info(r.get("org"))
            if info:
                it["nis2"] = info
                g = sorted(groups[(r.get("orgkey") or r.get("org"), r.get("service"))], key=lambda x: x.get("signed") or "")
                it["ih"] = [[x.get("signed"), x.get("end"), x.get("value"), x.get("holder"), x["adam"]] for x in g][-6:]
        items.append(it)
    if with_verify:
        verify(items)
    for it in items:
        it["k"] = it.pop("org_k", None)
        it["hv"] = it.pop("_vat", None) if (it["st"] == "none" or it.get("study") or it.get("nis2")) else (it.pop("_vat", None) and None)
    items.sort(key=lambda x: x["end"])
    return items


VERIFY = "data/verify.json"


def _odd_dates(it):
    """End date we cannot trust as 'the service stops here': under 30 days
    after signing (often end = signing day, a data-entry slip, or a one-off
    job), or an 'ετήσια' contract that supposedly lasts under 300 days.
    e.g. Δ. Δυτικής Λέσβου «Ετήσια Παροχή…» signed AND 'ended' 20/11/2026."""
    if not it.get("signed"):
        return False
    d = (date.fromisoformat(it["end"]) - date.fromisoformat(it["signed"][:10])).days
    import ingest_contracts as ing
    return d < 30 or ("ετησ" in ing._fold(it["s"]) and d < 300)


def verify(items):
    """Mark every "not renewed" lead:
      ok      — title confirms the service, not an amendment, and BOTH ΚΗΜΔΗΣ
                (all CPVs) and Διαύγεια cover the buyer from the earliest
                possible renewal date to today with nothing related found
      warn    — something related was found (shown, so you can judge)
      title   — the contract's own title does not confirm the service
      pending — coverage not complete yet (next runs fill it)"""
    if not os.path.exists(VERIFY):
        for it in items:
            if it["st"] == "none":
                it["vf"] = "title" if not it["tc"] else "pending"
        return
    from verify_leads import similar
    v = json.load(open(VERIFY, encoding="utf-8"))
    fresh = (date.today() - timedelta(days=1)).isoformat()
    kh_fresh = (v.get("kh_until") or "") >= fresh
    dv_fresh = (v.get("dv_until") or "") >= fresh
    by_org = {}
    for h in v["hits"]:
        by_org.setdefault(h["org"], []).append(h)
    for it in items:
        if it["st"] != "none":
            continue
        svc = it["cats"][0] if it["cats"] else None
        later = [h for h in by_org.get(it["org_k"], [])
                 if h["id"] != it["adam"] and (h["date"] or "") >= it["lo"]
                 and (h["date"] or "") > (it.get("signed") or "")]
        # related: names the same service, or (ΚΗΜΔΗΣ, any CPV) closely repeats this title
        found = [h for h in later if svc in h["svcs"] or similar(it["s"], h["title"])]
        # same contractor ΑΦΜ has a newer contract with this buyer (any subject)
        lv = set(it["_vat"])
        samev = [h for h in later if h not in found and lv and set((h.get("vat") or "").split(" / ")) & lv]
        found = [h for h in found if h["src"] != "pay"]
        samev = [h for h in samev if h["src"] != "pay"]
        found.sort(key=lambda h: h["date"], reverse=True)
        samev.sort(key=lambda h: h["date"], reverse=True)
        # ended? then: is the buyer still PAYING the same contractor (Διαύγεια)?
        ended = it["end"] < date.today().isoformat()
        pays = [h for h in by_org.get(it["org_k"], [])
                if h["src"] == "pay" and lv and (h["date"] or "") > it["end"]
                and set((h.get("vat") or "").split(" / ")) & lv]
        pays.sort(key=lambda h: h["date"], reverse=True)
        pc = v.get("pay_org", {}).get(it["org_k"]) or {}
        pay_cov = (not ended) or (bool(lv) and (pc.get("since") or "9999") <= it["end"]
                                  and (pc.get("until") or "") >= fresh and lv <= set(pc.get("vats") or []))
        kh_cov = kh_fresh and (it["lo"] >= (v.get("kh_global_since") or "9999")
                               or (v["kh_org"].get(it["org_k"]) or "9999") <= it["lo"])
        dv_cov = dv_fresh and it["lo"] >= (v.get("dv_since") or "9999")
        if found:
            it["vf"] = "warn"
            it["vh"] = [{k: h.get(k) for k in ("src", "id", "date", "title", "holder", "type")} for h in found[:4]]
        elif pays:
            it["vf"] = "pay"
            last = (date.fromisoformat(pays[0]["date"]) - date.fromisoformat(it["end"])).days
            it["vp"] = last                      # days after the end of the latest payment
            it["vh"] = [{k: h.get(k) for k in ("src", "id", "date", "title", "type", "value")} for h in pays[:4]]
        elif samev:
            it["vf"] = "vat"
            it["vh"] = [{k: h.get(k) for k in ("src", "id", "date", "title", "holder", "type")} for h in samev[:4]]
        elif not it["tc"]:
            it["vf"] = "title"
        elif _odd_dates(it):
            it["vf"] = "dates"
        elif ended and (date.today() - date.fromisoformat(it["end"])).days < GRACE_DAYS:
            it["vf"] = "recent"
        elif ended and not lv:
            it["vf"] = "novat"
        elif not (kh_cov and dv_cov and pay_cov):
            it["vf"] = "pending"
        else:
            it["vf"] = "ok"
    # CANDIDATE CLIENT = nothing found, AND more than ~13.5 months since this
    # contract was signed (so a yearly cycle should already have produced the
    # next one — Κύθηρα signs every June: not a candidate before June 2027),
    # AND not a one-off: for project-type services the buyer must have bought
    # the same service before; cyber products (firewall/licences) never count.
    import ingest_contracts as ing
    cyc = (date.today() - timedelta(days=410)).isoformat()
    hist = {}
    for it in items:
        hist[(it["org_k"], tuple(it["cats"]))] = hist.get((it["org_k"], tuple(it["cats"])), 0) + 1
    ONE_OFF = {"Επιχειρηματική / οικονομική συμβουλευτική", "Χαρτογράφηση / Οργάνωση", "Διαχείριση κινδύνων"}
    for it in items:
        if it.get("vf") != "ok" or (it.get("signed") or "9999") > cyc:
            continue
        if it["end"] > (date.today() + timedelta(days=90)).isoformat():   # not due yet
            continue
        svc = it["cats"][0] if it["cats"] else ""
        t = ing._fold(it["s"])
        if svc == "Κυβερνοασφάλεια" and _re.search(r"firewall|αδει|συνδρομ|λογισμικ|προμηθ|εξοπλισμ", t):
            continue
        if svc in ONE_OFF and _prior.get((it["org_k"], svc), 0) < 2:
            continue
        it["cand"] = True
    stamp = min(v.get("kh_until") or "", v.get("dv_until") or "") or None
    for it in items:
        if it.get("vf") == "ok":
            it["vt"] = stamp


def categories(items):
    present = {c for it in items for c in it["cats"]}
    return [s for s in SERVICE_ORDER if s in present] + sorted(present - set(SERVICE_ORDER))


def match_spec():
    """The nightly matcher's rules (verify_leads.py) for the page's live check."""
    import ingest_contracts as ing
    import verify_leads as vl
    return {
        "decide": [[svc, [k for k in kws if k not in vl.DROP_FROM_DECIDE]] for svc, kws in ing.TITLE_DECIDES],
        "strict": vl.STRICT,
        "neg": list(ing.NEGATIVE_KEYWORDS),
        "it": sorted(ing.IT_NEGATIVES),
        "dv": vl.DV_PHRASES,
        "stop": sorted(vl._STOP),
    }


def build_html(items):
    stamp = datetime.now(ZoneInfo("Europe/Athens")).strftime("%d/%m · %H:%M")
    return (TEMPLATE
            .replace("__DATA__", json.dumps(items, ensure_ascii=False))
            .replace("__MATCH__", json.dumps(match_spec(), ensure_ascii=False))
            .replace("__NIS2FREE__", json.dumps(nis2_free()[0], ensure_ascii=False))
            .replace("__STAMP__", stamp)
            .replace("__CATS__", json.dumps(categories(items), ensure_ascii=False)))


def main():
    items = collect()
    os.makedirs("docs", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build_html(items))
    from collections import Counter
    print(f"Wrote {OUT}: {len(items)} contracts (ended ≤{PAST_DAYS}d ago or running); "
          f"renewal status {dict(Counter(i['st'] for i in items))}; "
          f"verification {dict(Counter(i.get('vf') for i in items if i['st'] == 'none'))}")
    free, taken = nis2_free()
    print(f"NIS2: {len(free)} Δήμοι without a cyber/NIS2 contract since {NIS2_SINCE} "
          f"({taken} have one); {sum(1 for i in items if i.get('nis2'))} expiring NIS2 contracts")


TEMPLATE = r"""<!doctype html>
<html lang="el">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contract Expiry Radar</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Commissioner:wght@500;600;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root{
    --page:#0a0e14;--panel:#0f141c;--panel-2:#131a24;--card:#0f141c;
    --text:#d4dae3;--bright:#f0f4f9;--muted:#5f6e82;--hair:#1c2530;--hair2:#26313f;
    --accent:#3ddc84;--accent-dim:#1f5f3f;--live:#3ddc84;
    --ink:#0f141c;--ink-2:#0f141c;
    --signal:#e8a13a;--signal-bg:#2a2010;--link:#5db0ff;--link-ink:#5db0ff;
    --hot:#ff5d52;--hot-bg:#2a1210;--warn:#e8a13a;--warn-bg:#2a2010;
    --has:#3ddc84;--has-bg:#0f2418;--gap-c:#ff5d52;--gap-bg:#2a1210;
    --c-audit:#3ddc84;--c-audit-bg:#0f2418;--c-acct:#5db0ff;--c-acct-bg:#12233a;
    --c-cons:#c58be0;--c-cons-bg:#241a2e;
    --mono:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,monospace;
  }
  *{box-sizing:border-box}html,body{margin:0}
  body{background:var(--page);color:var(--text);font-family:var(--mono);line-height:1.5;-webkit-font-smoothing:antialiased;padding:14px 12px 40px}
  .wrap{max-width:none;margin:0 auto}
  .nav{max-width:none;margin:0 auto 12px;display:flex;gap:8px;font-size:13px}
  .nav a{text-decoration:none;color:var(--muted);padding:6px 12px;border:1px solid var(--hair);border-radius:8px;background:var(--card)}
  .nav a.on{background:var(--ink);color:#fff;border-color:var(--ink)}
  .desk{background:var(--panel);color:var(--text);border:1px solid var(--hair);padding:22px 24px 20px;position:relative;overflow:hidden}
  
  .top{display:flex;align-items:center;gap:10px;position:relative;z-index:1}
  .dot{width:9px;height:9px;border-radius:50%;background:var(--live);animation:pulse 2.4s ease-out infinite}
  @keyframes pulse{0%{box-shadow:0 0 0 0 rgba(183,156,240,.5)}70%{box-shadow:0 0 0 9px rgba(183,156,240,0)}100%{box-shadow:0 0 0 0 rgba(183,156,240,0)}}
  .live-label{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:#c9b6f0;font-weight:600}
  h1{font-family:var(--mono);font-weight:700;font-size:27px;letter-spacing:-.01em;margin:8px 0 2px;position:relative;z-index:1}
  .sub{position:relative;z-index:1;color:#bcb0d8;font-size:12.5px}
  .readout{display:flex;flex-wrap:wrap;gap:22px;margin-top:16px;position:relative;z-index:1}
  .stat .n{font-family:var(--mono);font-size:22px;font-weight:700;line-height:1}
  .stat .l{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#a99ec7;margin-top:4px}
  .stat .n.hot{color:#f0a79c}
  .controls{background:var(--card);border-left:1px solid var(--hair);border-right:1px solid var(--hair);padding:12px 18px;border-bottom:1px solid var(--hair)}
  .controls.top{padding-bottom:6px}
  .search{position:relative;display:block}
  .search input{width:100%;padding:11px 12px 11px 36px;border:1px solid var(--hair);border-radius:9px;font:inherit;font-size:14.5px;color:var(--text);background:var(--page)}
  .search input:focus{outline:2px solid var(--link);outline-offset:1px;border-color:transparent}
  .search svg{position:absolute;left:12px;top:50%;transform:translateY(-50%);opacity:.45}
  .filters{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
  .fgroup{display:flex;align-items:center;gap:7px}
  .flabel{font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);font-weight:600}
  .seg{display:inline-flex;border:1px solid var(--hair);border-radius:9px;overflow:hidden;flex-wrap:wrap}
  .seg button{font:inherit;font-size:12.5px;font-weight:500;color:var(--muted);background:var(--card);border:0;padding:8px 11px;cursor:pointer;border-left:1px solid var(--hair)}
  .seg button:first-child{border-left:0}
  .seg button[aria-pressed="true"]{background:var(--ink);color:#fff}
  .list{background:var(--card);border:1px solid var(--hair);border-top:0;;overflow:hidden}
  .row{display:block;padding:16px 18px 15px;border-top:1px solid var(--hair);text-decoration:none;color:inherit;transition:background .15s ease}
  .row:first-child{border-top:0}.row:hover{background:#faf9fc}
  .chips{display:flex;gap:8px;align-items:center;margin-bottom:7px;flex-wrap:wrap}
  .exp{font-size:11.5px;font-weight:700;border-radius:5px;padding:3px 8px;color:var(--signal);background:var(--signal-bg)}
  .exp.hot{color:var(--hot);background:var(--hot-bg)}
  .exp.warn{color:var(--warn);background:var(--warn-bg)}
  .amount{font-family:var(--mono);font-weight:700;font-size:13px;color:#8a5a11;background:#f6ecd2;border-radius:6px;padding:3px 9px}
  .amount.unknown{color:var(--muted);background:#eef1f4;font-weight:600}
  .cat{font-size:11.5px;font-weight:600;color:var(--tag);background:var(--tag-bg);border-radius:5px;padding:3px 8px}
  .subject{font-size:15px;font-weight:500;color:var(--text)}
  .holder{margin-top:8px;font-size:13px;color:var(--text)}
  .holder b{color:var(--link-ink)}
  .meta{display:flex;gap:14px;align-items:center;margin-top:7px;flex-wrap:wrap}
  .org{font-size:12.5px;color:var(--muted)}
  .open{font-size:13px;color:var(--link-ink);font-weight:600;display:inline-flex;align-items:center;gap:4px;margin-left:auto}
  .row:hover .open{text-decoration:underline}
  .ren{font-size:11.5px;font-weight:700;border-radius:5px;padding:3px 8px;border:1px solid currentColor}
  .ren.same{color:#3ddc84;background:#0f2418}
  .ren.other{color:#e8a13a;background:#2a2010}
  .ren.amend{color:#5db0ff;background:#12233a}
  .ren.none{color:#ff5d52;background:#2a1210}
  .ren.wait{color:var(--muted);background:transparent;border-style:dashed}
  .exp.past{color:var(--muted);background:transparent;border:1px solid var(--hair2)}
  .next{margin-top:8px;font-size:12.5px;color:var(--text);border-left:2px solid var(--hair2);padding:2px 0 2px 10px}
  .next b{color:var(--bright)}
  .next .go{color:var(--link-ink);cursor:pointer;font-weight:600;margin-left:6px}
  .next .go:hover{text-decoration:underline}
  .vf{font-size:11.5px;font-weight:700;border-radius:5px;padding:3px 8px}
  .vf.ok{color:#3ddc84;border:1px solid #3ddc84}
  .vf.recent{color:var(--muted);border:1px dashed var(--hair2)}
  .vf.warn{color:#0a0e14;background:#e8a13a}
  .vf.vat,.vf.pay{color:#e8a13a;border:1px solid #e8a13a}
  .vf.dates,.vf.novat{color:var(--muted);border:1px dashed var(--hair2)}
  .vf.title,.vf.pending{color:var(--muted);border:1px dashed var(--hair2)}
  .vh{margin-top:8px;font-size:12.5px;border-left:2px solid #e8a13a;padding:2px 0 2px 10px}
  .vh div{margin:2px 0}
  .vh .go{color:var(--link-ink);cursor:pointer;font-weight:600;margin-left:6px}
  .sure{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--text);cursor:pointer;user-select:none}
  .live{font:inherit;font-size:12px;font-weight:600;color:var(--link-ink);background:transparent;border:1px solid var(--hair2);border-radius:6px;padding:3px 9px;cursor:pointer}
  .liveres{margin-top:8px;font-size:12.5px;border-left:2px solid var(--hair2);padding:2px 0 2px 10px}
  .liveres.ok{border-color:#3ddc84}.liveres.warn{border-color:#e8a13a}.liveres.err{border-color:#ff5d52}
  .liveres div{margin:2px 0}
  .liveres .go{color:var(--link-ink);cursor:pointer;font-weight:600;margin-left:6px}
  .studyb{font:inherit;font-size:12px;font-weight:700;color:#0a0e14;background:#5db0ff;border:0;border-radius:6px;padding:4px 10px;cursor:pointer}
  .studyb:disabled{opacity:.6;cursor:wait}
  .nisb{font:inherit;font-size:12.5px;font-weight:600;color:var(--text);background:var(--card);border:1px solid var(--hair2);border-radius:9px;padding:8px 11px;cursor:pointer}
  .nisb[aria-pressed="true"]{background:#5db0ff;color:#0a0e14;border-color:#5db0ff}
  .nisinfo{font-size:12.5px;color:var(--muted);margin:6px 0 2px}
  #studymodal{position:fixed;inset:0;background:rgba(0,0,0,.6);display:none;align-items:center;justify-content:center;z-index:50}
  #studymodal .box{background:var(--panel);border:1px solid var(--hair2);border-radius:10px;width:min(820px,92vw);max-height:86vh;display:flex;flex-direction:column;padding:16px;gap:10px}
  #studymodal textarea{flex:1;min-height:340px;background:#0a0e14;color:var(--text);border:1px solid var(--hair2);border-radius:6px;padding:10px;font:12.5px/1.5 var(--mono)}
  #studymodal .acts{display:flex;gap:8px;justify-content:flex-end;align-items:center}
  #studymodal .acts span{margin-right:auto;color:var(--muted);font-size:12px}
  #studymodal button{font:inherit;font-size:12.5px;padding:6px 12px;border-radius:6px;border:1px solid var(--hair2);background:transparent;color:var(--text);cursor:pointer}
  #studymodal button.pri{background:#3ddc84;color:#0a0e14;border:0;font-weight:700}
  .empty{padding:34px 18px;text-align:center;color:var(--muted);font-size:14px;display:none}
  .foot{max-width:none;margin:16px auto 0;color:var(--muted);font-size:12.5px;line-height:1.55}
  .foot b{color:var(--text);font-weight:600}
  .row{opacity:0;transform:translateY(6px);animation:in .3s ease forwards}
  @media (prefers-reduced-motion:reduce){.row{opacity:1;transform:none;animation:none}.dot{animation:none}}
  @keyframes in{to{opacity:1;transform:none}}
  @media (max-width:520px){h1{font-size:22px}.readout{gap:16px}.open{margin-left:0}}
</style>
</head>
<body>
<link rel="stylesheet" href="godel.css">
<div id="nav"></div>
<script src="nav.js"></script>
<div class="wrap">
  <div class="deskbar">
    <span class="db-title">EXPIRY RADAR</span>
    <span class="db-sub">ΚΗΜΔΗΣ · λήξεις & ανανεώσεις</span>
    <div class="db-filters">
      <div class="seg">
        <button data-win="-1" aria-pressed="false" title="Έληξαν τους τελευταίους 6 μήνες">Έληξαν</button>
        <button data-win="90" aria-pressed="false">3μ</button>
        <button data-win="180" aria-pressed="false">6μ</button>
        <button data-win="365" aria-pressed="false">12μ</button>
        <button data-win="0" aria-pressed="true">Όλα</button>
      </div>
      <div class="seg" role="group" aria-label="Ανανέωση">
        <button data-st="all" aria-pressed="true">Όλες</button>
        <button data-st="none" aria-pressed="false">Χωρίς ανανέωση</button>
        <button data-st="same" aria-pressed="false">Ίδιος ανάδοχος</button>
        <button data-st="other" aria-pressed="false">Άλλος ανάδοχος</button>
        <button data-st="amend" aria-pressed="false">Παράταση</button>
      </div>
      <label class="sure" title="Κρύβει ό,τι δεν είναι επιβεβαιωμένο: τίτλος που δεν επιβεβαιώνει την υπηρεσία, τροποποιήσεις, και «χωρίς ανανέωση» που δεν επαληθεύτηκαν σε ΚΗΜΔΗΣ + Διαύγεια">
        <input type="checkbox" id="cand" checked> <b>Υποψήφιοι πελάτες</b></label>
      <label class="sure"><input type="checkbox" id="sure"> Χωρίς ευρήματα</label>
      <button class="nisb" id="nisbtn" aria-pressed="false" title="Δήμοι χωρίς καμία σύμβαση κυβερνοασφάλειας/NIS2 στο ΚΗΜΔΗΣ από 1/1/2025 — με πρόταση ποσού ανά πληθυσμό">NIS2 · Δήμοι χωρίς σύμβαση</button>
      <div class="seg" id="seg-cat" role="group" aria-label="Category"></div>
      <div class="seg">
        <button data-min="0" aria-pressed="true">€ όλα</button>
        <button data-min="10000" aria-pressed="false">10k+</button>
        <button data-min="30000" aria-pressed="false">30k+</button>
      </div>
    </div>
    <div class="db-stats">
      <span><b id="stat-shown">0</b> εμφαν.</span>
      <span><b class="hot" id="stat-soon">0</b> ≤90ημ</span>
      <span><b class="hot" id="stat-none">0</b> χωρίς ανανέωση</span>
      <span class="db-stamp">__STAMP__</span>
    </div>
    <input id="q" type="search" style="position:absolute;width:1px;height:1px;opacity:0;pointer-events:none" tabindex="-1" aria-hidden="true">
  </div>
  <main class="list" id="list"></main>
  <div class="empty" id="empty">No contracts match these filters.</div>
</div>
<p class="foot">
  Συμβάσεις από το <b>ΚΗΜΔΗΣ</b> στις κατηγορίες μας που λήγουν (ή έληξαν τους τελευταίους 6 μήνες), με την επίσημη <b>ημερομηνία λήξης</b>.
  <b>Ανανέωση</b> = νεότερη σύμβαση του ίδιου φορέα για την ίδια υπηρεσία, υπογεγραμμένη το πολύ 6 μήνες πριν τη λήξη ή αργότερα.
  Ίδιος / άλλος ανάδοχος κρίνεται με τον <b>ΑΦΜ</b>. Παράταση = τροποποίηση που αφορά τη συγκεκριμένη σύμβαση.
  <b>Υποψήφιοι πελάτες</b> (προεπιλογή): χωρίς ευρήματα ΚΑΙ πέρασαν πάνω από 13 μήνες από την υπογραφή χωρίς νέα ανάθεση (άρα δεν είναι απλώς ο ετήσιος κύκλος), όχι εφάπαξ έργο, όχι προϊόν. <b>Χωρίς ευρήματα</b> — <b>δεν σημαίνει «σίγουρη ευκαιρία»</b>, σημαίνει ότι οι αυτόματοι έλεγχοι δεν βρήκαν ανανέωση: ο τίτλος επιβεβαιώνει την υπηρεσία, δεν είναι τροποποίηση, και για τις «χωρίς ανανέωση»
  δεν είναι τροποποίηση/παράταση, έληξε πριν από τουλάχιστον 60 ημέρες, η διάρκεια είναι εύλογη (όχι κάτω από 30 ημέρες, ούτε «ετήσια» κάτω από 300), ελέγχθηκαν <b>όλες</b> οι πληρωμές του φορέα στη Διαύγεια μετά τη λήξη (καμία στον ίδιο ΑΦΜ αναδόχου), <b>όλες</b> οι συμβάσεις του φορέα στο ΚΗΜΔΗΣ (κάθε CPV) και οι αποφάσεις του στη Διαύγεια (ανάθεση, διακήρυξη,
  κατακύρωση, ανάληψη υποχρέωσης, αποφάσεις οργάνων) χωρίς να βρεθεί τίποτα σχετικό.
  Πάντα επιβεβαίωσε στο έγγραφο πριν κινηθείς — κάποιες συμβάσεις έχουν δικαίωμα προαίρεσης που μεταθέτει τη λήξη.
</p>
<script>
  const CONTRACTS = __DATA__;
  const CATS = __CATS__;
  const MATCH = __MATCH__;
  const NIS2FREE = __NIS2FREE__;   // Δήμοι without a cyber/NIS2 contract since 1/1/2025
  const BYK={}; NIS2FREE.forEach(o=>BYK[o.k]=o);
  let nisMode=false;
  // ── same matcher as verify_leads.py (fold → stems; DECIDE wins alone) ──
  const fold=t=>(t||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/\s+/g,' ').trim();
  const esc=x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  function pat(kw){
    const k=fold(kw); const W='[\\p{L}\\p{N}_]';
    const lead=/^[\p{L}\p{N}]/u.test(k)?'(?<!'+W+')':'';
    let body=k.split(' ').map(esc).join(W+'*[^\\p{L}\\p{N}_]+');
    if(kw.endsWith(' ')) body+='[^\\p{L}\\p{N}_]';
    if(kw.startsWith(' ')) body='[^\\p{L}\\p{N}_]'+body;
    return new RegExp(lead+body,'u');
  }
  const NEG=MATCH.neg.map(pat), NEG_NON_IT=MATCH.neg.filter(k=>!MATCH.it.includes(k)).map(pat);
  const negs=svc=>svc==='Κυβερνοασφάλεια'?NEG_NON_IT:NEG;
  const DEC=MATCH.decide.map(([s,k])=>[s,k.map(pat)]);
  const STR=Object.entries(MATCH.strict).map(([s,k])=>[s,k.map(pat)]);
  const STOP=new Set(MATCH.stop);
  const toks=t=>new Set((fold(t).match(/[^\P{L}]{4,}/gu)||[]).filter(w=>!STOP.has(w)).map(w=>w.slice(0,7)));
  function similar(a,b){ const x=toks(a),y=toks(b); if(x.size<3||y.size<3) return false;
    let i=0; x.forEach(w=>{ if(y.has(w)) i++; }); return i/(x.size+y.size-i)>=0.6; }
  function servicesOf(title){
    const t=fold(title); if(!t) return [];
    for(const [s,rx] of DEC) if(rx.some(r=>r.test(t)) && !negs(s).some(r=>r.test(t))) return [s];
    return STR.filter(([s,rx])=>rx.some(r=>r.test(t)) && !negs(s).some(r=>r.test(t))).map(([s])=>s);
  }
  const NOW=Date.now(),DAY=86400000;
  let win=0, catFilter='all', minValue=0, stFilter='all';
  const sureEl=document.getElementById('sure'), candEl=document.getElementById('cand');
  const listEl=document.getElementById('list'),emptyEl=document.getElementById('empty'),qEl=document.getElementById('q');
  const fmtMoney=n=>new Intl.NumberFormat('el-GR',{maximumFractionDigits:0}).format(n)+' €';
  const catClass=c=>c.startsWith('Account')?'Accounting':(c.startsWith('Consult')?'Consulting':'Audit');
  function daysTo(iso){ if(!iso) return null; return Math.ceil((new Date(iso).getTime()-NOW)/DAY); }
  function fmtEnd(iso){
    const d=daysTo(iso); if(d===null) return {t:'—',c:''};
    const dt=new Date(iso).toLocaleDateString('el-GR',{day:'2-digit',month:'short',year:'numeric'});
    let c=''; if(d<=90)c='hot'; else if(d<=180)c='warn';
    if(d<0){ const a=-d; return {t:'έληξε '+dt+' · πριν '+(a<=60?a+' ημ.':'~'+Math.round(a/30)+' μήνες'), c:'past'}; }
    const rel = d<=60 ? ('σε '+d+' ημ.') : ('σε ~'+Math.round(d/30)+' μήνες');
    return {t:'λήγει '+dt+' · '+rel, c};
  }
  function passes(t){
    const d=daysTo(t.end);
    if(win===-1){ if(d===null || d>=0) return false; }
    else if(win!==0 && (d===null || d<0 || d>win)) return false;
    if(stFilter!=='all' && t.st!==stFilter) return false;
    if(candEl.checked && !t.cand) return false;
    if(sureEl.checked){ if(!t.tc) return false; if(t.st==='none' && t.vf!=='ok') return false; }
    if(catFilter!=='all' && !(t.cats||[]).includes(catFilter)) return false;
    if((t.amount||0) < minValue) return false;
    return true;
  }
  function renderNis(){
    listEl.innerHTML='';
    const fmtN=n=>Number(n).toLocaleString('el-GR');
    const info=document.createElement('div'); info.className='nisinfo';
    info.innerHTML='<b>'+NIS2FREE.length+'</b> Δήμοι χωρίς καμία σύμβαση κυβερνοασφάλειας ή NIS2 στο ΚΗΜΔΗΣ από 1/1/2025 (σε όλες τις κατηγορίες μας). '+
      'Πριν τη μελέτη τρέχει ζωντανός έλεγχος ΚΗΜΔΗΣ (αιτήματα, προσκλήσεις, αναθέσεις, συμβάσεις) και Διαύγειας. Ποσό: έως 10.000 κατ. → 14.000 €, έως 25.000 → 20.000 €, πάνω → 28.890 € (χωρίς ΦΠΑ).';
    listEl.appendChild(info);
    NIS2FREE.forEach((o,idx)=>{
      const a=document.createElement('div'); a.className='row'; a.style.animationDelay=Math.min(idx*12,260)+'ms';
      const big=o.pop>100000?'<span class="vf warn">Μεγάλος Δήμος — πιθανότατα με διαγωνισμό ή μέσω δικής του εταιρείας</span>':'';
      const old=o.old?'<div class="holder">Παλαιότερη σύμβαση κυβερνοασφάλειας: '+(o.old[0]||'—')+' · '+(o.old[2]?'<b>'+o.old[2]+'</b> · ':'')+o.old[1]+'</div>':'';
      a.innerHTML='<div class="chips"><span class="ren none">○ Χωρίς σύμβαση NIS2 από 1/1/2025</span>'+big+
        '<button class="live" data-nlive="'+o.k+'">Έλεγχος τώρα</button>'+
        '<button class="studyb" data-nisk="'+o.k+'" title="Ζωντανός έλεγχος + στοιχεία για τη μελέτη NIS2, έτοιμα για επικόλληση στο Claude">📄 Μελέτη NIS2</button>'+
        '<span class="amount">'+fmtMoney(o.net)+'</span><span class="cat">Πληθυσμός '+fmtN(o.pop)+'</span></div>'+
        '<div class="subject">'+o.org+'</div>'+old+'<div class="liveslot"></div>'+
        '<div class="meta"><span class="org">'+(o.region||'')+' · κωδ. '+o.k+'</span></div>';
      listEl.appendChild(a);
    });
    emptyEl.style.display=NIS2FREE.length?'none':'block';
    document.getElementById('stat-shown').textContent=NIS2FREE.length;
  }
  function nisT(o){ return {adam:'', k:o.k, org:o.org, region:o.region, s:'', signed:'', cats:['Κυβερνοασφάλεια'], hv:[],
    lo:new Date(Date.now()-180*DAY).toLocaleDateString('sv-SE',{timeZone:'Europe/Athens'})}; }
  function render(){
    if(nisMode){ renderNis(); return; }
    const q=qEl.value.trim().toLowerCase();
    let rows=CONTRACTS.filter(passes);
    if(q)rows=rows.filter(t=>((t.s||'')+' '+(t.org||'')+' '+(t.holder||'')+' '+(t.adam||'')+' '+(t.cats||[]).join(' ')).toLowerCase().includes(q));
    rows.sort((a,b)=>(a.end||'9999').localeCompare(b.end||'9999'));
    if(win===-1) rows.reverse();   // ended: most recent first
    listEl.innerHTML='';
    rows.forEach((t,idx)=>{
      const a=document.createElement('a');a.className='row';
      a.href='https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+t.adam;
      a.target='_blank';a.rel='noopener';a.style.animationDelay=Math.min(idx*12,260)+'ms';
      const e=fmtEnd(t.end);
      const exp='<span class="exp '+e.c+'">'+e.t+'</span>';
      const amt=t.amount!=null?'<span class="amount">'+fmtMoney(t.amount)+'</span>':'<span class="amount unknown">Χωρίς αξία</span>';
      const cats=(t.cats||[]).map(c=>'<span class="cat">'+c+'</span>').join('');
      const past=(daysTo(t.end)||0)<0;
      const REN={same:'✓ Ανανεώθηκε · ίδιος ανάδοχος',other:'⇄ Ανανεώθηκε · άλλος ανάδοχος',amend:'↻ Παράταση / τροποποίηση',
                 none: past?'✗ Έληξε χωρίς νέα σύμβαση':'○ Δεν έχει ανανεωθεί ακόμα'};
      const ren='<span class="ren '+(t.st==='none'&&!past?'wait':t.st)+'">'+REN[t.st]+'</span>';
      const fd=iso=>iso?new Date(iso).toLocaleDateString('el-GR',{day:'2-digit',month:'2-digit',year:'numeric'}):'—';
      const VF={ok:(t.cand?'★ Υποψήφιος: τελευταία ανάθεση '+fd(t.signed)+', καμία νέα (έλεγχος '+fd(t.vt)+')':'○ Δεν βρέθηκε ανανέωση · έλεγχος '+fd(t.vt)),
                recent:'… Έληξε πριν από '+(-daysTo(t.end))+' ημ. — οι ανανεώσεις συχνά καταχωρίζονται αργότερα', warn:'⚠ Πιθανή ανανέωση — έλεγξε',
                vat:'⚠ Ο ίδιος ανάδοχος έχει νεότερη σύμβαση με τον φορέα',
                pay: (t.vp>60?'⚠ Συνεχίζει: πληρωμή στον ίδιο ανάδοχο '+t.vp+' ημ. μετά τη λήξη':'⚠ Πληρωμή στον ίδιο ανάδοχο '+t.vp+' ημ. μετά τη λήξη (ίσως εξόφληση)'),
                novat:'? Χωρίς ΑΦΜ αναδόχου — δεν ελέγχονται πληρωμές',
                dates:'? Ύποπτη διάρκεια (υπογραφή '+fd(t.signed)+' → λήξη '+fd(t.end)+') — έλεγξε ημερομηνίες', title:'? Ο τίτλος δεν επιβεβαιώνει την υπηρεσία', pending:'… Επαλήθευση σε εξέλιξη'};
      const vf=(t.st==='none'&&t.vf)?'<span class="vf '+t.vf+'" title="'+(t.vf==='ok'?'Ελέγχθηκαν όλες οι συμβάσεις του φορέα στο ΚΗΜΔΗΣ (όλα τα CPV) και οι αποφάσεις του στη Διαύγεια από '+fd(t.lo)+' έως '+fd(t.vt)+': τίποτα σχετικό.':'')+'">'+VF[t.vf]+'</span>':'';
      let vh='';
      if(t.vh&&t.vh.length){
        vh='<div class="vh">'+(t.vf==='pay'?'Πληρωμές στον ίδιο ΑΦΜ μετά τη λήξη ('+fd(t.end)+'):':'Βρέθηκαν μετά από '+fd(t.lo)+':')+t.vh.map(h=>'<div>'+(h.src==='kh'?'ΚΗΜΔΗΣ σύμβαση':h.src==='pay'?'Πληρωμή (Διαύγεια '+(h.type||'')+')'+(h.value?' · '+fmtMoney(h.value):''):'Διαύγεια '+(h.type||''))+' · '+fd(h.date)+
          (h.holder?' · <b>'+h.holder+'</b>':'')+' · '+h.title.slice(0,140)+
          '<span class="go" data-'+(h.src==='kh'?'adam':'ada')+'="'+h.id+'">Άνοιγμα ↗</span></div>').join('')+'</div>';
      }
      const study=t.study?'<button class="studyb" data-study="'+t.adam+'" title="Ζωντανός έλεγχος + όλα τα στοιχεία για τη μελέτη, έτοιμα για επικόλληση στο Claude">📄 Ετοίμασε μελέτη</button>':'';
      const nis=(t.nis2&&t.st==='none')?'<button class="studyb" data-nis="'+t.adam+'" title="Ζωντανός έλεγχος + στοιχεία για τη μελέτη NIS2">📄 Μελέτη NIS2</button>':'';
      const live=(t.st==='none'&&t.k)?'<button class="live" data-live="'+t.adam+'" title="Ρωτά ΤΩΡΑ το ΚΗΜΔΗΣ (όλες οι συμβάσεις του φορέα) και τη Διαύγεια">Έλεγχος τώρα</button>':'';
      let next='';
      if(t.nx){
        const n=t.nx, sd=n.signed?new Date(n.signed).toLocaleDateString('el-GR',{day:'2-digit',month:'short',year:'numeric'}):'—';
        const ed=n.end?new Date(n.end).toLocaleDateString('el-GR',{day:'2-digit',month:'short',year:'numeric'}):'—';
        next='<div class="next">Νέα: <b>'+(n.holder||'—')+'</b> · υπογρ. '+sd+' · λήξη '+ed+
          (n.amount!=null?' · '+fmtMoney(n.amount):'')+
          '<span class="go" data-adam="'+n.adam+'" title="'+(n.s||'').replace(/"/g,'&quot;')+'">Άνοιγμα νέας ↗</span></div>';
      }
      const holder=t.holder?'<div class="holder">Ανάδοχος: <b>'+t.holder+'</b></div>':'';
      a.innerHTML='<div class="chips">'+exp+ren+vf+live+study+nis+amt+cats+'</div><div class="subject">'+(t.s||'(χωρίς τίτλο)')+'</div>'+holder+next+vh+'<div class="liveslot"></div>'+
        '<div class="meta"><span class="org">'+(t.org||'')+(t.region?' · '+t.region:'')+'</span>'+
        '<span class="open">Άνοιγμα σύμβασης <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M7 17L17 7M9 7h8v8"/></svg></span></div>';
      listEl.appendChild(a);
    });
    emptyEl.style.display=rows.length?'none':'block';
    document.getElementById('stat-shown').textContent=rows.length;
    document.getElementById('stat-soon').textContent=CONTRACTS.filter(t=>{const d=daysTo(t.end);return d!==null&&d>=0&&d<=90;}).length;
    document.getElementById('stat-none').textContent=rows.filter(t=>t.st==='none').length;
  }
  document.getElementById('seg-cat').innerHTML='<button data-cat="all" aria-pressed="true">Όλα</button>'+
    CATS.map(c=>'<button data-cat="'+c+'">'+c+'</button>').join('');
  function wire(sel, apply){
    document.querySelectorAll(sel).forEach(b=>b.addEventListener('click',()=>{
      apply(b); document.querySelectorAll(sel).forEach(x=>x.setAttribute('aria-pressed', x===b)); render();
    }));
  }
  const TODAY=new Date().toLocaleDateString('sv-SE',{timeZone:'Europe/Athens'});
  const BYADAM={}; CONTRACTS.forEach(t=>BYADAM[t.adam]=t);
  async function liveCheck(btn, tt){
    const t=tt||BYADAM[btn.dataset.live]; const row=btn.closest('.row'); const slot=row.querySelector('.liveslot');
    const svc=(t.cats||[])[0]; const fd=iso=>iso?new Date(iso).toLocaleDateString('el-GR',{day:'2-digit',month:'2-digit',year:'numeric'}):'—';
    btn.disabled=true; btn.textContent='Έλεγχος…'; slot.className='liveslot liveres'; slot.textContent='Ρωτάω ΚΗΜΔΗΣ και Διαύγεια…';
    try{
      const ph=(MATCH.dv[svc]||[]).join('|');
      // one call per source (each gets its own Cloudflare subrequest budget), merged
      const base='/api/verify?org='+encodeURIComponent(t.k)+'&from='+(t.lo<TODAY?t.lo:TODAY)+'&p='+encodeURIComponent(ph)+'&ep=';
      // ΚΗΜΔΗΣ one endpoint AFTER the other (in parallel it answers 429 — 25/12/2026); Διαύγεια alongside
      const one=async ep=>{
        try{ const r=await fetch(base+ep); if(!r.ok) throw new Error('HTTP '+r.status); return await r.json(); }
        catch(e){ return ep==='dv'?{kh:{list:[],ok:true},dv:{list:[],ok:false,error:e.message}}:{kh:{list:[],ok:false,error:ep+' '+e.message},dv:{list:[],ok:true}}; }
      };
      const KHN={contract:'συμβάσεις',request:'αιτήματα',notice:'προσκλήσεις',auction:'αναθέσεις'};
      const dvP=one('dv');
      const parts=[];
      for(const ep of ['contract','request','notice','auction']){
        slot.textContent='Ρωτάω ΚΗΜΔΗΣ ('+KHN[ep]+') και Διαύγεια…';
        let x=await one(ep);
        if(!x.kh.ok && /429/.test(x.kh.error||'')){   // still throttled: one more try after a pause
          slot.textContent='Το ΚΗΜΔΗΣ ζήτησε παύση — ξαναδοκιμάζω ('+KHN[ep]+')…';
          await new Promise(z=>setTimeout(z,8000)); x=await one(ep);
        }
        parts.push(x);
      }
      parts.push(await dvP);
      const d={at:(parts.find(x=>x.at)||{}).at||new Date().toISOString(),
               kh:{list:[].concat(...parts.map(x=>x.kh.list||[])),ok:parts.every(x=>x.kh.ok),error:parts.map(x=>x.kh.error).filter(Boolean).join(' · ')},
               dv:{list:[].concat(...parts.map(x=>x.dv.list||[])),ok:parts.every(x=>x.dv.ok),error:parts.map(x=>x.dv.error).filter(Boolean).join(' · ')}};
      const later=x=>x.id!==t.adam && (x.date||'')>=t.lo && (x.date||'')>(t.signed||'');
      const rel=x=>later(x) && (servicesOf(x.title).includes(svc) || similar(t.s,x.title));
      const kh=(d.kh.list||[]).filter(rel), dv=(d.dv.list||[]).filter(rel);
      const lv=new Set(t.hv||[]);
      const kv=(d.kh.list||[]).filter(x=>later(x) && !rel(x) && (x.vat||'').split(' / ').some(v=>lv.has(v)));
      const when=new Date(d.at).toLocaleString('el-GR',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
      const probs=[]; if(!d.kh.ok) probs.push('ΚΗΜΔΗΣ: '+(d.kh.error||'ελλιπής απάντηση')); if(!d.dv.ok) probs.push('Διαύγεια: '+(d.dv.error||'ελλιπής απάντηση'));
      const head='Ζωντανός έλεγχος '+when+' · από '+fd(t.lo)+' · ΚΗΜΔΗΣ: '+(d.kh.list||[]).length+' έγγραφα του φορέα (αιτήματα, προσκλήσεις, αναθέσεις, συμβάσεις) · Διαύγεια: '+(d.dv.list||[]).length+' σχετικές αποφάσεις';
      t._live={when,kh,dv,kv,probs,nkh:(d.kh.list||[]).length,ndv:(d.dv.list||[]).length,from:t.lo<TODAY?t.lo:TODAY};
      if(kh.length||dv.length||kv.length){
        slot.className='liveslot liveres warn';
        slot.innerHTML='<div><b>⚠ Βρέθηκαν σχετικά έγγραφα — μην στείλεις πριν τα δεις.</b></div><div>'+head+'</div>'+
          kh.map(x=>'<div>ΚΗΜΔΗΣ '+(KL[x.kind]||'σύμβαση')+' · '+fd(x.date)+(x.holder?' · <b>'+x.holder+'</b>':'')+' · '+x.title.slice(0,140)+'<span class="go" data-adam="'+x.id+'">Άνοιγμα ↗</span></div>').join('')+
          kv.map(x=>'<div>Ίδιος ανάδοχος · ΚΗΜΔΗΣ '+(KL[x.kind]||'σύμβαση')+' · '+fd(x.date)+' · '+x.title.slice(0,140)+'<span class="go" data-adam="'+x.id+'">Άνοιγμα ↗</span></div>').join('')+
          dv.map(x=>'<div>Διαύγεια '+(x.type||'')+' · '+fd(x.date)+' · '+x.title.slice(0,140)+'<span class="go" data-ada="'+x.id+'">Άνοιγμα ↗</span></div>').join('')+
          (probs.length?'<div>Προσοχή: '+probs.join(' · ')+'</div>':'');
      } else if(probs.length){
        slot.className='liveslot liveres err';
        slot.innerHTML='<div><b>✗ Ο έλεγχος δεν ολοκληρώθηκε — δεν μπορώ να βεβαιώσω.</b></div><div>'+head+'</div><div>'+probs.join(' · ')+'</div>';
      } else {
        slot.className='liveslot liveres ok';
        slot.innerHTML='<div><b>✓ Τίποτα σχετικό τώρα</b> — κανένα νέο αίτημα, πρόσκληση, ανάθεση, σύμβαση ή απόφαση για «'+svc+'».</div><div>'+head+'</div>'+
          '<div>Δεν φαίνονται: διαγωνισμός σε εξέλιξη χωρίς απόφαση ακόμα, ή δικαίωμα προαίρεσης μέσα στη σύμβαση — δες το έγγραφο.</div>';
      }
    }catch(err){
      slot.className='liveslot liveres err'; slot.innerHTML='<b>✗ Ο έλεγχος απέτυχε</b> ('+err.message+'). Δοκίμασε ξανά.';
      t._live=null;
    }
    btn.disabled=false; btn.textContent='Έλεγχος τώρα';
    return t._live;
  }
  const KL={contract:'σύμβαση',request:'αίτημα',notice:'πρόσκληση',auction:'απόφαση ανάθεσης'};
  // ── «Ετοίμασε μελέτη»: live check, then everything the study needs, ready to paste ──
  const money=v=>v==null?'—':Number(v).toLocaleString('el-GR',{minimumFractionDigits:2,maximumFractionDigits:2})+' €';
  async function prepareStudy(btn){
    const t=BYADAM[btn.dataset.study]; const row=btn.closest('.row');
    btn.disabled=true; btn.textContent='Έλεγχος…';
    const lb=row.querySelector('[data-live]');
    const L=await liveCheck(lb||{dataset:{live:t.adam},closest:()=>row,disabled:false,textContent:''});
    btn.disabled=false; btn.textContent='📄 Ετοίμασε μελέτη';
    const fd=iso=>iso?new Date(iso).toLocaleDateString('el-GR',{day:'2-digit',month:'2-digit',year:'numeric'}):'—';
    const lo=t.amount?Math.round(t.amount*0.80/500)*500:null, hi=t.amount?Math.round(t.amount*0.85/500)*500:null;
    const lines=[];
    lines.push('Ετοίμασε μελέτη εσωτερικού ελέγχου (template Δήμων).');
    lines.push('');
    lines.push('Φορέας: '+t.org+' · κωδ. ΚΗΜΔΗΣ/Διαύγεια '+t.k+(t.region?' · '+t.region:''));
    lines.push('Τρέχουσα σύμβαση: ΑΔΑΜ '+t.adam+' · «'+t.s+'»');
    lines.push('  ανάδοχος: '+(t.holder||'—')+(t.hv&&t.hv.length?' (ΑΦΜ '+t.hv.join(' / ')+')':''));
    lines.push('  υπογραφή '+fd(t.signed)+' · λήξη '+fd(t.end)+' · '+money(t.amount)+' χωρίς ΦΠΑ');
    lines.push('  κείμενο σύμβασης στο εργαλείο: '+(t.tx?'ΝΑΙ (docs/contracts/'+t.adam+'.html)':'όχι — ζήτα το PDF από το ΚΗΜΔΗΣ'));
    if(t.ih&&t.ih.length){ lines.push('Ιστορικό εσωτερικού ελέγχου στον φορέα:');
      t.ih.forEach(h=>lines.push('  · '+fd(h[0])+' → '+fd(h[1])+' · '+money(h[2])+' · '+(h[3]||'—')+' · '+h[4])); }
    lines.push('Πρόταση ποσού: '+(lo?money(lo)+' – '+money(hi)+' χωρίς ΦΠΑ (−20% έως −15% του σημερινού, ίδια διάρκεια)':'—')+(lo&&lo<5000?' ⚠ κάτω από το κατώτατο 5.000 €':''));
    if(L){
      lines.push('Ζωντανός έλεγχος '+L.when+' (από '+fd(L.from)+'): ΚΗΜΔΗΣ '+L.nkh+' έγγραφα του φορέα (αιτήματα, προσκλήσεις, αναθέσεις, συμβάσεις), Διαύγεια '+L.ndv+' αποφάσεις.');
      const f=[].concat(L.kh.map(x=>'ΚΗΜΔΗΣ '+(KL[x.kind]||'σύμβαση')+' '+fd(x.date)+' '+x.id+' «'+x.title.slice(0,120)+'»'),
                         L.kv.map(x=>'Ίδιος ανάδοχος · ΚΗΜΔΗΣ '+(KL[x.kind]||'σύμβαση')+' '+fd(x.date)+' '+x.id+' «'+x.title.slice(0,120)+'»'),
                         L.dv.map(x=>'Διαύγεια '+(x.type||'')+' '+fd(x.date)+' '+x.id+' «'+x.title.slice(0,120)+'»'));
      if(f.length){ lines.push('  ⚠ ΒΡΕΘΗΚΑΝ σχετικά έγγραφα — έλεγξέ τα πριν τη μελέτη:'); f.forEach(x=>lines.push('    · '+x)); }
      else lines.push('  ✓ Τίποτα σχετικό.');
      if(L.probs.length) lines.push('  Προσοχή: '+L.probs.join(' · '));
    } else lines.push('Ζωντανός έλεγχος: ΑΠΕΤΥΧΕ — να γίνει έλεγχος πριν τη μελέτη.');
    openStudy(lines.join('\n'), L&&(L.kh.length||L.kv.length||L.dv.length));
  }
  // ── «Μελέτη NIS2» (20/12/2026): incumbent (data-nis = ΑΔΑΜ) or Δήμος without contract (data-nisk = κωδ.) ──
  async function prepareNis2(btn){
    const row=btn.closest('.row'); const inc=btn.dataset.nis?BYADAM[btn.dataset.nis]:null;
    const o=inc?null:BYK[btn.dataset.nisk]; const t=inc||nisT(o); const N=inc?inc.nis2:o;
    btn.disabled=true; btn.textContent='Έλεγχος…';
    const lb=row.querySelector('[data-live],[data-nlive]');
    const L=await liveCheck(lb||{dataset:{},closest:()=>row,disabled:false,textContent:''}, t);
    btn.disabled=false; btn.textContent='📄 Μελέτη NIS2';
    const fd=iso=>iso?new Date(iso).toLocaleDateString('el-GR',{day:'2-digit',month:'2-digit',year:'numeric'}):'—';
    const Y=+TODAY.slice(0,4), M=+TODAY.slice(5,7), by=M>=10?[Y+1,Y+2]:[Y,Y+1];
    let net=N.net, note='';
    const lines=['Ετοίμασε μελέτη NIS2 (template Δήμων).',''];
    lines.push('Φορέας: '+t.org+' · κωδ. ΚΗΜΔΗΣ/Διαύγεια '+t.k+(t.region?' · '+t.region:''));
    lines.push('Πληθυσμός (ΕΛΣΤΑΤ 2021): '+Number(N.pop).toLocaleString('el-GR')+' · «Δήμου '+N.gen+'»');
    if(inc){
      const lo=inc.amount?Math.round(inc.amount*0.80/500)*500:null, hi=inc.amount?Math.round(inc.amount*0.85/500)*500:null;
      lines.push('Τρέχουσα σύμβαση NIS2: ΑΔΑΜ '+inc.adam+' · «'+inc.s+'»');
      lines.push('  ανάδοχος: '+(inc.holder||'—')+(inc.hv&&inc.hv.length?' (ΑΦΜ '+inc.hv.join(' / ')+')':''));
      lines.push('  υπογραφή '+fd(inc.signed)+' · λήξη '+fd(inc.end)+' · '+money(inc.amount)+' χωρίς ΦΠΑ');
      if(inc.ih&&inc.ih.length){ lines.push('Ιστορικό στον φορέα:'); inc.ih.forEach(h=>lines.push('  · '+fd(h[0])+' → '+fd(h[1])+' · '+money(h[2])+' · '+(h[3]||'—')+' · '+h[4])); }
      if(hi){ net=hi; lines.push('Πρόταση ποσού: '+money(lo)+' – '+money(hi)+' χωρίς ΦΠΑ (−20% έως −15% του σημερινού)'); }
      if(net>=30000){ net=29500; note='⚠ Το −15% ξεπερνά το όριο απευθείας ανάθεσης (30.000 €): προτείνω 29.500 €.'; }
      if(net<5000) note='⚠ κάτω από το κατώτατο 5.000 €';
      lines.push('Τίτλος: όπως του αναδόχου, για την επόμενη περίοδο.');
      lines.push('⚠ Ο Δήμος έχει ήδη κάνει NIS2: η ενότητα 3 «Υφιστάμενη κατάσταση» και το Παραδοτέο 1 (εγγραφή/ΥΑΣΠΕ) θέλουν προσαρμογή πριν την αποστολή.');
    } else {
      lines.push('Καμία σύμβαση κυβερνοασφάλειας/NIS2 στο ΚΗΜΔΗΣ από 1/1/2025.'+(o.old?' Παλαιότερη: '+(o.old[0]||'—')+' · '+(o.old[2]||'—')+' · «'+o.old[1]+'»':''));
      lines.push('Πρόταση ποσού: '+money(net)+' χωρίς ΦΠΑ (κλιμάκιο πληθυσμού)'+(N.pop>100000?' ⚠ μεγάλος Δήμος — πιθανότατα με διαγωνισμό':''));
    }
    if(note) lines.push(note);
    lines.push('spec: '+JSON.stringify({org_upper:t.org, nomos_upper:N.nomos, place_gen:N.gen, net:net, title:inc?'(τίτλος αναδόχου, επόμενη περίοδος)':null, study_year:Y, budget_years:by}));
    if(L){
      lines.push('Ζωντανός έλεγχος '+L.when+' (από '+fd(L.from)+'): ΚΗΜΔΗΣ '+L.nkh+' έγγραφα του φορέα (αιτήματα, προσκλήσεις, αναθέσεις, συμβάσεις), Διαύγεια '+L.ndv+' αποφάσεις.');
      const f=[].concat(L.kh.map(x=>'ΚΗΜΔΗΣ '+(KL[x.kind]||'σύμβαση')+' '+fd(x.date)+' '+x.id+' «'+x.title.slice(0,120)+'»'),
                         L.kv.map(x=>'Ίδιος ανάδοχος · ΚΗΜΔΗΣ '+(KL[x.kind]||'σύμβαση')+' '+fd(x.date)+' '+x.id+' «'+x.title.slice(0,120)+'»'),
                         L.dv.map(x=>'Διαύγεια '+(x.type||'')+' '+fd(x.date)+' '+x.id+' «'+x.title.slice(0,120)+'»'));
      if(f.length){ lines.push('  ⚠ ΒΡΕΘΗΚΑΝ σχετικά έγγραφα — έλεγξέ τα πριν τη μελέτη:'); f.forEach(x=>lines.push('    · '+x)); }
      else lines.push('  ✓ Τίποτα σχετικό.');
      if(L.probs.length) lines.push('  Προσοχή: '+L.probs.join(' · '));
    } else lines.push('Ζωντανός έλεγχος: ΑΠΕΤΥΧΕ — να γίνει έλεγχος πριν τη μελέτη.');
    openStudy(lines.join('\n'), L&&(L.kh.length||L.kv.length||L.dv.length));
  }
  function openStudy(text, warn){
    let m=document.getElementById('studymodal');
    if(!m){ m=document.createElement('div'); m.id='studymodal';
      m.innerHTML='<div class="box"><b>Αίτημα μελέτης — επικόλλησέ το στη συνομιλία με το Claude</b><textarea readonly></textarea><div class="acts"><span></span><button data-x="close">Κλείσιμο</button><button class="pri" data-x="copy">Αντιγραφή</button></div></div>';
      document.body.appendChild(m);
      m.addEventListener('click',async e=>{
        const x=e.target.dataset.x;
        if(e.target===m||x==='close'){ m.style.display='none'; return; }
        if(x==='copy'){ const ta=m.querySelector('textarea'); ta.select();
          try{ await navigator.clipboard.writeText(ta.value); }catch(_){ try{ document.execCommand('copy'); }catch(__){} }
          m.querySelector('.acts span').textContent='✓ Αντιγράφηκε'; }
      });
    }
    m.querySelector('textarea').value=text;
    m.querySelector('.acts span').textContent=warn?'⚠ Βρέθηκαν σχετικά έγγραφα — δες τα πριν προχωρήσεις':'';
    m.style.display='flex';
  }
  listEl.addEventListener('click',e=>{
    const lb=e.target.closest('[data-live]');
    if(lb){ e.preventDefault(); e.stopPropagation(); liveCheck(lb); return; }
    const nl=e.target.closest('[data-nlive]');
    if(nl){ e.preventDefault(); e.stopPropagation(); liveCheck(nl, nisT(BYK[nl.dataset.nlive])); return; }
    const nb=e.target.closest('[data-nis],[data-nisk]');
    if(nb){ e.preventDefault(); e.stopPropagation(); prepareNis2(nb); return; }
    const sb=e.target.closest('[data-study]');
    if(sb){ e.preventDefault(); e.stopPropagation(); prepareStudy(sb); return; }
    const g=e.target.closest('.go'); if(!g) return;
    e.preventDefault(); e.stopPropagation();
    const u=g.dataset.ada?'https://diavgeia.gov.gr/doc/'+g.dataset.ada:'https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+g.dataset.adam;
    window.open(u,'_blank','noopener');
  });
  qEl.addEventListener('input',render);
  wire('[data-st]', b=>stFilter=b.dataset.st);
  sureEl.addEventListener('change',render);
  candEl.addEventListener('change',()=>{ if(candEl.checked){ win=0; stFilter='all';
    document.querySelectorAll('[data-win]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.win==='0'));
    document.querySelectorAll('[data-st]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.st==='all')); } render(); });
  const nisBtn=document.getElementById('nisbtn');
  nisBtn.textContent='NIS2 · Δήμοι χωρίς σύμβαση ('+NIS2FREE.length+')';
  nisBtn.addEventListener('click',()=>{ nisMode=!nisMode; nisBtn.setAttribute('aria-pressed',nisMode); render(); });
  wire('[data-win]', b=>win=+b.dataset.win);
  wire('[data-cat]', b=>catFilter=b.dataset.cat);
  wire('[data-min]', b=>minValue=+b.dataset.min);
  render();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
