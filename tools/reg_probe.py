"""Dev: ΦΕΚ — can we list a year's Β/Α issues and read each PDF? Read-only."""
import json
import subprocess
import time
import requests

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})
API = "https://searchetv99.azurewebsites.net/api"
BLOB = "https://ia37rg02wpsa01.blob.core.windows.net/fek"

for issue in ("1", "2"):
    t = time.time()
    r = S.post(API + "/search", json={"selectYear": ["2026"], "selectIssue": [issue]}, timeout=120)
    d = json.loads(r.json()["data"] or "[]")
    nums = sorted(int(x["search_DocumentNumber"]) for x in d)
    print("LIST issue", issue, "rows", len(d), "max", nums[-1] if nums else None,
          "last dates", [x["search_PublicationDate"] for x in d[-3:]], f"{time.time()-t:.1f}s")

for issue, num in (("02", 7601), ("01", 103)):
    url = f"{BLOB}/{issue}/2026/2026{issue}{num:05d}.pdf"
    r = S.get(url, timeout=120)
    print("PDF", url, r.status_code, len(r.content))
    if r.ok:
        open("/tmp/f.pdf", "wb").write(r.content)
        subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "poppler-utils"], capture_output=True)
        txt = subprocess.run(["pdftotext", "-layout", "/tmp/f.pdf", "-"], capture_output=True, text=True).stdout
        print("TEXT", len(txt), "κυβερνοασφάλ" in txt.lower(), txt[:1500].replace("\n", " | "))
