# C4 · The run used for the report, site and recording

## Decision

**Option A. The submission ships `neuro-v1` unchanged.**

| Field | Value |
|---|---|
| Chosen run | `neuro-v1` |
| Decided | 2026-12-20 |
| Status | Recorded by Vaishnavi; to be confirmed by the whole team |

The salt-eligibility fix was merged into `main` as pull request #3 on
2026-12-20, **after** `neuro-v1` was frozen. No rebuild followed, so the
repository's code and the submitted results deliberately differ:

- The submitted ZIP `submission/DrugRePurposeIR-code.zip` is pinned to the
  pre-fix code that produced `neuro-v1`, so it reproduces the reported
  numbers. Do not regenerate it before submission.
- `main` carries the fix as future work. A rebuild from `main` would produce
  different eligibility and therefore different numbers.

### Why not a rebuild

Rebuilding requires the private collection inputs, a full re-evaluation, and
regeneration of every table, figure, site export, ZIP and demo. There is not
enough time before the deadline to do that and rewrite the affected numbers.
A partial rebuild would be worse than none.

### Why the fix must not merge yet

C5 asks a second reader to reproduce a result from a clean copy of the code
ZIP. If the fix merges while the report carries `neuro-v1` numbers, the code
and the shipped run no longer correspond, and that reproduction will fail.
Merge after submission.

## Identifiers of the shipped run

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

Every number in the report, every figure, the site, the ZIP and the demo must
come from this run and no other.

## The limitation this decision accepts

| Quantity | Value |
|---|---|
| In-scope pairs | 139 |
| Pairs whose drug matched Drugs@FDA exactly | 84 |
| Pairs whose drug had **unknown** approval | 55 |
| Of those, resolved by the salt rule | 36 |
| **Relevant pairs whose drug is ineligible, so unreachable** | **27 of 106** |

An ineligible drug is excluded from `candidate_ids` and cannot be returned by
any query. **27 of 106 relevant pairs, 25 percent, have a positive the system
is structurally unable to retrieve.** Recall@k is therefore computed against
positives that were never reachable, and the reported figures understate the
system.

| Disease | Unreachable relevant pairs |
|---|---|
| parkinson | 9 |
| migraine | 9 |
| epilepsy | 4 |
| alzheimer | 2 |
| multiple_sclerosis | 2 |
| narcolepsy | 1 |

Abacavir is among the ineligible drugs, which is why the anchor case study
cannot run on this run and is reported as a diagnosed negative result.

### Required wording in the report

Results must be described as a **lower bound**, not as the system's
performance. The cause is identified in `C2-salt-rule-note.md`: the Drugs@FDA
ingredient join matched on exact name only, so a drug recorded by DrugBank as
a base and by the FDA as a salt was dropped. 34 of 52 in-scope exclusions are
resolved by the fix held in the open pull request.

## After submission

1. Merge `fix/salt-eligibility-and-full-corpus`.
2. Rebuild under a fresh run name against the collection inputs.
3. Regenerate tables, figures, site, ZIP and demo together, in one pass.
4. Re-check the anchor case: abacavir should become returnable.
5. Keep `neuro-v1` unchanged as the submitted artefact.
