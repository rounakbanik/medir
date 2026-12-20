# C1 · How the papers were collected

Run `neuro-v1` · index `00b67eccbe55` · labels `f2e068e7d02b`

Every figure below comes from the executed checks in `evidence.ipynb` and the
shipped snapshot, not from the progress report.

## The 150 limit per disease per query year

The limit applies to a **collection request**: for each disease and each
publication year from 1995 to 2025 we retrieve at most 150 abstracts. Across
31 years that allows at most **4,650 fetched rows per disease**. It is
enforced at ingestion, not only at request time: `team.read_collection`
rejects any (disease, year) cell holding more than
`acquisition.pubmed_per_disease` rows.

Of the 12 x 31 = **372 possible query cells, 365 are populated and 178 sit
exactly at the 150 cap.** The observed peak per query year is 150, which
confirms the cap bound every cell that reached it.

## Collection chain

| Stage | Count |
|---|---|
| Rows across the 12 files | 34,203 |
| Distinct PMIDs | 33,020 |
| Retained after screening | 32,752 |
| Papers with at least one drug mention | 16,179 |

1,183 rows are repeat PMIDs appearing in more than one disease file; 359
PMIDs are returned under more than one disease.

Screening removed 268 records: type 207, short 38, year 14, text duplicate 6,
language 3. Raw flags before screening, which may overlap: year mismatch 859,
outside 1995-2025 14, missing abstract 5, non-English 4, retracted 40.

## Why two diseases exceed the 4,650 ceiling

A disease's final tag count is **what its own file retained, plus papers from
other diseases' files whose MeSH headings match it**. Parkinson disease is the
worked example:

| Step | Count |
|---|---|
| Rows across 31 query years | 4,650 (at cap every year) |
| Distinct PMIDs | 4,645 |
| Retained from this file | 4,617 |
| Added by exact MeSH from other files | 125 |
| **Distinct papers carrying this tag** | **4,742** |

4,617 + 125 = 4,742. Epilepsy reaches 4,715 the same way. Neither is a cap
violation: the cap governs rows fetched per file, the table counts tags after
cross-file MeSH matching.

## Per-disease counts, by stage

| Query | Rows | PMIDs | Kept | Added by MeSH | Tagged | Above 4,650 |
|---|---|---|---|---|---|---|
| als | 2,047 | 1,843 | 1,833 | 6 | 1,839 | no |
| alzheimer | 4,517 | 4,514 | 4,469 | 176 | 4,645 | no |
| epilepsy | 4,650 | 4,650 | 4,635 | 80 | 4,715 | yes |
| huntington | 1,329 | 1,174 | 1,171 | 5 | 1,176 | no |
| migraine | 4,429 | 4,417 | 4,373 | 16 | 4,389 | no |
| multiple_sclerosis | 4,229 | 4,224 | 4,166 | 105 | 4,271 | no |
| narcolepsy | 708 | 636 | 632 | 4 | 636 | no |
| neuromyelitis_optica | 961 | 817 | 806 | 7 | 813 | no |
| parkinson | 4,650 | 4,645 | 4,617 | 125 | 4,742 | yes |
| sma | 982 | 852 | 841 | 5 | 846 | no |
| stroke | 4,136 | 4,132 | 4,102 | 88 | 4,190 | no |
| tbi | 1,565 | 1,542 | 1,530 | 6 | 1,536 | no |

## The seven blank query cells

372 possible cells minus 365 populated leaves exactly seven, all in the two
lowest-yield diseases. Each was re-queried against PubMed on 2026-12-20 with
`scripts/check_blank_years.py`, and the records behind the non-empty cells
were dated with `scripts/check_blank_pmids.py`.

| Disease | Year | Results today | Classification |
|---|---|---|---|
| Neuromyelitis optica | 1996 | 0 | Empty search |
| Neuromyelitis optica | 1997 | 0 | Empty search |
| Neuromyelitis optica | 2000 | 2 | Unexplained gap |
| Neuromyelitis optica | 2003 | 0 | Empty search |
| Brain injuries, traumatic | 1999 | 2 | Unexplained gap |
| Brain injuries, traumatic | 2002 | 1 | Unexplained gap |
| Brain injuries, traumatic | 2009 | 2 | Unexplained gap |

**Three cells are confirmed empty searches.** They return nothing today even
though our check used a *narrower* query than the collection could have used,
so the original search cannot have returned more.

**Four cells are unexplained.** Seven records sit behind them:

| PMID | Cell | Entrez date | Last revised |
|---|---|---|---|
| 10932899 | NMO 2000 | 2000-08-10 | 2013-11-21 |
| 10844309 | NMO 2000 | 2000-06-09 | 2013-11-21 |
| 10412698 | TBI 1999 | 1999-07-21 | 2019-10-24 |
| 10369089 | TBI 1999 | 1999-06-16 | 2019-09-15 |
| 12443582 | TBI 2002 | 2002-11-22 | 2016-11-24 |
| 19934725 | TBI 2009 | 2009-11-26 | 2018-12-01 |
| 19187290 | TBI 2009 | 2009-02-04 | 2009-02-03 |

### Retroactive indexing is ruled out

Every record entered PubMed in its publication year and was last revised
between 2009 and 2019, all before this corpus was collected. PMID 19187290
was never revised at all. So these are not papers that gained a MeSH heading
after the collection ran: each looked the same then as now.

### What remains

Two explanations survive, and the repository cannot separate them:

1. **The records were lost at collection.** A failed or truncated request for
   those cells would leave exactly this pattern.
2. **The supplied export used a more restrictive query than ours.** The
   corpus came from supplied annual exports, and `configs/neuro.yaml` sets no
   `pubmed_extra_query`, so the original query string is not recorded in this
   repository. A collection filtered on MeSH *major* topic, or excluding
   article types at export time, would legitimately omit these. Several are
   case reports, and in at least one the disease looks like a minor heading.

> **Action for the data owner:** supply the exact query string and the
> collection log. If the query matches the one used here, these four cells
> were lost and should be recollected. If it was more restrictive, all seven
> are correct exclusions and the note should say so.

### Scale

At most seven papers out of 32,752 are involved, in two diseases that
together hold 2,349 tags. No reported result depends on them. This is
recorded for completeness of the collection account, not because it changes
a number.

## Still outstanding

The original queries, search dates, year logs, selection order, inclusion
rules and original PMID list live in the private collection inputs.

> **Action for the data owner:** attach the collection log, or run
> `scripts/check_blank_years.py` and record the result for each of the seven
> cells as empty / failed / unknown.
