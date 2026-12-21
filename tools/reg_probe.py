"""Dev: test fek_watch parsers on real issues. Read-only (writes nothing)."""
import os
import subprocess
import sys

sys.path.insert(0, os.getcwd())
subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "poppler-utils"], capture_output=True)
import fek_watch as fw  # noqa: E402

for issue, num in (("2", 7601), ("2", 7600), ("2", 7550), ("2", 2186), ("2", 5472), ("1", 103), ("1", 195)):
    year = 2024 if (issue, num) == ("1", 195) else (2025 if num in (2186, 5472) else 2026)
    url, txt = fw.pdf_text(issue, year, num)
    if txt is None:
        print("MISSING", issue, num)
        continue
    print("=" * 10, fw.ISSUES[issue], num, year, fw.issue_date(txt))
    if issue == "2":
        for t in fw.contents_titles(txt):
            tp = fw.topics_of(t)
            print("  ", "HIT" if tp and not fw.NOISE.search(fw.fold(t)) else "   ", tp, "|", t[:230])
    else:
        print("  LAW", fw.law_title(txt)[:300], fw.topics_of(fw.law_title(txt)))
        for s in fw.body_mentions(txt):
            print("   mention", s[:300])
