# Rebuilding the neurological study

These instructions reproduce the original baseline. The same prepared data and index support [repurposing search and paper review](repurposing.md). The [hosted tracker](https://rounakbanik.github.io/medir/tracker/#evidence) lets the team review papers without rebuilding.

The main configuration is [configs/neuro.yaml](../configs/neuro.yaml). The old [mixed pilot](pilot.md) still uses `configs/default.yaml` and the original folders. Never add the pilot PubMed results or the supplemental anchor query to the annual sample. An unqualified `drugir run` uses the pilot.

## Inputs

Place the supplied files under the root of the checkout. The archive intentionally omits raw PubMed text, the team exports, FDA data, models and environment files. The code archive has a small synthetic corpus and a numeric replay. Full text search on the 12-disease corpus requires access to the team's inputs.

```text
data_new/
  RAW/PUBMED/{als,alzheimer,epilepsy,huntington,migraine,multiple_sclerosis,
              narcolepsy,neuromyelitis_optica,parkinson,sma,stroke,tbi}.jsonl
  Processed/drugs.csv
  Processed/drug_bbb.csv
  Processed/b3db_clean.csv  # source check only
  Processed/repodb_all.csv
  Processed/repodb_pairs_in_scope.csv
data/raw/openfda/drugsfda-000.json.zip
```

The FDA archive for this run is the 2026-11-06 export. `drugir fetch --config configs/neuro.yaml --source openfda` downloads the currently available bulk data if the file is absent. A new export can change eligibility. Compare the file hashes in `results/ingestion-report.json`, where `team/` means `data_new/` and `raw/` means `data/raw/`. The importer reads the supplied mappings. The separate B3DB check uses the optional cleaned source file and records its digest in `lookup-checks.json`. Original PubMed query logs and the scripts used to make the team CSVs are unavailable. The replay reconstructs the pipeline from these inputs and cannot recreate the collection from the live APIs.

## Build and run

Use the environment in the [main guide](../README.md). For lexical search only, run the following.

```bash
drugir run --config configs/neuro.yaml
drugir search "Migraine" --config configs/neuro.yaml --method bm25 --k 5
drugir search DB01048 --config configs/neuro.yaml --direction drug-to-disease
drugir serve --config configs/neuro.yaml --port 8650
```

The complete run includes preparation, indexing, eight variants, sensitivity checks, offline replay, local benchmark publication and seven editable SVG figures. It may take hours on CPU. Use a fresh run name. The scripts never upload the results.

```bash
python scripts/reproduce.py --name study
python scripts/verify_results.py runs/neuro/study/results
drugir search "Migraine" --config configs/neuro.yaml --method hybrid --feasibility
drugir search "Migraine" --config configs/neuro.yaml --method hybrid --aggregation sum
drugir serve --config configs/neuro.yaml --port 8650
```

The recorded document build used `--embedding-device mps` on Apple silicon. CPU is the portable default for both encoding and serving. On Apple silicon the document encoder uses half precision, stores normalized vectors as float32 and keeps the query model on CPU. Small floating-point differences can move ties across hardware. The pinned checkpoints use `artifacts/models` unless `HF_HOME` points elsewhere. After caching both models, `HF_HUB_OFFLINE=1` disables network lookup. The CLI reuses an existing compatible final matrix across devices. To compare precision, use separate index folders. The embedding cache keys include the text batch, checkpoint, length limit, batch size, precision and device. A label change alone leaves the index unchanged. A metadata change rebuilds the index and can reuse unchanged text batches. Restart the server after changes.

```bash
drugir doctor --config configs/neuro.yaml
drugir index --config configs/neuro.yaml --dense --embedding-device mps
drugir evaluate --config configs/neuro.yaml --methods random,bm25,bm25+feasibility,dense,hybrid,hybrid+feasibility,abc,cross-encoder --output runs/neuro/recheck
python scripts/analyze_run.py runs/neuro/recheck --publish
python scripts/figures.py runs/neuro/recheck/results
python scripts/review_app.py runs/neuro/recheck/review
python scripts/replay.py runs/neuro/recheck
python scripts/package.py runs/neuro/recheck/results
```

The last command validates the study and writes `delivery/DrugRePurposeIR-code.zip`. The app uses a matching `runs/neuro/study.json` for its benchmark tab. Each run keeps the original per-query results, rankings with excerpts, query manifest, configuration, package versions and hashes. The compact archive strips excerpts and machine-specific paths. Inspect `SHA256SUMS` in the archive. For local tests run `python -m pytest -q`, `ruff check src tests scripts` and `ruff format --check src tests scripts`. The separate reference suite requires original course fixtures outside the ZIP.

## What each stage does

1. **Collection.** Merge repeated PMIDs in sorted file order and retain every query key. Keep English abstracts of at least 150 characters after removing markup and collapsing whitespace. Exclude retractions, errata, editorials, comments and letters, then article years outside 1995–2025, then duplicate cleaned abstracts. Preserve year precision using December 31 for the stored date. The full collection ledger is `data/processed/neuro/collection.jsonl`. The compact `pmids.jsonl` records identifiers and exclusions. A zero in `annual.csv` means that no input row was observed for that query cell.
2. **Links.** Diseases come from source query tags plus exact MeSH name and identifier matches. The team catalogue provides one canonical entry per DrugBank key. Terms must have at least four normalized characters and match whole normalized words in the title or abstract. Chemical metadata alone never links a drug. Raw alternative names sharing an identifier are not aliases. Two blank catalogue names remain unresolved, without text links. Only a single-ingredient match to an original approved FDA application qualifies a drug candidate by default. An unmatched drug has unknown approval evidence. A drug used as the query can still be searched.
3. **Direct methods.** The [course tokenizer and index](../src/drug_repurpose_ir/ir) use title, abstract and MeSH for BM25. PubMedBERT uses title and abstract, truncated at 512 tokens. Each retrieves up to 200 papers using the resolved name and aliases. Hybrid sums reciprocal ranks with offset 60 and retains the top 200. The general MS MARCO MiniLM variant scores query and paper pairs in batches over that same fused pool. A paper must link both entities. The candidate's highest paper score, divided by the query's largest positive candidate score, gives the main retrieval score. Degenerate pools use the fallback in [engine.py](../src/drug_repurpose_ir/engine.py). Optional sum and top-three mean settings change aggregation.
4. **BBB.** A CNS pair gets +0.15 for BBB+ or −0.15 for BBB− when enabled. Other labels add zero. The heuristic is fixed and uncalibrated. Ties break by ascending canonical entity ID. All 12 diseases here are CNS, so reverse rankings receive one constant offset. Scores can exceed one. The excerpt finder favors sentences with both names and labels the fallback.
5. **Other baselines.** Seeded random samples the eligible catalogue by random scores. ABC bridges through non-entity MeSH terms, excludes the query's papers on the candidate side, weights bridges by query frequency and inverse document frequency, then divides by candidate document count. Its cited papers can be indirect. See [the reference code manifest](../src/drug_repurpose_ir/ir/provenance.json) for the division between assignments and project adapters.
6. **Outcome evaluation.** Only after linking, group repoDB events using the team's mapped indication strings and DrugBank IDs. Count any grouped approval as positive. Flag approved plus stopped groups and rerun a sensitivity check excluding them. Only stopped outcomes count as a judged negative. They do not establish ineffectiveness. Missing pairs are unjudged. Score known indications retrospectively. No verified outcome and earlier distinct indication dates support a temporal test.

## Reading the exports

| File in `results/` | Contents |
|---|---|
| `diseases.csv`, `annual.csv`, `ingestion-report.json` | Data, label distribution and provenance. Disease totals overlap. |
| `metrics.csv`, `per-query.csv`, `paired.csv` | Means by query within direction and matched differences with 1,000 query bootstrap resamples, seed 650. The eight forward queries give coarse, descriptive intervals. |
| `replay.jsonl` | One ID ranking per method per query. `scripts/verify_results.py` checks the six displayed quantities at five cutoffs independently of the IR package. |
| `positive-traces.csv`, `losses.csv` | One stage per known positive and direction for each direct baseline, including blocked and unretrieved pairs. Query-level precision claims need more judgments. |
| `paper-traces.csv` | Full first-stage ranks, scores, query links, candidate IDs and eligibility for the forward hybrid pool. Eligible IDs and BBB states are in matching order. The verifier independently rebuilds the best, adjusted and summed rankings from these rows. |
| `bbb-by-disease.csv`, `bbb-movements.csv` | Same-query changes, label composition, entrants and exits. A missing rank beyond the saved 20 is bounded. |
| `policies.csv` | Rescoring under any approval, the update's extra-indication rule and removal of mixed outcomes. Query subsets differ between rules. |
| `weights.csv`, `experiments.csv`, `aggregation.csv`, `sum-rankings.jsonl` | Exploratory sensitivity to weight, aggregation and the approval gate. The final two files also cover the reverse direction. No held-out tuning set. |

Recall divides by all positives for that query, including unreachable ones. Reciprocal rank uses the first positive, with zero if absent. Binary nDCG uses a log discount and the ideal list of all judged positives at the cutoff. The unjudged fraction divides by actual returned length and uses zero on an empty list. The empty rate is reported separately. Each eligible query has equal weight. The starter MAP denominator is nonstandard, so use the other metrics for comparisons. The legacy pooled block in `summary.json` mixes directions and is retained for compatibility only.

## Review and rerun

Original exports stay unchanged. The analysis writes `review/` alongside `results/`. Open `review/Review.html` locally to check source events and save only recorded decisions. Download the decision files before closing the tab. A reviewer can supply only the rows they intend to override as UTF-8 CSV under `data_new/Reviewed/`.

- `pairs.csv` columns are `drug_id,disease_id,decision,reviewer,reason`. Use the team tags with underscores and a decision of `relevant`, `non_relevant` or `unjudged`.
- `ingredients.csv` columns are `drug_id,ingredient,reviewer,reason`. One record per DrugBank ID, with an exact verified ingredient from the approved FDA export. This changes eligibility and retains the original text matcher. Never accept a suggestion solely because the spelling is similar.
- Resolve identity or BBB changes with the data owner in corrected, versioned copies of the upstream mapping tables. Update all affected tables together and retain the prior release. Recompute the study after any change. If new labels introduce a new query, the earlier sensitivity checks may need their own search run.

Use `python scripts/reproduce.py --name reviewed` with any appropriate device option. Inspect the new counts and queue before relying on it. Check that the browser's index, labels in the benchmark file and figure footers match the new run.


## Source checks and local review tools

- **Pair mappings**. Open `Review.html`. The FDA panel lists application numbers for exact or potential ingredient matches. Look up the product, route and application in `approval-sources.csv`. This source table covers names shown in the pair review. Each ingredient may correspond to several products. An application date pertains to a product. It does not date a specific indication. The original approved submission rule can include discontinued products.
- **BBB records**. `bbb-sources.csv` links matches to one-based data rows in the optional cleaned B3DB file. The audit checks the union of normalized and salt-stripped source names and de-duplicates identical row keys. It removes the final token of the catalogue name for entries marked `name_no_salt` in this export. `bbb-review.csv` includes conflicts, stripped names on either side and mismatches. This text join reproduced the supplied counts and states for this snapshot. It cannot establish chemical equivalence or recover the original script. The scorer continues to use `drug_bbb.csv`.
- **Paper evidence**. `Papers.html` shows the title and cleaned abstract for one highest-scoring paper from each top-five candidate in BM25, hybrid and adjusted hybrid forward results. Identical disease, drug and PMID triples share an item. Items are shuffled with the run seed. This local page contains neither ranks nor method names. Agree on the fields and reviewer responsibilities before reading. Download each person's CSV before closing. `paper-key.csv` restores the method and rank by item number after review. Keep these notes separate from pair judgments.
- **Data handling**. The source review pages, review exports, raw rankings and original literature stay local. Only source templates, identifiers, derived results and the compact viewer are included in the code archive. Rebuild local materials for each reviewed run. Never transfer review item numbers to a different run without checking all identifiers.
