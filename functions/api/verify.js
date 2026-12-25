/**
 * Cloudflare PAGES FUNCTION — live "has this been renewed?" check (19/12/2026)
 * ------------------------------------------------------------
 * File location in repo:  functions/api/verify.js   →  /api/verify
 *
 * Used by Expiry radar's «Έλεγχος τώρα» button, right before a technical study
 * is sent to a buyer. Asks BOTH public sources at this moment:
 *   · ΚΗΜΔΗΣ   — EVERY contract of the buyer since `from` (all CPVs)
 *   · Διαύγεια — the buyer's decisions since `from` (ανάθεση, διακήρυξη,
 *                κατακύρωση, ανάληψη υποχρέωσης, αποφάσεις οργάνων) whose
 *                subject contains one of the phrases `p`
 * It returns the raw lists; the page decides what is "related" with the SAME
 * rules the nightly check uses (embedded in expiry.html by build_expiry.py).
 *
 * GET ?org=<ΚΗΜΔΗΣ/Διαύγεια organisation key>&from=YYYY-MM-DD&p=φράση1|φράση2
 * ------------------------------------------------------------
 */

const KH = "https://cerpp.eprocurement.gov.gr/khmdhs-opendata/contract";
const DV = "https://diavgeia.gov.gr/luminapi/opendata/search/advanced";
const DV_TYPES = ["Δ.1", "Δ.2.1", "Δ.2.2", "Β.1.3", "2.4.7.1"];
const MAX_KH_PAGES = 18;      // Cloudflare allows 50 subrequests per call
const MAX_EARLY_PAGES = 3;    // per early-stage endpoint (request / notice / auction)
const MAX_DV_CALLS = 12;

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });

function isoDay(d) { return d.toISOString().slice(0, 10); }

const sleep = ms => new Promise(z => setTimeout(z, ms));
const PAGE_PAUSE = 450;       // ms between pages — ΚΗΜΔΗΣ answers 429 to bursts (25/12/2026)
const MAX_FETCHES = 48;       // Cloudflare: 50 subrequests per call, retries included

async function khAll(org, from, to, ep = "contract", maxPages = MAX_KH_PAGES) {
  const out = [];
  let total = null, fetches = 0;
  for (let page = 0; page < maxPages; page++) {
    let r = null;
    // ΚΗΜΔΗΣ throttles (429) and has short outages (5xx): wait and retry the SAME page
    for (let attempt = 0; attempt < 4; attempt++) {
      if (++fetches > MAX_FETCHES) return { list: out, ok: false, total, error: "ΚΗΜΔΗΣ " + ep + ": όριο αιτημάτων (" + out.length + " από " + (total ?? "?") + ")" };
      r = await fetch(`${KH.replace(/contract$/, ep)}?page=${page}`, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json" },
        body: JSON.stringify({ organizations: [org], dateFrom: from, dateTo: to }),
      });
      if (r.status !== 429 && r.status < 500) break;
      const ra = parseInt(r.headers.get("retry-after") || "", 10);
      await sleep(Math.min(Number.isFinite(ra) ? ra * 1000 : 2000 * 2 ** attempt, 10000));
    }
    if (r.status === 404) return { list: out, ok: true, total: 0 };
    if (!r.ok) return { list: out, ok: false, total, error: "ΚΗΜΔΗΣ " + ep + " HTTP " + r.status + (r.status === 429 ? " (πολλά αιτήματα — ξαναδοκίμασε σε 1 λεπτό)" : "") };
    const d = await r.json();
    if (page === 0) total = d.totalElements ?? null;
    for (const c of d.content || []) {
      const mem = (c.contractingDataDetails || {}).contractingMembersDataList || [];
      out.push({
        id: c.referenceNumber,
        title: (c.title || c.subject || "").trim(),
        date: (c.contractSignedDate || c.signedDate || c.submissionDate || "").slice(0, 10),
        kind: ep,
        holder: mem.map(m => m.name).filter(Boolean).join(" / ") || null,
        vat: mem.map(m => String(m.vatNumber || "").trim()).filter(Boolean).join(" / ") || null,
        value: c.contractBudget || c.totalCostWithoutVAT || null,
      });
    }
    if (d.last !== false) return { list: out, ok: total == null || out.length >= total, total };
    await sleep(PAGE_PAUSE);
  }
  return { list: out, ok: false, total, error: ep + ": πάνω από " + maxPages * 20 + " έγγραφα" };
}

async function dvAll(org, from, to, phrases) {
  const types = DV_TYPES.map(t => `decisionTypeUid:"${t}"`).join(" OR ");
  const subj = phrases.map(p => `subject:"${p.replace(/"/g, "")}"`).join(" OR ");
  const out = [];
  let calls = 0, ok = true;
  // Διαύγεια answers ≤ ~6 months per query → 90-day windows
  for (let a = new Date(from + "T00:00:00Z"); isoDay(a) <= to; ) {
    const b = new Date(a); b.setUTCDate(b.getUTCDate() + 90);
    const bb = isoDay(b) > to ? to : isoDay(b);
    const q = `organizationUid:"${org}" AND (${types}) AND (${subj}) AND issueDate:[DT(${isoDay(a)}T00:00:00) TO DT(${bb}T23:59:59)]`;
    for (let page = 0; page < 5; page++) {
      if (++calls > MAX_DV_CALLS) return { list: out, ok: false, error: "πάρα πολλές κλήσεις" };
      const u = `${DV}?q=${encodeURIComponent(q)}&size=100&page=${page}&sort=recent`;
      const r = await fetch(u, { headers: { accept: "application/json" } });
      if (!r.ok) { ok = false; break; }
      const d = await r.json();
      const got = d.decisions || [];
      for (const x of got) {
        out.push({
          id: x.ada, title: (x.subject || "").trim(), type: x.decisionTypeId,
          date: x.issueDate ? new Date(x.issueDate).toLocaleDateString("sv-SE", { timeZone: "Europe/Athens" }) : "",
        });
      }
      const total = (d.info || {}).total || 0;
      if (!got.length || (page + 1) * 100 >= total) break;
    }
    a = new Date(bb + "T00:00:00Z"); a.setUTCDate(a.getUTCDate() + 1);
  }
  return { list: out, ok };
}

export async function onRequestGet({ request }) {
  const url = new URL(request.url);
  const org = (url.searchParams.get("org") || "").trim();
  const from = (url.searchParams.get("from") || "").trim();
  const phrases = (url.searchParams.get("p") || "").split("|").map(s => s.trim()).filter(Boolean).slice(0, 12);
  if (!/^\d+$/.test(org) || !/^\d{4}-\d{2}-\d{2}$/.test(from)) return json({ error: "org/from" }, 400);
  const to = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Athens" });
  // ep=… → ONE source per call, so each gets the whole subrequest budget
  // (a Δήμος can have 400+ ΚΗΜΔΗΣ documents in 6 months — 20/12/2026).
  const ep = url.searchParams.get("ep");
  if (ep) {
    if (["contract", "request", "notice", "auction"].includes(ep)) {
      const kh = await khAll(org, from, to, ep, 45).catch(e => ({ list: [], ok: false, error: String(e) }));
      return json({ org, from, to, at: new Date().toISOString(), kh, dv: { list: [], ok: true } });
    }
    if (ep === "dv") {
      const dv = phrases.length ? await dvAll(org, from, to, phrases).catch(e => ({ list: [], ok: false, error: String(e) }))
                                : { list: [], ok: false, error: "χωρίς φράσεις" };
      return json({ org, from, to, at: new Date().toISOString(), kh: { list: [], ok: true }, dv });
    }
    return json({ error: "ep" }, 400);
  }
  // Early signs (Χανιά 14/12/2026 was an AWARD, not yet a contract):
  //   request = πρωτογενές/εγκεκριμένο αίτημα, notice = πρόσκληση/προκήρυξη,
  //   auction = απόφαση ανάθεσης/κατακύρωσης (ΑΔΑΜ …AWRD…)
  const early = ["request", "notice", "auction"];
  const [kh, dv, ...ea] = await Promise.all([
    khAll(org, from, to).catch(e => ({ list: [], ok: false, error: String(e) })),
    phrases.length ? dvAll(org, from, to, phrases).catch(e => ({ list: [], ok: false, error: String(e) }))
                   : Promise.resolve({ list: [], ok: false, error: "χωρίς φράσεις" }),
    ...early.map(ep => khAll(org, from, to, ep, MAX_EARLY_PAGES).catch(e => ({ list: [], ok: false, error: String(e) }))),
  ]);
  // merge the early-stage lists into kh so every caller checks them too
  for (const e of ea) {
    kh.list = kh.list.concat(e.list || []);
    if (!e.ok) { kh.ok = false; kh.error = (kh.error ? kh.error + " · " : "") + (e.error || "ελλιπής απάντηση (αιτήματα/προσκλήσεις/αναθέσεις)"); }
  }
  return json({ org, from, to, at: new Date().toISOString(), kh, dv });
}
