#!/usr/bin/env python3
"""Identify the PMIDs behind the four non-empty blank cells and date them.

A blank cell that returns results today has two possible causes: the record
was lost at collection, or PubMed indexed the paper (or added the MeSH
subheading) after the collection ran. Entrez dates distinguish them.
"""
import json, os, sys, time
from xml.etree import ElementTree
import httpx

CELLS = [("Neuromyelitis Optica", 2000), ("Brain Injuries, Traumatic", 1999),
         ("Brain Injuries, Traumatic", 2002), ("Brain Injuries, Traumatic", 2009)]
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

def main():
    key = os.environ.get("NCBI_API_KEY")
    common = {"tool": "DrugRePurposeIR", "email": os.environ.get("NCBI_EMAIL", "")}
    if key:
        common["api_key"] = key
    delay = 0.11 if key else 0.34
    with httpx.Client(follow_redirects=True) as c:
        for disease, year in CELLS:
            term = (f'"{disease}"[MeSH Terms] AND hasabstract[text] '
                    f'AND {year}:{year}[pdat] AND (drug therapy[Subheading])')
            r = c.get(f"{BASE}/esearch.fcgi", params={**common, "db": "pubmed",
                      "term": term, "retmode": "json", "retmax": 20}, timeout=60)
            ids = json.loads(r.text)["esearchresult"]["idlist"]
            time.sleep(delay)
            if not ids:
                continue
            f = c.get(f"{BASE}/efetch.fcgi", params={**common, "db": "pubmed",
                      "id": ",".join(ids), "retmode": "xml"}, timeout=60)
            time.sleep(delay)
            root = ElementTree.fromstring(f.text)
            print(f"\n{disease} {year}")
            for art in root.findall(".//PubmedArticle"):
                pmid = art.findtext(".//PMID", "")
                rev = art.find(".//DateRevised")
                revised = "-".join(rev.findtext(t, "?") for t in ("Year","Month","Day")) if rev is not None else "?"
                hist = art.findall(".//PubMedPubDate[@PubStatus='entrez']")
                entrez = "-".join(hist[0].findtext(t, "?") for t in ("Year","Month","Day")) if hist else "?"
                title = (art.findtext(".//ArticleTitle", "") or "")[:70]
                print(f"  PMID {pmid}  entrez {entrez}  revised {revised}")
                print(f"       {title}")
    print("\nIf 'revised' postdates your collection date, retroactive MeSH")
    print("indexing explains the gap and nothing was lost.")

if __name__ == "__main__":
    raise SystemExit(main())
