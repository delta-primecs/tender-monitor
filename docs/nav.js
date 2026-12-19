/* Shared nav + Gödel keyboard navigation — the ONE place this lives.
   Loads on every page. Add/rename a tab here; no page rebuilds needed. */
(function () {
  const TABS = [
    { key: "1", href: "index.html",       label: "Open tenders",     code: "OPEN" },
    { key: "2", href: "expiry.html",      label: "Expiry radar",     code: "EXP"  },
    { key: "3", href: "orgs.html",         label: "Orgs · φορείς",     code: "ORGS" },
    { key: "4", href: "regulation.html",  label: "Regulatory radar", code: "REG"  },
    { key: "5", href: "contractors.html", label: "Contractors",      code: "CON"  },
    { key: "6", href: "news.html",        label: "NEWS",              code: "NEWS" },
    { key: "7", href: "chat.html",         label: "Chat",              code: "CHAT" },
  ];

  // Φάκελος φορέα (Gödel DES/HDS/ERN-style). "ORG ωρωπου | εσωτερικος ελεγχος"
  const ORG_VIEWS = { ORG: "des", DES: "des", INC: "inc", NEXT: "next", HIST: "hist" };
  const ORG_LABEL = { des: "Φάκελος φορέα", inc: "Ποιος κρατά τον φορέα", next: "Τι θα προκηρύξει", hist: "Ιστορικό φορέα" };
  function orgCmd(head, term) {
    // ACC = the retired Account Map habit: "ACC DPO" (who has it) / "ACC ναουσα"
    if (head === "ACC") {
      return { href: "orgs.html" + (term ? "?acc=" + encodeURIComponent(term) : ""),
               label: "Orgs (πρώην Account Map)" + (term ? ' · "' + term + '"' : ""),
               code: "ACC" + (term ? " " + term : " <φορέας | υπηρεσία>") };
    }
    // CHG = the retired What changed page (19/12/2026): renewals now live in Expiry radar
    if (head === "CHG") {
      return { href: "expiry.html" + (term ? "?q=" + encodeURIComponent(term) : ""),
               label: "Expiry radar (πρώην What changed)" + (term ? ' · "' + term + '"' : ""),
               code: "CHG" + (term ? " " + term : "") };
    }
    const v = ORG_VIEWS[head];
    if (!v) return null;
    const href = "orgs.html" + (term ? "?view=" + v + "&q=" + encodeURIComponent(term) : "");
    return { href, label: ORG_LABEL[v] + (term ? ' · "' + term + '"' : ""), code: head + (term ? " " + term : " <φορέας>") };
  }

  const here = () => (location.pathname.split("/").pop() || "index.html").toLowerCase();

  // ── Theme (per page) — applied immediately, before anything else renders ──
  const THEMES = ["godel", "soft", "paper"];
  const THEME_LABEL = { godel: "◐ Gödel", soft: "◑ Soft", paper: "○ Paper" };
  const themeKey = () => "tr_theme:" + (here().replace(/\.html$/, "") || "index");
  function applyTheme(t) {
    if (t === "godel" || !THEMES.includes(t)) document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", t);
  }
  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") || "godel";
  }
  try { applyTheme(localStorage.getItem(themeKey()) || "godel"); } catch (e) {}

  // ── Διαύγεια: free-text search opened in a SEPARATE window ───────────────
  // Type "DIAV <όροι>" (also ΔΙΑΥΓΕΙΑ / DY) in the command bar and our own
  // Διαύγεια results page opens in its own window, showing the decisions for
  // those words — e.g.  DIAV οικονομικές καταστάσεις λιμενικό ταμείο σκάλας ωρωπού.
  // It calls /api/diavgeia (server-side proxy to the Διαύγεια OpenData API),
  // because the Διαύγεια website itself does NOT run a free-text search from a
  // deep link. Our page always works and renders the results in Gödel style.
  const DIAV_CODES = ["DIAV", "DIAVGEIA", "ΔΙΑΥΓΕΙΑ", "DY"];
  // Accent-proof: "διαύγεια" (with tonos) upper-cases to "ΔΙΑΎΓΕΙΑ", so strip
  // diacritics before matching the command codes.
  function deAccent(s) {
    return (s || "").toUpperCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }
  function isDiavHead(s) { return DIAV_CODES.includes(deAccent(s)); }
  function openDiavgeia(term) {
    const url = "diavgeia.html" + (term ? "?q=" + encodeURIComponent(term) : "");
    // One named Διαύγεια window reused across searches. A reused window is not
    // reliably re-navigated by window.open alone, so we force it to the new URL
    // (and focus it) — otherwise it keeps showing the previous search.
    const w = window.open(url, "tr_diavgeia",
      "width=1180,height=940,left=90,top=40,scrollbars=yes,resizable=yes");
    if (w) { try { w.location.href = url; w.focus(); } catch (e) {} }
  }
  // If v is a Διαύγεια command, return its term ("" when no term); else null.
  function externalTerm(v) {
    const parts = (v || "").trim().split(/\s+/);
    if (!parts.length || !parts[0]) return null;
    if (isDiavHead(parts[0])) return parts.slice(1).join(" ").trim();
    return null;
  }
  function clearTop() {
    const i = document.getElementById("tcinput");
    if (i) i.value = "";
    const l = document.getElementById("tclist");
    if (l) l.innerHTML = "";
  }

  function renderNav() {
    const slot = document.getElementById("nav");
    if (!slot) return;
    // Inject the permanent command bar ABOVE the nav, once.
    ensureTopCmd();
    const cur = here();
    const active = TABS.find(t => t.href.toLowerCase() === cur) || TABS[0];
    // Slim location indicator — the command bar is the navigator now.
    slot.className = "nav navslim";
    slot.innerHTML =
      `<span class="nav-here"><span class="kbd">${active.key}</span>${active.label}</span>` +
      `<span class="nav-hint">πληκτρολόγησε παραπάνω για μετάβαση · ? για βοήθεια</span>`;
  }

  // ── Permanent top command bar (always visible, like Gödel) ───────────────
  function ensureTopCmd() {
    if (document.getElementById("topcmd")) return;
    const nav = document.getElementById("nav");
    if (!nav) return;
    const bar = document.createElement("div");
    bar.id = "topcmd";
    bar.innerHTML =
      '<div class="tc-row">' +
      '<span class="tc-prompt">&gt;</span>' +
      '<input id="tcinput" autocomplete="off" spellcheck="false" ' +
      'placeholder="π.χ.  CON kps   ·   ORG ναουσα   ·   REG 4795   ·   DIAV οικονομικές καταστάσεις λιμενικό ταμείο">' +
      '<button id="densbtn" class="tc-dens" title="Πυκνότητα εμφάνισης">◧ Πυκνότητα</button>' +
      '<button id="themebtn" class="tc-theme" title="Θέμα για ΑΥΤΗ τη σελίδα (Gödel → Soft → Paper)">◐ Gödel</button>' +
      '<span class="tc-hint">` για άνοιγμα · &lt;TAB&gt; &lt;όρος&gt; · CON EXP REG OPEN NEWS ORGS · ORG/INC/NEXT &lt;φορέας&gt; · DIAV ↗</span>' +
      '</div>' +
      '<div class="tc-list" id="tclist"></div>';
    nav.parentNode.insertBefore(bar, nav);

    // Density toggle — cycles comfortable → compact → dense, remembered.
    const DENS = ["comfortable", "compact", "dense"];
    const DENS_LABEL = { comfortable: "◧ Άνετο", compact: "▤ Συμπαγές", dense: "▦ Πυκνό" };
    function applyDensity(d) {
      document.documentElement.setAttribute("data-density", d);
      const b = document.getElementById("densbtn");
      if (b) b.textContent = DENS_LABEL[d] || DENS_LABEL.comfortable;
      try { localStorage.setItem("tr_density", d); } catch (e) {}
    }
    let curDens = "comfortable";
    try { curDens = localStorage.getItem("tr_density") || "comfortable"; } catch (e) {}
    applyDensity(curDens);
    const db = document.getElementById("densbtn");
    if (db) db.addEventListener("click", (e) => {
      e.preventDefault();
      const i = DENS.indexOf(document.documentElement.getAttribute("data-density") || "comfortable");
      applyDensity(DENS[(i + 1) % DENS.length]);
    });

    // Theme toggle — Gödel → Soft → Paper, remembered PER PAGE, so e.g. Orgs
    // can be Paper while Open Tenders stays Gödel. (applyTheme also runs at
    // the very top of this file to avoid a dark flash on load.)
    const tb = document.getElementById("themebtn");
    if (tb) {
      tb.textContent = THEME_LABEL[currentTheme()];
      tb.addEventListener("click", (e) => {
        e.preventDefault();
        const i = THEMES.indexOf(currentTheme());
        const next = THEMES[(i + 1) % THEMES.length];
        applyTheme(next);
        try { localStorage.setItem(themeKey(), next); } catch (err) {}
        tb.textContent = THEME_LABEL[next];
      });
    }

    const input = document.getElementById("tcinput");
    input.addEventListener("input", () => renderTopSuggestions(input.value.trim()));
    input.addEventListener("focus", () => renderTopSuggestions(input.value.trim()));
    input.addEventListener("blur", () => {
      // delay so a click on a suggestion still registers
      setTimeout(() => { const l = document.getElementById("tclist"); if (l) l.innerHTML = ""; }, 150);
    });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { input.value = ""; document.getElementById("tclist").innerHTML = ""; input.blur(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); moveTopSel(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); moveTopSel(-1); }
      else if (e.key === "Enter") { runTopSelected(input.value.trim()); }
    });
  }

  let topSug = [], topSel = 0;

  function computeSug(v) {
    const parts = v.trim().split(/\s+/);
    const head = (parts[0] || "").toUpperCase();
    const term = parts.slice(1).join(" ").trim();
    const out = [];

    // Διαύγεια — external portal search in a separate window
    if (isDiavHead(head)) {
      out.push({ type: "ext",
        label: "Διαύγεια" + (term ? ' · "' + term + '"' : " — αναζήτηση στο portal"),
        code: "ΔΙΑΥΓΕΙΑ ↗", term: term });
      return out;
    }

    const oc = orgCmd(head, term);
    if (oc) { out.push({ type: "go", label: oc.label, code: oc.code, key: "3", href: oc.href }); return out; }

    const exact = TABS.find(t => t.code === head);
    if (exact) {
      // Recognized tab code first → show the resolved action
      out.push({
        type: "go",
        label: exact.label + (term ? ' · φίλτρο: "' + term + '"' : ""),
        code: exact.code + (term ? " " + term : ""),
        key: exact.key,
        href: exact.href + (term ? "?q=" + encodeURIComponent(term) : ""),
      });
      return out;
    }

    // Otherwise: suggest tabs whose code/label matches what's typed
    const low = v.toLowerCase();
    TABS.forEach(t => {
      if (!low || t.code.toLowerCase().startsWith(low) ||
          t.label.toLowerCase().includes(low) || t.key === low) {
        out.push({ type: "tab", label: t.label, code: t.code + " <όρος>",
                   key: t.key, href: t.href });
      }
    });
    // Διαύγεια discovery when the user starts typing the command (accent-proof)
    var lowN = deAccent(low).toLowerCase();
    if (lowN && ("diavgeia".startsWith(lowN) || "diav".startsWith(lowN) ||
                 lowN === "dy" || "διαυγεια".startsWith(lowN))) {
      out.push({ type: "fill", label: "Διαύγεια — αναζήτηση στο portal (νέο παράθυρο)",
                 code: "DIAV <όρος>", fill: "DIAV " });
    }
    // default search action for a free term
    if (low) {
      out.push({ type: "search", label: 'Αναζήτηση: "' + v.trim() + '"',
                 code: "→ CON", href: "contractors.html?q=" + encodeURIComponent(v.trim()) });
    }
    return out;
  }

  function renderTopSuggestions(v) {
    topSug = computeSug(v); topSel = 0;
    const list = document.getElementById("tclist");
    if (!list) return;
    if (!v && document.activeElement !== document.getElementById("tcinput")) { list.innerHTML = ""; return; }
    if (!topSug.length) { list.innerHTML = ""; return; }
    list.innerHTML = topSug.map((s, i) =>
      '<div class="tc-item' + (i === 0 ? ' sel' : '') + '" data-i="' + i + '">' +
      (s.type === "tab" ? '<span class="tc-key">' + s.key + '</span>'
        : s.type === "ext" ? '<span class="tc-key tc-search">↗</span>'
        : '<span class="tc-key tc-search">⌕</span>') +
      '<span class="tc-label">' + s.label + '</span>' +
      '<span class="tc-code">' + s.code + '</span>' +
      '<span class="tc-enter">Enter ⏎</span></div>'
    ).join("");
    Array.from(list.querySelectorAll(".tc-item")).forEach(el => {
      el.addEventListener("mousedown", (ev) => {   // mousedown fires before blur
        ev.preventDefault();
        topSel = parseInt(el.dataset.i, 10);
        runTopSelected(document.getElementById("tcinput").value.trim());
      });
    });
  }

  function moveTopSel(d) {
    if (!topSug.length) return;
    topSel = (topSel + d + topSug.length) % topSug.length;
    document.querySelectorAll("#tclist .tc-item").forEach((el, i) =>
      el.classList.toggle("sel", i === topSel));
  }

  function runTopSelected(v) {
    const s = (topSug.length && topSug[topSel]) ? topSug[topSel] : null;
    if (s) {
      if (s.type === "ext") { openDiavgeia(s.term); clearTop(); return; }
      if (s.type === "fill") {
        const i = document.getElementById("tcinput");
        if (i) { i.value = s.fill; i.focus(); }
        renderTopSuggestions(s.fill.trim());
        return;
      }
      location.href = s.href; return;
    }
    // no suggestion row: honour a raw "DIAV <όροι>" typed and submitted
    const t = externalTerm(v);
    if (t !== null) { openDiavgeia(t); clearTop(); return; }
    if (v) location.href = "contractors.html?q=" + encodeURIComponent(v);
  }

  function ensureCmdBar() {
    if (document.getElementById("cmdbar")) return;
    const bar = document.createElement("div");
    bar.id = "cmdbar";
    bar.innerHTML =
      '<div class="cmdbox">' +
      '<div class="cmdrow">' +
      '<span class="cmdprompt">&gt;</span>' +
      '<input id="cmdinput" autocomplete="off" spellcheck="false" ' +
      'placeholder="tab (open/exp/acc/chg/reg/con) or search...">' +
      '</div>' +
      '<div class="cmdlist" id="cmdlist"></div>' +
      '</div>';
    document.body.appendChild(bar);
    const input = document.getElementById("cmdinput");
    input.addEventListener("input", () => renderSuggestions(input.value.trim()));
    input.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Escape") { closeCmd(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); moveSel(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); moveSel(-1); }
      else if (e.key === "Enter") { runSelected(input.value.trim()); }
    });
    bar.addEventListener("click", (e) => { if (e.target === bar) closeCmd(); });
  }

  let suggestions = [], selIdx = 0;

  function computeSuggestions(v) {
    const low = v.toLowerCase();
    const out = [];
    // Διαύγεια — external portal search in a separate window
    const dhead = (v.trim().split(/\s+/)[0] || "").toUpperCase();
    const dterm = v.trim().split(/\s+/).slice(1).join(" ").trim();
    if (isDiavHead(dhead)) {
      out.push({ type: "ext",
        label: "Διαύγεια" + (dterm ? ' · "' + dterm + '"' : " — αναζήτηση στο portal"),
        code: "ΔΙΑΥΓΕΙΑ ↗", term: dterm });
      return out;
    }
    const ocx = orgCmd(dhead, dterm);
    if (ocx) { out.push({ type: "go", label: ocx.label, code: ocx.code, key: "3", href: ocx.href }); return out; }
    // matching tabs first
    TABS.forEach(t => {
      if (!low || t.code.toLowerCase().startsWith(low) ||
          t.label.toLowerCase().includes(low) || t.key === low) {
        out.push({ type: "tab", label: t.label, code: t.code,
                   key: t.key, href: t.href });
      }
    });
    // Διαύγεια discovery when the user starts typing the command (accent-proof)
    var lowN = deAccent(low).toLowerCase();
    if (lowN && ("diavgeia".startsWith(lowN) || "diav".startsWith(lowN) ||
                 lowN === "dy" || "διαυγεια".startsWith(lowN))) {
      out.push({ type: "fill", label: "Διαύγεια — αναζήτηση στο portal (νέο παράθυρο)",
                 code: "DIAV <όρος>", fill: "DIAV " });
    }
    // a search action if there's a query that isn't just a tab code
    if (low) {
      out.push({ type: "search", label: 'Αναζήτηση: "' + v + '"',
                 code: "→ Contractors", href: "contractors.html?q=" + encodeURIComponent(v) });
    }
    return out;
  }

  function renderSuggestions(v) {
    suggestions = computeSuggestions(v);
    selIdx = 0;
    const list = document.getElementById("cmdlist");
    if (!suggestions.length) { list.innerHTML = ""; return; }
    list.innerHTML = suggestions.map((s, i) =>
      '<div class="cmditem' + (i === 0 ? ' sel' : '') + '" data-i="' + i + '">' +
      (s.type === "tab" ? '<span class="ci-key">' + s.key + '</span>' :
        s.type === "ext" ? '<span class="ci-key ci-search">↗</span>' :
                          '<span class="ci-key ci-search">⌕</span>') +
      '<span class="ci-label">' + s.label + '</span>' +
      '<span class="ci-code">' + s.code + '</span>' +
      '<span class="ci-enter">Enter ⏎</span></div>'
    ).join("");
    Array.from(list.querySelectorAll(".cmditem")).forEach(el => {
      el.addEventListener("click", () => {
        selIdx = parseInt(el.dataset.i, 10);
        runSelected(document.getElementById("cmdinput").value.trim());
      });
    });
  }

  function moveSel(d) {
    if (!suggestions.length) return;
    selIdx = (selIdx + d + suggestions.length) % suggestions.length;
    const items = document.querySelectorAll("#cmdlist .cmditem");
    items.forEach((el, i) => el.classList.toggle("sel", i === selIdx));
  }

  function runSelected(v) {
    const s = (suggestions.length && suggestions[selIdx]) ? suggestions[selIdx] : null;
    if (s) {
      if (s.type === "ext") { openDiavgeia(s.term); closeCmd(); return; }
      if (s.type === "fill") {
        const i = document.getElementById("cmdinput");
        if (i) { i.value = s.fill; i.focus(); }
        renderSuggestions(s.fill.trim());
        return;
      }
      location.href = s.href; return;
    }
    runCmd(v);
  }

  function openCmd() {
    ensureCmdBar();
    document.getElementById("cmdbar").classList.add("show");
    const i = document.getElementById("cmdinput");
    i.value = ""; i.focus();
    renderSuggestions("");
  }
  function closeCmd() {
    const b = document.getElementById("cmdbar");
    if (b) b.classList.remove("show");
  }

  function parseCommand(v) {
    // Grammar:  <TAB> [term...]   e.g. "CON kps",  "ORG ναουσα",  "REG 4795"
    //           <TAB>             e.g. "CON"       → tab, no filter
    //           <term...>         e.g. "ναουσα"    → default search (Contractors)
    const parts = v.trim().split(/\s+/);
    if (!parts.length || !parts[0]) return null;
    const head = parts[0].toUpperCase();
    const oc = orgCmd(head, parts.slice(1).join(" ").trim());
    if (oc) return { href: oc.href, label: oc.label };
    const tab = TABS.find(t => t.code === head);
    if (tab) {
      const term = parts.slice(1).join(" ").trim();
      let href = tab.href;
      if (term) href += "?q=" + encodeURIComponent(term);
      return { href, label: tab.label + (term ? ' · "' + term + '"' : "") };
    }
    // no recognized tab code → treat whole thing as a search term
    return { href: "contractors.html?q=" + encodeURIComponent(v.trim()),
             label: 'Αναζήτηση: "' + v.trim() + '"' };
  }

  function runCmd(v) {
    if (!v) { closeCmd(); return; }
    const t = externalTerm(v);
    if (t !== null) { openDiavgeia(t); closeCmd(); return; }
    const cmd = parseCommand(v);
    if (cmd) location.href = cmd.href;
  }

  function ensureHelp() {
    if (document.getElementById("kbhelp")) return;
    const rows = TABS.map(t =>
      `<tr><td class="k">${t.key}</td><td>${t.label}</td></tr>`).join("");
    const el = document.createElement("div");
    el.id = "kbhelp";
    el.innerHTML =
      '<div class="kbbox"><div class="kbtitle">Συντομεύσεις πληκτρολογίου</div>' +
      '<table>' + rows +
      '<tr><td class="k">`</td><td>Άνοιγμα γραμμής εντολών (από παντού)</td></tr>' +
      '<tr><td class="k">ORG</td><td>Φάκελος φορέα — π.χ. ORG ωρωπου | εσωτερικος ελεγχος (INC: ποιος τον κρατά · NEXT: τι έρχεται)</td></tr>' +
      '<tr><td class="k">DIAV</td><td>Αναζήτηση στη Διαύγεια σε ξεχωριστό παράθυρο — π.χ. DIAV οικονομικές καταστάσεις λιμενικό ταμείο σκάλας ωρωπού</td></tr>' +
      '<tr><td class="k">/</td><td>Εστίαση στην αναζήτηση</td></tr>' +
      '<tr><td class="k">:</td><td>Γραμμή εντολών (tab ή αναζήτηση)</td></tr>' +
      '<tr><td class="k">g</td><td>Γραμμή εντολών (ίδιο με :)</td></tr>' +
      '<tr><td class="k">?</td><td>Αυτή η βοήθεια</td></tr>' +
      '<tr><td class="k">Esc</td><td>Κλείσιμο</td></tr>' +
      '</table><div class="kbfoot">Πάτα Esc για κλείσιμο</div></div>';
    document.body.appendChild(el);
    el.addEventListener("click", (e) => { if (e.target === el) el.classList.remove("show"); });
  }
  function toggleHelp() {
    ensureHelp();
    document.getElementById("kbhelp").classList.toggle("show");
  }

  function isTyping(e) {
    const t = e.target;
    return t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" ||
                 t.tagName === "SELECT" || t.isContentEditable);
  }

  function onKey(e) {
    // Backtick (`) — focus the command bar from ANYWHERE, Gödel-style.
    // Fires even from inside a search box; the char is never inserted.
    if (e.key === "`" || e.code === "Backquote") {
      const tc = document.getElementById("tcinput");
      if (tc) {
        e.preventDefault();
        tc.focus(); tc.select();
        renderTopSuggestions(tc.value.trim());
      }
      return;
    }
    const cmdOpen = document.getElementById("cmdbar")?.classList.contains("show");
    if (cmdOpen) return;
    if (isTyping(e)) {
      if (e.key === "Escape") e.target.blur();
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const tab = TABS.find(t => t.key === e.key);
    if (tab) { location.href = tab.href; return; }
    if (e.key === "/") {
      const s = document.querySelector('input[type="search"], #q');
      const target = s || document.getElementById("tcinput");
      if (target) { e.preventDefault(); target.focus(); }
    } else if (e.key === ":" || e.key === "g") {
      const tc = document.getElementById("tcinput");
      if (tc) { e.preventDefault(); tc.focus(); }
    } else if (e.key === "?") {
      e.preventDefault(); toggleHelp();
    } else if (e.key === "Escape") {
      document.getElementById("kbhelp")?.classList.remove("show");
    }
  }

  function init() {
    renderNav();
    document.addEventListener("keydown", onKey);
    const q = new URLSearchParams(location.search).get("q");
    if (q) {
      const s = document.querySelector('input[type="search"], #q');
      if (s) { s.value = q; s.dispatchEvent(new Event("input", { bubbles: true })); }
    }
    initChatWidget();
    initFreshness();
    initPresence();
  }

  // ── Presence: heartbeat + who's-online indicator ────────────────────────
  function initPresence() {
    const tc = document.getElementById("topcmd");
    if (!tc) return;
    // indicator element in the command bar row
    const row = tc.querySelector(".tc-row");
    if (!row) return;
    const ind = document.createElement("div");
    ind.id = "presence";
    ind.title = "Ομάδα online";
    row.appendChild(ind);

    const pageName = (here() || "index.html").replace(".html", "");

    async function beat() {
      try {
        await fetch("/api/presence", {
          method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ page: pageName }),
        });
      } catch (e) {}
    }
    async function refresh() {
      try {
        const r = await fetch("/api/presence", { cache: "no-store" });
        const d = await r.json();
        if (!d.ok) { ind.style.display = "none"; return; }
        render(d.users);
      } catch (e) {}
    }
    function ago(ts) {
      const m = Math.floor((Date.now() - ts) / 60000);
      if (m < 1) return "τώρα";
      if (m < 60) return "πριν " + m + "'";
      const h = Math.floor(m / 60);
      if (h < 24) return "πριν " + h + "h";
      return "πριν " + Math.floor(h / 24) + "μ";
    }
    function render(users) {
      if (!users.length) { ind.innerHTML = ""; return; }
      const online = users.filter(u => u.online);
      const dots = users.slice(0, 6).map(u =>
        '<span class="pres-item">' +
        '<span class="pres-dot' + (u.online ? " on" : "") + '"></span>' +
        '<span class="pres-name">' + esc(u.name) + '</span>' +
        (u.online
          ? '<span class="pres-page">' + (u.page ? "· " + esc(u.page) : "") + '</span>'
          : '<span class="pres-page">· ' + ago(u.ts) + '</span>') +
        '</span>'
      ).join("");
      ind.innerHTML = '<span class="pres-count">' + online.length + ' online</span>' + dots;
    }
    function esc(s){return (s||"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}

    beat();
    refresh();
    setInterval(beat, 60000);     // heartbeat every 60s
    setInterval(refresh, 30000);  // refresh the list every 30s
  }

  // ── Freshness indicator ─────────────────────────────────────────────────
  // Reads the .db-stamp on the page (format dd/mm/yyyy HH:MM), computes how
  // old the data is, and colors it: green<12h, amber 12-24h, red>24h.
  // Red = something didn't run; you should manually refresh the workflows.
  function initFreshness() {
    const el = document.querySelector(".db-stamp");
    if (!el) return;
    const txt = el.textContent.trim();
    // parse dd/mm/yyyy HH:MM  (also tolerate dd/mm · HH:MM)
    const m = txt.match(/(\d{1,2})\/(\d{1,2})(?:\/(\d{2,4}))?[^\d]+(\d{1,2}):(\d{2})/);
    if (!m) return;
    const now = new Date();
    let [, dd, mm, yy, hh, mi] = m;
    let year = yy ? (yy.length === 2 ? 2000 + +yy : +yy) : now.getFullYear();
    const stamp = new Date(year, +mm - 1, +dd, +hh, +mi);
    const ageH = (now - stamp) / 3600000;

    let color, label, cls;
    if (ageH < 12)      { color = "var(--accent)"; label = "φρέσκο";        cls = "fresh"; }
    else if (ageH < 24) { color = "var(--amber,#e8a13a)"; label = "παλαιώνει"; cls = "aging"; }
    else                { color = "var(--red,#ff5d52)"; label = "ΠΑΛΙΟ — κάνε refresh"; cls = "stale"; }

    // wrap stamp with a colored dot + tooltip
    el.innerHTML = '<span class="fresh-dot" style="background:' + color +
      '"></span>' + txt + ' <span class="fresh-lab" style="color:' + color +
      '">· ' + label + '</span>';
    el.title = "Ηλικία δεδομένων: " + (ageH < 1 ? Math.round(ageH * 60) + " λεπτά"
                                                 : ageH.toFixed(1) + " ώρες");
  }

  // ── Floating chat widget (every page except the full chat page) ──────────
  function initChatWidget() {
    const onChatPage = here() === "chat.html";
    if (onChatPage) return;               // full page already shows chat
    if (document.getElementById("cw")) return;

    const cw = document.createElement("div");
    cw.id = "cw";
    cw.innerHTML =
      '<button id="cw-bubble" title="Chat ομάδας">' +
        '<span class="cw-ic">💬</span><span class="cw-badge" id="cw-badge" style="display:none">0</span>' +
      '</button>' +
      '<div class="cw-panel" id="cw-panel" style="display:none">' +
        '<div class="cw-head"><span>CHAT · Ομάδα</span>' +
          '<a class="cw-full" href="chat.html" title="Πλήρης οθόνη">⤢</a>' +
          '<span class="cw-x" id="cw-x" title="Κλείσιμο">✕</span></div>' +
        '<div class="cw-msgs" id="cw-msgs"></div>' +
        '<div class="cw-compose"><input id="cw-input" type="text" maxlength="2000" ' +
          'placeholder="Μήνυμα…" autocomplete="off"><button id="cw-send">➤</button></div>' +
      '</div>';
    document.body.appendChild(cw);

    const bubble = document.getElementById("cw-bubble");
    const panel = document.getElementById("cw-panel");
    const badge = document.getElementById("cw-badge");
    const msgs = document.getElementById("cw-msgs");
    const input = document.getElementById("cw-input");

    let seen = new Set();
    let myName = null;
    let unread = 0;
    let open = false;
    let firstLoad = true;

    const pad = n => String(n).padStart(2, "0");
    const fmtTime = ts => { const d = new Date(ts); return pad(d.getHours()) + ":" + pad(d.getMinutes()); };
    const esc = s => (s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

    function beep() {
      try {
        const ac = new (window.AudioContext || window.webkitAudioContext)();
        const o = ac.createOscillator(), g = ac.createGain();
        o.connect(g); g.connect(ac.destination);
        o.frequency.value = 660; g.gain.value = 0.05;
        o.start(); o.stop(ac.currentTime + 0.12);
      } catch (e) {}
    }

    function addMsg(m) {
      if (seen.has(m.id)) return false;
      seen.add(m.id);
      const isMe = myName && m.name === myName;
      const el = document.createElement("div");
      el.className = "cw-msg" + (isMe ? " me" : "");
      el.innerHTML = '<span class="cw-who">' + esc(m.name) + '</span>' +
        '<span class="cw-txt">' + esc(m.text) + '</span>' +
        '<span class="cw-tm">' + fmtTime(m.ts) + '</span>';
      msgs.appendChild(el);
      return !isMe;   // returns true if it's from someone else (for unread)
    }

    async function poll() {
      try {
        const r = await fetch("/api/chat", { cache: "no-store" });
        const d = await r.json();
        if (!d.ok) return;
        const atBottom = msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 60;
        let newFromOthers = 0;
        d.messages.forEach(m => { if (addMsg(m)) newFromOthers++; });
        if (atBottom) msgs.scrollTop = msgs.scrollHeight;
        // notify only after the first load (don't beep for history)
        if (!firstLoad && newFromOthers > 0 && !open) {
          unread += newFromOthers;
          badge.textContent = unread;
          badge.style.display = "block";
          bubble.classList.add("pulse");
          beep();
        }
        firstLoad = false;
      } catch (e) {}
    }

    async function send() {
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      try {
        const r = await fetch("/api/chat", {
          method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ text }),
        });
        const d = await r.json();
        if (d.ok) {
          if (!myName) myName = d.message.name;
          addMsg(d.message);
          msgs.scrollTop = msgs.scrollHeight;
        }
      } catch (e) {}
    }

    bubble.addEventListener("click", () => {
      open = !open;
      panel.style.display = open ? "flex" : "none";
      if (open) {
        unread = 0; badge.style.display = "none";
        bubble.classList.remove("pulse");
        msgs.scrollTop = msgs.scrollHeight;
        input.focus();
      }
    });
    document.getElementById("cw-x").addEventListener("click", (e) => {
      e.stopPropagation(); open = false; panel.style.display = "none";
    });
    document.getElementById("cw-send").addEventListener("click", send);
    input.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); send(); } });

    poll();
    setInterval(poll, 5000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
