#!/usr/bin/env python3
"""Re-run the seven blank (disease, year) searches to classify them.

evidence.ipynb records 365 populated cells out of 12 x 31 = 372. The seven
absent cells fall in neuromyelitis optica and traumatic brain injury. This
re-queries PubMed for exactly those cells. A count of 0 today means the
original search was empty; a non-zero count means the record was lost at
collection time and the cell needs recollecting.

Needs network. Set NCBI_API_KEY to raise the rate limit.
"""
import json, os, sys, time
import httpx

BLANKS = {
    "Neuromyelitis Optica": [1996, 1997, 2000, 2003],
    "Brain Injuries, Traumatic": [1999, 2002, 2009],
}
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
EXTRA = "drug therapy[Subheading]"

def main():
    key = os.environ.get("NCBI_API_KEY")
    common = {"tool": "DrugRePurposeIR", "email": os.environ.get("NCBI_EMAIL", "")}
    if key:
        common["api_key"] = key
    delay = 0.11 if key else 0.34
    verdicts = []
    with httpx.Client(follow_redirects=True) as client:
        for disease, years in BLANKS.items():
            for year in years:
                term = (f'"{disease}"[MeSH Terms] AND hasabstract[text] '
                        f"AND {year}:{year}[pdat] AND ({EXTRA})")
                r = client.get(EUTILS, params={**common, "db": "pubmed",
                                               "term": term, "retmode": "json",
                                               "retmax": 1}, timeout=60)
                r.raise_for_status()
                n = int(json.loads(r.text)["esearchresult"]["count"])
                verdict = "empty search" if n == 0 else "NON-EMPTY - record lost"
                print(f"{disease:28} {year}  count={n:5}  {verdict}", flush=True)
                verdicts.append((disease, year, n, verdict))
                time.sleep(delay)
    lost = [v for v in verdicts if v[2] > 0]
    print()
    if lost:
        print(f"{len(lost)} of 7 cells return results today: these were not empty searches.")
    else:
        print("All 7 cells return zero today: every blank is an empty search, not a failure.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
