# C1 · How the papers were collected

Run `neuro-v1` · index `00b67eccbe55` · labels `f2e068e7d02b`

## The 150 limit per disease per query year

The limit applies to a **collection request**: for each disease and each
publication year from 1995 to 2025 we retrieve at most 150 abstracts.
Across 31 years that allows at most **4,650 fetched records per
disease**. The limit is enforced at ingestion, not merely at request time:
`team.read_collection` rejects any (disease, year) cell holding more than
`acquisition.pubmed_per_disease` rows.

## Why two diseases exceed that ceiling

The per-disease table is counted **after merging and entity normalisation**.
At that point a document carries a disease tag from two sources: the disease
whose query returned it, and any in-scope disease matched by its MeSH
headings. A paper retrieved under one disease that also carries another
in-scope heading ends up tagged with both.

- **Epilepsy**: 4,715 tags against a 4,650 fetch ceiling
- **Parkinson Disease**: 4,742 tags against a 4,650 fetch ceiling

This is tag propagation, not a cap violation.

## The three quantities, reconciled

| Quantity | Value | What it counts |
|---|---|---|
| Maximum fetched per disease | 4,650 | 31 years x 150, a limit on requests, pre-merge |
| Sum of the per-disease column | 33,798 | Disease **tags** after MeSH propagation |
| Distinct documents after cleaning | 32,752 | Unique PMIDs (1.032 tags per document) |

About 1,046 tag assignments are second or later tags on a document
that was already in the corpus.

## Per-disease counts (post-merge tags)

| Disease | Tags | Above fetch ceiling |
|---|---|---|
| Parkinson Disease | 4,742 | yes |
| Epilepsy | 4,715 | yes |
| Alzheimer Disease | 4,645 | no |
| Migraine Disorders | 4,389 | no |
| Multiple Sclerosis | 4,271 | no |
| Stroke | 4,190 | no |
| Amyotrophic Lateral Sclerosis | 1,839 | no |
| Brain Injuries, Traumatic | 1,536 | no |
| Huntington Disease | 1,176 | no |
| Muscular Atrophy, Spinal | 846 | no |
| Neuromyelitis Optica | 813 | no |
| Narcolepsy | 636 | no |

## Still outstanding

The original queries, search dates, year logs, selection order, inclusion
rules and original PMID list live in the private collection inputs, not in
this repository. The **seven blank years** cannot be classified as empty
searches, failed downloads or unknown from the snapshot alone; that requires
the collection log from the data owner.

> **Action for the data owner:** attach the collection log and mark each of the
> seven blank years as empty / failed / unknown.
