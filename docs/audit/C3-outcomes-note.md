# C3 · Mixed outcomes, multi-indication groups and subtype mapping

## The labelling rule, as implemented

`pair_tables()` in `src/drug_repurpose_ir/team.py` groups source events by
drug and indication, then:

- `positive = "approved" in statuses` — **any** approved status makes the pair
  positive, whatever else the group contains.
- `primary = relevant if positive else non_relevant`.
- `update = unjudged` when the pair is positive but the drug has **no other
  approved indication**, because such a pair is an original approval rather
  than a repurposing.
- A group containing only stopped outcomes is negative under both rules.

Two things make this auditable rather than asserted. The reconstruction is
**validated against the supplied repoDB table** and raises
`Outcome disagrees with repoDB` on any mismatch. And a third column,
`exclude_mixed`, already exists as a sensitivity check that drops mixed pairs
entirely, so the effect of the rule can be measured instead of argued.

## Mixed outcomes

6 pairs carry more than one outcome, counted as a pair whose group
holds several distinct outcome values **or** a single value that itself mixes
approved with a trial stop. The task text says five; this definition yields
6, and the reviewer should confirm which definition to report.

| Drug | Disease | Outcomes | Assigned labels |
|---|---|---|---|
| Erythropoietin | tbi | terminated Phase 2 / withdrawn Phase 2 | primary=non_relevant, update=non_relevant |
| Alemtuzumab | multiple_sclerosis | approved / terminated Phase 2 | primary=relevant, update=unjudged |
| Topiramate | epilepsy | approved / terminated Phase 3 | primary=relevant, update=relevant |
| Prednisolone | multiple_sclerosis | approved / terminated Phase 1 / terminated Phase 2/Phase 3 / terminated Phase 3 | primary=relevant, update=relevant |
| Methylprednisolone | multiple_sclerosis | approved / terminated Phase 1 / terminated Phase 2/Phase 3 / terminated Phase 3 | primary=relevant, update=relevant |
| Dimethyl fumarate | multiple_sclerosis | approved / terminated Phase 3 | primary=relevant, update=unjudged |

Erythropoietin for traumatic brain injury is the useful case to read first: it
holds only stopped outcomes, so it is `non_relevant` under both rules, which
is a benchmark negative rather than a claim the pharmacology failed.
Alemtuzumab and Topiramate differ from each other only because Topiramate has
other approved indications and Alemtuzumab does not.

## Multi-indication groups

36 further pairs merge more than one indication into a single
drug-disease pair without any outcome conflict. The merge is the intended
behaviour: one broad disease target covers several indication names, and the
pair is the judged unit.

## Subtype mapping

Two families need a stated position.

**Parkinsonian subtypes.** Several drugs map `Parkinson Disease`,
`Parkinson Disease, Postencephalitic` and `Parkinsonian Disorders` to the same
`parkinson` target. `Parkinsonian Disorders` is the broader category and
includes secondary parkinsonism, so folding it into Parkinson disease is a
deliberate widening of the target. It does not change any pair's label here,
because every such group already contains `Parkinson Disease` itself.

**Seizure subtypes.** Drugs such as DB00252 map eight indication names to
`epilepsy`, including `Status Epilepticus`, `Epilepsies, Partial`,
`Tonic-Clonic Epilepsy` and `Simple Partial Seizures`. These are epilepsy
syndromes and the mapping is sound. `Status Epilepticus` is the one worth
flagging: it is an acute emergency rather than a chronic syndrome, and a
reviewer may prefer to exclude it.

Neither family produces a label change, so neither appears in `pairs.csv`.

## The two named checks

Both were verified against the live FDA label endpoint, and both confirm the
extra-indication rule is doing what it should.

**Zolmitriptan** is recorded as `relevant` under the primary rule and
`unjudged` under the update rule. The FDA label indicates it for the acute
treatment of migraine with or without aura, explicitly not for migraine
prevention and not for cluster headache. Migraine is therefore its only
approved indication, so it is correctly **not** counted as a repurposing.
Source: `api.fda.gov/drug/label.json?search=openfda.generic_name:"zolmitriptan"`

**Stiripentol** is likewise `relevant` / `unjudged`. The DIACOMIT label
indicates it for seizures associated with Dravet syndrome, as add-on therapy
with clobazam, and for nothing else. Its two indication names in our data,
`Epilepsies, Myoclonic` and `Infantile Severe Myoclonic Epilepsy`, are both
that one syndrome. Correctly `unjudged`.
Source: `api.fda.gov/drug/label.json?search=openfda.generic_name:"stiripentol"`

Both are examples of the restriction that makes a positive a genuine
repurposing rather than an original approval. That restriction is why
Alzheimer disease has only one relevant pair, and it is worth stating in the
report.

## Deliberate pair changes

`review/pairs.csv` is **empty**. No pair label is changed, because every case
examined is the labelling rule behaving as designed, and the two named checks
confirm it against the FDA labels. Changes require a reviewer's signature and
a source; the file carries those columns for when one is made.

`review/C3-pairs-review.csv` holds all 55
examined rows with their evidence and assigned labels.
