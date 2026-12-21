"""Dev: run fek_watch parsers over real issues (raw text). Read-only."""
import os
import subprocess
import sys

sys.path.insert(0, os.getcwd())
subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "poppler-utils"], capture_output=True)
import fek_watch as fw  # noqa: E402

cases = [("2", 2025, 2186), ("2", 2025, 5472), ("2", 2025, 463), ("2", 2025, 4250), ("2", 2025, 4241),
         ("1", 2024, 195), ("1", 2026, 103)]
cases += [("2", 2026, n) for n in (7444, 7511, 7587, 7600, 7601)]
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
        ts = fw.contents_titles(txt)
        if num in (7601, 5472, 2186):
            i = txt.find("Φύλλου")
            print("RAWHEAD", num, repr(txt[i:i + 700]))
        for t in ts:
            total += 1
            tp = fw.topics_of(t)
            t = t.split(" ‖ ")[0]
            if tp and not fw.NOISE.search(fw.fold(t)):
                hits += 1
                print("HIT", fw.ISSUES[issue], num, year, tp, "|", t[:260])
            elif year == 2025:
                print("MISS", num, year, tp, "|", t[:260])
    else:
        lt = fw.law_title(txt)
        print("LAW", num, year, fw.topics_of(fw.fold(lt).split(" — ")[-1]), "|", lt[:200])
        for s in fw.body_mentions(txt):
            print("   amend", s[:260])
print("SUMMARY titles", total, "hits", hits)
