"""Dev: read ΚΥΑ 358/9388/2022 (Β΄ 3093/2022) Art. 3 and its 2023 amendment (Β΄ 520/2023). Read-only."""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.getcwd())
subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "poppler-utils"], capture_output=True)
import fek_watch as fw  # noqa: E402

for year, num, marks in ((2022, 3093, ["358/9388"]), (2023, 520, ["358/9388"])):
    url, txt = fw.pdf_text("2", year, num)
    print("=" * 20, f"Β΄ {num}/{year}", url, "MISSING" if txt is None else len(txt))
    if not txt:
        continue
    flat = re.sub(r"[ \t]+", " ", txt)
    i = flat.find(marks[0])
    if year == 2022:
        a = flat.find("Άρθρο 3", i)
        b = flat.find("Άρθρο 4", a)
        print(flat[a:b] if a > 0 else flat[i:i + 9000])
    else:
        print(flat[max(0, i - 1500): i + 6000])
