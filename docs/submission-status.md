# Final project tracking

**Current handoff.** Start with [paper review](https://rounakbanik.github.io/medir/tracker/#evidence) before inspecting rankings. The new search screens papers for a specific change of use. We still need human judgments and confirmation of the infectious source mappings and target scope. See [the new method](repurposing.md), [data checks](https://rounakbanik.github.io/medir/tracker/#review) and [current code ZIP](../submission/DrugRePurposeIR-code.zip). The draft report and the earlier results below cover the original neuro-v1 baseline.

[Team tracker and walkthrough](https://rounakbanik.github.io/medir/tracker/) · [Shared checklist](../site/tracker/STATUS.md) · [Hosted explorer](https://rounakbanik.github.io/medir/) · [Verified code ZIP](https://rounakbanik.github.io/medir/results/DrugRePurposeIR-code.zip)

On another laptop, start with the [first-time README](../README.md#first-time-here). The `delivery/` paths below are local working files and are omitted from Git. The tracker links to the public results and review forms. Keep all reviewer downloads private.

Initial estimate for December 18 is **45%** with four equally weighted components. Code is 85% and the frontend is 95%. Final report writing and video production start at 0%. The tracker counts the earlier draft, figures and silent clips as preparation and tracks submission separately. Use the interactive checklist for subsequent updates.

[Canvas assignment](https://umich.instructure.com/courses/860821/assignments/3307406) · [Team task list](https://docs.google.com/document/d/1Ee3uFy_H1_jWXKCPY38NGMCixkSrJ95ISQECKiszqPg) · [Student report draft](https://docs.google.com/document/d/1-xZRn95rltWHt5rcykE2OEeaiClt0E9frKW9eW3SCTA) · [Full audit checklist](audit/README.md) · [Run instructions](neuro.md)

**Due Monday, December 21, 2026, at 11:59 p.m. Eastern.** Canvas shows a group assignment. The available-until date of December 25 is later than the deadline. The handout excludes final-report late days. Suggested team targets are to flag known issues by December 20 at 6 p.m. Eastern and finish the group upload by December 21 at 8 p.m. Eastern. The PDF rubric totals 150 points while Canvas shows 100 possible points. Follow all rubric sections and leave the conversion to the instructors.

## Current technical handoff

The frozen study is **neuro-v1**. Use [the meeting guide](../delivery/START-HERE.md) for decisions, run-specific numbers and demo cases. [The verification record](../delivery/VERIFICATION.md) identifies the tested archive and input versions. Do not mix these results with the earlier pilot or the lexical rehearsals.

| Checklist area | Evidence |
|---|---|
| Data and sampling | [Ingestion counts](../delivery/results/ingestion-report.json), [annual cells](../delivery/results/annual.csv), [tags by disease](../delivery/results/diseases.csv), [PMID ledger](../delivery/results/pmids.jsonl) |
| Method and trace | [Methodology chart](../delivery/results/figures/pipeline.svg), [paper scores](../delivery/results/paper-traces.csv), [positive traces](../delivery/results/positive-traces.csv) |
| Required comparisons | [Interactive replay](../delivery/results/Explore.html), [all eight variants](../delivery/results/metrics.csv), [paired differences](../delivery/results/paired.csv), [query data](../delivery/results/per-query.csv) |
| Sensitivity and errors | [Weight sweep](../delivery/results/weights.csv), [aggregation](../delivery/results/aggregation.csv), [label rules](../delivery/results/policies.csv), [losses](../delivery/results/losses.csv) |
| App and recording | [Local app](http://127.0.0.1:8650/), [Mac launcher](../delivery/Open-Explorer.command), [two silent clips and cue sheets](../delivery/recording/README.md), [seven figures](../delivery/results/figures/) |
| Code | [Verified ZIP](../delivery/DrugRePurposeIR-code.zip), [setup](../README.md), [reproduction](neuro.md) |

## Decisions and evidence

| Status | Item | Work product |
|---|---|---|
| Confirmed | Study scope | 12 neurological diseases. The shared [PubMed folder](https://drive.google.com/drive/u/0/folders/1MoHmk_5kYW-YW-k2AplVg-FzHKdK6WSN) showed the same 12 filenames. The pilot and its supplemental query remain separate. No neurological versus infectious comparison. |
| Confirmed | Primary policy | Any mapped repoDB approval is positive. Mixed approvals and stopped trials use the grouped approval from the supplied pair table and remain flagged. All outcome mappings remain provisional. The update's extra-indication rule and exclusion of mixed outcomes have separate exports. |
| Completed | Annual import and catalogue | `configs/neuro.yaml` and `src/drug_repurpose_ir/team.py`. Article-year and query-year counts remain separate. The ingestion manifest, collection ledger, disease and year tables reconcile. |
| Completed | Literature index and search | 32,752 indexed papers with disease links, 16,179 with an identified drug, 1,571 drug IDs and 12 disease IDs. Every configured disease resolves. The previous pilot stays in its own paths. |
| Completed | Browser interface | Search, BBB rank comparison, evidence, editable aggregation, pair diagnostics, reverse direction and run-specific charts. |
| Completed | Technical checks | [Reproduction instructions](neuro.md) cover offline demo, source requirements, package tests and checksums. Detailed run checks are in the local meeting folder. |
| Completed | Citation audit | [Five proposed readings and source records](references.md). Students must write the comparisons. |
| Deferred | Temporal experiment | No reviewed indication event dates and earlier distinct indication dates. The rejection path has a regression test. Do not use PubMed year or the FDA product approval date as a pair outcome date. |
| Deferred | Expert feasibility claims | A composition change under the BBB rule and recovery of known indications measure different things. Independent feasibility judgments would require a separate qualified assessment. |
| Open | Original acquisition provenance | Ask the data owner for query strings, dates, source scripts, inclusion rules, annual logs, matching code, exact PMIDs behind the update and reasons for seven unobserved cells. The observed files alone cannot verify the old total. |

## Meeting decisions

1. Start with [the local review form](../delivery/meeting/Review.html) and choose **Approved and stopped**. Check the indication IDs, status combinations and drug identity for the five mixed groups. Decide if any mapping must become unjudged.
2. Filter **Identity check**. Pay particular attention to DB01073 and DB06710. A blank canonical name is deliberately unresolved. The broader ID queue is in `identity-review.csv`.
3. Review the **Missing FDA match** filter. Exact matching excludes 42 positives from forward eligibility. Textual candidates exist for 33 pairs. Verify actual ingredients and formulations before recording a mapping. Consider combinations separately.
4. Check broad indication families, including seizure subtypes and parkinsonian syndromes. Verify conflicting BBB entries and any salt-stripped matches. Leave conflicted and missing labels neutral if evidence remains insufficient.
5. Review the abacavir records as text examples. Use [the shuffled abstracts](../delivery/meeting/Papers.html) or `paper-review.csv` before opening `paper-key.csv` if the team wants a manual evidence audit. Do not make an expert claim from a few anecdotes.
6. Download decisions before closing the form. Keep independent raw files, reconcile duplicates and rerun [the study](neuro.md#review-and-rerun). Coordinate any revised totals across the report, app and recording.

## What the student authors still own

- [ ] Check the shared draft for the old “Project Update” title, scope, totals, label definitions, score tables, claims about timing and manual labels. Preserve what still holds. Replace pilot figures only with outputs from the same reviewed run.
- [ ] Write the report. Use the [rubric and section checklist](audit/README.md#scorecard-for-the-student-written-report-and-recording). Include the data statistics, five paper comparisons, chart, baseline comparisons, errors, attempts and lessons, next steps and actual contributions. Explain why the team chose the weight and what changed since the update.
- [ ] Check the [video timing plan](audit/frontend-plan.md#recording). Record original narration and at least one checked insight, verify playback and keep the final MOV or MPEG-4 below four minutes. The local clips are silent source assets.
- [ ] Review [the actual Codex prompts and usage record](../delivery/AI-use-and-prompts.md). Add any other tools and team members' histories and actual student verification. The earlier setup prompts cover broad implementation work. Clarify uncertain uses with the instructors before submission.
- [ ] Have a second person try the exact archive from a clean directory. Verify the PDF at normal zoom, audiovisual playback and matched index and label versions. Upload the PDF, narrated recording, code ZIP and disclosure with prompt histories to Canvas. Confirm all four open and retain the group receipt.
