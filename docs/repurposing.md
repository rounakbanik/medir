# Repurposing search and paper review

[Download the two-path methodology diagram](repurposing.svg)

[Search](https://rounakbanik.github.io/medir/) · [Review papers](https://rounakbanik.github.io/medir/tracker/#evidence) · [Data checks](https://rounakbanik.github.io/medir/tracker/#review) · [General search](https://rounakbanik.github.io/medir/?view=explore) · [Baseline study](neuro.md)

The input is a neurological disease and an optional filter on recorded uses. The output is a ranked list of eligible drugs with supporting PubMed IDs. Each result shows an example repoDB indication, the selected target, a BBB label and the reason each paper passed. The hosted search links out for article text. The local server can also display titles.

## What gets through

1. **Start before the 200-paper cutoff.** The prepared collection has 32,752 papers. Look for a linked disease and a phrase about repurposing, drug repositioning or a potential change of use anywhere in the title or abstract. These expressions can miss papers using different language.
2. **Check the drug ID.** Use existing name links and the same FDA ingredient eligibility as the baseline. Require a recorded approved use in `repodb_all.csv`. Check the approved strings and `repodb_pairs_in_scope.csv` for a match to the target. Exclude known target matches even when the drug has another approved use. The check uses the source events and mappings, independently of the baseline label-policy experiments.
3. **Check the role of each drug.** A disease collection tag cannot establish a relationship by itself. Look for one of the four text patterns below. Hold ambiguous cases separately, including likely comparators and papers about prices, adverse events or imaging. These are conservative rules, so a qualified match can still be incidental and a held paper can still be relevant.
4. **Order papers.** Within each tier, the existing homework BM25 ranker scores the disease names and aliases plus `repurposing repurpose repurposed drug repositioning new therapeutic indication`. We use the full ranking with scores rounded to six decimals. Break remaining ties by PMID string. Each drug takes its best paper, with drug ID as the final tie-breaker.
5. **Display and filter.** BBB is descriptive only. The infectious filter checks literal terms in approved indication strings, including "infection" and "bacterial". A qualifying term can be outside the earlier 12 infectious groups. We show at most three examples, with infectious terms first, then shorter strings. A missing indication or the order of displayed uses cannot establish approval chronology or novelty.

| Priority | Text evidence |
|---|---|
| 1 | The title names the target and drug and signals a change of use. |
| 2 | One sentence names the drug and signals a change of use. The target is in that sentence or the title. We require a named drug in the title, a candidate cue in the sentence or a direct repurposing term in the sentence. |
| 3 | The title names both entities and the abstract explicitly mentions repurposing. |
| 4 | The title signals a change of use. A sentence names a candidate drug, with the target in that sentence or the title. |

See [the exact patterns](../src/drug_repurpose_ir/repurposing.py). When a paper meets both the third and fourth tests the implementation uses the candidate sentence to explain the match. The displayed reason determines the tier.

## What we can report today

The first screen on the frozen neuro-v1 collection returned **45 drug–target pairs** for nine of 12 targets. There are 52 matched drug–target–paper combinations and 38 distinct PMIDs. Of those 52 combinations, 43 involve papers outside their target's original disease-only BM25 pool. Four pairs passed the infectious source filter. These counts measure retrieval coverage, with relevance pending.

- **Check after independent review.** In the [Stroke example](https://rounakbanik.github.io/medir/?view=repurposing&target=stroke&origin=infectious), the source string for Azithromycin is “Pneumonia, Bacterial”. Check PMIDs 26657075 and 27663279 separately. For [Alzheimer Disease](https://rounakbanik.github.io/medir/?view=repurposing&target=alzheimer), compare the original BM25 lead PMID 19735595 with PMID 36172600. A single example cannot establish overall precision.
- **Scope.** The supply of papers covers neurological targets only. The original mixed pilot remains separate. For an infectious-target comparison, obtain parallel PubMed exports, original queries, search dates, annual logs, sampling order and disease mapping rules. Make a new configuration, review the groupings and rerun under a fresh name.
- **Indication audit.** Of 70 approved groups tagged influenza, six have an approved string equal to “Influenza” or “Influenza due to Influenza A virus”. The other 64 are held out of that group. [Check those mappings](https://rounakbanik.github.io/medir/tracker/influenza.csv) against source strings. A separate infectious indication can still qualify a drug. The [held paper links](https://rounakbanik.github.io/medir/tracker/held.csv) are a diagnostic sample outside the proposed list.

## How to measure relevance

Use the [shuffled review queue](https://rounakbanik.github.io/medir/tracker/#evidence) before checking example rankings. For each target we take one lead PMID per drug from the original unadjusted BM25 best-paper ranking and from the new search with all recorded uses. Deduplicate identical target, drug and PMID triples. A paper discussing several drugs requires a separate decision on each. The queue hides method and rank. The public data remain accessible, so this relies on reviewers following the protocol.

| Cutoff | Baseline positions | Repurposing positions | Unique cases to judge |
|---|---:|---:|---:|
| 5 | 60 | 33 | 91 |
| 10 | 120 | 41 | 156 |

- A **Yes** means the authors specifically propose, investigate or review the drug for a different therapeutic use for this target. A study finding no benefit can qualify. **No** includes an incidental mention, routine treatment alone, a different target, a comparison drug or a paper solely about harm, diagnosis or cost. Choose **Unsure** when the paper is insufficient.
- Agree on the rule first. Assign targets, double-read an agreed subset independently, and keep each original JSON in the private team folder. Use one browser tab per reviewer. Saved decisions persist in local browser storage where available. CSV is for inspection. JSON resumes or merges work. On the same device, use separate browser profiles for independent reviewers.
- Import the files. Different reason codes flag a conflict even if the broad verdict matches. Reconcile those cases together, then export one agreed JSON. Leave unresolved cases pending. The browser refuses scores for any cutoff with unfinished cases. Record overlap and disagreements separately before reconciling.
- Precision at k is Yes positions divided by 12 × k. Missing positions get no credit. Precision among returned positions is Yes divided by the actual number returned. Report both with the number of targets that received any result. These measures describe one selected set of queries and rules, without held-out validation. The earlier 70-item paper sample and original known-pair metrics answer other questions.
- After judgment, **Use review JSON** in the hosted search filters its results to triples marked Yes. Unjudged secondary papers are hidden too. The filter lasts until cleared or reloaded. It changes only the display. The team should disclose if only a subset has been judged.

## Reproduce the comparison

After [setting up the team data](../README.md#set-up-the-real-study), run the first command to regenerate the versioned screen. To replay scores without the private source collection, download the [published screen JSON](https://rounakbanik.github.io/medir/repurposing.json) instead. Save it as `repurposing.json` in your working folder and point the second command to the agreed review. Node 18+ is sufficient.

```sh
python scripts/export_repurposing.py --output repurposing.json
node scripts/score_evidence.mjs repurposing.json /path/to/agreed.json
```

The search index, implementation and exported lists identify one review version. A new version requires a fresh review file. Keep all decisions, reasons and reviewer details private. Never add them to the answer keys for the original benchmark.
