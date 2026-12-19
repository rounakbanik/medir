# DrugRePurposeIR

Search PubMed in both directions. Choose a disease to find drugs or a drug to find diseases. Each result shows linked papers and the effect of an optional blood–brain barrier (BBB) score adjustment. A link can be incidental. Use the abstracts to check what the paper studied.

**[Open the hosted explorer](https://rounakbanik.github.io/medir/)** · [Replay all eight methods](https://rounakbanik.github.io/medir/results/Explore.html) · [Download the verified neuro-v1 code and results](https://rounakbanik.github.io/medir/results/DrugRePurposeIR-code.zip)

The hosted app runs in your browser. It uses the recorded paper matches for 12 diseases and 1,571 drugs. Try [Migraine with BM25](https://rounakbanik.github.io/medir/?method=bm25&k=5&select=Sumatriptan) and switch on **Compare BBB adjustment**. Open the PMID link to read the original paper. The local app can also show excerpts. [How the site updates on main](site/README.md).

## Run the interactive demo

Use Python 3.12 from this directory. The first install needs internet access.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install -e '.[api,dev]'
drugir run --config configs/demo.yaml
drugir serve --config configs/demo.yaml --port 8650
```

Open [the explorer](http://127.0.0.1:8650/). Choose **Brain disease**, select a result, compare BBB scores and use **Search this drug**. The demo is fictional and runs offline after installation. Press Ctrl+C to stop the server.

## Check the recorded study

Open **results/Explore.html** directly from the unpacked ZIP to check real queries, method scores and PMIDs in a browser. The code archive includes compact rankings and judgments in `results/`. This check uses just the Python standard library, without model downloads, private sources or a running server.

```bash
python scripts/verify_results.py results
```

It recomputes Recall, MRR, nDCG, the unjudged fraction, returned length and empty rate from ranked IDs in both directions. It also checks the PMID counts, rebuilds the forward hybrid lists from paper scores and verifies the BBB weight sweep. With NumPy installed, `python scripts/verify_intervals.py results` checks the paired bootstrap intervals and leave-one-out calculations. See `results/figures/` for the charts. In the original workspace, pass the chosen `runs/neuro/<name>/results` directory instead.

## Run the 12-disease study

This configuration uses the team's neurological exports and an independent Drugs@FDA snapshot. See [inputs, review files and experiments](docs/neuro.md) for the exact layout and rebuild commands. If the index is already built, start here.

```bash
drugir serve --config configs/neuro.yaml --port 8650
```

Try **Migraine**, switch between **Best paper** and **Sum**, and inspect any rank change with the BBB switch. In **Check a pair**, use **Alzheimer Disease** and **Donepezil** to inspect the filtering stages. **Benchmark** opens after a matching run has been analyzed. The paper score and final candidate score use different scales.

[Original mixed pilot](docs/pilot.md) · [Assignment code reuse](docs/reference-integration.md) · [Source records](docs/references.md) · [Local API](http://127.0.0.1:8650/docs)
