"""Read a contract's text for continuation clauses (step 1, 21/12/2026).

What can let a buyer keep the SAME contractor after the end date:
  option   — δικαίωμα προαίρεσης (art. 132 §1α): extra months/money, decided
             unilaterally by the buyer. Strongest «may continue» signal.
  extend   — παράταση by agreement / decision, NOT the standard delay clause.
  exhaust  — duration «μέχρι εξάντλησης του ποσού»: runs until the money ends,
             so the end date is not the real end.
  time50   — standard delay clause (διάρκεια παρατείνεται έως 50% σε αντικειμενικά
             δικαιολογημένες περιπτώσεις, upon the contractor's request, art. 217):
             time to finish, no new money. Informational only.
  no_option— the text says explicitly there is no option / no renewal.
Mentions of art. 132 for receipt, termination or «ουσιώδης τροποποίηση» are noise.

Absence of a clause is reported as «δεν αναφέρεται στη σύμβαση», never as
«δεν υπάρχει»: an option may also sit in the πρόσκληση/διακήρυξη.
"""
import html
import re
import unicodedata


def fold(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def contract_text(path):
    h = open(path, encoding="utf-8").read()
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


NEG = re.compile(r"(?:δεν προβλεπ\w*|χωρις|δεν υφισταται|δεν παρεχεται|ουτε|δεν περιλαμβαν\w*|δεν εχει)"
                 r"[^.]{0,80}?(?:δικαιωμα(?:τος)? )?προαιρεσ")
NEG_RENEW = re.compile(r"(?:δεν προβλεπ\w*|χωρις|αποκλειεται)[^.]{0,60}?(?:αυτοματη )?ανανεωσ")
OPT = re.compile(r"προαιρεσ")
TIME50 = re.compile(r"(?:διαρκεια|προθεσμια)[^.]{0,120}?παρατειν\w*[^.]{0,160}?(?:50 ?%|πενηντα)"
                    r"|παρατειν\w*[^.]{0,120}?(?:50 ?%|πενηντα)[^.]{0,200}?(?:αιτημα του αναδοχου|δικαιολογημεν)")
EXTEND = re.compile(r"(?:δικαιωμα|δυνατοτητα) παρατασ|παρατειν\w*[^.]{0,80}?(?:κατοπιν|μετα απο|με) (?:συμφωνια|κοινη συμφωνια|αποφαση)"
                    r"|παραταση[^.]{0,40}?(?:κατοπιν|με) (?:συμφωνια|κοινη συμφωνια)")
EXHAUST = re.compile(r"(?:μεχρι|εως) (?:την )?εξαντλησ\w* (?:του )?(?:συμβατικου |οικονομικου )?(?:ποσου|αντικειμεν|προυπολογισμ)")
# the document itself is (or includes) a decision that already extended it
DONE = re.compile(r"αποφασιζ\w* (?:την|τη) παραταση|εγκριν\w* (?:την|τη) παραταση|παραταση του χρονου (?:υλοποιησης|εκτελεσης|παραδοσης)")
MONTHS = re.compile(r"(\d{1,2}|δωδεκα|εξι|τρεις|τριων|εξαμην\w*|ενος ετους|ενα ετος) ?(?:\(\d+\) )?(?:μην|ετ)")


def _snip(text, f, i, w=170):
    return text[max(0, i - 70): i + w].strip()


def read_clauses(text):
    """→ dict(kind→[evidence snippets]) and a verdict string."""
    f = fold(text)
    if len(f) != len(text):          # folding must keep offsets aligned
        text = f
    found = {}

    def add(kind, i):
        found.setdefault(kind, [])
        if len(found[kind]) < 2:
            found[kind].append(_snip(text, f, i))

    neg_spans = []
    for m in NEG.finditer(f):
        add("no_option", m.start())
        neg_spans.append((m.start(), m.end()))
    for m in NEG_RENEW.finditer(f):
        add("no_option", m.start())
    for m in OPT.finditer(f):
        if any(a <= m.start() <= b for a, b in neg_spans):
            continue
        ctx = f[max(0, m.start() - 120): m.start() + 60]
        if re.search(r"δεν προβλεπ|χωρις|ουτε", ctx):
            continue
        # «άσκηση δικαιωμάτων παράτασης ή προαίρεσης» as the SUBJECT of a
        # consulting service (helping the buyer manage other contracts) is not
        # an option of this contract.
        if re.search(r"ασκησης? δικαιωματων|των συμβασεων|εκαστοτε διακηρυξη|διαχειριση συμβασεων", ctx):
            continue
        add("option", m.start())
    t50 = [(m.start(), m.end()) for m in TIME50.finditer(f)]
    for a, _ in t50:
        add("time50", a)
    for m in EXTEND.finditer(f):
        if any(a - 50 <= m.start() <= b for a, b in t50):
            continue
        add("extend", m.start())
    for m in DONE.finditer(f):
        add("extended", m.start())
    for m in EXHAUST.finditer(f):
        add("exhaust", m.start())

    if "extended" in found:
        verdict = "extended"
    elif "option" in found:
        verdict = "option"
    elif "extend" in found or "exhaust" in found:
        verdict = "extend" if "extend" in found else "exhaust"
    elif "no_option" in found:
        verdict = "no_option"
    else:
        verdict = "silent"
    return verdict, found


LABEL = {
    "option": "⚠ Έχει δικαίωμα προαίρεσης — μπορεί να συνεχίσει με τον ίδιο",
    "extended": "⚠ Έχει ήδη δοθεί παράταση (απόφαση μέσα στο έγγραφο)",
    "extend": "⚠ Προβλέπει παράταση με συμφωνία/απόφαση — μπορεί να συνεχίσει με τον ίδιο",
    "exhaust": "⚠ Διάρκεια «μέχρι εξάντλησης του ποσού» — η λήξη μπορεί να μετακινηθεί",
    "no_option": "✓ Η σύμβαση γράφει ρητά ότι δεν έχει προαίρεση/ανανέωση",
    "silent": "Δεν αναφέρεται προαίρεση ή παράταση στη σύμβαση",
}
