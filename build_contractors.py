"""
Contractors page — build docs/contractors.html
Sixth tab. Reads data/contracts.jsonl (the ingester's memory store), lets you
type a contractor name to see every contract they've ever signed across your
service lines, and downloads exactly that view as a CSV that opens in Excel.
"""

import os
import re
import json
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

STORE = "data/contracts.jsonl"
OUT = "docs/contractors.html"


def load_store():
    if not os.path.exists(STORE):
        return []
    rows = []
    with open(STORE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("holder") and not r.get("superseded_by") and not r.get("excluded"):
                rows.append({
                    "holder": r.get("holder"),
                    "org": r.get("org"),
                    "region": r.get("region"),
                    "service": r.get("service"),
                    "value": r.get("value") or 0,
                    "signed": r.get("signed"),
                    "end": r.get("end"),
                    "adam": r.get("adam"),
                    "amendment": bool(r.get("amendment")),
                    "subject": r.get("subject") or "",
                    "subject_check": r.get("subject_check") or "unverified",
                    "vat": (r.get("holder_vat") or "").split(" / ")[0] or None,
                })
    # newest first
    rows.sort(key=lambda x: x.get("signed") or "", reverse=True)
    assign_groups(rows)
    for r in rows:
        r.pop("vat", None)
    return rows


# ── One contractor = one ΑΦΜ ────────────────────────────────────────────────
# ΚΗΜΔΗΣ spells the same firm a dozen ways ("KPS GROUP IKE", "KPS GROUP Ι.Κ.Ε.",
# "ΑΝΔΡΕΑΣ ΚΟΥΤΟΥΠΗΣ ΚΑΙ ΣΥΝΕΡΓΑΤΕΣ ΙΚΕ KPS"). The ΑΦΜ is the identity; where
# a record has no ΑΦΜ yet we fall back to a cleaned name, and a cleaned name
# seen with exactly one ΑΦΜ elsewhere inherits it.
_LOOK = str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX")
_FORMS = {"IKE", "AE", "EPE", "EΠE", "OE", "EE", "AEOEL", "AEOEΛ", "SA", "LTD", "PC",
          "MONOΠPOΣΩΠH"}


def name_key(name):
    t = unicodedata.normalize("NFD", (name or "").upper())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").translate(_LOOK)
    t = t.replace(".", "")                                  # Ι.Κ.Ε. → ΙΚΕ, Δ.Ο.Μ.Υ. → ΔΟΜΥ
    t = re.sub(r"[^\w]+", " ", t)
    t = re.sub(r"\b(\w) (\w) (\w)\b", r"\1\2\3", t)        # Ι Κ Ε → ΙΚΕ
    toks = [w for w in t.split() if w not in _FORMS]
    return " ".join(toks) or (name or "").strip().upper()


def assign_groups(rows):
    """Group key per row: 'v<ΑΦΜ>' or 'n<clean name>'.
    1. ΑΦΜ typed wrong by one digit by the buyer (801025172 → 861025172):
       a rare ΑΦΜ that shares a name with a common one and differs in ONE
       digit is folded into the common one.
    2. A row with no ΑΦΜ takes the ΑΦΜ that its cleaned name carries in at
       least 80% of the rows that have one."""
    vats_of = defaultdict(Counter)
    vat_n = Counter(r["vat"] for r in rows if r.get("vat"))
    for r in rows:
        if r.get("vat"):
            vats_of[name_key(r["holder"])][r["vat"]] += 1

    def one_digit(a, b):
        return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1

    remap = {}
    for cnt in vats_of.values():
        if len(cnt) < 2:
            continue
        (top, ntop), *rest = cnt.most_common()
        for v, n in rest:
            if one_digit(v, top) and vat_n[v] * 5 <= vat_n[top]:
                remap[v] = top
    for r in rows:
        if r.get("vat"):
            r["g"] = "v" + remap.get(r["vat"], r["vat"])
            continue
        cnt = vats_of.get(name_key(r["holder"]))
        if cnt:
            v, n = cnt.most_common(1)[0]
            if n >= 0.8 * sum(cnt.values()):
                r["g"] = "v" + remap.get(v, v)
                continue
        r["g"] = "n" + name_key(r["holder"])


def main():
    rows = load_store()
    os.makedirs("docs", exist_ok=True)
    athens = datetime.now(ZoneInfo("Europe/Athens"))
    # Which contracts already have a readable text page. Asked up front because
    # Cloudflare Pages answers a missing file with the home page (200), so a
    # HEAD check showed the Tender Radar dashboard in the side pane.
    have = sorted(f[:-5] for f in os.listdir("docs/contracts") if f.endswith(".html")) \
        if os.path.isdir("docs/contracts") else []
    html = (TEMPLATE
            .replace("__TEXTS__", json.dumps(have))
            .replace("__DATA__", json.dumps(rows, ensure_ascii=False))
            .replace("__STAMP__", athens.strftime("%d/%m/%Y %H:%M")))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    holders = len({r["holder"] for r in rows})
    groups = len({r["g"] for r in rows})
    with_vat = sum(1 for r in rows if r["g"].startswith("v"))
    print(f"Wrote {OUT}: {len(rows)} contracts, {holders} name spellings → {groups} contractors "
          f"({with_vat} contracts identified by ΑΦΜ).")


TEMPLATE = r"""<!doctype html>
<html lang="el">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contractors</title>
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
  
  
  .desk{background:var(--panel);color:var(--text);border:1px solid var(--hair);padding:22px 24px 20px}
  .live-label{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:#9fd0ca;font-weight:600}
  h1{font-family:var(--mono);font-weight:700;font-size:27px;margin:8px 0 2px;letter-spacing:-.01em}
  .sub{color:#a7c3bd;font-size:12.5px}
  .readout{display:flex;gap:22px;margin-top:16px;flex-wrap:wrap}
  .stat .n{font-family:var(--mono);font-size:22px;font-weight:700;line-height:1}
  .stat .l{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#8fae9f;margin-top:4px}
  .controls{background:var(--card);border-left:1px solid var(--hair);border-right:1px solid var(--hair);border-bottom:1px solid var(--hair);padding:12px 18px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
  .search{flex:1;min-width:220px}
  .search input{width:100%;padding:11px 12px;border:1px solid var(--hair);border-radius:9px;font:inherit;font-size:14.5px;background:var(--page)}
  .search input:focus{outline:2px solid var(--link);outline-offset:1px}
  .btn{font:inherit;font-size:13px;font-weight:600;color:#fff;background:var(--link);border:0;padding:10px 14px;border-radius:9px;cursor:pointer}
  .btn:hover{background:var(--link-ink)}
  .btn[disabled]{background:#b5c2c0;cursor:default}
  .profile{background:#f6f9f8;border-left:1px solid var(--hair);border-right:1px solid var(--hair);border-bottom:1px solid var(--hair);padding:14px 18px}
  .profile-head{display:flex;align-items:baseline;gap:20px;flex-wrap:wrap;padding-bottom:10px;border-bottom:1px solid var(--hair)}
  .profile-name{font-family:var(--mono);font-weight:700;font-size:18px;color:var(--ink);letter-spacing:-.005em}
  .profile-stats{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-left:auto}
  .profile-stats b{color:var(--link-ink);font-family:var(--mono);font-weight:700;font-size:13px}
  .profile-lines{padding:10px 0 4px;display:flex;flex-direction:column;gap:5px}
  .profile-line{font-size:13px;color:var(--muted)}
  .profile-line .p-label{color:var(--muted);font-weight:600;letter-spacing:.02em}
  .profile-line .p-value{color:var(--text)}
  .profile-line.hot .p-value{color:var(--gold);font-weight:700}
  .profile-tools{display:flex;align-items:center;gap:10px;margin-top:8px;padding-top:10px;border-top:1px solid var(--hair)}
  .p-label{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:700}
  .seg{display:inline-flex;border:1px solid var(--hair);border-radius:7px;overflow:hidden;background:var(--card)}
  .seg button{font:inherit;font-size:12px;font-weight:500;color:var(--muted);background:var(--card);border:0;padding:5px 10px;cursor:pointer;border-left:1px solid var(--hair)}
  .seg button:first-child{border-left:0}
  .seg button[aria-pressed="true"]{background:var(--ink);color:#fff}
  tr.group-head td{background:#f0f4f2;font-family:var(--mono);font-weight:700;color:var(--ink);font-size:13px;padding-top:14px;padding-bottom:8px;letter-spacing:.005em}
  tr.group-head td .g-count{color:var(--muted);font-weight:500;font-size:12px;font-family:var(--mono);margin-left:8px}
  .list{background:var(--card);border:1px solid var(--hair);border-top:0;;overflow-x:auto}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{padding:10px 12px;text-align:left;border-top:1px solid var(--hair);vertical-align:top}
  th{background:#f5f7f6;font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:700;cursor:pointer;user-select:none;position:sticky;top:0}
  th:hover{color:var(--text)}
  th .arr{display:inline-block;width:10px;color:var(--muted)}
  tr:hover td{background:#faf9f5}
  .holder{font-weight:600;color:var(--link-ink)}
  .org{color:var(--text)}
  .service{font-size:11.5px;font-weight:600;color:var(--tag);background:var(--tag-bg);border-radius:5px;padding:2px 8px;white-space:nowrap}
  .tag-amend{display:inline-block;margin-left:6px;font-size:10.5px;font-weight:700;letter-spacing:.04em;color:#8a5a11;background:#f6ecd2;border-radius:5px;padding:2px 8px;white-space:nowrap;cursor:help}
  .tag-chk{display:inline-block;margin-left:6px;font-size:10.5px;font-weight:700;border-radius:5px;padding:2px 8px;white-space:nowrap;cursor:help}
  .tag-bad{color:#8a1a10;background:#f4d0cb}
  .tag-warn{color:#8a5a11;background:#f6ecd2}
  tr.is-amend td{background:#fdfbf3}
  .value{font-family:var(--mono);font-weight:700;color:var(--gold);white-space:nowrap}
  .date{color:var(--muted);white-space:nowrap}
  .adam{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11.5px;color:var(--muted)}
  .doc{color:var(--link-ink);text-decoration:none;font-weight:600}
  .doc:hover{text-decoration:underline}
  .empty{padding:34px;text-align:center;color:var(--muted)}
  .foot{max-width:none;margin:16px auto 0;color:var(--muted);font-size:12.5px;line-height:1.55}
  .split{display:flex;align-items:flex-start}
  .left{flex:1 1 auto;min-width:0;overflow-x:auto}
  /* Text pane: closed until you click a contract; drag the bar to resize,
     double-click it to reset, ✕ / Esc closes. Width is remembered. */
  .right{flex:0 0 auto;width:var(--pane-w,42vw);min-width:280px;max-width:80vw;
         position:sticky;top:12px;height:calc(100vh - 24px);
         background:var(--panel);border:1px solid var(--hair);border-top:0;
         display:flex;flex-direction:column;overflow:hidden}
  .split.pane-closed .right,.split.pane-closed .gutter{display:none}
  .gutter{flex:0 0 9px;align-self:stretch;position:sticky;top:12px;height:calc(100vh - 24px);
          cursor:col-resize;display:flex;align-items:center;justify-content:center;
          background:transparent;user-select:none;touch-action:none}
  .gutter::before{content:"";width:3px;height:56px;border-radius:2px;background:var(--hair2);transition:background .12s}
  .gutter:hover::before,.gutter.drag::before{background:var(--accent);height:100%}
  body.resizing{cursor:col-resize;user-select:none}
  body.resizing iframe{pointer-events:none}
  .dh-btn{color:var(--muted);cursor:pointer;text-decoration:none;font-size:12px;padding:2px 6px;border:1px solid var(--hair);border-radius:4px}
  .dh-btn:hover{color:var(--bright);border-color:var(--hair2)}
  .pane-tab{position:fixed;right:0;top:45%;z-index:40;writing-mode:vertical-rl;
            background:var(--panel);color:var(--accent);border:1px solid var(--hair2);border-right:0;
            padding:12px 6px;font-size:11px;letter-spacing:.08em;cursor:pointer;display:none}
  .pane-tab:hover{background:var(--accent-dim)}
  /* ── Directory (CON with no name): every contractor, newest first ── */
  .dir-tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 14px;
             background:var(--panel);border:1px solid var(--hair);border-top:0}
  .dir-tools input,.dir-tools select{font:inherit;font-size:12.5px;background:var(--page);color:var(--text);
             border:1px solid var(--hair2);padding:6px 9px;border-radius:5px}
  .dir-tools input{min-width:240px}
  .dir-note{font-size:11px;color:var(--muted);margin-left:auto}
  tr.dir-row{cursor:pointer}
  tr.dir-row td.tw{width:18px;color:var(--muted);padding-right:0}
  tr.dir-row.open td{background:var(--panel-2)}
  tr.dir-row .nvar{font-size:10.5px;color:var(--muted);margin-left:6px;font-weight:400;white-space:nowrap}
  tr.dir-row td.holder{min-width:260px}
  tr.dir-row .open-prof{font-size:10.5px;color:var(--link);margin-left:8px;opacity:0;text-decoration:none}
  tr.dir-row:hover .open-prof{opacity:1}
  tr.dir-sub>td{padding:0 0 10px 30px;background:var(--panel-2)}
  tr.dir-sub table{font-size:12px}
  tr.dir-sub td,tr.dir-sub th{padding:6px 10px}
  .more{display:block;margin:12px auto;font:inherit;font-size:12px;background:var(--panel);color:var(--link);
        border:1px solid var(--hair2);padding:8px 16px;cursor:pointer}
  tbody tr[data-adam]{cursor:pointer}
  tbody tr.sel{background:var(--accent-dim)!important;box-shadow:inset 3px 0 0 var(--accent)}
  .opencue{color:var(--link);font-size:10.5px;margin-left:6px;opacity:0;white-space:nowrap}
  tbody tr:hover .opencue{opacity:1}
  .detail-empty{margin:auto;text-align:center;color:var(--muted);font-size:13px;padding:40px}
  .de-icon{font-size:40px;color:var(--hair2);margin-bottom:14px}
  .detail-head{display:flex;align-items:center;gap:12px;padding:10px 14px;
       border-bottom:1px solid var(--hair);background:#0c1219}
  .dh-adam{color:var(--accent);font-weight:700;font-size:12px;letter-spacing:.04em}
  .dh-close{margin-left:auto;color:var(--muted);cursor:pointer;text-decoration:none;font-size:14px}
  .dh-close:hover{color:var(--hot,#ff5d52)}
  #detail-frame{flex:1;width:100%;border:0;background:var(--page)}
  .detail-missing{margin:auto;text-align:center;padding:40px 30px;max-width:420px}
  .dm-title{color:var(--signal,#e8a13a);font-size:14px;font-weight:700;margin-bottom:10px}
  .dm-sub{color:var(--muted);font-size:12px;line-height:1.6;margin-bottom:20px}
  .dm-btn{display:inline-block;background:var(--accent-dim);color:var(--accent);
       border:1px solid var(--accent);padding:10px 18px;text-decoration:none;
       font-weight:700;font-size:12px;letter-spacing:.04em;text-transform:uppercase}
  .dm-btn:hover{background:var(--accent);color:var(--page)}
  .dm-alt{display:block;margin-top:16px;color:var(--link);font-size:11px;text-decoration:none}
  .hint-cmd{font-size:11px;color:var(--muted)}
  .hint-cmd b{color:var(--accent)}
  @media(max-width:900px){
    .split{flex-direction:column}
    .right{position:static;width:100%;height:70vh;border-top:1px solid var(--hair)}
  }
  .foot b{color:var(--text)}
</style>
</head>
<body>
<link rel="stylesheet" href="godel.css">
<div id="nav"></div>
<script src="nav.js"></script>
<div class="wrap">
  <div class="deskbar">
    <span class="db-title">CONTRACTORS</span>
    <span class="db-sub">ΚΗΜΔΗΣ</span>
    <div class="db-filters">
      <button id="dl" class="btn" disabled>Download CSV</button>
      <button id="dl90" class="btn" title="Συμβάσεις που λήγουν στις επόμενες 90 ημέρες — hit list">⬇ Λήξεις 90ημ</button>
      <span class="hint-cmd">αναζήτηση: <b>CON &lt;όνομα&gt;</b></span>
    </div>
    <div class="db-stats">
      <span><b id="s-rows">0</b> συμβ.</span>
      <span><b id="s-sum">0 €</b></span>
      <span class="db-stamp">__STAMP__</span>
    </div>
    <input id="q" type="search" style="position:absolute;width:1px;height:1px;opacity:0;pointer-events:none" tabindex="-1" aria-hidden="true">
  </div>
  <section id="profile" class="profile" style="display:none">
    <div class="profile-head">
      <div class="profile-name" id="p-name"></div>
      <div class="profile-stats">
        <span><b id="p-contracts">0</b> συμβάσεις</span>
        <span><b id="p-value">0 €</b> συνολική αξία</span>
        <span><b id="p-clients">0</b> διαφορετικοί φορείς</span>
        <span>μ.ό. <b id="p-avg">0 €</b> ανά σύμβαση</span>
      </div>
    </div>
    <div class="profile-lines">
      <div class="profile-line"><span class="p-label">Κυρίως δραστήρια σε:</span> <span id="p-topsvc" class="p-value">—</span></div>
      <div class="profile-line"><span class="p-label">Τελευταία υπογραφή:</span> <span id="p-latest" class="p-value">—</span></div>
      <div class="profile-line hot"><span class="p-label">Λήγουν στους επόμενους 6 μήνες:</span> <span id="p-expiring" class="p-value">—</span></div>
    </div>
    <div class="profile-tools">
      <a class="dh-btn" id="to-dir" title="Πίσω στον κατάλογο όλων των αναδόχων">← Όλοι οι ανάδοχοι</a>
      <span class="p-label">Ομαδοποίηση:</span>
      <div class="seg">
        <button data-grp="none" aria-pressed="true">Καμία</button>
        <button data-grp="service" aria-pressed="false">Ανά υπηρεσία</button>
        <button data-grp="org" aria-pressed="false">Ανά οργανισμό</button>
      </div>
    </div>
  </section>
  <div class="split pane-closed" id="split">
    <div class="left">
      <section id="dir" style="display:none">
        <div class="dir-tools">
          <span class="p-label">Όλοι οι ανάδοχοι</span>
          <input id="dirq" type="text" placeholder="φίλτρο ονόματος ή ΑΦΜ…" autocomplete="off">
          <select id="dirsvc"><option value="">Όλες οι υπηρεσίες</option></select>
          <span class="dir-note" id="dirnote"></span>
        </div>
        <main class="list">
          <table id="dtbl">
            <thead><tr>
              <th style="width:18px"></th>
              <th data-dk="name">Ανάδοχος <span class="arr"></span></th>
              <th data-dk="n">Συμβάσεις <span class="arr"></span></th>
              <th data-dk="sum">Συνολική αξία <span class="arr"></span></th>
              <th data-dk="last">Τελευταία σύμβαση <span class="arr"></span></th>
              <th data-dk="first">Πρώτη σύμβαση <span class="arr"></span></th>
              <th>Κύριες υπηρεσίες</th>
            </tr></thead>
            <tbody id="dbody"></tbody>
          </table>
          <button class="more" id="dmore" style="display:none"></button>
        </main>
      </section>
      <main class="list" id="clist">
        <table id="tbl">
          <thead><tr>
            <th data-k="holder">Ανάδοχος <span class="arr"></span></th>
            <th data-k="org">Οργανισμός <span class="arr"></span></th>
            <th data-k="service">Υπηρεσία <span class="arr"></span></th>
            <th data-k="value">Αξία <span class="arr"></span></th>
            <th data-k="signed">Υπογραφή <span class="arr"></span></th>
            <th data-k="end">Λήγει <span class="arr"></span></th>
          </tr></thead>
          <tbody id="body"></tbody>
        </table>
        <div class="empty" id="empty" style="display:none">Χρησιμοποίησε το command bar: <b>CON &lt;όνομα&gt;</b></div>
      </main>
    </div>
    <div class="gutter" id="gutter" title="Σύρε για αλλαγή πλάτους · διπλό κλικ: επαναφορά"></div>
    <div class="right" id="detail">
      <div class="detail-empty" id="detail-empty">
        <div class="de-icon">◧</div>
        <div>Κλικ σε σύμβαση αριστερά<br>για το πλήρες κείμενο εδώ.</div>
      </div>
      <div class="detail-head" id="detail-head" style="display:none">
        <span class="dh-adam" id="dh-adam"></span>
        <span style="margin-left:auto;display:flex;gap:6px">
          <a class="dh-btn" id="dh-narrow" title="Στενότερο">⇥</a>
          <a class="dh-btn" id="dh-wide" title="Φαρδύτερο">⇤</a>
          <a class="dh-close" id="dh-close" title="Κλείσιμο (Esc)" style="margin-left:4px">✕</a>
        </span>
      </div>
      <iframe id="detail-frame" style="display:none"></iframe>
      <div class="detail-missing" id="detail-missing" style="display:none">
        <div class="dm-title">Το κείμενο δεν έχει δημιουργηθεί ακόμα</div>
        <div class="dm-sub">Τρέξε το Contract Reader για αυτό το ΑΔΑΜ (μία φορά), και μετά ανοίγει εδώ αμέσως.</div>
        <a class="dm-btn" id="dm-btn" target="_blank" rel="noopener">▶ Δημιουργία κειμένου</a>
        <a class="dm-alt" id="dm-alt" target="_blank" rel="noopener">ή άνοιξε το πρωτότυπο PDF ↗</a>
      </div>
    </div>
  </div>
</div>
<div class="pane-tab" id="pane-tab" title="Άνοιγμα κειμένου σύμβασης">◧ ΚΕΙΜΕΝΟ</div>
<p class="foot">
  Πηγή: <b>data/contracts.jsonl</b> (η μνήμη του συστήματος, ανανεώνεται 2×/ημέρα από τον ingester).
  Το CSV εξάγει ό,τι φαίνεται στην οθόνη με τα φίλτρα σου. Ανοίγει σε Excel — για ελληνικά χρησιμοποιεί UTF-8 με BOM.
</p>
<script>
const ROWS = __DATA__;
const HAS_TEXT = new Set(__TEXTS__);
const qEl=document.getElementById('q'), body=document.getElementById('body'),
      empty=document.getElementById('empty'), dl=document.getElementById('dl');
const profile=document.getElementById('profile');
const money=n=>new Intl.NumberFormat('el-GR',{maximumFractionDigits:0}).format(n||0)+' €';
const dmy=s=>s?s.split('-').reverse().join('/'):'';
const TODAY = new Date().toISOString().slice(0,10);
const SIX_MO = (()=>{const d=new Date();d.setMonth(d.getMonth()+6);return d.toISOString().slice(0,10);})();
let sortKey='signed', sortDir=-1, current=[], grpMode='none';

let profG=null;            // contractor opened from the directory (ΑΦΜ group)
function filtered(){
  if(profG) return ROWS.filter(r=>r.g===profG);
  const q=qEl.value.trim().toLowerCase();
  if(!q) return [];
  return dedupRepublications(ROWS.filter(r=>(r.holder||'').toLowerCase().includes(q)));
}

// Public bodies sometimes republish the SAME contract to ΚΗΜΔΗΣ with a fresh
// ΑΔΑΜ — typically to correct a typo, tax number, or attachment. Commercially
// it is ONE contract, but the ingester (correctly) sees two records because
// the ΑΔΑΜ differs. Collapse them here on the read side, keeping the newest
// ΑΔΑΜ (the corrected version). Match key: holder + org + value + signed + end.
// All five fields must agree — tight enough that genuine separate contracts
// (even between the same parties in the same week) don't collapse.
function dedupRepublications(rows){
  const groups = new Map();
  rows.forEach(r=>{
    const k = [r.holder||'', r.org||'', r.value||0, r.signed||'', r.end||''].join('|');
    (groups.get(k) || groups.set(k, []).get(k)).push(r);
  });
  const kept = [];
  groups.forEach(g=>{
    if(g.length === 1){ kept.push(g[0]); return; }
    // Multiple with identical business fingerprint → keep newest ΑΔΑΜ.
    // ΚΗΜΔΗΣ ΑΔΑΜ sort lexicographically in publication order, so max wins.
    g.sort((a,b)=>(a.adam||'').localeCompare(b.adam||''));
    kept.push(g[g.length-1]);
  });
  return kept;
}

function rowHTML(r){
  const amend = r.amendment
    ? '<span class="tag-amend" title="'+(r.subject||'').replace(/"/g,'&quot;')+'">ΠΑΡΑΤΑΣΗ / ΤΡΟΠΟΠΟΙΗΣΗ</span>'
    : '';
  const sc = r.subject_check || 'unverified';
  const chk = sc==='mismatch'
    ? '<span class="tag-chk tag-bad" title="'+(r.subject||'').replace(/"/g,'&quot;')+'">⚠ τίτλος αντίθετος</span>'
    : (sc==='unverified'
        ? '<span class="tag-chk tag-warn" title="Ο τίτλος δεν επιβεβαιώνει την υπηρεσία — έλεγξε τη σύμβαση">⚠ προς επιβεβαίωση</span>'
        : '');
  return '<tr'+(r.amendment?' class="is-amend"':'')+' data-adam="'+(r.adam||'')+'">'+
    '<td class="holder">'+(r.holder||'')+'</td>'+
    '<td class="org">'+(r.org||'')+(r.region?' <span class="date">· '+r.region+'</span>':'')+'</td>'+
    '<td>'+(r.service?'<span class="service">'+r.service+'</span>':'')+amend+chk+'</td>'+
    '<td class="value">'+money(r.value)+'</td>'+
    '<td class="date">'+dmy(r.signed)+'</td>'+
    '<td class="date">'+dmy(r.end)+(r.adam?' <span class="opencue">κείμενο →</span>':'')+'</td>'+
  '</tr>';
}

function renderProfile(rows){
  if(!rows.length){ profile.style.display='none'; return; }
  // Dominant holder name (there may be minor spelling variants — pick the most common)
  const nameCount={};
  rows.forEach(r=>{ const n=r.holder||''; nameCount[n]=(nameCount[n]||0)+1; });
  const topName = Object.keys(nameCount).sort((a,b)=>nameCount[b]-nameCount[a])[0];

  const totalVal = rows.reduce((s,r)=>s+(r.value||0),0);
  const clients  = new Set(rows.map(r=>r.org).filter(Boolean)).size;
  const avg      = rows.length ? totalVal/rows.length : 0;

  // Top service
  const svcCount={};
  rows.forEach(r=>{ if(r.service){ svcCount[r.service]=(svcCount[r.service]||0)+1; }});
  const svcRanked = Object.entries(svcCount).sort((a,b)=>b[1]-a[1]);
  const topSvcText = svcRanked.length
    ? svcRanked.slice(0,3).map(([s,n])=>s+' ('+n+')').join(' · ')
    : '—';

  // Latest signing
  const dated = rows.filter(r=>r.signed).sort((a,b)=>b.signed.localeCompare(a.signed));
  const latest = dated[0];
  const latestText = latest
    ? dmy(latest.signed)+' — '+(latest.org||'—')
    : '—';

  // Expiring in the next 6 months
  const expiring = rows.filter(r=>r.end && r.end>=TODAY && r.end<=SIX_MO)
                       .sort((a,b)=>a.end.localeCompare(b.end));
  const expText = expiring.length
    ? expiring.length+' — από '+dmy(expiring[0].end)+' ('+(expiring[0].org||'—')+')'
    : 'καμία';

  document.getElementById('p-name').textContent      = topName;
  document.getElementById('p-contracts').textContent = rows.length;
  document.getElementById('p-value').textContent     = money(totalVal);
  document.getElementById('p-clients').textContent   = clients;
  document.getElementById('p-avg').textContent       = money(avg);
  document.getElementById('p-topsvc').textContent    = topSvcText;
  document.getElementById('p-latest').textContent    = latestText;
  document.getElementById('p-expiring').textContent  = expText;
  profile.style.display='block';
}

function renderGrouped(rows){
  // Group rows by the chosen key, preserving current sort inside each group.
  const key = grpMode==='service' ? 'service' : 'org';
  const groups = {};
  rows.forEach(r=>{
    const k = r[key] || '(χωρίς τιμή)';
    (groups[k] = groups[k] || []).push(r);
  });
  // Sort groups by size, biggest first
  const ordered = Object.entries(groups).sort((a,b)=>b[1].length-a[1].length);
  return ordered.map(([g, gRows])=>{
    const gVal = gRows.reduce((s,r)=>s+(r.value||0),0);
    return '<tr class="group-head"><td colspan="7">'+g+
           ' <span class="g-count">'+gRows.length+' συμβάσεις · '+money(gVal)+'</span></td></tr>'+
           gRows.map(rowHTML).join('');
  }).join('');
}

function render(){
  const dirMode = !profG && !qEl.value.trim();
  document.getElementById('dir').style.display = dirMode ? 'block' : 'none';
  document.getElementById('clist').style.display = dirMode ? 'none' : 'block';
  if(dirMode){ profile.style.display='none'; current=[]; renderDir(); return; }
  current = filtered().slice();
  current.sort((a,b)=>{
    const x=a[sortKey]||'', y=b[sortKey]||'';
    if(sortKey==='value') return (x-y)*sortDir;
    return String(x).localeCompare(String(y),'el')*sortDir;
  });
  renderProfile(current);
  body.innerHTML = grpMode==='none'
    ? current.slice(0,2000).map(rowHTML).join('')
    : renderGrouped(current.slice(0,2000));
  const showing = qEl.value.trim().length > 0;
  empty.style.display = (!showing || current.length===0) ? 'block' : 'none';
  empty.textContent = !showing ? 'Γράψε όνομα αναδόχου παραπάνω.'
                       : (current.length===0 ? 'Κανένας ανάδοχος δεν ταιριάζει.' : '');
  document.getElementById('s-rows').textContent = current.length;
  document.getElementById('s-sum').textContent = money(current.reduce((s,r)=>s+(r.value||0),0));
  dl.disabled = current.length===0;
}
qEl.addEventListener('input', ()=>{ profG=null; render(); });

// ── Directory: CON with no name → every contractor, most recent first ─────
// One row per contractor (same ΑΦΜ = same contractor, whatever the spelling).
// Click a row: all its contracts inline, newest → oldest (all the way back).
let dirSort='last', dirDir=-1, dirShow=300, dirOpen=new Set();
const dirq=document.getElementById('dirq'), dirsvc=document.getElementById('dirsvc'),
      dbody=document.getElementById('dbody'), dmore=document.getElementById('dmore');
[...new Set(ROWS.map(r=>r.service).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'el'))
  .forEach(v=>{ const o=document.createElement('option'); o.value=o.textContent=v; dirsvc.appendChild(o); });
const fold=t=>(t||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
function groupsFor(svc){
  const m=new Map();
  for(const r of ROWS){                       // ROWS are newest first
    if(svc && r.service!==svc) continue;
    let g=m.get(r.g);
    if(!g){ g={g:r.g,rows:[],names:{},sum:0,svc:{}}; m.set(r.g,g); }
    g.rows.push(r); g.sum+=r.value||0;
    g.names[r.holder]=(g.names[r.holder]||0)+1;
    if(r.service) g.svc[r.service]=(g.svc[r.service]||0)+1;
  }
  const out=[];
  m.forEach(g=>{
    const nm=Object.entries(g.names).sort((a,b)=>b[1]-a[1]);
    g.name=nm[0][0]; g.variants=nm.map(x=>x[0]);
    g.n=g.rows.length; g.lastR=g.rows[0]; g.firstR=g.rows[g.rows.length-1];
    g.last=g.lastR.signed||''; g.first=g.firstR.signed||'';
    g.key=fold(g.variants.join(' '))+' '+(g.g[0]==='v'?g.g.slice(1):'');
    out.push(g);
  });
  return out;
}
let dirCache={svc:null,groups:null};
function renderDir(){
  const svc=dirsvc.value;
  if(dirCache.svc!==svc || !dirCache.groups){ dirCache={svc, groups:groupsFor(svc)}; }
  const f=fold(dirq.value.trim());
  let gs=dirCache.groups.filter(g=>!f || g.key.includes(f));
  gs.sort((a,b)=>{
    const x=a[dirSort], y=b[dirSort];
    if(typeof x==='number') return (x-y)*dirDir;
    return String(x).localeCompare(String(y),'el')*dirDir;
  });
  const shown=gs.slice(0,dirShow);
  dbody.innerHTML=shown.map(g=>{
    const open=dirOpen.has(g.g);
    const top=Object.entries(g.svc).sort((a,b)=>b[1]-a[1]).slice(0,2).map(x=>x[0]).join(' · ');
    const nv=g.variants.length>1?'<span class="nvar" title="'+g.variants.join(' | ').replace(/"/g,'&quot;')+'">+'+(g.variants.length-1)+' γραφές ονόματος</span>':'';
    let h='<tr class="dir-row'+(open?' open':'')+'" data-g="'+g.g.replace(/"/g,'&quot;')+'">'+
      '<td class="tw">'+(open?'▾':'▸')+'</td>'+
      '<td class="holder">'+g.name+nv+'<a class="open-prof" data-prof="1">προφίλ →</a></td>'+
      '<td class="value" style="color:var(--text)">'+g.n+'</td>'+
      '<td class="value">'+money(g.sum)+'</td>'+
      '<td class="date">'+dmy(g.last)+' <span class="org">· '+(g.lastR.org||'')+'</span></td>'+
      '<td class="date">'+dmy(g.first)+'</td>'+
      '<td><span class="date">'+top+'</span></td></tr>';
    if(open){
      h+='<tr class="dir-sub"><td colspan="7"><table><thead><tr><th>Οργανισμός</th><th>Υπηρεσία</th><th>Αξία</th><th>Υπογραφή</th><th>Λήγει</th></tr></thead><tbody>'+
        g.rows.map(r=>'<tr data-adam="'+(r.adam||'')+'"><td class="org">'+(r.org||'')+(r.region?' <span class="date">· '+r.region+'</span>':'')+'</td>'+
          '<td>'+(r.service?'<span class="service">'+r.service+'</span>':'')+'</td>'+
          '<td class="value">'+money(r.value)+'</td><td class="date">'+dmy(r.signed)+'</td>'+
          '<td class="date">'+dmy(r.end)+(r.adam?' <span class="opencue">κείμενο →</span>':'')+'</td></tr>').join('')+
        '</tbody></table></td></tr>';
    }
    return h;
  }).join('');
  dmore.style.display = gs.length>dirShow ? 'block' : 'none';
  dmore.textContent = 'Εμφάνιση περισσότερων ('+Math.min(500,gs.length-dirShow)+' από '+(gs.length-dirShow)+' ακόμα)';
  document.getElementById('dirnote').textContent = gs.length.toLocaleString('el-GR')+' ανάδοχοι · κλικ για όλες τις συμβάσεις τους, από την πιο πρόσφατη ως την πιο παλιά';
  const nC=gs.reduce((s,g)=>s+g.n,0);
  document.getElementById('s-rows').textContent = nC;
  document.getElementById('s-sum').textContent = money(gs.reduce((s,g)=>s+g.sum,0));
  dl.disabled = gs.length===0;
  document.querySelectorAll('th[data-dk] .arr').forEach(a=>a.textContent='');
  const th=document.querySelector('th[data-dk="'+dirSort+'"] .arr'); if(th) th.textContent=dirDir<0?'↓':'↑';
  dirVisible=gs;
}
let dirVisible=[];
dirq.addEventListener('input', ()=>{ dirShow=300; renderDir(); });
dirsvc.addEventListener('change', ()=>{ dirShow=300; dirOpen.clear(); renderDir(); });
dmore.addEventListener('click', ()=>{ dirShow+=500; renderDir(); });
document.querySelectorAll('th[data-dk]').forEach(th=>th.addEventListener('click',()=>{
  const k=th.dataset.dk;
  if(dirSort===k) dirDir=-dirDir; else { dirSort=k; dirDir = k==='name' ? 1 : -1; }
  renderDir();
}));
function openProfile(gk){
  const g=dirCache.groups.find(x=>x.g===gk) || groupsFor('').find(x=>x.g===gk);
  profG=gk; qEl.value=g?g.name:'';
  window.scrollTo({top:0}); render();
}
document.getElementById('to-dir').addEventListener('click', ()=>{ profG=null; qEl.value=''; render(); });
dbody.addEventListener('click', (e)=>{
  const c=e.target.closest('tr[data-adam]');
  if(c){ openContract(c); return; }
  const row=e.target.closest('tr.dir-row'); if(!row) return;
  const gk=row.dataset.g;
  if(e.target.closest('[data-prof]')){ openProfile(gk); return; }
  dirOpen.has(gk) ? dirOpen.delete(gk) : dirOpen.add(gk);
  renderDir();
});

// ── Split-view: click a row → open its contract text on the right ─────────
const REPO_ACTIONS="https://github.com/delta-primecs/tender-monitor/actions/workflows/contract_reader.yml";
const KHMDHS_PDF="https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/";
let selRow=null;
const split=document.getElementById('split'), gutter=document.getElementById('gutter'),
      paneTab=document.getElementById('pane-tab'), PANE_KEY='tr_con_pane_w';
function setPaneW(px){
  const w=Math.max(280, Math.min(px, window.innerWidth*0.8));
  split.style.setProperty('--pane-w', w+'px');
  try{ localStorage.setItem(PANE_KEY, String(Math.round(w))); }catch(e){}
}
try{ const w=+localStorage.getItem(PANE_KEY); if(w) split.style.setProperty('--pane-w', w+'px'); }catch(e){}
function paneOpen(){ split.classList.remove('pane-closed'); paneTab.style.display='none'; }
function paneClose(){ split.classList.add('pane-closed'); paneTab.style.display = selRow ? 'block' : 'none'; }
gutter.addEventListener('pointerdown', (e)=>{
  e.preventDefault(); gutter.setPointerCapture(e.pointerId);
  gutter.classList.add('drag'); document.body.classList.add('resizing');
  const right=split.getBoundingClientRect().right;
  const move=ev=>setPaneW(right-ev.clientX);
  const up=()=>{ gutter.classList.remove('drag'); document.body.classList.remove('resizing');
                 gutter.removeEventListener('pointermove',move); gutter.removeEventListener('pointerup',up); };
  gutter.addEventListener('pointermove',move); gutter.addEventListener('pointerup',up);
});
gutter.addEventListener('dblclick', ()=>{ split.style.removeProperty('--pane-w'); try{localStorage.removeItem(PANE_KEY);}catch(e){} });
const curW=()=>document.getElementById('detail').getBoundingClientRect().width;
document.getElementById('dh-narrow').addEventListener('click', ()=>setPaneW(curW()-window.innerWidth*0.12));
document.getElementById('dh-wide').addEventListener('click', ()=>setPaneW(curW()+window.innerWidth*0.12));
paneTab.addEventListener('click', paneOpen);
document.addEventListener('keydown', (e)=>{
  if(e.key==='Escape' && !split.classList.contains('pane-closed') &&
     !/INPUT|TEXTAREA|SELECT/.test((e.target.tagName||''))) paneClose();
});
body.addEventListener('click', (e)=>{
  const tr=e.target.closest('tr[data-adam]');
  if(tr) openContract(tr);
});
function openContract(tr){
  const adam=tr.getAttribute('data-adam');
  if(!adam) return;
  if(selRow) selRow.classList.remove('sel');
  tr.classList.add('sel'); selRow=tr;
  const deEmpty=document.getElementById('detail-empty'),
        deHead=document.getElementById('detail-head'),
        deFrame=document.getElementById('detail-frame'),
        deMiss=document.getElementById('detail-missing');
  deEmpty.style.display='none';
  paneOpen();
  const url='contracts/'+adam+'.html';
  deHead.style.display='flex';
  document.getElementById('dh-adam').textContent=adam;
  if(HAS_TEXT.has(adam)){
    deFrame.style.display='block'; deMiss.style.display='none'; deFrame.src=url;
  } else { deFrame.removeAttribute('src'); showMiss(); }
  function showMiss(){
    deHead.style.display='flex';
    document.getElementById('dh-adam').textContent=adam;
    deFrame.style.display='none';
    deMiss.style.display='flex'; deMiss.style.flexDirection='column';
    document.getElementById('dm-btn').href=REPO_ACTIONS;
    document.getElementById('dm-alt').href=KHMDHS_PDF+adam;
  }
}
document.getElementById('dh-close').addEventListener('click', ()=>{
  document.getElementById('detail-head').style.display='none';
  document.getElementById('detail-frame').style.display='none';
  document.getElementById('detail-missing').style.display='none';
  document.getElementById('detail-empty').style.display='flex';
  if(selRow){selRow.classList.remove('sel');selRow=null;}
  paneClose();
});
document.querySelectorAll('[data-grp]').forEach(b=>b.addEventListener('click',()=>{
  grpMode = b.dataset.grp;
  document.querySelectorAll('[data-grp]').forEach(x=>x.setAttribute('aria-pressed', x===b));
  render();
}));
document.querySelectorAll('th[data-k]').forEach(th=>th.addEventListener('click',()=>{
  const k=th.dataset.k;
  if(sortKey===k) sortDir=-sortDir; else { sortKey=k; sortDir = (k==='value'||k==='signed'||k==='end') ? -1 : 1; }
  render();
}));

// CSV export — UTF-8 with BOM so Excel reads Greek correctly.
function csvField(v){
  const s = v==null ? '' : String(v);
  return /[",;\n]/.test(s) ? '"'+s.replace(/"/g,'""')+'"' : s;
}
dl.addEventListener('click', ()=>{
  if(!current.length && dirVisible.length){
    const L=[['Ανάδοχος','ΑΦΜ','Συμβάσεις','Συνολική αξία (€)','Τελευταία σύμβαση','Τελευταίος φορέας','Πρώτη σύμβαση','Γραφές ονόματος'].join(';')];
    dirVisible.forEach(g=>L.push([g.name, g.g[0]==='v'?g.g.slice(1):'', g.n, Math.round(g.sum), dmy(g.last), g.lastR.org, dmy(g.first), g.variants.join(' | ')].map(csvField).join(';')));
    const b=new Blob(['\ufeff'+L.join('\n')],{type:'text/csv;charset=utf-8'}), a=document.createElement('a');
    a.href=URL.createObjectURL(b); a.download='anadoxoi_'+TODAY+'.csv'; document.body.appendChild(a); a.click(); a.remove();
    return;
  }
  if(!current.length) return;
  const header = ['Ανάδοχος','Οργανισμός','Περιοχή','Υπηρεσία','Αξία (€)','Υπογραφή','Λήγει','ΑΔΑΜ','Σύμβαση'];
  const lines = [header.join(';')];
  current.forEach(r=>{
    lines.push([
      r.holder, r.org, r.region, r.service, r.value,
      dmy(r.signed), dmy(r.end), r.adam,
      r.adam ? 'https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+r.adam : ''
    ].map(csvField).join(';'));
  });
  const blob = new Blob(['\ufeff'+lines.join('\n')], {type:'text/csv;charset=utf-8'});
  const a = document.createElement('a');
  const name = (qEl.value.trim() || 'contractors').replace(/[^\p{L}\p{N}._-]+/gu,'_').slice(0,60);
  a.href = URL.createObjectURL(blob);
  a.download = 'contractors_'+name+'.csv';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href), 2000);
});

// Hit-list export: ALL contracts across ALL contractors expiring in the next
// 90 days, regardless of what's in the search box. This is the "who's ripe
// to displace" list — one row per contract, sorted by soonest end date.
document.getElementById('dl90').addEventListener('click', ()=>{
  // Compute +90 day window (today inclusive → today+90 inclusive)
  const today = TODAY;
  const in90 = (()=>{ const d=new Date(); d.setDate(d.getDate()+90); return d.toISOString().slice(0,10); })();
  // Filter: end date exists, is today or later, and within window.
  // Apply the same dedup pass we use elsewhere so republications don't inflate.
  const all = dedupRepublications(ROWS.filter(r =>
    r.end && r.end >= today && r.end <= in90
  ));
  if(!all.length){
    alert('Καμία σύμβαση δεν λήγει στις επόμενες 90 ημέρες.');
    return;
  }
  // Soonest expiring at the top — that's the call order
  all.sort((a,b)=>(a.end||'').localeCompare(b.end||''));
  // Compute days-until-end for the sales team's convenience
  const daysUntil = (endStr)=>{
    const [y,m,d]=endStr.split('-').map(Number);
    const end=new Date(Date.UTC(y,m-1,d));
    const now=new Date(TODAY);
    return Math.round((end - now)/86400000);
  };
  const header = ['Λήγει σε (ημ.)','Λήγει','Ανάδοχος','Οργανισμός','Περιοχή','Υπηρεσία','Αξία (€)','Υπογραφή','ΑΔΑΜ','Σύμβαση'];
  const lines = [header.join(';')];
  all.forEach(r=>{
    lines.push([
      daysUntil(r.end),
      dmy(r.end),
      r.holder, r.org, r.region, r.service, r.value,
      dmy(r.signed), r.adam,
      r.adam ? 'https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract/attachment/'+r.adam : ''
    ].map(csvField).join(';'));
  });
  const blob = new Blob(['\ufeff'+lines.join('\n')], {type:'text/csv;charset=utf-8'});
  const a = document.createElement('a');
  // filename includes today's date for versioning
  a.href = URL.createObjectURL(blob);
  a.download = 'hitlist_lixeis_90d_'+today+'.csv';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href), 2000);
});

render();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
