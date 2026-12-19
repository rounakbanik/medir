# C4 · The run used for the report, site and recording

## Identifiers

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

## The decision this task is really asking

The salt-suffix fix changes `approved`, which feeds `candidate_ids`, which
changes candidate sets and therefore recall denominators. So:

- **Option A — ship `neuro-v1` unchanged.** Report the salt defect as a
  documented limitation. Every existing table, figure, site export and ZIP
  stays valid. No rebuild.
- **Option B — merge the fix and rebuild under a new name.** More drugs become
  eligible, the anchor drug becomes returnable, and **every number in the
  report, every figure, the site, the ZIP and the demo must be regenerated**
  from the new run.

Never mix the two. A table with rows from both runs is not comparable: the
candidate sets differ.

> **DECISION (team, record here):** _______________
>
> Chosen run name: _______________

## If Option B

Technical lead rebuilds under a fresh run name, then refreshes tables,
figures, site, ZIP and demo together, and records the new index and label
hashes above before anyone writes a number into the report.
