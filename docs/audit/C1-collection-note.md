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

## Selection order, inclusion rules and tagging

All three are implemented in `src/drug_repurpose_ir/team.py` and are
reproducible from the repository.

### Order of operations

`read_collection()` then `link_collection()`, in this order:

1. **Validate.** Exactly one JSONL per configured disease, or the build fails.
   Every row's `query_disease_id` must equal its filename and `query_year`
   must fall inside 1995-2025.
2. **Merge by PMID before any exclusion.** A paper returned by two disease
   searches, or in two query years, is kept once and retains every source
   key. Two rows sharing a PMID but disagreeing on article fields raise an
   error rather than being silently reconciled.
3. **Enforce the cap.** Any (disease, query year) cell holding more than
   `pubmed_per_disease` rows raises `Annual query cap exceeded`.
4. **Screen** each merged record (rules below).
5. **Tag** diseases, from the originating searches plus MeSH matches.
6. **Match drug mentions** in title and abstract text.

Merging before screening is why the exclusion counts are disjoint totals over
distinct papers rather than over rows.

### Inclusion rules

`screen()` returns the **first** reason a paper is dropped, so every excluded
paper is counted exactly once and the reasons sum to the total. The order is
fixed:

| Order | Rule | Dropped |
|---|---|---|
| 1 | `language != "eng"` | 3 |
| 2 | Cleaned abstract shorter than 150 characters | 38 |
| 3 | Publication type in the excluded set | 207 |
| 4 | Article year outside 1995-2025 | 14 |
| 5 | Abstract identical to one already kept | 6 |
| - | Otherwise kept | 32,752 |

Excluded publication types: Retracted Publication, Retraction of
Publication, Published Erratum, Editorial, Comment, Letter.

Because the first matching rule wins, a retracted non-English letter is
counted once under `language`, not three times. The raw flag counts reported
earlier (year mismatch 859, retracted 40, and so on) are overlapping
diagnostics measured before screening and do not sum the same way.

### Tagging

A paper carries a disease tag from two sources:

- **Query tags**, from the searches that returned it.
- **MeSH extras**, added only when a heading matches the configured disease
  on **both** name and descriptor UI:
  `d.name in mesh and mesh[d.name] in d.identifiers["mesh"]`.

Requiring both is what keeps cross-tagging conservative, and it is the exact
mechanism behind the 125 papers added to Parkinson disease and the 176 added
to Alzheimer disease.

### Drug mentions

Canonical drug names are matched in title and abstract text only. Repeated
mentions of one drug in a paper count once.

## Where the logs live

These are build outputs, written to `data/processed/neuro/`. They are
gitignored, so they are produced by the build rather than stored in the
repository.

| File | Contents |
|---|---|
| `collection.jsonl` | Per-PMID ledger: query keys, article year, journal, language, publication types, query tags, MeSH extras, disposition, and `duplicate_of` for suppressed duplicates. This is the original PMID list with full provenance. |
| `annual.csv` | Every one of the 372 (disease, query year) cells with its row count. This is the year log, and it is where the seven blank cells are visible. |
| `diseases.csv` | Per-disease raw, kept, added-by-MeSH and tagged counts. |
| `drugs.csv` | Per-drug audit including approval match type and paper counts. |

Regenerate them with `drugir build --config configs/neuro.yaml` against the
collection inputs.

## Still outstanding

Two items cannot be recovered from the repository, because the corpus was
built from **supplied annual exports** rather than by `drugir fetch`:

- The exact **PubMed query strings** used to produce those exports.
  `configs/neuro.yaml` sets no `pubmed_extra_query`, so the repository's own
  query form is `"<disease>"[MeSH Terms] AND hasabstract[text] AND
  <year>:<year>[pdat]`, but whether the supplied exports used that form is
  not recorded.
- The **search dates**.

Both matter for one open question only: whether the four unexplained blank
cells were lost records or correct exclusions under a stricter query.

> **Action for the data owner:** supply the query string and the search dates.
> Everything else in this note is reproducible from the repository.

## Filing

This note belongs in the shared report folder as well as in the repository.
Copy `docs/audit/C1-collection-note.md` there, or export it to the team's
document format, so it sits alongside the rest of the collection record.
