"""Dev: read ΚΥΑ 358/9388/2022 (Β΄ 3093/2022) Art. 1-2, ν. 4795/2021 art. 9 (Α΄ 62/2021)
and its amendment by ν. 4940/2022 (Α΄ 112/2022). Read-only."""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.getcwd())
subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "poppler-utils"], capture_output=True)
import fek_watch as fw  # noqa: E402


def show(issue, year, num, start_mark, a_mark, b_mark, span=9000):
    url, txt = fw.pdf_text(issue, year, num)
    print("=" * 20, f"{issue} {num}/{year}", url, "MISSING" if txt is None else len(txt))
    if not txt:
        return
    flat = re.sub(r"[ \t]+", " ", txt)
    i = flat.find(start_mark)
    a = flat.find(a_mark, max(i, 0))
    b = flat.find(b_mark, a + 10) if b_mark else -1
    if a < 0:
        print("NOT FOUND", a_mark)
        return
    print(flat[a:b] if b > a else flat[a:a + span])


show("2", 2022, 3093, "358/9388", "Άρθρο 1", "Άρθρο 3")
show("1", 2021, 62, "Σύσταση, οργάνωση και στελέχωση", "Άρθρο 9\nΣύσταση", "Άρθρο 10\n")
url, txt = fw.pdf_text("1", 2022, 112)
print("=" * 20, "Α 112/2022", url, "MISSING" if txt is None else len(txt))
if txt:
    flat = re.sub(r"[ \t]+", " ", txt)
    for m in re.finditer(r"άρθρου 9 του ν\. ?4795", flat):
        print("---", flat[max(0, m.start() - 600): m.start() + 2500])
