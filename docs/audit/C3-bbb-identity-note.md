# C3 · BBB and identity corrections — note for the data owner

Separate from the pair review, as the task asks.

## The 13 conflicting BBB pairs

A drug is `conflict` when B3DB holds records disagreeing on barrier
permeability. All 13 in-scope cases:

| Drug | B3DB positive rows | B3DB negative rows | Exact matches | Salt-stripped matches |
|---|---|---|---|---|
| Ethosuximide | 3 | 1 | 4 | 0 |
| Triamcinolone | 1 | 1 | 2 | 0 |
| Prednisone | 2 | 1 | 3 | 0 |
| Ergotamine | 2 | 1 | 3 | 0 |
| Hydrocortisone | 2 | 2 | 2 | 2 |
| Prednisolone | 5 | 1 | 4 | 2 |
| Sirolimus | 1 | 2 | 3 | 0 |
| Cyclobenzaprine | 1 | 1 | 1 | 1 |
| Methylprednisolone | 5 | 1 | 3 | 3 |
| Bromocriptine | 1 | 3 | 4 | 0 |
| Dexamethasone | 3 | 1 | 3 | 1 |
| Levodopa | 3 | 1 | 4 | 0 |
| Sevoflurane | 2 | 1 | 3 | 0 |

### Current handling is correct and needs no change

A conflicting label receives **no feasibility adjustment**: the drug keeps its
retrieval score and is neither promoted nor penalised. This is the right
default. The alternative — resolving each conflict to a single value — would
assert a permeability claim the source data does not support, and it would do
so for drugs that are disproportionately likely to matter.

### The pattern worth reporting

**6 of the 13 conflicts are corticosteroids**:
Triamcinolone, Prednisone, Hydrocortisone, Prednisolone, Methylprednisolone
and Dexamethasone. That is not random. Corticosteroids are measured under
varied experimental conditions and as several derivatives, so a database
aggregating published measurements will hold disagreeing records for them.

This is worth a sentence in the report, because it means the feasibility
signal is weakest precisely for a drug class that appears often in
neurological indications.

### Interaction with the salt rule

The `exact` and `salt-stripped` match counts in the table above differ for
several drugs, meaning B3DB's own salt-stripped join pulls in records that the
exact join does not. Where those added records carry the opposite label, the
stripping is what created the conflict. This is the same normalisation
question C2 settled on the Drugs@FDA side, and the data owner should decide
whether B3DB matching should use the same rule.

## Identity corrections

Covered in `C2-salt-rule-note.md` and `review/C2-identity-flags.csv`: 12
in-scope DrugBank IDs carry more than one raw name. Five are benign NA
placeholders, six are multi-drug regimen rows needing a reviewer to confirm
which row belongs to the ID, and `DB01073` has no name at all and cannot be
used until resolved.

## Actions for the data owner

1. Decide whether B3DB matching should adopt the C2 salt rule, and re-derive
   the conflict set if so.
2. Resolve `DB01073`, which currently has no name.
3. Confirm the six multi-drug regimen rows.
