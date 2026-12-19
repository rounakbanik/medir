# DrugRePurposeIR

DrugRePurposeIR searches PubMed in two directions. Enter **Migraine** to see a ranked list of drugs, or **Sumatriptan** to see the diseases linked to that drug. Open a result to inspect the supporting papers. You can also check why a specific pair was left out and see how a blood–brain barrier (BBB) adjustment changes the ranking.

The research question is how well literature search recovers known drug–disease relationships. A paper can mention a drug in passing or describe an adverse effect. A high rank alone tells us nothing about whether a treatment works.

## First time here?

| Goal | Start here |
|---|---|
| Try the real study in a browser | [Open the explorer](https://rounakbanik.github.io/medir/?method=bm25&k=5&select=Sumatriptan) and toggle **Compare BBB adjustment**. In the recorded BM25 example, Sumatriptan moves from fifth to fourth. |
| Pick up the team's work | [Project tracker](https://rounakbanik.github.io/medir/tracker/) · [Review the flagged pairs](https://rounakbanik.github.io/medir/tracker/Review.html) · [Editable report draft](https://github.com/rounakbanik/medir/blob/main/DrugRePurposeIR%20-%20Final%20Report%20Draft.docx) |
| Get the tested Python code and results | [Download the revised code ZIP](https://github.com/rounakbanik/medir/raw/refs/heads/main/submission/DrugRePurposeIR-code.zip). It includes the local app, demo, tests and numerical replay. The team inputs are separate. |
| Run the app on a laptop | [Install once](#install-once), then try the [fictional demo](#fictional-demo) or [set up the real study](#set-up-the-real-study). |
| Get the study data | [Download the private input ZIP](https://drive.google.com/file/d/1novWXdofma5UYGi1Z54lMt6RA2TnyWTY/view?usp=sharing) · [Team Drive folder](https://drive.google.com/drive/folders/1QsGIivXCgeEZP17C028f7LJGRTfmfVur). Sign in with the account that has access. |
| Inspect the measurements | [Replay all eight methods](https://rounakbanik.github.io/medir/results/Explore.html) · [Recorded study ZIP](https://rounakbanik.github.io/medir/results/DrugRePurposeIR-code.zip) · [Data and model sources](docs/references.md) |
| Explain or change the code | [Walk through one query](#how-one-search-works) · [Find the relevant files](#project-structure) |

The hosted explorer uses saved paper matches from **neuro-v1**, the provisional 12-disease study. It works without an installation. The local Python app runs the search itself and can display excerpts, use new data and evaluate changes.

## Run locally

### Install once

Use Python 3.12. To clone the repository you also need Git. If you already have the project or have unzipped the revised code ZIP, open a terminal in the folder containing `README.md`, `configs/` and `src/` and skip the first two lines.

```bash
git clone https://github.com/rounakbanik/medir.git
cd medir
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install -e ".[api,dev]"
```

On Windows PowerShell, replace the two environment commands with `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1`. Installation needs internet access. The supplied data and the demo require no API keys.

Run all commands below from the project folder. In each new terminal, activate the environment again. The editable install makes Python use the files in `src/` directly.

### Fictional demo

This is the fastest way to check your installation. The five example papers are already in the repository.

```bash
drugir run --config configs/demo.yaml
drugir search "Brain disease" --config configs/demo.yaml --k 2
drugir serve --config configs/demo.yaml --port 8650
```

Expect **5 documents and 4 entities**. Leave the last command running and open [the local app](http://127.0.0.1:8650/). Choose **Brain disease** and BM25. You should see **Alpha** and **Beta**. Press **Ctrl+C** in the terminal to stop the server before switching datasets.

## Set up the real study

### 1. Put the data in place

Download [neuro-v1-private-inputs.zip](https://drive.google.com/file/d/1novWXdofma5UYGi1Z54lMt6RA2TnyWTY/view?usp=sharing) to the folder **one level above** your project folder (`medir/` in a clone or `DrugRePurposeIR/` in the code ZIP). From inside the project folder run the following on a fresh copy. If you already have local edits to the data, check them first and extract the backup into a separate folder.

```bash
python -m zipfile -e ../neuro-v1-private-inputs.zip .
python scripts/check_inputs.py
```

The outer ZIP puts **`data_new/` and `data/` side by side** next to this README. Leave the FDA ZIP inside `data/raw/openfda/` compressed. The checker should print **17/17 study inputs match**. It compares file contents with the recorded study and flags missing, changed or extra files. The optional BBB audit file is checked separately.

<details>
<summary>Exact folder tree and instructions for copying files manually</summary>

If you have the separate files, run `python scripts/check_inputs.py --init` to create the folders. It lists missing files and exits with an error until you add them. Copy the files below and rerun `python scripts/check_inputs.py`.

```text
medir/
├── README.md
├── configs/neuro.yaml
├── data_new/
│   ├── RAW/
│   │   └── PUBMED/
│   │       ├── als.jsonl
│   │       ├── alzheimer.jsonl
│   │       ├── epilepsy.jsonl
│   │       ├── huntington.jsonl
│   │       ├── migraine.jsonl
│   │       ├── multiple_sclerosis.jsonl
│   │       ├── narcolepsy.jsonl
│   │       ├── neuromyelitis_optica.jsonl
│   │       ├── parkinson.jsonl
│   │       ├── sma.jsonl
│   │       ├── stroke.jsonl
│   │       └── tbi.jsonl
│   └── Processed/
│       ├── drugs.csv
│       ├── drug_bbb.csv
│       ├── repodb_all.csv
│       ├── repodb_pairs_in_scope.csv
│       └── b3db_clean.csv          (optional source audit)
└── data/
    └── raw/
        └── openfda/
            └── drugsfda-000.json.zip
```

Match capitalization and underscores. Avoid extra wrapper folders like `data_new/data_new/` or filenames like `als (1).jsonl`. The 12 files in `PUBMED/` are the entire paper collection for this experiment. Leave out the older mixed pilot. The original Drugs@FDA snapshot is dated November 6, 2026. A newer release can change which drugs qualify.

</details>

### 2. Build the index and start the app

```bash
drugir run --config configs/neuro.yaml
drugir search "Migraine" --config configs/neuro.yaml --method bm25 --k 5
drugir search "Sumatriptan" --config configs/neuro.yaml --direction drug-to-disease --k 3
drugir serve --config configs/neuro.yaml --port 8650
```

The first command prepares the records and builds the word index. Expect **32,752 papers and 1,583 entities** comprising 12 diseases and 1,571 drugs. The study's ingredient rule allows 761 drugs to appear as candidates. Always pass `--config configs/neuro.yaml` for this study. An unqualified `drugir run` selects the older [mixed pilot](docs/pilot.md).

Open [the local app](http://127.0.0.1:8650/) and try **Migraine**. Select **Check a pair** and try **Alzheimer Disease** with **Donepezil** to see the approval filter in action. [Health](http://127.0.0.1:8650/health) shows what loaded and the [API docs](http://127.0.0.1:8650/docs) let you test requests. No separate frontend build is needed. On later visits run just the `serve` command unless the inputs or settings changed.

### 3. Run neural search or the entire evaluation

For **dense or hybrid search only**, stop the server, run `drugir index --config configs/neuro.yaml --dense` and start it again. The first run downloads the pinned model and builds paper vectors.

For the **full benchmark**, the script below runs preparation, indexing, all eight methods, diagnostics and verification. It also prepares the local Benchmark tab, review forms and seven figures. Use an unused run name each time. A first run can take hours on CPU. On Apple silicon you can add `--embedding-device mps` to the first command.

```bash
python scripts/reproduce.py --name my-study
python scripts/verify_results.py runs/neuro/my-study/results
drugir serve --config configs/neuro.yaml --port 8650
```

Open `runs/neuro/my-study/results/Explore.html` for the saved rankings or `runs/neuro/my-study/review/Review.html` for the review queue. Follow the [review and rerun guide](docs/neuro.md#review-and-rerun) before adding agreed changes to `data_new/Reviewed/`. Keep private exports, reviewer notes, prompts and credentials out of Git.

## How one search works

For `drugir search "Migraine" --config configs/neuro.yaml --method bm25 --k 5`, follow [`SearchEngine.search`](src/drug_repurpose_ir/engine.py).

1. **Resolve the name.** `Registry.resolve` maps “Migraine” to `disease:migraine`. The direction tells the engine to look for drugs. A DrugBank ID can also resolve a query, but the literature search uses natural names.
2. **Rank papers.** `retrieve` asks the homework BM25 ranker for up to 200 papers. Dense search uses vector similarity. Hybrid adds each paper's contributions of `1 / (60 + rank)` from the two lists.
3. **Group papers by drug.** `_direct` keeps papers linked to the query and an eligible drug. Each paper counts once per drug. The default score is that drug's best paper score. You can compare `--aggregation sum` and `--aggregation top-mean`.
4. **Rank the drugs.** `_rank_entities` scales the scores within this query. If the best score is 8, a score of 6 becomes 0.75. With `--feasibility`, a known BBB-positive drug gets 0.15 more and a BBB-negative drug gets 0.15 less for a CNS disease. Unknown and conflicting labels add zero. This example would become 0.90 for a positive label.
5. **Return the top five.** In neuro-v1, BM25 finds 27 eligible drug candidates for Migraine. Sumatriptan has eight supporting papers in the pool. The app shows up to three excerpts per result with PubMed links.

**Where the correct answers come in.** Search never reads the answer key. Afterward, [`evaluation.py`](src/drug_repurpose_ir/evaluation.py) checks the ranked IDs against repoDB pairs. The primary rule counts any approved indication mapped to that disease. All 106 positive pairs count toward recall, including 42 with no exact FDA ingredient match and five more without a shared paper. Those missing matches are review questions. The labels measure recovery of known links and cannot establish biological feasibility.

## Project structure

Start in [`src/drug_repurpose_ir/`](src/drug_repurpose_ir/). The table follows the order in which a query runs.

| File or folder | What lives here |
|---|---|
| [`configs/`](configs/) and [`config.py`](src/drug_repurpose_ir/config.py) | Experiment settings, paths, disease aliases, model revisions and cutoffs. Choose `demo.yaml`, `neuro.yaml` or the separate pilot `default.yaml`. |
| [`cli.py`](src/drug_repurpose_ir/cli.py) and [`models.py`](src/drug_repurpose_ir/models.py) | Terminal entry points and the definitions of a document, entity, judgment, search request and response. |
| [`ingestion.py`](src/drug_repurpose_ir/ingestion.py), [`team.py`](src/drug_repurpose_ir/team.py) and [`entities.py`](src/drug_repurpose_ir/entities.py) | `ingest_team` reads the annual exports. `catalogue` matches ingredients, `link_collection` merges papers and links names, and `pair_tables` builds the separate answer keys. |
| [`indexing.py`](src/drug_repurpose_ir/indexing.py) and [`vector_cache.py`](src/drug_repurpose_ir/vector_cache.py) | Build or reuse the word index and vectors. The same row number identifies a paper in both. |
| [`ir/`](src/drug_repurpose_ir/ir/) and [`reference_adapter.py`](src/drug_repurpose_ir/reference_adapter.py) | Packaged SI 650 tokenizer, index, rankers and metrics. The adapter passes them integer paper IDs and configured models. [Reuse notes](docs/reference-integration.md) explain the homework boundary. You do not need a separate `reference/` folder to run the app. |
| [`engine.py`](src/drug_repurpose_ir/engine.py) | Paper retrieval, reciprocal rank fusion, cross-encoder reranking, random and indirect MeSH baselines, entity scoring, BBB adjustment and excerpts. |
| [`api.py`](src/drug_repurpose_ir/api.py) and [`web/`](src/drug_repurpose_ir/web/) | FastAPI endpoints, pair inspection, and the browser's HTML, CSS and JavaScript. The CLI and local app share one search implementation. |
| [`evaluation.py`](src/drug_repurpose_ir/evaluation.py) and [`scripts/analyze_run.py`](scripts/analyze_run.py) | `build_queries` selects queries, `run_methods` scores each method, `summarize` compares them and `trace_pair` identifies where a known pair drops out. |
| [`scripts/`](scripts/) | `check_inputs.py` checks the backup, `reproduce.py` runs the study, `verify_results.py` and `verify_intervals.py` check outputs, and `package.py` builds a filtered code ZIP. |
| [`acquisition.py`](src/drug_repurpose_ir/acquisition.py), [`pubmed.py`](src/drug_repurpose_ir/pubmed.py) and [`io.py`](src/drug_repurpose_ir/io.py) | Download helpers, the older pilot's PubMed XML reader, file checksums and safe JSON writes. The neurological study reads existing JSONL exports. |
| [`examples/demo/`](examples/demo/) and [`tests/`](tests/) | Fictional data and repeatable tests for preparation, ranking, evaluation and the API. |
| [`site/`](https://github.com/rounakbanik/medir/tree/main/site) and [Pages workflow](https://github.com/rounakbanik/medir/blob/main/.github/workflows/pages.yml) | Public snapshot, tracker and deployment. A push to `main` rebuilds the website. [Preview and refresh instructions](https://github.com/rounakbanik/medir/blob/main/site/README.md) explain how to publish new measurements. |
| [`docs/`](docs/) | [Study methods and output guide](docs/neuro.md), [data contracts](docs/data-contracts.md) and [sources](docs/references.md). The proposal, update, feedback, report guidelines and editable draft are at the [repository root](https://github.com/rounakbanik/medir). |

**Generated locally.** `data/processed/neuro/` contains cleaned documents, entities, judgments and audit tables. `artifacts/neuro/` contains the indexes and `artifacts/models/` holds downloaded models unless `HF_HOME` is set. `runs/neuro/<name>/` contains each evaluation, including `results/metrics.csv`, `results/positive-traces.csv`, `results/figures/` and `review/`. You never need to create these output folders by hand.

## Verify a run

From the project root, run `python -m pytest -q` for the offline tests. To check the recorded study without the private inputs, unzip either the [revised code ZIP](https://github.com/rounakbanik/medir/raw/refs/heads/main/submission/DrugRePurposeIR-code.zip) or the [original neuro-v1 archive](https://rounakbanik.github.io/medir/results/DrugRePurposeIR-code.zip). Open `DrugRePurposeIR/results/Explore.html` or run these commands from the unpacked `DrugRePurposeIR/` folder.

```bash
python scripts/verify_results.py results
python scripts/verify_intervals.py results
```

The first check uses standard Python. The interval check needs NumPy. The revised code reproduced all 896 original query rankings and per-query scores. The [repository](https://github.com/rounakbanik/medir) also includes the website build tools.

After a new full study, run `python scripts/package.py runs/neuro/my-study/results --output delivery/my-study-code.zip` to package the matching code and compact results. The ZIPs are snapshots. Rebuild after changing the code, data or decisions you intend to submit.

**If something fails**, check that the environment is active and the terminal is in the project root. A missing or stale index means you should rerun `drugir run` with the same config and restart the server. If port 8650 is busy, use `--port 8651` and open [port 8651](http://127.0.0.1:8651/).
