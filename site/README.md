# Deploy the public explorer

[Explorer](https://rounakbanik.github.io/medir/) · [Team tracker](https://rounakbanik.github.io/medir/tracker/) · [Edit team progress](https://github.com/rounakbanik/medir/edit/main/site/tracker/STATUS.md)

Both sites have their own URLs. The same workflow deploys them together. To update team progress, edit just your task lines in [STATUS.md](tracker/STATUS.md) and commit to main. Checkmarks on the website stay in your browser as drafts until you update that file. The review forms download decisions to your computer. Never put names, reasons or reviewer CSVs in the shared checklist.

A push to `main` runs [the Pages workflow](../.github/workflows/pages.yml). It builds the site in a fresh directory, verifies the recorded study and checks the browser rankings before publishing. The previous deployment stays live if a check fails. Check [Actions](https://github.com/rounakbanik/medir/actions/workflows/pages.yml) for the latest run. [release.json](https://rounakbanik.github.io/medir/release.json) identifies the deployed commit and snapshot. Only the deploy job can write Pages. GitHub supplies its credentials.

## Preview from a clean clone

Use Python 3.12 and Node 18+ for checks. Run these commands from the repository root. Use a new build folder each time.

```sh
python3 site/build.py _site
python3 scripts/verify_results.py _site/results
python3 site/check_links.py _site
node site/check.mjs _site
python3 -m http.server 8080 --bind 127.0.0.1 --directory _site
```

Open http://127.0.0.1:8080/ and stop the server with Ctrl+C. You can serve the same files under a project subdirectory. Do not serve the whole checkout.

## Which files change the site?

- [The frontend](../src/drug_repurpose_ir/web/) is shared with FastAPI. The local server still uses its own live API. The Pages build adds a snapshot flag to the HTML, makes assets relative and replaces the API link with the benchmark replay.
- [snapshot.mjs](snapshot.mjs) reads `snapshot/search.json`. The local [exporter](export.py) runs the actual three first-stage retrievers for each catalogue query. It stores the ranked papers that link the query to at least one target, including ineligible targets for diagnostics. The browser groups the matches, combines scores, applies eligibility and BBB rules, breaks ties and checks pairs. It never uses judgments for search. It links to PubMed for article text.
- [tracker/](tracker/) contains the guide, styling and task definitions. [handoff.py](handoff.py) combines these with grouped indication summaries, public FDA references and PMID links. It builds the review pages from the shared templates in `scripts/`. The hosted pages never receive reviewer downloads or full paper text.
- [build.py](build.py) reads the pinned, previously verified neuro-v1 code ZIP. That archive is a frozen copy of the original evaluated code and compact results. Later site edits are in this repo. Only explicitly listed results and figures are extracted. [check.mjs](check.mjs) compares IDs and order against the saved rankings and exercises every query. No live model or data download runs on GitHub.

## Change the study deliberately

A UI push publishes the new frontend against the same benchmark. A Python change, private CSV edit or new model requires a new study export to change the numbers. Preserve neuro-v1. On a machine with the approved files, follow [the rebuild instructions](../docs/neuro.md#review-and-rerun) and run the following after the new study passes review. Replace `reviewed` with its run name.

```sh
python site/export.py runs/neuro/reviewed/results
python site/export_review.py runs/neuro/reviewed/review
python scripts/export_repurposing.py --output site/snapshot/repurposing.json
python scripts/package.py runs/neuro/reviewed/results --output site/snapshot/DrugRePurposeIR-code.zip
```

Check the archive contents and new SHA-256 before updating the pin in `build.py`. Export the seven figures as 1920 × 1080 PNGs under `site/snapshot/figures/` with the same stems as the SVGs. Reconcile the walkthrough, study-specific regression examples, labels, figures and recording with this same run. Rebuild and verify locally before merging. The snapshot includes derived names, identifiers, scores, and counts. See [attribution and data sources](../docs/references.md). Keep raw exports, paper excerpts, reviewer files, credentials, model weights and prompt histories out of the public repository.

## Refresh the repurposing search

The homepage leads with repurposing. The original browser rankings, pair inspector and benchmark remain available under Baseline and Benchmark. The [paper review](https://rounakbanik.github.io/medir/tracker/#evidence) uses the same export as the new search. See [screen and review rules](../docs/repurposing.md) for examples, limitations and replay.

After preparing and indexing the private data on a trusted machine, regenerate the export whenever the screening code, index or indication inputs change.

```sh
python scripts/export_repurposing.py --output site/snapshot/repurposing.json
```

Check the export and its new version before committing. The build checks the index, code and payload hashes. The browser checks reproduce the baseline lead lists, expected screen counts and review queues. Update the walkthrough, expected counts and tests deliberately if the study changes. An old review JSON cannot be imported into a new version.

`scripts/evidence.mjs` is shared by the browser and the Node replay. `tracker/judge.mjs` manages reviewer drafts, local downloads and conflict handling. The browser never sends judgments to GitHub. Avoid putting any private files under `site/`. Users can import agreed judgments in the public search to restrict it to papers marked Yes for the displayed drug and target.
