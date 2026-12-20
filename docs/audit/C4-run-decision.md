# C4 · The run used for the report, site and recording

## Identifiers of the current run

| Field | Value |
|---|---|
| Run name | `neuro-v1` |
| Index hash | `00b67eccbe5510dc459968fe8055ff747542acdd7c8aa198f6ef2912eb350647` |
| Label hash | `f2e068e7d02bb2a4c91c4243908151ba479652c2e3ee5ffc9a6cd55506c17b6b` |
| Documents | 32,752 |
| Disease targets | 12 (all CNS: True) |
| Drugs / eligible | 1,571 / 761 |
| Aggregation | `max`, top_n 3 |
| BBB weight | 0.15 |
| RRF k | 60 · candidate depth 200 |

## What the salt fix changes, measured

This is the decision. It is not a question of tidiness: the fix moves the
numbers.

| Quantity | Value |
|---|---|
| In-scope pairs | 139 |
| Pairs whose drug matched Drugs@FDA exactly | 84 |
| Pairs whose drug had **unknown** approval | 55 |
| Of those, resolved by the salt rule | 36 |
| **Relevant pairs whose drug is currently ineligible** | **27 of 106** |

An ineligible drug is excluded from `candidate_ids`, so it cannot be returned
by any query. **27 of 106 relevant pairs, 25 percent, therefore have a
positive the system is structurally unable to retrieve.** Recall@k in the
current results is computed against positives that were never reachable, so
the reported figures understate the system by an unknown but non-trivial
margin.

Relevant pairs made reachable, by disease:

| Disease | Newly reachable relevant pairs |
|---|---|
| parkinson | 9 |
| migraine | 9 |
| epilepsy | 4 |
| alzheimer | 2 |
| multiple_sclerosis | 2 |
| narcolepsy | 1 |

Alzheimer disease gains reachable positives, and abacavir becomes returnable
at all, which is what makes the anchor case study possible.

## The two options

**Option A, ship `neuro-v1` unchanged.** Report the salt defect as a
documented limitation, citing `C2-salt-rule-note.md`. Every existing table,
figure, site export, ZIP and demo stays valid and consistent. Zero rebuild
cost. The cost is shipping metrics computed with 25 percent of positives
unreachable, and an anchor case study that cannot run.

**Option B, merge the fix and rebuild under a fresh name.** Requires the
collection inputs, a rebuild, a re-evaluation, and regeneration of **every**
table, figure, site export, ZIP and demo. Nothing may be reused from
`neuro-v1`: the candidate sets differ, so the two runs are not comparable
even on the same queries.

Never mix them. A table holding rows from both is invalid.

> **DECISION (team, record here):** _______________
>
> Chosen run name: _______________
>
> Decided by: _______________  Date: _______________

## Recommendation

Option B **if and only if** the technical lead can rebuild and regenerate
everything with time left to rewrite the affected numbers. The defect is
large enough that shipping it knowingly is worse than a late night: a quarter
of the positives cannot be retrieved.

Option A is the honest fallback if the rebuild cannot be completed. It is
defensible precisely because the defect is now measured, sourced and
documented rather than unknown, and the report can state the figure above.

What is not acceptable is a partial rebuild, or a report whose numbers come
from one run and whose demo comes from another.

## If Option B is chosen

1. Technical lead rebuilds under a fresh run name against the collection
   inputs.
2. Record the new index and label hashes in the table above **before** any
   number is written into the report.
3. Regenerate tables, figures, site, ZIP and demo together, in one pass.
4. Re-check the anchor case: abacavir should now be returnable.
5. `neuro-v1` is retained unchanged as the fallback.
