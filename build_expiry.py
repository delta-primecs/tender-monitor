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
OUT = "docs/expiry.html"
FORWARD_LIMIT_DAYS = 760   # ~25 months of future expiries

SERVICE_ORDER = [
    "Εσωτερικός έλεγχος", "Οικονομικός έλεγχος / Ορκωτοί", "DPO / Προστασία δεδομένων",
    "Διαχείριση κινδύνων", "Συμμόρφωση / Whistleblowing", "Χαρτογράφηση / Οργάνωση",
    "Κυβερνοασφάλεια", "Λογιστικές υπηρεσίες", "Φορολογικές υπηρεσίες", "Μισθοδοσία",
    "Επιχειρηματική / οικονομική συμβουλευτική",
]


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


def collect():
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
    groups = defaultdict(list)
    for r in rows:
        groups[(r.get("orgkey") or r.get("org"), r.get("service"))].append(r)

    items = []
    for r in rows:
        end = (r.get("end") or "")[:10]
        if not end or not (lo <= end <= hi):
            continue
        it = {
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
        items.append(it)
    items.sort(key=lambda x: x["end"])
    return items


def categories(items):
    present = {c for it in items for c in it["cats"]}
    return [s for s in SERVICE_ORDER if s in present] + sorted(present - set(SERVICE_ORDER))


def build_html(items):
    stamp = datetime.now(ZoneInfo("Europe/Athens")).strftime("%d/%m · %H:%M")
    return (TEMPLATE
            .replace("__DATA__", json.dumps(items, ensure_ascii=False))
            .replace("__STAMP__", stamp)
            .replace("__CATS__", json.dumps(categories(items), ensure_ascii=False)))


def main():
    items = collect()
    os.makedirs("docs", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build_html(items))
    from collections import Counter
    print(f"Wrote {OUT}: {len(items)} contracts (ended ≤{PAST_DAYS}d ago or running); "
          f"renewal status {dict(Counter(i['st'] for i in items))}")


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
  Πάντα επιβεβαίωσε στο έγγραφο πριν κινηθείς — κάποιες συμβάσεις έχουν δικαίωμα προαίρεσης που μεταθέτει τη λήξη.
</p>
<script>
  const CONTRACTS = __DATA__;
  const CATS = __CATS__;
  const NOW=Date.now(),DAY=86400000;
  let win=0, catFilter='all', minValue=0, stFilter='all';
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
    if(catFilter!=='all' && !(t.cats||[]).includes(catFilter)) return false;
    if((t.amount||0) < minValue) return false;
    return true;
  }
  function render(){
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
      let next='';
      if(t.nx){
        const n=t.nx, sd=n.signed?new Date(n.signed).toLocaleDateString('el-GR',{day:'2-digit',month:'short',year:'numeric'}):'—';
        const ed=n.end?new Date(n.end).toLocaleDateString('el-GR',{day:'2-digit',month:'short',year:'numeric'}):'—';
        next='<div class="next">Νέα: <b>'+(n.holder||'—')+'</b> · υπογρ. '+sd+' · λήξη '+ed+
          (n.amount!=null?' · '+fmtMoney(n.amount):'')+
          '<span class="go" data-adam="'+n.adam+'" title="'+(n.s||'').replace(/"/g,'&quot;')+'">Άνοιγμα νέας ↗</span></div>';
      }
      const holder=t.holder?'<div class="holder">Ανάδοχος: <b>'+t.holder+'</b></div>':'';
      a.innerHTML='<div class="chips">'+exp+ren+amt+cats+'</div><div class="subject">'+(t.s||'(χωρίς τίτλο)')+'</div>'+holder+next+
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
  listEl.addEventListener('click',e=>{
    const g=e.target.closest('.go'); if(!g) return;
    e.preventDefault(); e.stopPropagation();
    window.open('https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+g.dataset.adam,'_blank','noopener');
  });
  qEl.addEventListener('input',render);
  wire('[data-st]', b=>stFilter=b.dataset.st);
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
