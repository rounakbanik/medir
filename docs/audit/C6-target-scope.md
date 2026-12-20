# C6 · Are infectious diseases also required as search targets?

## Position

**No. `neuro-v1` searches neurological targets only**, and the report
states this as a scope limit rather than implying broader coverage.

| Field | Value |
|---|---|
| Disease targets collected | 12 |
| All CNS | True |
| Documents | 32,752 |

## What "infectious + neuro" means in this run

The system can filter for a **recorded infectious use** and search for a
different **neurological target**. An indication literally marked e.g.
"Pneumonia, Bacterial" qualifies. What the run does **not** do is search
infectious targets: there are no infectious-disease queries and no infectious
literature in the index.

## Consequence worth stating plainly

Because no infectious literature was collected, drug-side evidence for
antivirals is close to absent. This is a property of the corpus, not of the
ranking method, and any claim about antiviral candidates must be read against
it.

## Why we are not extending now

Adding infectious files to the current 12-file input **fails
validation** — the collection requires exactly one file per configured
disease. Extending the scope needs a separate collection, a fresh index and a
fresh evaluation, which would invalidate every number already reported.
`scripts/fetch_annual.py` and `configs/full-bm25.yaml` are kept in the
repository as the path for future work.

## Still outstanding (reviewer)

- The **64 flagged influenza mappings**: of 70 approved groups mapped to
  influenza, 6 carry an exact "Influenza" string; the other 64 include labels
  such as "Haemophilus influenzae pneumonia" or "Influenza-like symptoms" and
  are excluded from the influenza mapping. Mark keep / correct / unsure with a
  source.
- The **four infectious matches**: both ALS drugs, the Stroke drug and the
  spinal muscular atrophy drug. Verify recorded use, drug identity, and
  whether the paper studies that exact drug for that target.

Download both sets from the tracker review panel. Corrected mapping notes go
in the private folder, not this repository.
