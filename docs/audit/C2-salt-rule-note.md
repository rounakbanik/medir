# C2 · When a salt counts for its parent drug

> **Not in the shipped run.** This fix is held in the open pull request
> `fix/salt-eligibility-and-full-corpus` and is deliberately **not** merged
> before submission. The submitted run `neuro-v1` still carries the defect
> described here. See `C4-run-decision.md`.

## The rule

A trailing counterion, hydrate or ester token is stripped from a Drugs@FDA
ingredient name **only when** no exact match exists for the base name and no
human review has already decided the drug. Implemented as `SALT_TOKENS`,
`strip_salt()` and `salt_normalized_index()` in `src/drug_repurpose_ir/team.py`,
with tests in `tests/test_salt_normalization.py`.

Three properties make it safe to apply without case-by-case judgment:

1. **Exact matches always win.** The fallback runs only when the exact lookup
   returns nothing, so no existing mapping changes.
2. **Human review is never overridden.** A reviewed ingredient short-circuits
   the fallback entirely.
3. **Prodrug suffixes are excluded by design.** `disoproxil` and
   `alafenamide` are deliberately absent from `SALT_TOKENS`: tenofovir
   disoproxil and tenofovir alafenamide are distinct compounds with distinct
   DrugBank IDs, and merging them would be a worse error than the one being
   fixed. A test pins this.

Every match is auditable: `approval_match` records `salt_normalized` and the
drug's sources gain `normalized:salt`.

## Applied to every exclusion

52 in-scope drugs had no exact Drugs@FDA single-ingredient match. Each was
checked against the live openFDA Drugs@FDA endpoint; the per-drug source URL
and application number are in `review/C2-ingredients.csv`.

| Verdict | Count | Meaning |
|---|---|---|
| `salt_resolved` | 34 | FDA name is this drug plus a counterion; the rule fixes it with no override |
| `no_single_ingredient` | 17 | No single-ingredient US application found |
| `synonym_needs_mapping` | 1 | FDA uses a different base name; needs a manual mapping |
| `ambiguous_unresolved` | 0 | Several distinct base names; left unresolved |

**34 of 52 exclusions are resolved by the rule alone**, with no manual
mapping required. These were approved drugs the catalogue was silently
discarding because DrugBank records the base and Drugs@FDA records the salt.

### Resolved by the rule

| DrugBank name | Drugs@FDA ingredient | Verdict |
|---|---|---|
| Alfuzosin | ALFUZOSIN HYDROCHLORIDE | salt_resolved |
| Almotriptan | ALMOTRIPTAN MALATE | salt_resolved |
| Amitriptyline | AMITRIPTYLINE HYDROCHLORIDE | salt_resolved |
| Apomorphine | APOMORPHINE HYDROCHLORIDE | salt_resolved |
| Bromocriptine | BROMOCRIPTINE MESYLATE | salt_resolved |
| Caffeine | CAFFEINE CITRATE | salt_resolved |
| Cyclobenzaprine | CYCLOBENZAPRINE HYDROCHLORIDE | salt_resolved |
| Dexmedetomidine | DEXMEDETOMIDINE HYDROCHLORIDE | salt_resolved |
| Dihydroergotamine | DIHYDROERGOTAMINE MESYLATE | salt_resolved |
| Donepezil | DONEPEZIL HYDROCHLORIDE | salt_resolved |
| Dopamine | DOPAMINE HYDROCHLORIDE | salt_resolved |
| Duloxetine | DULOXETINE HYDROCHLORIDE | salt_resolved |
| Eletriptan | ELETRIPTAN HYDROBROMIDE | salt_resolved |
| Ergotamine | ERGOTAMINE TARTRATE | salt_resolved |
| Fingolimod | FINGOLIMOD HYDROCHLORIDE | salt_resolved |
| Fosphenytoin | FOSPHENYTOIN SODIUM | salt_resolved |
| Frovatriptan | FROVATRIPTAN SUCCINATE | salt_resolved |
| Galantamine | GALANTAMINE HYDROBROMIDE | salt_resolved |
| Ketamine | KETAMINE HYDROCHLORIDE | salt_resolved |
| Mitoxantrone | MITOXANTRONE HYDROCHLORIDE | salt_resolved |
| Naratriptan | NARATRIPTAN HYDROCHLORIDE | salt_resolved |
| Norepinephrine | NOREPINEPHRINE BITARTRATE | salt_resolved |
| Orphenadrine | ORPHENADRINE CITRATE | salt_resolved |
| Phenobarbital | PHENOBARBITAL SODIUM | salt_resolved |
| Pioglitazone | PIOGLITAZONE HYDROCHLORIDE | salt_resolved |
| Pramipexole | PRAMIPEXOLE DIHYDROCHLORIDE | salt_resolved |
| Pyridoxine | PYRIDOXINE HYDROCHLORIDE | salt_resolved |
| Rasagiline | RASAGILINE MESYLATE | salt_resolved |
| Rizatriptan | RIZATRIPTAN BENZOATE | salt_resolved |
| Ropinirole | ROPINIROLE HYDROCHLORIDE | salt_resolved |
| Sertraline | SERTRALINE HYDROCHLORIDE | salt_resolved |
| Tiagabine | TIAGABINE HYDROCHLORIDE | salt_resolved |
| Trihexyphenidyl | TRIHEXYPHENIDYL HYDROCHLORIDE | salt_resolved |
| Viloxazine | VILOXAZINE HYDROCHLORIDE | salt_resolved |

### Left unresolved

18 drugs remain unresolved, as the task instructs for uncertain matches.
They are listed with their DrugBank IDs in `review/C2-unresolved-ids.csv`.

| DrugBank name | Drugs@FDA ingredient | Verdict |
|---|---|---|
| Acetylsalicylic acid | - | no_single_ingredient |
| Amobarbital | - | no_single_ingredient |
| Benzatropine | - | no_single_ingredient |
| Biperiden | - | no_single_ingredient |
| Chloral hydrate | - | no_single_ingredient |
| Cycrimine | - | no_single_ingredient |
| Erythropoietin | EPOETIN ALFA | synonym_needs_mapping |
| Gamma Hydroxybutyric Acid | - | no_single_ingredient |
| Lisuride | - | no_single_ingredient |
| Methylphenobarbital | - | no_single_ingredient |
| Metixene | - | no_single_ingredient |
| Nitrazepam | - | no_single_ingredient |
| Pergolide | - | no_single_ingredient |
| Piracetam | - | no_single_ingredient |
| Procyclidine | - | no_single_ingredient |
| Salicylic acid | - | no_single_ingredient |
| Secobarbital | - | no_single_ingredient |
| Thiopental | - | no_single_ingredient |

Most `no_single_ingredient` entries are correct exclusions rather than
defects: drugs never approved as a single ingredient in the US, products
withdrawn from the US market, OTC monograph products with no NDA, and
biologics licensed under a BLA rather than an NDA. A smaller group are
nomenclature differences between DrugBank and Drugs@FDA. `Benzatropine` is the
clearest example: Drugs@FDA spells it BENZTROPINE, without the second 'a', so
a generic-name lookup misses it. That is a mapping question, not a missing
approval, and it is exactly what the unresolved list exists to catch.

## The 12 pair identity flags

12 in-scope DrugBank IDs carry more than one raw name across their repoDB
rows. Inspected in `review/C2-identity-flags.csv`:

| Pattern | Count | What it means |
|---|---|---|
| `multi_drug_rows` | 6 | Other drug names share this ID's rows, consistent with multi-drug regimen records |
| `placeholder_only` | 5 | Only `(missing)` placeholders beside the canonical name; benign |
| `blank_entity_name` | 1 | The entity carries no name at all and must be resolved before use |
| `canonical_absent` | 0 | The entity's own name is absent from its source rows |

The 5 `placeholder_only` flags need no action: the canonical name is
present and the other entry is an NA placeholder. The 6
`multi_drug_rows` flags need a reviewer to confirm which repoDB row belongs to
this ID, since a regimen record naming several drugs can attach the wrong one.
`DB01073` has no name and cannot be used until it is resolved.

## Deliverables

| File | Contents |
|---|---|
| `review/C2-ingredients.csv` | All 52 exclusions with FDA ingredient, application, salt-stripped form, whether the rule resolves it, and a source URL |
| `review/C2-unresolved-ids.csv` | The 18 unresolved DrugBank IDs |
| `review/C2-identity-flags.csv` | The 12 identity flags, classified, with decision and source columns |

No mapping file is handed over, because **the rule changes no mapping by
hand**: the 34 resolved drugs are fixed in code, auditably, rather than by
overriding individual entries. Only the unresolved list needs a reviewer.
