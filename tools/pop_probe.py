"""Dev: permanent population of Greek municipalities, census 2021 (ΕΛΣΤΑΤ).

Downloads ΕΛΣΤΑΤ's official "permanent population by settlement" workbook and
prints its rows (first sheet) as JSON between POP_JSON markers, keeping only
rows whose text mentions ΔΗΜΟΣ, to be pulled from the run log. Read-only.
Parses the .xlsx with the standard library only.
"""
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET

import requests

URL = ("https://www.statistics.gr/documents/20181/17286366/"
       "MON_PLI_DHM_OIKISN_2021.xlsx")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

r = requests.get(URL, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
r.raise_for_status()
z = zipfile.ZipFile(io.BytesIO(r.content))
print("files:", [n for n in z.namelist() if n.startswith("xl/worksheets")])
shared = []
if "xl/sharedStrings.xml" in z.namelist():
    for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
        shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))


def col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


rows = []
sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
for row in ET.fromstring(z.read(sheet)).iter("{%s}row" % NS["m"]):
    vals = {}
    for c in row.findall("m:c", NS):
        v = c.find("m:v", NS)
        if v is None:
            is_ = c.find("m:is", NS)
            txt = "".join(t.text or "" for t in is_.iter("{%s}t" % NS["m"])) if is_ is not None else None
        else:
            txt = shared[int(v.text)] if c.get("t") == "s" else v.text
        if txt is not None:
            vals[col(c.get("r"))] = txt
    if vals:
        rows.append([vals.get(i, "") for i in range(max(vals) + 1)])
print("rows:", len(rows))
for x in rows[:15]:
    print("HEAD", x)
keep = [x for x in rows if any("ΔΗΜΟΣ" in str(v).upper() or "ΔΗΜΟΥ" in str(v).upper() for v in x)]
print("municipality-like rows:", len(keep))
print("POP_JSON_START")
print(json.dumps(keep, ensure_ascii=False))
print("POP_JSON_END")
