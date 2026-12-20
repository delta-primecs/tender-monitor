"""Dev: population of Greek municipalities (census 2021) from Wikidata.

Prints one JSON object {label: population} between POP_JSON markers so it
can be pulled from the run log. No secrets, read-only.
"""
import json
import requests

Q = """
SELECT ?m ?label ?pop ?date WHERE {
  ?m wdt:P31 wd:Q1349648 .
  ?m rdfs:label ?label FILTER(lang(?label) = "el") .
  ?m p:P1082 ?st . ?st ps:P1082 ?pop .
  OPTIONAL { ?st pq:P585 ?date }
}"""

r = requests.get("https://query.wikidata.org/sparql",
                 params={"query": Q, "format": "json"},
                 headers={"User-Agent": "tender-monitor-dev/1.0"}, timeout=120)
r.raise_for_status()
best = {}
for b in r.json()["results"]["bindings"]:
    lab = b["label"]["value"]
    pop = int(float(b["pop"]["value"]))
    d = b.get("date", {}).get("value", "")[:10]
    cur = best.get(lab)
    if cur is None or d > cur[1]:
        best[lab] = (pop, d)
years = {}
for p, d in best.values():
    years[d[:4]] = years.get(d[:4], 0) + 1
print("municipalities:", len(best), "by year:", years)
print("POP_JSON_START")
print(json.dumps({k: v for k, v in sorted(best.items())}, ensure_ascii=False))
print("POP_JSON_END")
