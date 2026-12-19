# DrugRePurposeIR · submission checklist

> The discussion and scorecard below describe the original November pilot. Checkboxes now track the December 18 work on the neurological run. See [current submission status](../submission-status.md) and the [meeting guide](../../delivery/START-HERE.md) for updated counts, the app and handoff files. Open boxes still need the authors or data owner.

**My recommendation** — Use the teammate's year-stratified PubMed records in `data_new` as the primary literature source. Keep the Drugs@FDA export from `data` and the current Python pipeline. Freeze the existing 1,922-paper run as the pilot. **Do not reuse the progress update's score tables as results for the larger collection.** All 30 displayed metric values match the pilot, which uses different labels.

With the files available here, I recommend a **12-disease neurological scope**. On the same 59 provisional neurological pairs, a simple name-and-MeSH check found 54 in the screened teammate collection versus 30 in the pilot. This checks whether literature is present. The ranking comparison was pending at the time of the original audit. The trade-off is losing the infectious comparison and having only seven disease queries with any positive under the teammate's current rule, before label review.

[Technical findings and supporting files](findings.md) · [Executed audit notebook](evidence.ipynb) · [Frontend and recording plan](frontend-plan.md)

This is an internal work list for the team. The final report must be student-written. The course also reserves the idea, overall design, methodological choices and evaluation plan for the students. The checks below test the proposal and update against the current implementation. The team should record its own decisions and reasons.

## Start here

| Priority | Who can work on it | Handoff |
|---|---|---|
| 1 · Decide now | Whole team | Deadline, scope, one label rule, claims the data can support |
| 2 · In parallel | Data owner | Reproducible document manifest, entity mappings and reviewed pair file |
| 2 · In parallel | Retrieval owner | Tests, score trace, coverage checks and run procedure |
| 2 · In parallel | Demo owner | Search and evidence view against pilot API, then verify against the frozen index |
| 3 · After the freeze | Whole team | Final benchmark, error cases, original writing, chart and recording |
| 4 · Before upload | A teammate who did not prepare the ZIP | Clean-room run, playback and Canvas receipt |

These roles are suggestions. Record who actually completed each task.

### 1. Resolve the blockers before running expensive experiments

- [x] Check the official due time and timezone in Canvas now. The instructions give no date, allow no final-report late days and ask for at least 24 hours' notice of known issues. Set an internal upload cutoff.
- [ ] Ask the data owner about original collection and preprocessing scripts, query logs, disease definitions and the PMID list behind the update. The 12 infectious exports are outside the selected study. Also recover the code that made the pair and BBB CSVs. Confirm how zero-hit queries and failed downloads were logged.
- [x] Freeze one of the paths below **before** comparing rankings. Keep all generated files for it under distinct paths. Write down how its scope and inclusion rules differ from the update.
- [x] Agree what a positive means. The pilot scores any mapped approved indication. The update requires another approved indication as well. Neither provides the dates needed to show which indication came first. Make the chosen rule executable and test it on one pair where the rules disagree.
- [x] Keep two claims separate. The label set can test recovery of known relationships. The BBB switch can be audited for rank changes and label composition. Claiming improved biological feasibility would require independent evidence beyond the feature that moved the ranks. See [TA issues](findings.md#ta-feedback).
- [ ] Check the team's previous AI use against the course policy, including data collection and earlier coding. Start collecting the actual prompts or relevant chat histories now, including this audit. Ask the instructors about uncertain uses before relying on them.

| Path | When it is defensible | What to give up |
|---|---|---|
| **12 neurological diseases** | Current teammate files, once converted and checked. Best fit for the BBB question with today's inputs. | Cross-category claims. Recalculate all statistics. Reverse Recall@10 is weakly diagnostic with 12 candidates. |
| Full 24 from the update | Infectious exports or an equivalent reproducible collection are available, and both categories pass the same checks. Closest to the proposal. | Any previously reported total or score that cannot be regenerated. Fix influenza and review both categories first. |
| Existing 20-disease pilot | If the team cannot complete a clean import, rebuild and rerun before recording. Already works both ways. | Annual sampling, the 24-disease description and the teammate's label counts. Present an explicitly limited pilot and justify the change. |

Avoid pooling 100 relevance-ranked hits per disease with up to 150 hits per disease **per year**. That would confound disease category and collection strategy. Keep the supplemental abacavir search separate from an unbiased comparison, or disclose the targeted enrichment.

### 2. Prepare one consistent dataset

- [x] Save the chosen disease IDs, preferred names, MeSH IDs, aliases and CNS flags in a separate config. Reconcile underscores, hyphens and missing diseases. Test every query ID in both directions. A folder rename cannot convert the teammate's records.
- [x] Build an adapter for the teammate schema. Merge by PMID **before** ingestion, preserve source tags and original years, retain MeSH descriptors and IDs, and account for all filters and duplicate text. See [import details](findings.md#collection-reconciliation).
- [x] Generate two clearly titled tables from the same manifest. One should follow raw query hits through unique PMIDs, exclusions and indexed documents. The other should count distinct post-linking PMIDs per disease and category, identify added tags and explain overlap. Check the 150 cap on the original query keys.
- [ ] Review drug identity before relaxing any filter. Resolve literal `NA`, missing names, ambiguous DrugBank IDs, salt/base splits and combination products explicitly. Keep independent approval provenance. Count unknowns instead of assuming that an unmatched name failed approval.
- [ ] Review the neurological label mappings, including broad disease families. Reconcile mixed outcomes and define how truly unjudged pairs are represented. Use one label source at evaluation time. Check that held-out relationship labels never contribute to search text, features or scores.
- [x] Validate one export per drug–disease pair and one BBB state per drug. Print scoped positives, negatives, unjudged, conflicts, available queries and positive counts by disease. Account for diseases without positives. Verify every referenced ID resolves uniquely.
- [x] Build the lexical index first. Inspect a few raw-to-result examples and coverage losses. Then build dense embeddings once the dataset is stable. Record model revision, configuration, corpus and label hashes, code revision and random seed. Confirm the API is serving that index.

### 3. Verify the system and the results

- [x] Walk one real query from retrieved papers to candidate scores. Show the qualifying papers, aggregation, normalization, BBB contribution, tie rule and top-k boundary. Check a multiple-paper result, neutral label and rank change. Use the [engine trace](findings.md#retrieval-trace) to check the team's own methodology chart.
- [x] Add regression tests for the import, tag merging, conflicting outcomes, unjudged handling and ambiguous drug IDs. Test BBB differences in both directions, including an unchanged non-CNS pair. Confirm cutoff mode rejects undated labels. Re-run the existing suite.
- [x] Reproduce the comparisons the update promised on **one frozen query set**. Random, BM25, dense, hybrid and hybrid with BBB already work. ABC is available. Include it if the team can explain the indirect evidence. Describe omitted ideas honestly. A full neural cross-encoder comparison is optional.
- [x] Recompute Recall, MRR and nDCG at the chosen cutoffs separately by direction. Include earlier cutoffs for the small reverse universe, returned length, empty rate, unjudged share, coverage and positive denominators. If retaining both categories, separate them and explain any pooling. Check whether one disease dominates a change.
- [x] For the BBB comparison, check the same CNS queries with and without the rule. Verify rank changes, label coverage, unknown/conflicting counts, and the cost or gain in pair recovery. Keep the denominator consistent. Do not use a rise in BBB+ share as independent validation.
- [x] If reporting the planned bootstrap comparisons, verify paired differences for the actual methods and directions shown. The default combined delta against BM25 does not answer the BBB question. Keep exploratory tuning separate from final evaluation. State if all queries were used for development.
- [x] Decide the fate of the proposed temporal test. Use verified dates and a different earlier indication, or explicitly document why the planned test could not be supported. First mention in the corpus cannot date an approval. No current judgment has the required fields.
- [x] Inspect at least one success and one failure. Verify the actual abstracts and PMIDs, especially the abacavir anchor. Distinguish missing evidence, linking errors, mentions without a treatment relation, and effects of the cutoff or ranking rule. Do not promote the motivating case to a positive by hand.
- [x] Validate every table and chart against the named final run. Save the per-query results and retrieval examples. Record unsuccessful work while the details are available.

## Scorecard for the student-written report and recording

The handout totals **150 points**. Methods, evaluation and discussion together account for **90**. A polished demo helps explain the work, but carries no separate app points. The handout accepts weak or negative findings if the system works and the team explains them.

| Done | Section | Points | Check before export |
|---|---|---:|---|
| ☐ | Introduction | 10 | Plain-language task, prior approaches and difference, work and outcome, audience and impact, main contribution or lesson. |
| ☐ | Data | 0 · required | Actual sources, retrieval, cleaning, examples, changes since update, final table of sizes and relevance distribution, annotation or mapping procedure. |
| ☐ | Related work | 10 | At least five relevant papers. Explain what each did and how it differs from the actual final work. Check citation details and qualify novelty claims. |
| ☐ | Methods | 40 | Include and reference a methodology chart. Explain every stage, features, parameters, weights, choices, citations and libraries. Identify what was learned beyond assignments. |
| ☐ | Evaluation and results | 30 | Exact setup, label and metric definitions, baseline and proposed model on comparable data, at least one legible results table or figure. Ablation encouraged. |
| ☐ | Discussion | 20 | Explain differences, limitations, errors and user usefulness. Separate measured changes from explanations that still need testing. |
| ☐ | Conclusion | 0 · required | Main conclusions, remaining work and repository link if shared. |
| ☐ | Other things we tried | 10 | For actual attempts, document the goal, implementation, evidence, failure or trade-off and what was learned. Plans alone belong in future work. |
| ☐ | What we would change or try next | 10 | Reflect on decisions and specific improvements tied to observed problems. |
| ☐ | Team work distribution | 0 · required | State actual responsibilities for all members. The handout gives a separate private route for contribution disputes. |
| ☐ | Recording | 20 | Problem, data, methods, one result with visualization and insight. Content 10, clarity 5, organization 5. Audio required, face optional. [Timing and demo checklist](frontend-plan.md#recording). |

## Last checks and four Canvas items

- [ ] **PDF report.** Students write all substantive text. Cite borrowed material, methods, data and code. Mark quotations. Inspect the exported PDF at normal zoom for readable plots, headers, legends, table breaks, identifiers and references.
- [ ] **MOV or MPEG-4 recording.** Keep below four minutes. Play through with sound on another device. Check the final exported duration, axis labels, transitions and that no private tabs or credentials appear.
- [x] **Code used and an interactive README, preferably zipped.** Include the actual configs, adapters, dependencies, tests, entry point and frontend assets if used. Give exact commands for setup, quick offline example, real-data reconstruction, indexing, interactive search and evaluation. Supply permissible source manifests and compact results. Check redistribution terms first. Exclude environment files, private data, caches, virtual environments, unrelated homework datasets, unnecessary model weights and unreviewed raw corpora. Do not ZIP the entire working directory.
- [ ] **GenAI usage description and prompts or relevant chat history.** Collect across tools and teammates. Identify components assisted, student decisions, review and tests. Preserve the actual history, omitting credentials and unrelated private information. This checklist is not a substitute for the history.
- [ ] The automated clean-directory test passed. Have a teammate independently unpack the exact archive, follow the README, run both directions, open the evidence and reproduce a reported value. Confirm the UI, chart and report identify the same run. Check the submitted items open in Canvas and retain the submission receipt.

## Audit basis before integration

Reviewed the [proposal](../../Project%20Proposal.pdf), [progress check](../../Project%20Progress%20Check%20SI650%20-%20Vaishnavi%2C%20Sayee%2C%20Rounak.pdf), [TA feedback](../../Feedback%20on%20Project%20Update.png) and [final instructions](../../Final_Project_Report_and_Video.pdf), alongside the local source, docs, data, tests and saved runs at `d81c815`. The final-instructions PDF is a rubric. No student final-report draft, finished recording, submission ZIP or complete AI-use record was present in the project files reviewed. The official deadline and earlier AI history were not verified. The technical checks used existing local inputs and cached embeddings. No frontend, new study run, final report or submission was created.
