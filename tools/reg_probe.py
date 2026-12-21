"""Dev: run fek_watch parsers over a week of real Β΄ issues + some known ones. Read-only."""
import os
import subprocess
import sys

sys.path.insert(0, os.getcwd())
subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "poppler-utils"], capture_output=True)
import fek_watch as fw  # noqa: E402

cases = [("2", 2025, 2186), ("2", 2025, 5472), ("2", 2025, 463), ("2", 2025, 4250), ("1", 2024, 195), ("1", 2026, 103)]
cases += [("2", 2026, n) for n in range(7420, 7602)]
hits = total = 0
for issue, year, num in cases:
    try:
        url, txt = fw.pdf_text(issue, year, num)
    except Exception as e:  # noqa: BLE001
        print("ERR", num, e)
        continue
    if txt is None:
        print("MISSING", issue, year, num)
        continue
    if issue == "2":
        for t in fw.contents_titles(txt):
            total += 1
            tp = fw.topics_of(t)
            if tp and not fw.NOISE.search(fw.fold(t)):
                hits += 1
                print("HIT", fw.ISSUES[issue], num, year, tp, "|", t[:260])
            elif num in (2186, 5472, 463, 4250):
                print("MISS", num, year, tp, "|", t[:260])
    else:
        lt = fw.law_title(txt)
        print("LAW", num, year, fw.topics_of(lt), "|", lt[:200])
        for s in fw.body_mentions(txt):
            print("   amend", s[:260])
print("SUMMARY titles", total, "hits", hits)
