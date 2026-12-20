"""Dev: permanent population of Greek municipalities, census 2021 (ΕΛΣΤΑΤ).

Downloads ΕΛΣΤΑΤ's official "permanent population by settlement" workbook and
prints every row that is a municipality total (level label ΔΗΜΟΣ) as JSON
between POP_JSON markers, to be pulled from the run log. Read-only.
"""
import io
import json
import subprocess
import sys

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "openpyxl"], check=True)
import openpyxl  # noqa: E402
import requests  # noqa: E402

URL = ("https://www.statistics.gr/documents/20181/17286366/"
       "MON_PLI_DHM_OIKISN_2021.xlsx")
r = requests.get(URL, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
r.raise_for_status()
wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
for ws in wb.worksheets:
    print("sheet:", ws.title, ws.max_row, ws.max_column)
    rows = list(ws.iter_rows(values_only=True))
    for row in rows[:12]:
        print("HEAD", row)
    out = []
    for row in rows:
        cells = [c for c in row if c is not None]
        if any(isinstance(c, str) and c.strip().upper().startswith("ΔΗΜΟΣ")
               for c in cells):
            out.append([str(c) for c in row])
    print("municipality rows:", len(out))
    print("POP_JSON_START")
    print(json.dumps(out, ensure_ascii=False))
    print("POP_JSON_END")
