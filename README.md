# DrugRePurposeIR

Choose a neurological disease to find drugs, or a drug to find diseases. The explorer ranks candidates using PubMed papers and shows how a blood–brain barrier (BBB) adjustment changes their order. A paper may mention both names in passing. Check the original study before interpreting the link.

## First time here?

| What you want to do | Where to start | What you need |
|---|---|---|
| Pick up the project | [Open the team tracker](https://rounakbanik.github.io/medir/tracker/) for tasks, data review, code map and report figures. | A browser |
| Try the real search | [Open the explorer](https://rounakbanik.github.io/medir/?method=bm25&k=5&select=Sumatriptan). Turn on **Compare BBB adjustment** and watch Sumatriptan move from fifth to fourth. | A browser |
| Check the eight methods | [Open the benchmark replay](https://rounakbanik.github.io/medir/results/Explore.html) or [download the recorded study ZIP](https://rounakbanik.github.io/medir/results/DrugRePurposeIR-code.zip). | A browser, plus Python for numerical verification |
| Change the **website** | Follow the [Pages instructions](site/README.md). Push to `main` to rebuild and publish. | A clone of this repository. No private data or models |
| Run the **real Python pipeline** | Follow steps 1–4 below. | Python 3.12, the team exports and Drugs@FDA |
| Try Python without team data | Do step 1, then jump to [the fictional demo](#fictional-demo). | Python 3.12 and an internet connection for installation |

The hosted explorer uses the **neuro-v1** paper matches for 12 diseases and 1,571 drugs. It links to PubMed. The local app can show paper excerpts and run on a new collection.

## Set up the real study

### 1. Clone and install

Run these commands in a terminal. If you already downloaded the repository, open the folder containing `README.md`, `configs/` and `src/` and skip the first two lines.

```bash
git clone https://github.com/rounakbanik/medir.git
cd medir
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install -e '.[api,dev]'
```

On Windows PowerShell, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` instead of the two environment commands. Run the remaining commands from the project root with that environment active. You do not need API keys for the supplied files.

### 2. Add the data

**Create two sibling folders named `data_new` and `data` next to this README.** GitHub leaves them out. Run this once to create the subfolders and print any missing files. Missing files are expected on the first pass.

```bash
python scripts/check_inputs.py --init
```

1. Sign into your university Google Drive and open the team's project folder. The [project notes under Study scope](docs/submission-status.md#decisions-and-evidence) point to the shared PubMed folder. Download and unzip the 12 neurological exports. Place the JSONL files directly in `data_new/RAW/PUBMED/`.
2. Copy the four processed CSVs from the data owner into `data_new/Processed/`. If Drive only has the papers, ask for the processed tables separately. Include `b3db_clean.csv` if you want the additional BBB source check.
3. Put the **still zipped** November 6, 2026 Drugs@FDA snapshot in `data/raw/openfda/`. If you only have the current FDA release, see the fallback below.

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

Match spelling and capitalization exactly. Avoid nested folders such as `data_new/data_new/`, Drive suffixes such as `als (1).jsonl`, and extra disease files. You can leave the older pilot data, raw B3DB and raw repoDB folders out. The pipeline creates `data/processed/neuro/`, `artifacts/neuro/` and `runs/neuro/` itself.

**Missing the FDA file?** Ask for the original copy to reproduce the recorded run. For a new experiment, `drugir fetch --config configs/neuro.yaml --source openfda` fetches the currently available release. Different versions can change which drugs qualify.

### 3. Check before running

```bash
python scripts/check_inputs.py
```

Expect **17/17 study inputs match** for the original run. The checker compares file contents with the hashes in the frozen ZIP. It names missing, changed or extra inputs. Copy the correct file or record why it differs and use a fresh run name. The optional BBB source audit is reported separately.

For the original benchmark, leave `data_new/Reviewed/` absent. Only add agreed `ingredients.csv` or `pairs.csv` there for a [reviewed run](docs/neuro.md#review-and-rerun). Keep team data, reviewer notes and credentials out of Git.

### 4. Build and open the local app

The fastest check uses word matching (BM25).

```bash
drugir run --config configs/neuro.yaml
drugir search "Migraine" --config configs/neuro.yaml --method bm25 --k 5
drugir serve --config configs/neuro.yaml --port 8650
```

Open [the local explorer](http://127.0.0.1:8650/). For the original data expect **32,752 papers, 12 diseases and 1,571 drugs**. Press Ctrl+C to stop. The plain `drugir run` command defaults to the older pilot, so always pass the neurological config.

For dense search, hybrid, benchmark comparisons, review forms and figures, run the full study. This downloads the pinned models on first use and may take hours on CPU. Pick an unused name on every run. Apple silicon users can add `--embedding-device mps` to the first command.

```bash
python scripts/reproduce.py --name my-study
python scripts/verify_results.py runs/neuro/my-study/results
drugir serve --config configs/neuro.yaml --port 8650
```

In **Check a pair**, try Alzheimer Disease with Donepezil to inspect the eligibility filter. **Benchmark** becomes available after a matching evaluation. See [rebuild instructions](docs/neuro.md) for details.

## Verify the recorded study offline

Unzip the [verified neuro-v1 archive](https://rounakbanik.github.io/medir/results/DrugRePurposeIR-code.zip) and open `DrugRePurposeIR/results/Explore.html`. From the unpacked `DrugRePurposeIR` directory, run `python3 scripts/verify_results.py results`. It requires only standard Python. With NumPy installed, `python scripts/verify_intervals.py results` checks the bootstrap intervals. This archive preserves the original evaluated code. Use the latest GitHub clone for the setup checker and site tools.

## Fictional demo

After installation, run the following with no team files. Open [the local explorer](http://127.0.0.1:8650/) and choose **Brain disease**.

```bash
drugir run --config configs/demo.yaml
drugir serve --config configs/demo.yaml --port 8650
```

[Original mixed pilot](docs/pilot.md) · [Assignment code reuse](docs/reference-integration.md) · [Sources](docs/references.md) · [Local API](http://127.0.0.1:8650/docs)
