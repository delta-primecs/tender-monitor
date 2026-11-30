"""Republished duplicates in data/contracts.jsonl.

ΚΗΜΔΗΣ often republishes the same contract under a new ΑΔΑΜ (corrections,
re-uploads), with the title or the contractor name written slightly
differently.

Rule (user's choice, 30/11/2026): of a group of duplicates we KEEP THE MOST
RECENT one (latest signing date; on the same date the later ΑΔΑΜ, i.e. the
later publication). The others get superseded_by=<kept adam> and dup=True,
which every builder already excludes.

A duplicate needs the SAME amount (rounded to €1). Look-alikes with a
DIFFERENT amount are never merged: both stay live and carry `dup_value`
(the other ΑΔΑΜ / amount / date), so the screen can flag them for review.

  Rule 1  same organisation, signing date, subject, contractor, amount
  Rule 2  same organisation, service, contractor, amount, within 31 days
          (re-upload with a reworded title — Δυτική Σάμος, LEVER 2021)
  Check   same organisation, subject, contractor, within 31 days, but a
          different amount  →  dup_value on both, nothing merged

Every run starts from scratch (previous dup marks are cleared first), so
changing the rule re-applies it to the whole store.
"""
import collections
import json
import re
import unicodedata
from datetime import date

PATH = "data/contracts.jsonl"
WINDOW = 31


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\W", "", s)


def amount(r):
    try:
        return round(float(r.get("value") or 0))
    except (TypeError, ValueError):
        return 0


def key(r):
    """Same-day duplicate key (also used by enrich_store as fingerprint)."""
    return (str(r.get("orgkey")), r.get("signed"), norm(r.get("subject"))[:60],
            norm(r.get("holder"))[:8], amount(r))


def newest_first(r):
    return (r.get("signed") or "", r.get("adam") or "")


def days(a, b):
    return abs((date.fromisoformat(a["signed"][:10]) - date.fromisoformat(b["signed"][:10])).days)


def mark(r, keep):
    r["superseded_by"] = keep["adam"]
    r["dup"] = True


def main():
    recs = [json.loads(l) for l in open(PATH, encoding="utf-8") if l.strip()]

    # start clean: undo previous dedupe decisions (not amendment supersessions)
    for r in recs:
        if r.pop("dup", None):
            r.pop("superseded_by", None)
        r.pop("dup_value", None)

    def live():
        return [r for r in recs if not r.get("superseded_by") and not r.get("excluded")
                and r.get("signed")]

    n1 = n2 = 0
    # Rule 1 — identical contract published more than once
    g1 = collections.defaultdict(list)
    for r in live():
        if r.get("subject"):
            g1[key(r)].append(r)
    for g in g1.values():
        if len(g) > 1:
            g.sort(key=newest_first, reverse=True)
            for r in g[1:]:
                mark(r, g[0]); n1 += 1

    # Rule 2 — re-upload with reworded title, same amount, within 31 days
    g2 = collections.defaultdict(list)
    for r in live():
        if r.get("holder") and amount(r):
            g2[(str(r.get("orgkey")), r.get("service"), norm(r.get("holder"))[:8], amount(r))].append(r)
    for g in g2.values():
        if len(g) < 2:
            continue
        g.sort(key=newest_first, reverse=True)          # newest first
        keep = g[0]
        for r in g[1:]:
            if days(r, keep) <= WINDOW:
                mark(r, keep); n2 += 1
            else:
                keep = r

    # Check — same contract look-alike but a DIFFERENT amount: flag, never merge
    g3 = collections.defaultdict(list)
    for r in live():
        if r.get("subject") and r.get("holder") and not r.get("amendment"):
            g3[(str(r.get("orgkey")), norm(r.get("subject"))[:60], norm(r.get("holder"))[:8])].append(r)
    flagged = 0
    for g in g3.values():
        if len(g) < 2:
            continue
        for r in g:
            others = [o for o in g if o is not r and amount(o) != amount(r) and days(o, r) <= WINDOW]
            if others:
                r["dup_value"] = [{"adam": o["adam"], "value": o.get("value"), "signed": o["signed"]}
                                  for o in sorted(others, key=newest_first, reverse=True)]
                flagged += 1

    with open(PATH, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_live = sum(1 for r in recs if not r.get("superseded_by") and not r.get("excluded"))
    print(f"Dedupe (keep newest): rule1 {n1} · rule2 {n2} · different-amount look-alikes "
          f"flagged {flagged} · live {n_live}/{len(recs)}")


if __name__ == "__main__":
    main()
