#!/usr/bin/env python3
"""Resolve the in-scope drugs that have no exact Drugs@FDA ingredient match.

C2 asks for a decided salt rule applied to every exclusion, with sources, and
with uncertain matches left unresolved. The rule is implemented in
`team.strip_salt`. This applies it to each exclusion against the live openFDA
Drugs@FDA endpoint and records the actual FDA ingredient name, the
application evidencing it, and whether the rule resolves the mismatch.

Only products with exactly ONE active ingredient are considered, matching the
"original single-ingredient" basis the catalogue already uses.
"""
from __future__ import annotations

import csv, json, sys, time, urllib.parse
from pathlib import Path

import httpx

sys.path.insert(0, "src")
from drug_repurpose_ir.team import normalize, strip_salt  # noqa: E402

API = "https://api.fda.gov/drug/drugsfda.json"


def classify(drug_name: str, records: list) -> tuple:
    """Return (verdict, fda_ingredient, application) for one drug."""
    key = normalize(drug_name)
    if not records:
        return "no_single_ingredient", "", ""
    bases = {}
    for ing, app in records:
        n = normalize(ing)
        if n == key:
            return "exact_match", ing, app
        base = strip_salt(n)
        bases.setdefault(base or n, (ing, app))
    if key in bases:
        ing, app = bases[key]
        return "salt_resolved", ing, app
    if len(bases) == 1:
        ing, app = next(iter(bases.values()))
        return "synonym_needs_mapping", ing, app
    return "ambiguous_unresolved", " | ".join(i for i, _ in bases.values()), ""


def lookup(client, name):
    params = {"search": f'openfda.generic_name:"{name}"', "limit": "50"}
    try:
        r = client.get(API, params=params, timeout=60)
    except httpx.HTTPError:
        return []
    if r.status_code == 404:
        return []
    r.raise_for_status()
    out = []
    for result in r.json().get("results", []):
        app = result.get("application_number", "")
        for product in result.get("products", []):
            ingredients = product.get("active_ingredients", [])
            if len(ingredients) != 1:
                continue
            out.append((ingredients[0].get("name", ""), app))
    return out


def main():
    review = json.loads(Path("site/snapshot/review-items.json").read_text())
    names = sorted({r["drug_name"] for r in review["rows"] if r["drug_name"]})
    appkeys = {k.upper() for k in review["applications"]}
    missing = [n for n in names if n.upper() not in appkeys]
    ids = {}
    for r in review["rows"]:
        ids.setdefault(r["drug_name"], set()).add(r["drug_id"])
    out = Path("docs/audit/review")
    out.mkdir(parents=True, exist_ok=True)
    rows, unresolved = [], []
    print(f"Resolving {len(missing)} exclusions against openFDA\n", flush=True)
    with httpx.Client(follow_redirects=True) as client:
        for name in missing:
            records = lookup(client, name)
            verdict, ingredient, app = classify(name, records)
            url = f"{API}?search=" + urllib.parse.quote(f'openfda.generic_name:"{name}"')
            drug_ids = "|".join(sorted(ids.get(name, [])))
            rows.append({
                "drug_name": name, "drugbank_ids": drug_ids,
                "fda_ingredient": ingredient, "application": app,
                "salt_stripped": strip_salt(normalize(ingredient)) if ingredient else "",
                "rule_resolves": "yes" if verdict == "salt_resolved" else "no",
                "verdict": verdict, "source": url,
            })
            if verdict in ("synonym_needs_mapping", "ambiguous_unresolved",
                           "no_single_ingredient"):
                unresolved.append((drug_ids, name, verdict, ingredient))
            print(f"  {name:28} {verdict:22} {ingredient}", flush=True)
            time.sleep(0.3)
    with (out / "C2-ingredients.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with (out / "C2-unresolved-ids.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["drugbank_ids", "drug_name", "verdict", "fda_ingredient_seen"])
        w.writerows(unresolved)
    counts = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print("\nSummary")
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {k:24} {v}")
    print(f"\nWrote {out/'C2-ingredients.csv'} ({len(rows)} rows)")
    print(f"Wrote {out/'C2-unresolved-ids.csv'} ({len(unresolved)} unresolved)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
