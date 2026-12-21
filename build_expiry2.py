"""
Expiry v2 (21/12/2026) — one list, facts with evidence, three categories.

Default view: contracts that end in 2–6 months (the window where a Δήμος has
not moved yet and a study from us can still set the budget line). For each:
  • φορέας, υπηρεσία, λήξη, ποσό, ανάδοχος
  • ιστορικό: ποιος την είχε κάθε φορά + πόσα χρόνια συνεχόμενα ο ίδιος
  • τι λέει η ίδια η σύμβαση για προαίρεση / παράταση (tools/clause_reader.py)
  • κατηγορία, πάντα με την αιτία:
      🟢 Καμία ένδειξη συνέχισης — ΚΗΜΔΗΣ/Διαύγεια ελέγχθηκαν, τίποτα νέο,
         η σύμβαση δεν προβλέπει προαίρεση/παράταση
      🟡 Θέλει τηλέφωνο — κάτι δεν ξεκαθαρίζει (γράφεται τι)
      ⚪ Κλειστή — ανανεώθηκε ή ο φορέας κινήθηκε (με το έγγραφο)
Nothing is hidden; nothing is called «σίγουρο».

Reuses build_expiry.collect() (renewal + verification) unchanged.
    python build_expiry2.py [out.html]
"""
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import build_expiry as be  # noqa: E402
from clause_reader import contract_text, read_clauses  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "docs/expiry2.html"
STATE = "data/expiry2_state.json"   # last category per ΑΔΑΜ → what changed, and when
CHANGE_DAYS = 7
ONE_OFF = {"Επιχειρηματική / οικονομική συμβουλευτική", "Χαρτογράφηση / Οργάνωση", "Διαχείριση κινδύνων"}


_LEGAL = re.compile(r"\b(?:ΜΟΝΟΠΡΟΣΩΠΗ|ΑΝΩΝΥΜΗ|ΕΤΑΙΡΕΙΑ|ΕΤΑΙΡΙΑ|ΙΔΙΩΤΙΚΗ|ΚΕΦΑΛΑΙΟΥΧΙΚΗ|ΑΕ|Α\.Ε\.?|ΕΠΕ|ΙΚΕ|Ι\.Κ\.Ε\.?|ΟΕ|ΕΕ|Ο\.Ε\.?|Ε\.Ε\.?|ΚΑΙ ΣΙΑ|& ΣΙΑ)\b")


def _who(r):
    vat = (r.get("holder_vat") or "").split(" / ")[0].strip()
    name = _LEGAL.sub(" ", (r.get("holder") or "").upper())
    name = re.sub(r"[^Α-ΩA-Z0-9]", "", name)[:14]
    return vat, name


def same_holder(a, b):
    """Same contractor: same ΑΦΜ when both have one, else same name stem."""
    va, na = _who(a)
    vb, nb = _who(b)
    if va and vb:
        return va == vb
    return bool(na) and na == nb


def histories():
    """(orgkey, service) → contracts sorted by signing date."""
    g = defaultdict(list)
    with open(be.STORE, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if be._ok(r) and r.get("signed"):
                    g[(str(r.get("orgkey") or ""), r.get("service"))].append(r)
    for v in g.values():
        v.sort(key=lambda r: r.get("signed") or "")
    return g


def _end_of(r):
    e = (r.get("end") or "")[:10]
    if e:
        return date.fromisoformat(e)
    s = date.fromisoformat(r["signed"][:10])
    return s.replace(year=s.year + 1) if not (s.month == 2 and s.day == 29) else s.replace(year=s.year + 1, day=28)


def streak(hist, adam):
    """How long the CURRENT contractor has held this service at this buyer,
    without gaps: the chain breaks at another contractor OR at a gap of more
    than a year between one contract's end and the next one's signing."""
    idx = next((i for i, r in enumerate(hist) if r["adam"] == adam), None)
    if idx is None:
        return None
    cur = hist[idx]
    first, nxt = hist[idx], hist[idx]
    n = 1
    for r in reversed(hist[:idx]):
        if not same_holder(r, cur):
            break
        if (date.fromisoformat(nxt["signed"][:10]) - _end_of(r)).days > 365:
            break
        if r["signed"][:10] < first["signed"][:10]:
            first = r
            n += 1
        nxt = r
    span = (_end_of(hist[idx]) - date.fromisoformat(first["signed"][:10])).days
    years = max(1, round(span / 365))
    chain = []
    for r in hist[max(0, idx - 5): idx + 1]:
        chain.append({"y": (r.get("signed") or "")[:4], "h": r.get("holder") or "—",
                      "a": r["adam"], "same": same_holder(r, cur)})
    return {"years": years, "n": n, "from": int(first["signed"][:4]), "chain": chain}


def be_fold(t):
    import unicodedata
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


AUDIT_SVCS = ("Εσωτερικός έλεγχος", "Οικονομικός έλεγχος / Ορκωτοί")
RULE5 = "ΚΥΑ ΓΓΑΔΔΤ 358/9388/2022 (Β΄ 3093), άρθρο 3 παρ. 1 στοιχ. β΄"


def audit_streak(hist_org, cur):
    """5-year rule (ΚΥΑ 358/9388/2022, art. 3 §1β): an operator that has held
    «ελεγκτικές υπηρεσίες ή υπηρεσίες εσωτερικού ελέγχου» at the same body
    for 5 consecutive years is excluded from the next internal-audit award
    (can return after 2 years). Counts BOTH audit services with the same
    contractor, consecutively (gap ≤ 1 year), until the current contract's
    end; another contractor's internal-audit contract in between breaks it.
    → {"first", "years", "end"} or None."""
    rs = sorted(hist_org, key=lambda r: r["signed"])
    idx = next((i for i, r in enumerate(rs) if r["adam"] == cur["adam"]), None)
    if idx is None:
        return None
    first, nxt = cur, cur
    for r in reversed(rs[:idx]):
        if not same_holder(r, cur):
            if r.get("service") == "Εσωτερικός έλεγχος":
                break
            continue
        if (date.fromisoformat(nxt["signed"][:10]) - _end_of(r)).days > 365:
            break
        first = nxt = r
    end = _end_of(cur)
    yrs = (end - date.fromisoformat(first["signed"][:10])).days / 365.25
    return {"first": first["signed"][:10], "years": round(yrs, 1), "end": end.isoformat()}


def clause(adam):
    p = os.path.join("docs", "contracts", adam + ".html")
    if not os.path.exists(p):
        return "notext", {}
    v, f = read_clauses(contract_text(p))
    return v, {k: s[:260] for k, s in ((k, x[0]) for k, x in f.items()) if k != "time50"}


def categorize(it):
    """→ (cat, [reasons]) — every reason is a fact the user can check."""
    st, vf = it["st"], it.get("vf")
    if st != "none":
        nx = it.get("nx") or {}
        what = {"same": "Ανανεώθηκε με τον ίδιο ανάδοχο", "other": "Ανατέθηκε σε άλλον ανάδοχο",
                "amend": "Τροποποίηση/παράταση της σύμβασης"}[st]
        return "closed", [f"{what}: ΑΔΑΜ {nx.get('adam')} ({nx.get('holder') or '—'}, υπογραφή {nx.get('signed')})"]
    if vf == "warn":
        h = (it.get("vh") or [{}])[0]
        return "closed", [f"Ο φορέας έχει ήδη κινηθεί: {h.get('src', '').upper()} {h.get('id')} "
                          f"({h.get('date')}) «{(h.get('title') or '')[:110]}»"]
    why = []
    c = it["clause"]
    if c == "option":
        why.append("Η σύμβαση έχει δικαίωμα προαίρεσης")
    elif c == "extend":
        why.append("Η σύμβαση προβλέπει παράταση με συμφωνία/απόφαση")
    elif c == "exhaust":
        why.append("Διάρκεια «μέχρι εξάντλησης του ποσού» — η λήξη μπορεί να μετακινηθεί")
    elif c == "extended":
        why.append("Έχει ήδη δοθεί παράταση")
    elif c == "notext":
        why.append("Δεν έχουμε ακόμα το κείμενο της σύμβασης για να ελέγξουμε προαίρεση/παράταση")
    m = {"pay": "Ο φορέας πληρώνει τον ίδιο ανάδοχο και μετά τη λήξη",
         "vat": "Ο ίδιος ανάδοχος έχει νεότερη σύμβαση με τον φορέα (άλλος τίτλος)",
         "title": "Ο τίτλος της σύμβασης δεν επιβεβαιώνει την υπηρεσία",
         "dates": "Οι ημερομηνίες της σύμβασης δεν είναι αξιόπιστες",
         "recent": "Έληξε πρόσφατα — οι πληρωμές μπορεί να μην έχουν φανεί ακόμα",
         "novat": "Χωρίς ΑΦΜ αναδόχου — δεν ελέγχονται πληρωμές",
         "pending": "Ο έλεγχος ΚΗΜΔΗΣ/Διαύγειας δεν έχει ολοκληρωθεί για αυτόν τον φορέα"}
    if vf in m:
        why.append(m[vf])
    svc = it["cats"][0] if it["cats"] else ""
    if svc in ONE_OFF and be._prior.get((it["k"], svc), 0) < 2:
        why.append("Εφάπαξ έργο — ο φορέας δεν το έχει ξαναγοράσει")
    if why:
        return "call", why
    ok = ["Κανένα νέο αίτημα, πρόσκληση, ανάθεση ή σύμβαση στο ΚΗΜΔΗΣ και καμία πληρωμή/απόφαση στη Διαύγεια"]
    ok.append("Η σύμβαση γράφει ρητά ότι δεν έχει προαίρεση" if c == "no_option"
              else "Η σύμβαση δεν αναφέρει προαίρεση ή παράταση")
    return "free", ok


def _js_block(src, start, end_marker=None):
    """Cut a JS function/const from the old template by brace matching."""
    i = src.index(start)
    if end_marker:
        return src[i: src.index(end_marker, i) + len(end_marker)]
    j = src.index("{", i)
    depth = 0
    for k in range(j, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                return src[i: k + 1]
    raise ValueError(start)


def ported_js():
    """The live check, the study requests and the matcher, taken verbatim from
    build_expiry.TEMPLATE so both pages behave identically."""
    T = be.TEMPLATE
    parts = [
        _js_block(T, "const fold=", "const STOP=new Set(MATCH.stop);"),
        _js_block(T, "const toks="," return i/(x.size+y.size-i)>=0.6; }"),
        _js_block(T, "function servicesOf(title)"),
        _js_block(T, "function nisT(o)", "lo:new Date(Date.now()-180*DAY).toLocaleDateString('sv-SE',{timeZone:'Europe/Athens'})}; }"),
        _js_block(T, "async function liveCheck(btn, tt)"),
        _js_block(T, "const KL=", "auction:'απόφαση ανάθεσης'};"),
        _js_block(T, "const money=", "+' €';"),
        _js_block(T, "async function prepareStudy(btn)"),
        _js_block(T, "async function prepareNis2(btn)"),
        _js_block(T, "function openStudy(text, warn)"),
    ]
    return "\n".join(parts)


def build():
    items = be.collect(with_verify=True)
    hist = histories()
    audit_org = defaultdict(list)
    for (k, svc), rs in hist.items():
        if svc in AUDIT_SVCS:
            audit_org[k].extend(rs)
    today = date.today()
    out = []
    for it in items:
        it["clause"], it["cl_ev"] = clause(it["adam"])
        it["cat"], it["why"] = categorize(it)
        svc = it["cats"][0] if it["cats"] else None
        it["hist"] = streak(hist.get((it["k"] or "", svc), []), it["adam"])
        it["days"] = (date.fromisoformat(it["end"]) - today).days
        it["tx"] = os.path.exists(os.path.join("docs", "contracts", it["adam"] + ".html"))
        it["r5"] = None
        # only real internal-audit contracts (some audits of accounts are filed
        # under this service by CPV; their title says «έλεγχος χρήσης» etc.)
        if svc == "Εσωτερικός έλεγχος" and re.search(r"εσωτερικ", be_fold(it.get("s") or "")):
            cur = next((r for r in hist.get((it["k"] or "", svc), []) if r["adam"] == it["adam"]), None)
            a = audit_streak(audit_org.get(it["k"] or "", []), cur) if cur else None
            if a and a["years"] >= 4.5:
                a["block"] = a["years"] >= 5
                a["rule"] = RULE5
                nx = it.get("nx") or {}
                if it["st"] == "same":
                    a["note"] = f"Ανανεώθηκε με τον ίδιο ({nx.get('signed')}, ΑΔΑΜ {nx.get('adam')})"
                it["r5"] = a
        out.append({k: it.get(k) for k in ("adam", "org", "region", "s", "end", "days", "amount", "holder",
                                            "cats", "cat", "why", "clause", "cl_ev", "hist", "tx",
                                            # live check + «Ετοίμασε μελέτη» / «Μελέτη NIS2»
                                            "k", "lo", "signed", "hv", "ih", "study", "nis2", "r5")})
    # ── daily changes: compare with the previous run's categories ──
    first_run = not os.path.exists(STATE)
    st = {} if first_run else json.load(open(STATE, encoding="utf-8"))
    tday = today.isoformat()
    for o in out:
        prev = st.get(o["adam"])
        if prev is None:
            rec = {"cat": o["cat"], "chg": None if first_run else tday, "prev": None, "new": not first_run}
        elif prev["cat"] != o["cat"]:
            rec = {"cat": o["cat"], "chg": tday, "prev": prev["cat"], "new": False, "why": o["why"][0]}
        else:
            rec = prev
        st[o["adam"]] = rec
        if rec.get("chg") and (today - date.fromisoformat(rec["chg"])).days <= CHANGE_DAYS:
            o["chg"], o["prev"], o["new"] = rec["chg"], rec.get("prev"), rec.get("new")
    live = {o["adam"] for o in out}
    st = {a: v for a, v in st.items() if a in live}
    os.makedirs("data", exist_ok=True)
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)
    stamp = datetime.now(ZoneInfo("Europe/Athens")).strftime("%d/%m/%Y %H:%M")
    free, _ = be.nis2_free()
    html = (TEMPLATE.replace("__DATA__", json.dumps(out, ensure_ascii=False))
            .replace("__MATCH__", json.dumps(be.match_spec(), ensure_ascii=False))
            .replace("__NIS2FREE__", json.dumps(free, ensure_ascii=False))
            .replace("__PORTED__", ported_js())
            .replace("__STAMP__", stamp))
    open(OUT, "w", encoding="utf-8").write(html)
    from collections import Counter
    win = [o for o in out if 60 <= o["days"] <= 183]
    print(f"5-year rule: {sum(1 for o in out if o.get('r5') and o['r5']['block'])} blocked incumbents, "
          f"{sum(1 for o in out if o.get('r5') and not o['r5']['block'])} borderline (4.5–5 y)")
    print(f"Wrote {OUT}: {len(out)} contracts · window 2–6m {len(win)} "
          f"{dict(Counter(o['cat'] for o in win))} · changes (7d): {sum(1 for o in out if o.get('chg'))}"
          f"{' (first run: baseline saved)' if first_run else ''}")


TEMPLATE = r"""<!doctype html>
<html lang="el"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Expiry</title>
<style>
:root{--page:#0a0e14;--card:#0f141c;--panel:#131a24;--text:#d4dae3;--bright:#f0f4f9;--muted:#6b7a8f;--hair:#1c2530;--hair2:#26313f;
--g:#3ecf8e;--gbg:#0f2a1f;--y:#f5b942;--ybg:#2e2410;--w:#8b97a8;--wbg:#1a212b;--link:#5db0ff;
--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--text);font-family:var(--mono);padding:14px 14px 40px;line-height:1.45}
h1{font-size:15px;letter-spacing:.08em;color:var(--bright);margin:0 0 4px}
.sub{font-size:12px;color:var(--muted);margin-bottom:14px}
.bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.seg{display:inline-flex;border:1px solid var(--hair2);border-radius:9px;overflow:hidden}
.seg button{font:inherit;font-size:12.5px;color:var(--muted);background:var(--card);border:0;border-left:1px solid var(--hair2);padding:8px 12px;cursor:pointer}
.seg button:first-child{border-left:0}.seg button[aria-pressed=true]{color:var(--bright);background:var(--panel)}
.seg button b{color:var(--bright);margin-left:4px}
select,input{font:inherit;font-size:12.5px;background:var(--card);color:var(--text);border:1px solid var(--hair2);border-radius:9px;padding:8px 10px}
input{min-width:220px}
.list{border:1px solid var(--hair);border-radius:10px;overflow:hidden}
.row{padding:14px 16px;border-top:1px solid var(--hair);background:var(--card)}.row:first-child{border-top:0}
.top{display:flex;justify-content:space-between;gap:12px;align-items:baseline;flex-wrap:wrap}
.org{font-size:15px;color:var(--bright);font-weight:600}
.svc{font-size:12px;color:var(--muted);margin-left:8px}
.end{font-size:13px;color:var(--bright);white-space:nowrap}.end small{color:var(--muted)}
.subj{font-size:13px;color:var(--text);margin-top:3px}
.hold{font-size:13px;margin-top:6px}.hold b{color:var(--link);font-weight:500}
.amt{color:#ffcf6e;margin-left:8px}
.streak{display:inline-block;margin-left:8px;font-size:12px;padding:1px 7px;border-radius:5px;background:var(--panel);color:var(--text)}
.streak.long{background:#3a1d1d;color:#ff9b9b}
.chain{font-size:11.5px;color:var(--muted);margin-top:4px}.chain .x{color:var(--text)}
.cat{margin-top:8px;font-size:12.5px;border-radius:7px;padding:7px 10px}
.cat.free{background:var(--gbg);color:var(--g)}.cat.call{background:var(--ybg);color:var(--y)}.cat.closed{background:var(--wbg);color:var(--w)}
.cat ul{margin:3px 0 0 18px;padding:0;color:var(--text)}
.ev{font-size:11.5px;color:var(--muted);margin-top:4px;font-style:italic}
.links{margin-top:8px;font-size:12px}.links a{color:var(--link);text-decoration:none;margin-right:14px}
.empty{padding:30px;text-align:center;color:var(--muted)}
.stamp{font-size:11px;color:var(--muted);margin-left:auto}
.chg{display:inline-block;font-size:11px;font-weight:700;background:#123049;color:#7cc4ff;border-radius:5px;padding:2px 7px;margin-right:8px}
.row.changed{box-shadow:inset 3px 0 0 #5db0ff}
.r5{margin-top:8px;font-size:12.5px;border-radius:7px;padding:7px 10px}
.r5.blk{background:#2a1530;color:#e7b6ff}.r5.bord{background:var(--panel);color:var(--text)}
.btn{font:inherit;font-size:12px;font-weight:600;color:var(--link);background:transparent;border:1px solid var(--hair2);border-radius:6px;padding:4px 10px;cursor:pointer;margin-right:8px}
.btn.pri{color:#0a0e14;background:#5db0ff;border:0;font-weight:700}.btn:disabled{opacity:.6;cursor:wait}
.liveres{margin-top:8px;font-size:12.5px;border-left:2px solid var(--hair2);padding:2px 0 2px 10px}
.liveres.ok{border-color:#3ddc84}.liveres.warn{border-color:#e8a13a}.liveres.err{border-color:#ff5d52}
.liveres div{margin:2px 0}.liveres .go{color:var(--link);cursor:pointer;font-weight:600;margin-left:6px}
#studymodal{position:fixed;inset:0;background:rgba(0,0,0,.6);display:none;align-items:center;justify-content:center;z-index:50}
#studymodal .box{background:var(--panel);border:1px solid var(--hair2);border-radius:10px;width:min(820px,92vw);max-height:86vh;display:flex;flex-direction:column;padding:16px;gap:10px}
#studymodal textarea{flex:1;min-height:340px;background:#0a0e14;color:var(--text);border:1px solid var(--hair2);border-radius:6px;padding:10px;font:12.5px/1.5 var(--mono)}
#studymodal .acts{display:flex;gap:8px;justify-content:flex-end;align-items:center}
#studymodal .acts span{margin-right:auto;color:var(--muted);font-size:12px}
#studymodal button{font:inherit;font-size:12.5px;padding:6px 12px;border-radius:6px;border:1px solid var(--hair2);background:transparent;color:var(--text);cursor:pointer}
#studymodal button.pri{background:#3ddc84;color:#0a0e14;border:0;font-weight:700}
.nisinfo{font-size:12.5px;color:var(--muted);padding:12px 16px;background:var(--panel)}
</style></head><body>
<link rel="stylesheet" href="godel.css">
<div id="nav"></div>
<script src="nav.js"></script>
<div style="padding:4px 2px 0">
<h1>EXPIRY RADAR</h1>
<div class="sub">Συμβάσεις που λήγουν · τι λέει η ίδια η σύμβαση · ποιος την έχει και πόσα χρόνια · τι βρέθηκε στο ΚΗΜΔΗΣ/Διαύγεια</div>
<div class="bar">
  <div class="seg" id="win">
    <button data-w="2-6" aria-pressed="true">Λήγουν σε 2–6 μήνες</button>
    <button data-w="6-12">6–12 μήνες</button>
    <button data-w="0-2">&lt; 2 μήνες</button>
    <button data-w="past">Έληξαν</button>
    <button data-w="chg">🔔 Αλλαγές 7 ημ.<b id="n-chg"></b></button>
    <button data-w="r5">⚖ Κανόνας 5ετίας<b id="n-r5"></b></button>
    <button data-w="nis">NIS2 · Δήμοι χωρίς σύμβαση<b id="n-nis"></b></button>
  </div>
  <div class="seg" id="cat">
    <button data-c="all" aria-pressed="true">Όλες</button>
    <button data-c="free">🟢 Καμία ένδειξη<b id="n-free"></b></button>
    <button data-c="call">🟡 Θέλει τηλέφωνο<b id="n-call"></b></button>
    <button data-c="closed">⚪ Κλειστές<b id="n-closed"></b></button>
  </div>
  <select id="svc"><option value="">Όλες οι υπηρεσίες</option></select>
  <input id="q" type="search" placeholder="Φορέας ή ανάδοχος…">
  <span class="stamp">Ενημέρωση __STAMP__</span>
</div>
<div class="list" id="list"></div>
</div>
<script>
const D=__DATA__;
const MATCH=__MATCH__;
const NIS2FREE=__NIS2FREE__;
const BYK={}; NIS2FREE.forEach(o=>BYK[o.k]=o);
const NOW=Date.now(),DAY=86400000;
const TODAY=new Date().toLocaleDateString('sv-SE',{timeZone:'Europe/Athens'});
const BYADAM={}; D.forEach(t=>BYADAM[t.adam]=t);
__PORTED__
let W='2-6',C='all';
const fmtD=s=>s?s.slice(8,10)+'/'+s.slice(5,7)+'/'+s.slice(0,4):'—';
const amt0=v=>v==null?'':Number(v).toLocaleString('el-GR',{maximumFractionDigits:0})+' €';
const inWin=o=>W==='r5'?(!!o.r5&&o.days>=-120):W==='chg'?!!o.chg:W==='2-6'?(o.days>=60&&o.days<=183):W==='6-12'?(o.days>183&&o.days<=366):W==='0-2'?(o.days>=0&&o.days<60):(o.days<0);
const svcs=[...new Set(D.flatMap(o=>o.cats||[]))].sort();
const sel=document.getElementById('svc'); svcs.forEach(s=>{const o=document.createElement('option');o.value=s;o.textContent=s;sel.appendChild(o);});
const LBL={free:'🟢 Καμία ένδειξη συνέχισης',call:'🟡 Θέλει τηλέφωνο πριν τη μελέτη',closed:'⚪ Κλειστή'};
function when(o){ if(o.days<0) return 'έληξε '+fmtD(o.end)+' <small>(πριν '+Math.round(-o.days/30)+' μ.)</small>';
  return 'λήγει '+fmtD(o.end)+' <small>(σε '+(o.days<60?o.days+' ημ.':Math.round(o.days/30)+' μ.')+')</small>'; }
function renderNis(){
  const L=document.getElementById('list'); const q=document.getElementById('q').value.trim().toLowerCase();
  const rows=NIS2FREE.filter(o=>!q||o.org.toLowerCase().includes(q));
  L.innerHTML='<div class="nisinfo"><b>'+NIS2FREE.length+'</b> Δήμοι χωρίς καμία σύμβαση κυβερνοασφάλειας ή NIS2 στο ΚΗΜΔΗΣ από 1/1/2025. '+
    'Πριν τη μελέτη τρέχει ζωντανός έλεγχος ΚΗΜΔΗΣ και Διαύγειας. Ποσό: έως 10.000 κατ. → 14.000 €, έως 25.000 → 20.000 €, πάνω → 28.890 € (χωρίς ΦΠΑ).</div>';
  rows.forEach(o=>{
    const r=document.createElement('div'); r.className='row';
    r.innerHTML='<div class="top"><div><span class="org">'+o.org+'</span><span class="svc">'+(o.region||'')+' · πληθυσμός '+Number(o.pop).toLocaleString('el-GR')+'</span></div>'+
      '<div class="end"><span class="amt">'+amt0(o.net)+'</span></div></div>'+
      (o.old?'<div class="chain">Παλαιότερη σύμβαση κυβερνοασφάλειας: '+(o.old[0]?fmtD(o.old[0]):'—')+' · '+(o.old[2]||'—')+' · '+o.old[1]+'</div>':'')+
      (o.pop>100000?'<div class="cat call">Μεγάλος Δήμος — πιθανότατα με διαγωνισμό ή μέσω δικής του εταιρείας</div>':'')+
      '<div class="liveslot"></div><div class="links"><button class="btn" data-nlive="'+o.k+'">Έλεγχος τώρα</button><button class="btn pri" data-nisk="'+o.k+'">📄 Μελέτη NIS2</button>'+
      '<span style="color:var(--muted)">κωδ. '+o.k+'</span></div>';
    L.appendChild(r);
  });
}
function render(){
  document.getElementById('n-nis').textContent=NIS2FREE.length;
  if(W==='nis'){ document.getElementById('cat').style.display='none'; renderNis(); return; }
  document.getElementById('cat').style.display='';
  const q=document.getElementById('q').value.trim().toLowerCase(), sv=sel.value;
  const base=D.filter(o=>inWin(o)&&(!sv||(o.cats||[]).includes(sv))&&(!q||(o.org+' '+(o.holder||'')).toLowerCase().includes(q)));
  ['free','call','closed'].forEach(c=>document.getElementById('n-'+c).textContent=base.filter(o=>o.cat===c).length);
  document.getElementById('n-chg').textContent=D.filter(o=>o.chg).length;
  document.getElementById('n-r5').textContent=D.filter(o=>o.r5&&o.days>=-120&&o.cat!=='closed').length;
  const rows=base.filter(o=>C==='all'||o.cat===C).sort((a,b)=>W==='chg'?(b.chg||'').localeCompare(a.chg||'')||a.days-b.days:a.days-b.days);
  const L=document.getElementById('list'); L.innerHTML='';
  if(!rows.length){L.innerHTML='<div class="empty">Καμία σύμβαση με αυτά τα φίλτρα.</div>';return;}
  rows.forEach(o=>{
    const h=o.hist; let st='',ch='';
    if(h){ st='<span class="streak'+(h.years>=4?' long':'')+'">'+(h.n>1?h.n+' συνεχόμενες συμβάσεις · ~'+h.years+(h.years===1?' χρόνος':' χρόνια')+' (από '+h.from+')':'1η σύμβαση με αυτόν τον ανάδοχο')+'</span>';
      if(h.chain.length>1) ch='<div class="chain">Ιστορικό: '+h.chain.map(c=>'<span class="'+(c.same?'x':'')+'">'+c.y+' '+c.h.slice(0,34)+'</span>').join(' → ')+'</div>'; }
    const ev=Object.values(o.cl_ev||{})[0];
    let r5='';
    if(o.r5){ const R=o.r5, y=String(R.years).replace('.',',');
      r5='<div class="r5 '+(R.block?'blk':'bord')+'"><b>⚖ '+(R.block?'Ο ανάδοχος δεν μπορεί να ξαναμπεί':'Οριακά κάτω από 5 χρόνια')+'</b> — '+
        y+' συνεχόμενα χρόνια ελεγκτικών/εσωτερικού ελέγχου στον φορέα (από '+fmtD(R.first)+' έως τη λήξη '+fmtD(R.end)+'). '+
        (R.block?'Αποκλείεται από την επόμενη ανάθεση εσωτερικού ελέγχου· μπορεί να ξαναδώσει προσφορά 2 χρόνια μετά τη λήξη.':'Ο κανόνας μάλλον δεν τον αποκλείει ακόμα — θα τον αποκλείσει στην μεθεπόμενη ανάθεση.')+
        (R.note?' <b>'+R.note+'.</b>':'')+'<div class="ev">Πηγή: '+R.rule+'. Επιβεβαίωσε τα έτη στο ΚΗΜΔΗΣ πριν το χρησιμοποιήσεις.</div></div>'; }
    const CL={free:'🟢',call:'🟡',closed:'⚪'};
    const chg=o.chg?'<span class="chg">'+(o.new?'ΝΕΑ ΣΤΗ ΛΙΣΤΑ':'ΑΛΛΑΓΗ '+CL[o.prev]+' → '+CL[o.cat])+' · '+fmtD(o.chg)+'</span>':'';
    const r=document.createElement('div'); r.className='row'+(o.chg?' changed':'');
    r.innerHTML='<div class="top"><div>'+chg+'<span class="org">'+o.org+'</span><span class="svc">'+(o.cats||[]).join(', ')+'</span></div>'+
      '<div class="end">'+when(o)+'<span class="amt">'+amt0(o.amount)+'</span></div></div>'+
      '<div class="subj">'+o.s+'</div>'+
      '<div class="hold">Ανάδοχος: <b>'+(o.holder||'—')+'</b>'+st+'</div>'+ch+
      r5+'<div class="cat '+o.cat+'"><b>'+LBL[o.cat]+'</b><ul>'+o.why.map(w=>'<li>'+w+'</li>').join('')+'</ul>'+
      (ev&&o.cat!=='closed'?'<div class="ev">Από τη σύμβαση: «…'+ev+'…»</div>':'')+'</div>'+
      '<div class="liveslot"></div>'+
      '<div class="links">'+(o.cat!=='closed'&&o.k?'<button class="btn" data-live="'+o.adam+'">Έλεγχος τώρα</button>':'')+
      (o.study&&o.cat!=='closed'?'<button class="btn pri" data-study="'+o.adam+'">📄 Ετοίμασε μελέτη</button>':'')+
      (o.nis2&&o.cat!=='closed'?'<button class="btn pri" data-nis="'+o.adam+'">📄 Μελέτη NIS2</button>':'')+
      '<a target="_blank" href="https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+o.adam+'">Σύμβαση (ΚΗΜΔΗΣ) ↗</a>'+
      (o.tx?'<a target="_blank" href="contracts/'+o.adam+'.html">Κείμενο ↗</a>':'')+'<span style="color:var(--muted)">ΑΔΑΜ '+o.adam+'</span></div>';
    L.appendChild(r);
  });
}
function seg(id,fn){document.querySelectorAll('#'+id+' button').forEach(b=>b.onclick=()=>{fn(b);document.querySelectorAll('#'+id+' button').forEach(x=>x.setAttribute('aria-pressed',x===b));render();});}
seg('win',b=>W=b.dataset.w); seg('cat',b=>C=b.dataset.c);
sel.onchange=render; document.getElementById('q').oninput=render;
document.getElementById('list').addEventListener('click',e=>{
  const lb=e.target.closest('[data-live]'); if(lb){ liveCheck(lb); return; }
  const nl=e.target.closest('[data-nlive]'); if(nl){ liveCheck(nl, nisT(BYK[nl.dataset.nlive])); return; }
  const nb=e.target.closest('[data-nis],[data-nisk]'); if(nb){ prepareNis2(nb); return; }
  const sb=e.target.closest('[data-study]'); if(sb){ prepareStudy(sb); return; }
  const g=e.target.closest('.go'); if(!g) return;
  window.open(g.dataset.ada?'https://diavgeia.gov.gr/doc/'+g.dataset.ada:'https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+g.dataset.adam,'_blank','noopener');
});
const q0=new URLSearchParams(location.search).get('q'); if(q0){ document.getElementById('q').value=q0; }
render();
</script></body></html>"""

if __name__ == "__main__":
    build()
