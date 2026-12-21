"""
ΦΕΚ watch — read every new ΦΕΚ Α΄ (laws) and Β΄ (ministerial / authority
decisions) and keep the decisions that touch our services.

Why: the ΕΑΚ decision on incident reporting (37895 ΕΞ 2026, Β΄ 7601/16.12.2026)
was published ONLY in the ΦΕΚ, not on Διαύγεια, so the Διαύγεια-based radar
could not see it (21/12/2026).

How (no scraping of HTML, no guessing):
  • Each issue is a PDF at the Εθνικό Τυπογραφείο blob store:
      https://ia37rg02wpsa01.blob.core.windows.net/fek/{02}/{2026}/2026{02}{07601}.pdf
    Numbers are sequential per issue/year; we remember the last one read
    (data/fek_state.json) and walk forward until the next number is missing.
  • A Β΄ issue starts with ΠΕΡΙΕΧΟΜΕΝΑ: one numbered title per decision. We
    match those TITLES. A Α΄ issue is a law: we match its title AND look in the
    full text for amendments of the laws we care about (5160/2024 etc.).
  • Output: data/fek_hits.json (kept, newest first), read by build_regulation.py.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

BLOB = "https://ia37rg02wpsa01.blob.core.windows.net/fek"
STATE = "data/fek_state.json"
HITS = "data/fek_hits.json"
ISSUES = {"1": "Α΄", "2": "Β΄"}
# First run: start a little back so the December NIS2 decision is caught.
START = {"1": 200, "2": 7400}
MAX_PER_RUN = {"1": 40, "2": 260}     # bounded work per hourly run
MISS_STOP = 3                          # consecutive missing numbers → caught up

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (tender-monitor)"})


def fold(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# Topics → patterns on folded text. Title-level for Β΄ (precise), title or
# body for Α΄ laws (they amend laws deep inside omnibus bills).
TOPICS = {
    "NIS2 / Κυβερνοασφάλεια": r"κυβερνοασφαλ|\bnis ?2\b|5160/2024|2022/2555|ασφαλεια(?:ς)? (?:συστηματων |δικτυων )?(?:πληροφορικ|και πληροφοριακων)|υασπε",
    "Εσωτερικός έλεγχος": r"εσωτερικ\w* ελεγχ|4795/2021|μοναδ\w* εσωτερικου ελεγχου|επιτροπ\w* ελεγχου|εθνικη αρχη διαφανειας",
    "Προστασία δεδομένων": r"προστασια\w* (?:των )?(?:φυσικων προσωπων|προσωπικων δεδομενων|δεδομενων προσωπικου)|4624/2019|υπευθυν\w* προστασιας δεδομενων|2016/679",
    "Διαχείριση κινδύνων / Ακεραιότητα": r"διαχειριση\w* κινδυν|χαρτογραφηση\w* κινδυν|ακεραιοτητ|4990/2022|καταγγελ\w* παραβασεων",
    "Λογιστικά / Ελεγκτικά ΟΤΑ": r"ορκωτ\w* ελεγκτ|λογιστικ\w* σχεδι\w* (?:γενικης κυβερνησης|δημοσιου)|"
                                 r"(?:ελεγχ|συνταξ|καταρτισ)\w* (?:των )?οικονομικ\w* καταστασε\w*|^κωδικας τοπικης αυτοδιοικησης",
}
TOPIC_RX = {k: re.compile(v) for k, v in TOPICS.items()}
NOISE = re.compile(r"υπαγωγ\w* (?:στις διαταξεις|επενδυσ)|αναπτυξιακ\w* νομ|μετακλησ|μεταταξ|"
                   r"ανακηρυξ|πολεοδομ|χρηση γης|κινηση\w* εκτος εδρας|υπερωριακ|καθ.? υπερβαση του υποχρεωτικου ωραριου|"
                   r"διαθεση\w* (?:της |των )?(?:διαδικτυακ|ηλεκτρονικ)|ειδικ\w* ηλεκτρονικ\w* εφαρμογ|"
                   r"αναστολη\w* (?:μερους )?(?:των )?εργασιων|βραβει|υποτροφι")
CONTENTS = re.compile(r"Π\s*Ε\s*Ρ\s*Ι\s*Ε\s*Χ\s*Ο\s*Μ\s*Ε\s*Ν\s*Α")


def pdf_text(issue, year, num):
    url = f"{BLOB}/{int(issue):02d}/{year}/{year}{int(issue):02d}{num:05d}.pdf"
    r = S.get(url, timeout=90)
    if r.status_code == 404:
        return url, None
    r.raise_for_status()
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(r.content)
        f.flush()
        # reading order (no -layout): two-column first pages stay in column order
        out = subprocess.run(["pdftotext", f.name, "-"], capture_output=True, text=True, timeout=120)
    return url, out.stdout


def issue_date(txt):
    m = re.search(r"(\d{1,2}) (Ιανουαρίου|Φεβρουαρίου|Μαρτίου|Απριλίου|Μαΐου|Ιουνίου|Ιουλίου|Αυγούστου|"
                  r"Σεπτεμβρίου|Οκτωβρίου|Νοεμβρίου|Δεκεμβρίου) (\d{4})", txt[:3000])
    if not m:
        return None
    mon = ["Ιανουαρίου", "Φεβρουαρίου", "Μαρτίου", "Απριλίου", "Μαΐου", "Ιουνίου", "Ιουλίου", "Αυγούστου",
           "Σεπτεμβρίου", "Οκτωβρίου", "Νοεμβρίου", "Δεκεμβρίου"].index(m.group(2)) + 1
    return f"{m.group(3)}-{mon:02d}-{int(m.group(1)):02d}"


def contents_titles(txt):
    """Β΄ issue → list of decision titles from ΠΕΡΙΕΧΟΜΕΝΑ (or the single title)."""
    head = txt[:20000]
    mc = CONTENTS.search(head)
    i = mc.start() if mc else -1
    if i >= 0:
        block = head[mc.end():]
        # the contents end where the first decision body starts (a line «(1)»)
        end = re.search(r"\n\s*\(1\)\s*\n", block)
        block = block[: end.start()] if end else block[:12000]
        block = re.sub(r"[ \t]+", " ", block)
        parts = re.split(r"(?:^|\n)\s*(\d{1,2})\s+(?=[^\d\s])", block)
        titles = []
        for j in range(1, len(parts) - 1, 2):
            t = " ".join(parts[j + 1].split())
            # a title ends at its page number (5-digit running page) or where
            # the first decision body starts
            t = re.split(r"\s\d{4,6}(?:\s|$)|\sΑΠΟΦΑΣΕΙΣ\s|\sΑριθμ\.", t)[0]
            t = re.sub(r"\s*\d+\s*$", "", t)         # trailing page number
            t = re.sub(r"(\w)- (\w)", r"\1\2", t)   # de-hyphenate
            if len(t) > 15:
                titles.append(t[:500])
        if titles:
            return titles
    # single-decision issue: from «Αρ. Φύλλου N» to «Έχοντας υπόψη» (title + issuer)
    body = " ".join(txt[:12000].split())
    a = re.search(r"Αρ\. Φύλλου \d+", body)
    start = a.end() if a else 0
    e = re.search(r"Έχοντας υπόψη|ΕΧΟΝΤΑΣ ΥΠΟΨΗ|Αφού έλαβ|Λαμβάνοντας υπόψη|Έχοντας υπ['’]όψη", body[start:])
    t = body[start: start + (e.start() if e else 700)][:900]
    t = re.sub(r"^\s*(?:ΑΠΟΦΑΣΕΙΣ|ΑΠΟΦΑΣΗ)\s*", "", t)
    # In single-decision issues the reading order can put the preamble before
    # the title (e.g. ΚΥΑ 1689/2025, Β΄ 2186): match topics on the first page.
    if not topics_of(t):
        first = body[:4000]
        # only for NIS2: its ΚΥΑ (1689/2025) starts with the preamble; for other
        # topics the first page is full of routine references (ΓΚΠΔ etc.)
        if "NIS2 / Κυβερνοασφάλεια" in topics_of(first) and re.search(r"κυβερνοασφαλ", fold(first[:1500])):
            m2 = re.search(r"Αριθμ\.[^Έ]{5,400}", first)
            shown = (m2.group(0) if m2 else t)[:700]
            return [shown + " ‖ " + first]
    return [re.sub(r"(\w)- (\w)", r"\1\2", t)[:600]]


def law_title(txt):
    m = re.search(r"(N[OΟ]M[OΟ]Σ ΥΠ[’'] ?ΑΡΙΘΜ\. ?\d+)\s+(.{10,400}?)\s+(?:Ο ΠΡΟΕΔΡΟΣ|Άρθρο|ΠΙΝΑΚΑΣ)", txt[:20000], re.S)
    if m:
        return " ".join((m.group(1) + " — " + m.group(2)).split())
    return " ".join(txt[600:1100].split())


def topics_of(text):
    f = fold(text)
    return [k for k, rx in TOPIC_RX.items() if rx.search(f)]


AMEND = re.compile(r"τροποποιειται|τροποποιουνται|αντικαθισταται|αντικαθιστανται|προστιθεται|προστιθενται|"
                   r"καταργειται|καταργουνται|συμπληρωνεται|αναριθμειται")


def body_mentions(txt):
    """Α΄ laws: an article that AMENDS one of our laws (not a mere reference)."""
    out = []
    flat = " ".join(txt.split())
    f = fold(flat)
    for law in ("5160/2024", "4795/2021", "4624/2019", "4990/2022"):
        # the law must be the OBJECT of the amendment («Τροποποίηση άρθρου 3
        # του ν. 5160/2024», «Στον ν. 4795/2021 προστίθεται …»), not a citation
        rx = re.compile(r"(?:τροποποιηση|αντικατασταση|προσθηκη|καταργηση|συμπληρωση)[^.»]{0,90}?"
                        r"(?:στον|του) ν\. ?" + re.escape(law) +
                        r"|(?:στον|ο) ν\. ?" + re.escape(law) + r"[^.]{0,40}?(?:προστιθεται|τροποποιειται|αντικαθισταται)")
        m = rx.search(f)
        if m:
            out.append("…" + flat[max(0, m.start() - 60): m.start() + 300] + "…")
    return out


def run():
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    hits = json.load(open(HITS, encoding="utf-8")) if os.path.exists(HITS) else []
    seen = {(h["fek"], h["title"][:80]) for h in hits}
    year = datetime.now(ZoneInfo("Europe/Athens")).year
    new = 0
    for issue, label in ISSUES.items():
        st = state.get(issue) or {}
        if st.get("year") != year:
            st = {"year": year, "last": START[issue] if year == 2026 else 0}
        n, misses, done = st["last"] + 1, 0, 0
        while done < MAX_PER_RUN[issue] and misses < MISS_STOP:
            try:
                url, txt = pdf_text(issue, year, n)
            except Exception as e:  # noqa: BLE001
                print(f"  ΦΕΚ {label} {n}: {e} — stop, retry next run")
                break
            if txt is None:
                misses += 1
                n += 1
                continue
            if misses:                 # a gap was real: advance past it
                misses = 0
            st["last"] = n
            done += 1
            date = issue_date(txt)
            fek = f"{label} {n}/{year}"
            if issue == "2":
                for t in contents_titles(txt):
                    tp = topics_of(t)
                    t = t.split(" ‖ ")[0]
                    if tp and not NOISE.search(fold(t)) and (fek, t[:80]) not in seen:
                        hits.append({"date": date, "fek": fek, "url": url, "title": t, "topics": tp, "kind": "Απόφαση"})
                        seen.add((fek, t[:80]))
                        new += 1
            else:
                t = law_title(txt)
                tp = topics_of(fold(t).split(" — ")[-1])
                snips = body_mentions(txt)
                if (tp or snips) and (fek, t[:80]) not in seen:
                    hits.append({"date": date, "fek": fek, "url": url, "title": t,
                                 "topics": tp or ["Τροποποίηση νόμου που μας αφορά"],
                                 "kind": "Νόμος", "notes": snips[:4]})
                    seen.add((fek, t[:80]))
                    new += 1
            n += 1
            time.sleep(0.2)
        state[issue] = st
        print(f"ΦΕΚ {label}: read {done}, last {st['last']}/{year}")
    hits.sort(key=lambda h: (h.get("date") or "", h["fek"]), reverse=True)
    os.makedirs("data", exist_ok=True)
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(hits[:400], open(HITS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"ΦΕΚ watch: {new} new relevant decisions, {len(hits)} kept")
    return hits


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        # offline check of the parsers on a local PDF text file
        t = open(sys.argv[2], encoding="utf-8").read()
        for x in contents_titles(t):
            print(topics_of(x), "|", x[:160])
    else:
        run()
