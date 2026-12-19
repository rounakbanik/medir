# Technical audit · DrugRePurposeIR

> Historical audit of the November pilot, before the neurological import. See [current submission status](../submission-status.md) for the chosen labels, the working app and the new runs.

[Action checklist](README.md) · [Executed data checks](evidence.ipynb) · [Frontend plan](frontend-plan.md)

Scope covers the repository at `d81c815`, the two local collections, the saved November runs and the supplied course files. Findings describe the observed implementation. The counts from diagnostic screening and the proposed next steps are separate from completed project experiments.

## TA feedback

The [feedback image](../../Feedback%20on%20Project%20Update.png) records two separate three-point deductions. Address both explicitly in the team's own work.

| Concern | What the evidence establishes | What must be demonstrated |
|---|---|---|
| Methodology · sampling | The 150 cap applies to query disease × query year in the teammate data. One PMID can receive several disease tags. The pilot uses a different sampler. | Show query-level counts and distinct post-linking counts side by side. Reconcile one example from start to finish. |
| Methodology · retrieval unit | PubMed papers supply evidence. repoDB supplies pair outcomes independently. Several papers can point to one entity for a fixed query. | Trace paper ranks → unique pair → best-paper score → normalized score → BBB adjustment → final rank. Draw and refer to a chart with the evaluation branch separate. |
| Methodology · feasibility weight | The current default is a fixed, additive 0.15 with sign determined by a drug's label, conditional on a CNS disease. | Explain the sign, scale, neutral states, scope and reason for the choice. Show the actual effect, including any losses. Identify a heuristic weight as such. |
| Evaluation · target mismatch | The pilot measures recovery of known indications. The update's extra-indication rule is more restrictive. Neither file validates feasibility for a specific disease. | State precisely which question each measurement answers. Keep label composition descriptive. Never equate co-mention, approval for another condition or BBB status with clinical suitability. |
| Evaluation · manual judgments | No reviewed patient-level, expert feasibility or dated outcome labels were found. The paper and pair examples in the update do not document an annotation process. | If keeping a manual claim, specify the unit, sampling, instructions, reviewer qualifications, blindness to rankings, agreement and disagreement handling. A reader checking what a paper discusses can audit evidence quality. A clinical conclusion requires qualified independent evidence. Otherwise remove any promise of expert validation. |

## Collection reconciliation

### What is present

| Attribute | Existing system · `data` | Teammate · `data_new` | Progress check pp. 3–8 |
|---|---|---|---|
| Literature | 20 disease jobs + 1 abacavir job | 12 neurological JSONL files, no infectious query files | 12 neurological + 12 infectious |
| Sampler | Up to 100 per job over 1990–2026, ranked by relevance | 1995–2025 query years, observed maximum 150 per disease-year | English, MeSH with therapy qualifier, annual cap of 150 |
| Volume | 1,922 retained articles | 34,203 raw rows, 33,020 distinct PMIDs, 32,752 after one explicit audit screen | 75,050 cleaned papers, including 32,828 neurological and 42,394 infectious tags at category level |
| Catalogue | 3,315 drugs, 2,504 with approval evidence | 1,571 drug IDs in the processed drug file, no separate FDA export | 1,571 repoDB drugs |
| Pair labels | 178 usable pairs, 127 positive and 51 negative | 415 pairs, 236 positive, 59 negative, 120 explicitly unjudged | Same 415-pair breakdown as the teammate CSV |
| Eligible evaluation queries | 12 disease, 125 drug | Before review, positives span 18 diseases and 178 drugs across both categories, just 7 diseases and 60 drugs within neurology | Results tables say 12 disease, 125 drug |
| Rebuild status | Acquisition, input checksums, preparation, indices, scores and CLI available locally | No matching importer, full collection manifest, cleaning code or final document export supplied | Original cleaned set and word/mention statistics cannot be verified here |

The update's category counts would imply 172 papers in both categories **if** the union equals 75,050. This is a consistency check only. The 49.1% drug mention rate, 1,091 distinct mentions, 223/222 word mean/median and infectious per-disease totals cannot be carried over. In the pilot, 780/1,922 documents have a drug link and 1,881/1,922 have a disease link. The two linkers are different.

**Existing sample.** [Acquisition](../../src/drug_repurpose_ir/acquisition.py#L198-L268) builds one whole-window query per disease, plus the supplemental query in [the config](../../configs/default.yaml). The extra clause uses a therapy subheading **or** repurposing text. From 2,100 sampled IDs the XML contains 6 book records and 2,094 articles. Removing 58 without abstract text and 3 retracted records leaves 2,033. The [loader](../../src/drug_repurpose_ir/ingestion.py#L246-L304) drops 111 duplicates by ID, DOI or normalized title plus abstract. It does not implement the full update filter list or retain collection tags on repeated XML records.

**Teammate sample.** The [audit notebook](evidence.ipynb) reads every file. The 1,183 repeated rows beyond unique PMIDs must be merged. 359 PMIDs occur under multiple diseases and 299 distinct PMIDs also appear in the pilot. In 365 populated query cells out of 372 possible, 178 hit the 150 cap and none exceeded it. Seven cells have no rows. Logs are needed to distinguish empty searches from missing requests. There are 859 raw rows with a different article year from query year, including 14 with article year 2026. Recounting by article year gives a maximum of 164 for traumatic brain injury in 2018.

| Audit step on the teammate files | Documents left | Interpretation |
|---|---:|---|
| Distinct PMIDs | 33,020 | Retain all query tags |
| English only | 33,017 | 3 distinct PMIDs removed |
| At least 150 characters after markup and whitespace cleanup | 32,979 | 38 removed, including missing text |
| Exclude retractions, errata, editorials, comments and letters | 32,772 | 207 more removed |
| Limit stored article year to 1995–2025 | 32,758 | A separate decision from the query cap |
| Deduplicate exact cleaned abstracts | **32,752** | Six more removed. Without the article-year limit, 32,766 remain. |

**A verifiable answer to the cap question.** The Parkinson file has 4,650 rows (31 × 150), 4,645 unique PMIDs, and 4,617 retained PMIDs under that screen. Another 125 retained papers in other query files carry the exact Parkinson Disease MeSH heading. The union gives **4,742**, precisely the progress table entry. Applying the same check to Alzheimer gives 4,469 + 176 = 4,645 versus the reported 4,663. The first match demonstrates a mechanism for crossing the cap. It cannot authenticate all the reported totals, especially HIV's 5,683.

### Which files to keep

- **PubMed** — prefer the teammate's raw files for a neurological collection. For the six shared diseases with teammate positives, the identical check below recovered all 30 pilot matches plus 24 additional matches. This is direct evidence of improved text coverage using the two available samples. It is not a comparison of rankers.
- **Approval** — retain `data/raw/openfda`. [The loader](../../src/drug_repurpose_ir/ingestion.py#L124-L172) uses approved original applications and single-ingredient products, reading 29,446 application records and skipping 5,427 products without exactly one ingredient. It does not establish that a candidate is approved for the query disease or currently marketed.
- **repoDB and B3DB** — each raw source is byte-identical across folders by SHA-256. Use one copy with its provenance. Inspect the teammate's processed mappings as candidate crosswalks. Do not concatenate duplicate archives or silently substitute a second label policy.
- **Pilot** — preserve `runs/reference-ir-v1`, `artifacts/index`, the model cache and matching config as an isolated reference. Avoid combining its results with `runs/v1-verified`, which used an earlier backend.

| Provisional pair group | Tested | Existing collection | Teammate collection |
|---|---:|---:|---:|
| Alzheimer | 1 | 1 | 1 |
| Epilepsy | 20 | 9 | 18 |
| Migraine | 10 | 6 | 9 |
| Multiple sclerosis | 13 | 6 | 11 |
| Parkinson | 14 | 7 | 14 |
| Stroke | 1 | 1 | 1 |
| **Total** | **59** | **30** | **54** |

For this audit only, require an exact canonical disease MeSH heading and the whole drug name, case-insensitive, in the paper title or abstract. One hit suffices per pair. The pilot uses its existing processed sample. The teammate side uses the 32,752-document screen. The time windows, volume and collection rules differ. The check ignores aliases, eligibility, rank, treatment meaning and whether a provisional label survives review. The other three neurological positives concern narcolepsy, outside the pilot scope.

### Conversion and acceptance checks

The current paths point to `data/raw`. [Document validation](../../src/drug_repurpose_ir/models.py#L62-L98) rejects the teammate rows as supplied. The first ALS row produced 16 validation errors, including the missing canonical ID, nested MeSH objects and extra fields. Changing folder names alone cannot fix this.

| Source | Needed before indexing | Acceptance check |
|---|---|---|
| `pmid`, `title`, `abstract` | Map to `id=pubmed:<PMID>`, clean text and supply a traceable PubMed URL. Merge repeated records first. | One document per retained key. Preserve tag unions and audit any conflicting duplicate values. |
| `year`, `query_year`, `query_disease_id` | Use a reviewed article year with year precision and December 31 where only year is available. Preserve the original collection keys separately. | Test a year mismatch and a multi-query PMID. Store inclusion/exclusion reason and source-file digest. |
| `mesh`, `chemicals`, publication type, language | Split nested descriptors into names and name-to-UI mapping. Preserve collection metadata in a separate manifest. Decide which sources of mentions are used. | MeSH identifiers survive conversion. Filter counts reconcile. Record differences from the update's text-only drug matching. |
| Disease scope | Add SMA, TBI, neuromyelitis optica and narcolepsy for the neurological set. Reconcile `multiple_sclerosis` with `disease:multiple-sclerosis`. | All chosen diseases are searchable and CNS-flagged as intended. Unused default diseases do not remain as reverse distractors. |
| Full 24 if recovered | The pilot additionally has glioblastoma, meningitis, COVID-19 and pneumonia. The update instead includes cytomegalovirus, candidiasis, leishmaniasis, UTI and the four new neurological groups. Reconcile `herpes_simplex` with `disease:herpes`. | Freeze an explicit list and log empty disease-year groups. The default fetch command cannot recreate this annual study. |
| Labels and BBB | Map IDs through reviewed crosswalks and convert categorical values explicitly. | Fail on ambiguous joins, orphan IDs, duplicate pair keys, impossible states or injected label text. Count unknowns without discarding their provenance. |

## Label and identity risks

**Critical · the same word can name a different condition.** The [teammate pair table](../../data_new/Processed/repodb_pairs_in_scope.csv) reproduces the update's 65 influenza positives. Of these, 46 contain only *Haemophilus* terms and 18 contain only “Influenza-like symptoms.” One names influenza A virus. The [CDC distinction](https://www.cdc.gov/hi-disease/about/) matters here. A substring match on influenza can collapse different concepts. Quarantine the 64 for review if retaining infections. Revisit HIV complications, broad seizure and stroke terms, Parkinsonian disorders and other parent/subtype groupings. Use explicit indication IDs plus a reviewed inclusion list. Keep the unaltered strings for traceability.

**Critical · different labels would change the task.** [Current ingestion](../../src/drug_repurpose_ir/ingestion.py#L204-L243) matches disease names or aliases, maps approved to 1 and terminated, suspended or withdrawn to 0. Of 183 normalized records, 179 unique pairs remain before excluding a mixed bevacizumab–glioblastoma pair. The teammate table counts another approved indication outside the mapped indication strings before assigning a positive. Donepezil and galantamine for Alzheimer move from pilot positives to unjudged. Rivastigmine remains positive. In the update's policy, a drug having other indications is a proxy for multiple uses. It establishes no chronology.

- The 415 keys are unique. Neurology has 139 pairs (62 positive, 33 negative, 44 unjudged), infectious diseases 276 (174, 26, 76). Only 21 of the proposed 24 diseases have any rows. Huntington, neuromyelitis optica and dengue have none. ALS, SMA and TBI also lack positives. Count excluded queries rather than treating them as zero-scoring queries.
- Rejoining raw outcomes by drug ID and the listed indication strings exposes 22 grouped pairs spanning both approved and stopped-trial statuses, including five neurological groups. Different trial outcomes or subtypes may coexist. Decide the unit and precedence explicitly. Do not assume trial stops prove ineffectiveness. The [repoDB source paper](https://www.nature.com/articles/sdata201729) describes the source statuses.
- The loader **appends** local judgments to automatic repoDB judgments. If the team adopts the CSV rule, separate vocabulary loading from judgment generation. Merely omitting unjudged rows from a supplemental file leaves the old positives active. Test that the final label dictionary matches the intended policy in both directions. [Judgment](../../src/drug_repurpose_ir/models.py#L99-L119) accepts 0 or 1. Keep unjudged outside it and retain an audit table.

**High · drug identity and approval.** In the archive, 260 rows have the literal name `NA`. The pilot builds a `drug:na` entity with 43 DrugBank IDs, appearing in two scoped judgments. Overall, 53 DrugBank IDs point to multiple local entities. In the teammate file, DB06710 has an empty name for multiple sclerosis. Of 62 provisional neurological positives, an ID join into the current registry finds 32 unique approval matches, 23 unique matches with approval unknown and seven ambiguous IDs. This is a pre-import diagnostic, not the final eligible count.

- Base forms of abacavir, donepezil and galantamine lack approval flags while separate salt records have them. Name matching can split literature, BBB and eligibility across IDs. Resolve only documented equivalences **before** source joins. A late `aliases.csv` entry cannot merge already-created entities. See [registry logic](../../src/drug_repurpose_ir/entities.py#L62-L148).
- The update describes four-character drug terms with exclusions. The pilot links unique aliases of at least three normalized characters over title, abstract, MeSH **and** chemicals, with brand aliases. Inspect generic words, substrings after tokenization, disease abbreviations, ambiguous brands and symptom-management papers.
- [The BBB CSV](../../data_new/Processed/drug_bbb.csv) has 356 positive, 499 negative, 68 conflicting and 648 unknown across 1,571 IDs. Among 339 scoped drugs the counts are 101, 97, 33 and 108. Clear coverage is 198/339 (58.4%). The pilot's 1,041 drugs with any BBB state use a different catalogue and include conflicts. Audit what is actually returned. Keep unknown and conflicting distinguishable in the UI. [B3DB](https://www.nature.com/articles/s41597-021-01069-5) is a molecular permeability dataset.

**Critical · temporal claim.** No pilot judgment has all three reviewed fields required by [temporal evaluation](../../src/drug_repurpose_ir/evaluation.py#L96-L132). The teammate CSV has no such dates either. The update's earliest-publication idea would measure visibility in a sampled corpus. It cannot prove a later approval. A true test requires a dated earlier distinct indication, a dated target outcome after cutoff and a historical eligibility check, with explicit model, vocabulary and BBB snapshot limitations. If unavailable, retain the implemented retrospective task, document the gap and avoid calling a publication cutoff a discovery test.

## Retrieval trace

Use this as a code-reading guide for the team's methodology chart. The course requires students to describe the method in their own words and refer to their chart.

| Stage | Observed implementation at the pilot settings | Code |
|---|---|---|
| 1 · Separate inputs | Prepare canonical drugs, diseases, paper links and a separate pair file. Relationship status is absent from paper scores. Vocabulary still partly comes from repoDB. | [ingestion](../../src/drug_repurpose_ir/ingestion.py#L99-L231) |
| 2 · Shared corpus | Lexical inverted index over title, abstract and MeSH. Dense rows encode title and abstract with `NeuML/pubmedbert-base-embeddings`, 512-token limit and normalized document vectors. One document order, two retrieval representations. | [adapter](../../src/drug_repurpose_ir/reference_adapter.py#L28-L58), [index build](../../src/drug_repurpose_ir/indexing.py#L181-L253) |
| 3 · Query | Resolve a name, alias or canonical ID in the appropriate direction. Expand the entity's name and aliases. Unresolved mechanism text can return both types. There is no structured target/pathway index. | [search](../../src/drug_repurpose_ir/engine.py#L361-L398) |
| 4 · Papers first | BM25 with k1=1.2, b=0.75, k3=8. Dense uses a dot product. Hybrid takes up to 200 papers per list and adds `1 / (60 + rank)` for each list containing the PMID, using ranks starting at 1. Keep the best 200 fused papers. | [retrieval](../../src/drug_repurpose_ir/engine.py#L249-L294), [fusion](../../src/drug_repurpose_ir/engine.py#L39-L57) |
| 5 · Pairs | Direct entity searches keep papers linking the query and a candidate of the opposite kind. For a disease query, candidates require approval evidence by default. A reverse query drug itself is not subject to the same default filter. Group by candidate ID and distinct paper. | [eligibility](../../src/drug_repurpose_ir/engine.py#L134-L167), [grouping](../../src/drug_repurpose_ir/engine.py#L390-L408) |
| 6 · Aggregate | Default `max` uses the strongest paper. `sum` and mean of the best N (default 3) are alternatives. The citation list is capped independently at three. The count covers all matched papers in the retrieved pool. | [aggregation](../../src/drug_repurpose_ir/engine.py#L60-L72), [evidence](../../src/drug_repurpose_ir/engine.py#L437-L451) |
| 7 · Normalize | If the largest raw entity score is positive, divide each by that maximum. If all are nonpositive and unequal, min–max scale. If all are equal and nonpositive, use 1. Negative BM25 values are possible. | [normalization](../../src/drug_repurpose_ir/engine.py#L413-L425) |
| 8 · Optional BBB | For a pair with a CNS disease, add 0.15 for BBB+, subtract 0.15 for BBB−, otherwise add zero. In reverse, the drug belongs to the query and the CNS flag to each candidate. Rank by final score descending, then entity ID ascending. | [reranking](../../src/drug_repurpose_ir/engine.py#L426-L466) |
| 9 · Offline comparison | Join ranked entity IDs against the query's pair judgments. Keep this branch out of live scoring. | [evaluation](../../src/drug_repurpose_ir/evaluation.py#L175-L280) |

**Exceptions.** Random ranks the eligible catalogue, including entities without papers. ABC uses indirect MeSH bridges and excludes the original query papers from the candidate-side evidence. The optional general-domain MS MARCO cross-encoder rescores fused papers, one at a time. Free-text mechanism searches have no ordinary pair benchmark. None should be illustrated as if all followed the exact same direct-entity path.

**Sanity check using the saved migraine query.** Indomethacin has three papers with fused scores 0.03126, 0.01425 and 0.01316. The maximum, divided by the query maximum 0.03252, gives 0.9611 using full precision. BBB− changes it to 0.8111 and rank 2 becomes 7. Sumatriptan has nine matches and only three excerpts. Its 1.00 becomes 1.15. These scores are query-relative. Repeated co-mentions in the same paper do not create extra positive judgments.

## What the reported metrics can support

The independent checks in [the notebook](evidence.ipynb) recomputed Recall@10, MRR@10 and nDCG@10 from the 1,507 saved rankings. All 11 variants use the same 137 queries. These are **legacy indication-recovery results** from `runs/reference-ir-v1`. They should not be copied into a final comparison on different data.

| Pilot method | Disease → drug R@10 | MRR@10 | nDCG@10 | Drug → disease R@10 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|---:|---:|
| Random | 0.0000 | 0.0000 | 0.0000 | 0.5240 | 0.1607 | 0.2441 |
| BM25 | 0.2702 | 0.5104 | 0.3134 | 0.5640 | 0.5019 | 0.5151 |
| Dense | 0.2978 | 0.3646 | 0.3024 | 0.5320 | 0.4813 | 0.4920 |
| Hybrid | 0.2984 | 0.3989 | 0.3173 | 0.5720 | 0.5067 | 0.5210 |
| Hybrid + BBB | 0.2804 | 0.3980 | 0.3035 | 0.5720 | 0.5201 | 0.5310 |

- **Coverage precedes ranking.** Among 127 positive pairs, 66 match approval evidence, 72 have direct co-mentions, only 43 meet both. Meningitis, pneumonia and stroke each have zero such positives. Even a perfect direct ranker using every indexed paper would have macro Recall@10 at most 0.3862 here. To check, for each of 12 disease queries divide the smaller of 10 and its eligible co-mentioned positives by all its positives, then average. The actual 200-paper pool may lower that bound. The global fraction 43/127 is a different quantity.
- **Small changes are concentrated.** Hybrid improves forward recall over BM25 only for HIV, migraine and multiple sclerosis. The reverse increase of 0.008 comes entirely from eletriptan, one of 125 queries. The forward MRR drops despite higher recall. Inspect the first positive as well as all retrieved positives.
- **Reverse Recall@10 is easy to misread.** A random draw of 10 out of 20 diseases has expected recall 0.50. With 12 it becomes 0.8333. Hybrid returns no entities for 47/125 pilot drug queries, all lacking an indexed query mention. It averages 1.6 results and never exceeds eight. Reordering these lists cannot change Recall@10. Four queries improve in reciprocal rank. For an all-CNS index, each disease receives the same adjustment for a fixed drug, so reverse order should be unchanged apart from numerical ties. Use a disease query to illustrate the switch.
- **BBB changes the composition it was designed to change.** Across eight pilot CNS queries with ten returns each, positive / negative / unknown / conflicting positions change from 30 / 15 / 29 / 6 to 40 / 8 / 27 / 5. CNS-only mean Recall@10 falls from 0.2333 to 0.2063. Acetaminophen for migraine moves 10 → 11, natalizumab for multiple sclerosis 10 → 11 and carbidopa for Parkinson 7 → 16. No known positive enters these top tens. Carbidopa is unjudged under the other rule, which is why each example needs a run identifier.
- **Unjudged matters.** Hybrid forward has 93/120 unjudged positions. [The metrics code](../../src/drug_repurpose_ir/evaluation.py#L45-L65) gives unjudged results zero gain but distinguishes them from judged negatives. An empty result list receives `unjudged@k = 0`, which lowers the reverse average to 28.3% from 45.3% among nonempty queries. The BBB shares also default to zero for empty lists. Report empty counts, actual denominators and the averaging convention. Avoid implying missing labels are negatives.
- **Uncertainty.** Summary metrics use 1,000 query bootstrap samples with seed 650. The saved hybrid disease Recall@10 interval is approximately [0.115, 0.493]. [Default paired deltas](../../src/drug_repurpose_ir/evaluation.py#L282-L321) pool directions against BM25. In an audit replay using the same bootstrap on forward per-query changes, hybrid minus BM25 is +0.0282 with 95% interval [0, 0.0623], and adding BBB to hybrid gives −0.0181 [−0.0375, 0]. Small samples, dependence between directions and development use limit the claims. Do not infer a robust win.
- **Metric naming.** The progress tables really use MRR. [Reference integration docs](../reference-integration.md) also show MAP, with a nonstandard denominator based on positives in the supplied ranking. [The adapter](../../src/drug_repurpose_ir/reference_adapter.py#L153-L167) pads nDCG inputs. A change to the largest requested cutoff can change that MAP denominator. Keep the metrics unambiguous.

## Code and test audit

| Area | Verified | Remaining check or risk |
|---|---|---|
| Course reuse | Packaged tokenizer, lexical index/scorers, vector ranker, cross-encoder scorer and MAP/nDCG. See [provenance](../../src/drug_repurpose_ir/ir/provenance.json) and parity tests. | Credit the assignments. Identify the team's actual work on heterogeneous ingestion, entity ranking, evidence, RRF, feasibility logic, evaluation and error analysis. Copied L2R and graph modules are inactive. |
| Source and packaging | Python 3.12.16, installed dependency check, Ruff lint and formatting passed. 22 project tests passed. Supplied non-neural suite ran 66, with 55 passing and 11 skipped. | Ruff excludes the preserved homework package. The extra reference suite needs ignored homework fixtures. The tracked source and example data ran the offline CLI build, search and evaluation from a clean directory with installed dependencies. A clean install of the final ZIP remains to be tested. |
| Rebuild | Re-ingestion to a temporary directory reproduced the document, entity and judgment hashes. A fresh lexical build matched the index signature. Verified the existing embedding matrix SHA-256 and used cached PubMedBERT for queries. | No fresh network fetch or full re-encoding. Freeze the resolved revision and retain a rebuild path. `doctor` displays metadata but does not alone prove the API loads successfully. |
| Benchmark | Replayed all 11 variants offline in temporary run storage. Summary, query manifest, per-query CSV and ranked entity IDs matched. `runs/LATEST` and the pilot were left intact. | ABC differed in low-order scores in 84 query records and tied supporting PMIDs in one rilpivirine → HIV example. Inspect unordered [bridge iteration](../../src/drug_repurpose_ir/engine.py#L312-L334) and stabilize summation and tie order if retaining ABC. |
| API | FastAPI test client against the real snapshot returned 1,922 documents, successful hybrid searches for Alzheimer, abacavir and mechanism text, and 422 for an unknown query. | Preferred-name lookup misses “Alzheimer's” and “ALS” although search accepts aliases. The API has no custom frontend. Responses lack reverse-query drug metadata. See [frontend plan](frontend-plan.md). |
| Scaling | Lexical and dense indices, candidate depth, snapshot checks and query caching are in place. | `_dense_scores` stores a full score vector per new query without an eviction limit. The dense path also calls BM25 first. Bound memory if load testing, time the larger rebuild and prewarm the exact demo. `input_signature` tracks processed inputs and homework sources, not all adapter code or raw-file edits. Reprepare and isolate builds. |
| Stretch promises | ABC ran on the full pilot. The current cross-encoder smoke run used two queries and 20 candidate papers. | No completed full cross-encoder benchmark, learned reranker, structured target or mechanism catalogue, evidence of dated repurposing, or independent expert validation found. Do not claim them. |

### Checks to add in order

1. **Loader fixtures.** One PMID in two files with two query years must yield one document with both source tags. Include a year mismatch, short text, retraction, non-English row and missing abstract. Report exclusion counts and include a rerun-with-same-hashes check.
2. **Identifier and label fixtures.** Keep influenza separate from *Haemophilus* and symptom-only indications. Flag missing names and many-to-many joins. Test a reviewed salt mapping, approved-only versus multiple-use labels, mixed outcomes, missing BBB and a conflict. Verify a deliberately unjudged pair is absent from the evaluated dictionary.
3. **Ranking fixtures.** Two papers for one pair and one shared paper for two candidates. Check max, sum, top-mean, deterministic ties, excerpt truncation, score normalization, BBB+ and BBB− with both directions, neutral cases, and non-CNS no-op. Capture an entrant from below rank 10.
4. **Metrics and app fixtures.** A query with no positives, one with positives but no evidence, a partial list, an all-CNS reverse list, a fixed paired delta, a stale index and the actual UI launch command from the ZIP. The [current tests](../../tests/test_pipeline.py) cover a subset with small fixtures.

### Reproduce the checks without overwriting the pilot

From the repository root with the existing environment, run the following checks. The last command is optional and requires the original homework fixtures.

```bash
.venv/bin/python -m pip check
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
HF_HUB_OFFLINE=1 .venv/bin/pytest -q
.venv/bin/drugir doctor
HF_HUB_OFFLINE=1 .venv/bin/python scripts/check_reference.py
```

Open [the audit notebook](evidence.ipynb) to check the saved outputs. It needs both local data folders and the existing index and run. Its saved outputs can be read without a model download. To replay the pilot with the cached dense index, use a temporary output path so the evaluation does not replace `runs/LATEST`. This example changes no model settings.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from drug_repurpose_ir.config import load_config
from drug_repurpose_ir.evaluation import evaluate

settings = load_config()
reference = Path("runs/reference-ir-v1")
expected = json.loads((reference / "summary.json").read_text())
with TemporaryDirectory() as folder:
    settings.paths.runs = Path(folder)
    replay = evaluate(settings, methods=list(expected["metrics"]))
    actual = json.loads((replay / "summary.json").read_text())
    print("Same metrics", actual["metrics"] == expected["metrics"])
    print("Same per-query rows", (replay / "per-query.csv").read_bytes() ==
          (reference / "per-query.csv").read_bytes())
```

Use the cached model with `HF_HUB_OFFLINE=1` and set `HF_HOME` to the absolute path of `artifacts/models` before starting Python. A changed corpus or environment may legitimately give different results. This is a local pilot check, separate from the final archive rebuild.

## Cases and citations to verify

- In the pilot there are 85 abacavir-linked papers and zero shared with Alzheimer. The API instead finds HIV first. [PMID 37349200](https://pubmed.ncbi.nlm.nih.gov/37349200/) illustrates why a stroke mention in a cardiovascular-outcome study can mislead. In the teammate Alzheimer file, [PMID 18923406](https://pubmed.ncbi.nlm.nih.gov/18923406/) mentions both terms in separate examples. Inspect the actual abstract before interpreting the co-mention. A targeted search did not verify the exact quoted in-silico study title from p. 1. Obtain the authors and DOI or remove the unsupported attribution. Do not cite a different paper as though it were that study.
- The proposal's sildenafil, thalidomide and metformin sanity cases have 4, 0 and 15 pilot mention records respectively for their base IDs. These are exploratory cases. The team pair file does not supply them as in-scope positives. Check eligibility and actual evidence before showcasing one.
- The five listed related works have identifiable records. Check the cited versions and original methods when adapting student-authored notes. [DrugReX](https://pmc.ncbi.nlm.nih.gov/articles/PMC12204371/) and the [GraphRAG study](https://www.biorxiv.org/content/10.64898/2025.12.08.693009v1) are structured-knowledge comparators. [KEDRec-LM](https://arxiv.org/abs/2502.20350) concerns explainable recommendations. [Moreau](https://academic.oup.com/bioinformatics/article/39/2/btad090/7036333) and [Liang et al.](https://pubmed.ncbi.nlm.nih.gov/40750838/) are relevant to evaluation. The current list gives little direct support for permeability or retriever design. Cite actual data, models, scoring and fusion methods as well. Identify preprints and avoid claiming a head-to-head baseline or exhaustive novelty unless substantiated.
- The [source guide](../sources.md) identifies releases, attribution and redistribution concerns. A fetch of changing PubMed or FDA endpoints cannot be assumed to regenerate a frozen sample. Preserve IDs, checksums and source metadata. The repository tracks a currently empty `.env` despite its ignore rule, and `data_new` is untracked and outside the original data ignore patterns. Review the archive's file list explicitly.
