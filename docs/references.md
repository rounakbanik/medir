# Source checks for the team

These are locators and reading checks for the five entries in the proposal. Each author should read the material they cite and write their own comparison.

| Source in the proposal | Citation record | Check before citing |
|---|---|---|
| DrugReX | Huang et al. (2025), [Research Square preprint, PMID 40585221](https://pubmed.ncbi.nlm.nih.gov/40585221/) | Check graph inputs, prediction target and explanation method. No DrugReX run is included here. |
| Drug repurposing with graph embeddings and GraphRAG | George, Baratam and Dhyaneesh (2025), [bioRxiv v1](https://www.biorxiv.org/content/10.64898/2025.12.08.693009v1) | Distinguish a preprint from a journal publication. Check whether it actually evaluates the same text baselines on the same data before making a performance claim. |
| KEDRec-LM | Zhang et al. (2025), [arXiv 2502.20350](https://arxiv.org/abs/2502.20350) | Compare the recommendation and explanation task with the ranked candidate and extracted paper output. |
| Evaluation in literature-based discovery | Moreau (2023), [Bioinformatics 39(2), btad090](https://academic.oup.com/bioinformatics/article/39/2/btad090/7036333) | Check the difference between reconstructing known links and a dated discovery test. |
| Literature data and de novo drug candidates | Liang, Jiang and Ma (2025), [BMC Bioinformatics 26, 203](https://pubmed.ncbi.nlm.nih.gov/40750838/) | Check the units, benchmark negatives and evaluation metrics before comparing performance. |

## Data and implementation records

- [Original repoDB article](https://doi.org/10.1038/sdata.2017.29), [B3DB article](https://pubmed.ncbi.nlm.nih.gov/34716354/), [Drugs@FDA bulk data](https://open.fda.gov/apis/drug/drugsfda/) and [PubMed E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25499/). Review the source attribution and usage notes in [the pilot inventory](sources.md). The team tables supply canonical drug and BBB mappings. The original pilot's repoDB ingestion does not supply this study's labels.
- [PubMedBERT embedding checkpoint](https://huggingface.co/NeuML/pubmedbert-base-embeddings/tree/b79526d6ef3645e0df4530322e266f24c829f5ef) and [MiniLM cross-encoder checkpoint](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a). The checkpoint IDs and library versions are in the run metadata.
- [Assignment code provenance](../src/drug_repurpose_ir/ir/provenance.json) records the packaged modules. Check the course attribution requirements before sharing any starter code outside the course.
- [PMID 18923406](https://pubmed.ncbi.nlm.nih.gov/18923406/), [PMID 31284774](https://pubmed.ncbi.nlm.nih.gov/31284774/) and [PMID 33653604](https://pubmed.ncbi.nlm.nih.gov/33653604/) are the three linked abacavir records in this collection. Inspect the topic of each mention and whether the named drug appears as part of a combination.
