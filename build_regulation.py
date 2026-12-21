"""
Regulatory Radar — build docs/regulation.html
Watches ONLY the two authoritative bodies (resolved, not guessed):
    ΕΑΔ  (Εθνική Αρχή Διαφάνειας)  → 100051206
    ΥΠΕΣ (Υπουργείο Εσωτερικών)    → 100054492
for circulars / opinions / normative acts that create or clarify obligations
in your service lines. Legality-review / elections / πόθεν-έσχες noise excluded.

New requirement appears here → cross-reference the Account Map for every Δήμο
that doesn't have that service yet → those are your calls, with a real reason.
"""

import os
import json
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import requests

BASE = "https://diavgeia.gov.gr/luminapi/opendata"
OUT = "docs/regulation.html"

# The bodies to watch. IDs resolved from Διαύγεια, verified against real records.
ORGS = {
    "100051206": "ΕΑΔ",       # Εθνική Αρχή Διαφάνειας — writes the standards
    "100054492": "ΥΠΕΣ",      # Υπουργείο Εσωτερικών — the starting-gun circulars
    "14065":     "Ελ.Συν.",   # Ελεγκτικό Συνέδριο — court decisions & procurement
    # 21/12/2026: the NIS2 bodies were missing — the ΕΑΚ decision on incident
    # reporting went unnoticed. ΕΑΚ's whole regulatory output is in scope.
    "100091264": "ΕΑΚ",      # Εθνική Αρχή Κυβερνοασφάλειας (NIS2 authority)
    "100054486": "ΥΠΨΗΔ",    # Υπουργείο Ψηφιακής Διακυβέρνησης (NIS2 ΚΥΑ)
}

# Bodies whose ENTIRE output is by mandate relevant to your services.
# For these we skip topic-filtering — trust the body, don't second-guess.
# ΕΑΔ is *the* authority for internal audit & integrity in Greek public sector,
# so filtering its output was silently dropping the most important source.
# NOTE: Ελ.Συν. is DELIBERATELY not here. Its Διαύγεια feed is mostly
# administrative housekeeping (travel, payments, procurement); its actual
# audit πορίσματα on Δήμοι live on elsyn.gr and need a separate scraper.
# The topic filter keeps this feed clean without silencing the source.
TRUST_ORGS = {"ΕΑΔ"}
# Bodies whose Διαύγεια output is mostly administrative: keep ONLY subjects
# that name NIS2 / cybersecurity, and drop their own procurement/budget acts.
STRICT_ORGS = {"ΕΑΚ", "ΥΠΨΗΔ"}
STRICT_HINTS = ["κυβερνοασφάλ", "κυβερνοασφαλ", "nis2", "nis 2", "5160", "υασπε", "υ.α.σ.π.ε",
                "ασφάλειας συστημάτων πληροφορικ", "σημαντικών περιστατικ", "βασικών και σημαντικών οντοτήτων"]
STRICT_EXCLUDE = ["πρακτικ", "επιτροπής παρακολούθησης", "σύμβασης", "προϋπολογισμ", "αναμόρφωσ",
                  "μετακίνησ", "διάθεση", "διάθεσης", "προμήθει", "εξαίρεση"]

# Regulatory decision types.
REG_TYPES = {
    "Α.3":   "Εγκύκλιος",
    "Α.4":   "Γνωμοδότηση",
    "Α.2":   "Κανονιστική πράξη",
    "2.4.1": "Κανονιστικό",
}

# For ΥΠΕΣ (which publishes across many fields — elections, personnel, etc.)
# keep only subjects touching your world OR the alliance's (tax/accounting).
TOPIC_HINTS = [
    # audit / risk / integrity
    "εσωτερικ", "έλεγχ", "ελεγκτ", "μονάδα εσωτερικ",
    "διαχείριση κινδύν", "διαχείρισης κινδύν", "κινδύν",
    "συμμόρφωσ", "ακεραιότ", "δικλίδ", "whistlebl", "διαύλ",
    "χαρτογράφησ", "ορκωτ", "δημοσιονομικ",
    # data protection
    "προστασία δεδομέν", "δεδομένων προσωπ", "gdpr", "dpo", "γκπδ",
    # cybersecurity / NIS 2  (ν.5160/2024)
    "κυβερνοασφάλ", "κυβερνοασφαλ", "κυβερνοεπίθ", "κυβερνοεπιθ",
    "ασφάλεια πληροφορ", "ασφάλειας πληροφορ", "ασφάλεια δικτύ",
    "δικτύων και πληροφορ", "nis2", "nis 2", "οδηγ nis",
    # financial / accounting / tax  (alliance)
    "λογιστ", "φορολογ", "μισθοδοσ", "προϋπολογισμ", "οικονομικ",
    "διπλογραφικ", "ισολογισμ", "απολογισμ",
    # laws we care about
    "4795", "4990", "5013", "4624", "5160", "5256",
]
# Explicit noise to drop even if a hint matches.
EXCLUDE = ["νομιμότητ", "εκλογ", "πόθεν", "πειθαρχ", "αντικαπν", "εμβολιασ"]

PAGES = 4     # per org+type; circulars are low-volume so this covers months
PAUSE = 0.5

SESSION = requests.Session()
try:
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    SESSION.mount("https://", HTTPAdapter(max_retries=Retry(
        total=4, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=frozenset(["GET"]))))
except Exception:
    pass


def search(q, page, size=100):
    params = {"q": q, "size": size, "page": page, "sort": "recent"}
    r = SESSION.get(f"{BASE}/search/advanced", params=params,
                    headers={"Accept": "application/json"}, timeout=45)
    r.raise_for_status()
    d = r.json()
    return d.get("decisions") or d.get("results") or []


def as_date(rec):
    for f in ("publishTimestamp", "issueDate", "submissionTimestamp"):
        v = rec.get(f)
        if isinstance(v, (int, float)):
            return datetime.utcfromtimestamp(v / 1000).strftime("%Y-%m-%d")
    return None


def relevant(subject):
    s = (subject or "").lower()
    if any(x in s for x in EXCLUDE):
        return False
    return any(h in s for h in TOPIC_HINTS)


def collect():
    found = {}
    for org_id, org_label in ORGS.items():
        for tuid, tlabel in REG_TYPES.items():
            q = f'organizationUid:"{org_id}" AND decisionTypeUid:"{tuid}"'
            for page in range(PAGES):
                try:
                    recs = search(q, page)
                except Exception:
                    break
                if not recs:
                    break
                for rec in recs:
                    # Trust ΕΑΔ's whole output; filter others by topic.
                    subj = (rec.get("subject") or "").lower()
                    if org_label in STRICT_ORGS:
                        if not any(h in subj for h in STRICT_HINTS) or any(x in subj for x in STRICT_EXCLUDE):
                            continue
                    elif org_label not in TRUST_ORGS and not relevant(rec.get("subject")):
                        continue
                    ada = rec.get("ada")
                    if not ada or ada in found:
                        continue
                    found[ada] = {
                        "date": as_date(rec),
                        "org": org_label,
                        "type": tlabel,
                        "subject": (rec.get("subject") or "").strip().replace("\n", " "),
                        "ada": ada,
                    }
                time.sleep(PAUSE)
    items = [v for v in found.values() if v["date"]]
    items.sort(key=lambda x: x["date"], reverse=True)
    return items


def fek_items():
    """ΦΕΚ Α΄/Β΄ decisions found by fek_watch.py (data/fek_hits.json)."""
    path = "data/fek_hits.json"
    if not os.path.exists(path):
        return []
    out = []
    for h in json.load(open(path, encoding="utf-8")):
        out.append({"date": h.get("date"), "org": "ΦΕΚ", "type": f"{h['fek']} · {h.get('kind', '')}",
                    "subject": h["title"], "url": h["url"], "topics": h.get("topics", []),
                    "notes": h.get("notes", [])})
    return out


def main():
    items = collect() + fek_items()
    items.sort(key=lambda x: x.get("date") or "", reverse=True)
    os.makedirs("docs", exist_ok=True)
    athens = datetime.now(ZoneInfo("Europe/Athens"))
    html = (TEMPLATE
            .replace("__DATA__", json.dumps(items, ensure_ascii=False))
            .replace("__STAMP__", athens.strftime("%d/%m/%Y %H:%M")))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {OUT}: {len(items)} regulatory items (Διαύγεια: ΕΑΔ, ΥΠΕΣ, Ελ.Συν., ΕΑΚ, ΥΠΨΗΔ + ΦΕΚ Α΄/Β΄).")


TEMPLATE = r"""<!doctype html>
<html lang="el">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Regulatory Radar</title>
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
  body{background:var(--page);color:var(--text);font-family:var(--mono);line-height:1.5;padding:24px 16px 56px;-webkit-font-smoothing:antialiased}
  .wrap{max-width:none;margin:0 auto}
  .nav{max-width:none;margin:0 auto 12px;display:flex;gap:8px;font-size:13px;flex-wrap:wrap}
  .nav a{text-decoration:none;color:var(--muted);padding:6px 12px;border:1px solid var(--hair);border-radius:8px;background:var(--card)}
  .nav a.on{background:var(--ink);color:#fff;border-color:var(--ink)}
  .desk{background:var(--panel);color:var(--text);border:1px solid var(--hair);padding:22px 24px 20px}
  .live-label{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:#d8c3a8;font-weight:600}
  h1{font-family:var(--mono);font-weight:700;font-size:27px;margin:8px 0 2px;letter-spacing:-.01em}
  .sub{color:#cdbfac;font-size:12.5px}
  .readout{display:flex;gap:22px;margin-top:16px;flex-wrap:wrap}
  .stat .n{font-family:var(--mono);font-size:22px;font-weight:700;line-height:1}
  .stat .l{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#b7a68f;margin-top:4px}
  .controls{background:var(--card);border-left:1px solid var(--hair);border-right:1px solid var(--hair);border-bottom:1px solid var(--hair);padding:12px 18px}
  .search input{width:100%;padding:11px 12px;border:1px solid var(--hair);border-radius:9px;font:inherit;font-size:14.5px;background:var(--page)}
  .search input:focus{outline:2px solid var(--link);outline-offset:1px}
  .filters{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:10px}
  .flabel{font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);font-weight:600}
  .seg{display:inline-flex;border:1px solid var(--hair);border-radius:9px;overflow:hidden;flex-wrap:wrap}
  .seg button{font:inherit;font-size:12.5px;font-weight:500;color:var(--muted);background:var(--card);border:0;padding:8px 11px;cursor:pointer;border-left:1px solid var(--hair)}
  .seg button:first-child{border-left:0}
  .seg button[aria-pressed="true"]{background:var(--ink);color:#fff}
  .list{background:var(--card);border:1px solid var(--hair);border-top:0;}
  .row{padding:14px 18px;border-top:1px solid var(--hair);display:flex;gap:12px;align-items:flex-start}
  .row:first-child{border-top:0}
  .row a.block{flex:1;text-decoration:none;color:inherit}
  .row:hover{background:#faf8f5}
  .chips{display:flex;gap:7px;margin-bottom:5px;flex-wrap:wrap}
  .b{font-size:11px;font-weight:700;border-radius:5px;padding:2px 8px}
  .b.ΕΑΔ{background:var(--ead-bg);color:var(--ead)}
  .b.ΥΠΕΣ{background:var(--ypes-bg);color:var(--ypes)}
  .b.ΦΕΚ{background:#3a2a10;color:#ffcf6e}
  .b.ΕΑΚ,.b.ΥΠΨΗΔ{background:#10283a;color:#7cc4ff}
  .tp{font-size:11px;color:var(--muted);border:1px solid var(--hair2);border-radius:5px;padding:1px 6px}
  .note{font-size:12px;color:var(--muted);margin-top:4px}
  .t{font-size:11px;font-weight:600;border-radius:5px;padding:2px 8px;background:var(--type-bg);color:var(--type)}
  .subject{font-size:14px;font-weight:500}
  .open{font-size:12.5px;color:var(--link-ink);font-weight:600;margin-top:5px;display:inline-block}
  .date{font-size:12px;color:var(--muted);white-space:nowrap;margin-top:2px}
  .empty{padding:40px 24px;text-align:center;color:var(--muted);font-size:14px}
  .empty b{color:var(--text)}
  .foot{max-width:none;margin:16px auto 0;color:var(--muted);font-size:12.5px;line-height:1.55}
  .foot b{color:var(--text)}
</style>
</head>
<body>
<link rel="stylesheet" href="godel.css">
<div id="nav"></div>
<script src="nav.js"></script>
<div class="wrap">
  <div class="deskbar">
    <span class="db-title">REGULATORY RADAR</span>
    <span class="db-sub">Διαύγεια + ΦΕΚ</span>
    <div class="db-filters">
      <div class="seg">
        <button data-org="all" aria-pressed="true">Όλοι</button>
        <button data-org="ΕΑΔ" aria-pressed="false">ΕΑΔ</button>
        <button data-org="ΥΠΕΣ" aria-pressed="false">ΥΠΕΣ</button>
        <button data-org="ΕΑΚ" aria-pressed="false">ΕΑΚ</button>
        <button data-org="ΥΠΨΗΔ" aria-pressed="false">ΥΠΨΗΔ</button>
        <button data-org="ΦΕΚ" aria-pressed="false">ΦΕΚ</button>
      </div>
      <div class="seg">
        <button data-win="90" aria-pressed="false">90ημ</button>
        <button data-win="365" aria-pressed="false">1έτος</button>
        <button data-win="0" aria-pressed="true">Όλα</button>
      </div>
    </div>
    <div class="db-stats">
      <span><b id="s-all">0</b> items</span>
      <span><b id="s-90">0</b> /90ημ</span>
      <span class="db-stamp">__STAMP__</span>
    </div>
    <input id="q" type="search" style="position:absolute;width:1px;height:1px;opacity:0;pointer-events:none" tabindex="-1" aria-hidden="true">
  </div>
  <main class="list" id="list"></main>
  <div class="empty" id="empty" style="display:none"></div>
</div>
<p class="foot">
  Διαύγεια: <b>ΕΑΔ</b>, <b>ΥΠΕΣ</b>, <b>Ελ.Συν.</b>, <b>ΕΑΚ</b>, <b>ΥΠΨΗΔ</b> · εγκύκλιοι/γνωμοδοτήσεις/κανονιστικά στους τομείς σου.
  <b>ΦΕΚ</b>: κάθε νέο τεύχος Α΄ και Β΄ διαβάζεται αυτόματα — αποφάσεις με τίτλο για NIS2, εσωτερικό έλεγχο, προσωπικά δεδομένα, κινδύνους, λογιστικά ΟΤΑ, και νόμοι που τροποποιούν τους ν. 5160/2024, 4795/2021, 4624/2019, 4990/2022.
  Μια νέα υποχρέωση εδώ = λόγος να καλέσεις κάθε Δήμο που δεν την έχει καλύψει ακόμη (δες Account map).
</p>
<script>
const REG = __DATA__;
const TODAY = new Date().toISOString().slice(0,10), DAY=86400000;
let orgFilter='all', win=0;
const listEl=document.getElementById('list'), emptyEl=document.getElementById('empty'), qEl=document.getElementById('q');
const dmy=s=>s?s.split('-').reverse().join('/'):'—';
const daysAgo=s=>s?Math.round((new Date(TODAY)-new Date(s))/DAY):null;

function passes(e){
  if(orgFilter!=='all' && e.org!==orgFilter) return false;
  if(win){ const d=daysAgo(e.date); if(d===null||d>win) return false; }
  return true;
}
function render(){
  const q=qEl.value.trim().toLowerCase();
  let rows=REG.filter(passes);
  if(q) rows=rows.filter(e=>(e.subject||'').toLowerCase().includes(q));
  listEl.innerHTML='';
  if(!REG.length){
    emptyEl.style.display='block';
    emptyEl.innerHTML='<b>Καμία εγγραφή.</b><br>Ίσως χρειάζεται προσαρμογή στα φίλτρα θεμάτων — πες μου τι λείπει.';
    return;
  }
  rows.slice(0,300).forEach(e=>{
    const el=document.createElement('div'); el.className='row';
    const d=daysAgo(e.date);
    const ago=d===0?'σήμερα':(d===1?'χθες':'πριν '+d+' ημ.');
    const href=e.url||('https://diavgeia.gov.gr/doc/'+e.ada);
    const tps=(e.topics||[]).map(t=>'<span class="tp">'+t+'</span>').join('');
    const notes=(e.notes||[]).map(n=>'<div class="note">'+n+'</div>').join('');
    el.innerHTML='<a class="block" target="_blank" rel="noopener" href="'+href+'">'+
      '<div class="chips"><span class="b '+e.org+'">'+e.org+'</span><span class="t">'+e.type+'</span>'+tps+'</div>'+
      '<div class="subject">'+(e.subject||'')+'</div>'+notes+
      '<div class="open">'+(e.url?'Άνοιγμα ΦΕΚ (PDF) ↗':'Άνοιγμα στη Διαύγεια ↗')+'</div></a>'+
      '<div class="date">'+dmy(e.date)+'<br>'+ago+'</div>';
    listEl.appendChild(el);
  });
  emptyEl.style.display=rows.length?'none':'block';
  if(rows.length===0) emptyEl.innerHTML='Καμία εγγραφή δεν ταιριάζει με τα φίλτρα.';
  document.getElementById('s-all').textContent=REG.length;
  document.getElementById('s-90').textContent=REG.filter(e=>{const d=daysAgo(e.date);return d!==null&&d<=90;}).length;
}
function wire(sel,fn){document.querySelectorAll(sel).forEach(b=>b.addEventListener('click',()=>{
  fn(b); document.querySelectorAll(sel).forEach(x=>x.setAttribute('aria-pressed',x===b)); render();}));}
qEl.addEventListener('input',render);
wire('[data-org]', b=>orgFilter=b.dataset.org);
wire('[data-win]', b=>win=+b.dataset.win);
render();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
