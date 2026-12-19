# Frontend and recording plan

> Historical audit of the November pilot, before the neurological import. See [current submission status](../submission-status.md) for the chosen labels, the working app and the new runs.

[Submission checklist](README.md) · [Backend audit](findings.md) · [Operating the current API](../usage.md)

**Plan only.** Build one local literature-search screen where the viewer can follow a query to an entity, inspect its papers and see exactly why its rank changed. Use the team's existing FastAPI engine. A first-time viewer should understand the query direction, the unit being ranked and the purpose of the BBB switch within ten seconds.

## First screen

Use a calm, light research workspace with dark navy text, a single teal accent for selection and restrained amber for uncertainty. Give the selected candidate and its best paper the strongest visual emphasis. Use aligned numeric columns and enough space for long drug names. Keep controls and the first few ranks above the fold during capture.

```text
DrugRePurposeIR       Literature search                [snapshot name] · [paper count]

[ Disease → drugs  |  Drug → diseases ]     [ Migraine              ▾ ]  [ Search ]
[ BM25  |  Dense  |  Hybrid ]                 [ Compare BBB adjustment ]  [ Top 10 ▾ ]

Candidates for Migraine                              Selected candidate
─────────────────────────────────────────────────    ─────────────────────────────────
Rank   Candidate          Papers    BBB     Change    Indomethacin     2 → 7
  1    Sumatriptan           9       +       1 → 1    Retrieval score           0.961
  2    Gabapentin            1       +       4 → 2    BBB adjustment           −0.150
  3    Topiramate            2       +       5 → 3    Final score               0.811
 …                                                   3 matching papers
  7    Indomethacin          3       −       2 → 7    Migraine mimics.
 …                                                   [Year] · PMID 25660280  ↗
  9    Lidocaine             1       +      13 → 9    [Extracted sentence]
 10    Timolol               1    Conflict    9 → 10   [More papers] [Search this drug]

Outside top 10 · Acetaminophen 10 → 11               [What counts as evidence?]
```

This sketch abbreviates the middle ranks and uses the **pilot's adjusted list**. Source the actual rows from the selected index. Display the full list in the app. Recheck these examples after any change to the corpus or judgments.

### Visual and interaction details

- Target 1440 × 900 or a 16:9 capture at 1920 × 1080. Check the recording at 720p. Use a system sans-serif, 28–32 px headings, 17–19 px body, at least 15–16 px labels, tabular digits and visible focus states. Allow wrapping in headings and abstracts. No tiny labels or horizontal scrolling during recording.
- Use approximately 55% for the ranked list and 45% for evidence. Keep the evidence panel visible as the list scrolls. On a narrow screen, show the chosen row's details inline or in a focus-managed drawer. Restore focus on close.
- Start with a genuine, tested example chip such as **Migraine** plus **Search**. Show the current direction explicitly. Changing direction resets incompatible suggestions and results. Clicking **Search this drug** or **Search this disease** pivots with the candidate's canonical ID and preserves a back path.
- A BBB change should leave the selected entity selected **by ID** while its rank changes. Highlight its old and new rank, plus the signed score term. Use text and arrows in addition to color. If it moved outside the visible cutoff, keep its explanation open and show an exit row. Support reduced motion.
- Explain the labels at first use. BBB+ and BBB− are recorded permeability labels, unknown means no match, conflict means inconsistent observations. Both unresolved states are neutral in the current rule. Scores can exceed one. Avoid confidence percentages, success badges and treatment recommendations.
- Each paper shows the title, publication year, PMID link and verbatim snippet. Explain when only the best three of a larger number are displayed. Call these **matching papers**. A match may reflect a side effect, cohort description or metadata-only mention. No generated treatment rationale.

## Implementation order

| Priority | Component | Done when |
|---|---|---|
| 1 | Local launch and snapshot | One documented command serves the UI and API together. Health, paper count and run identity are visible. The existing `/docs` stays available. |
| 2 | Search and evidence | Both directions work by typed alias or chosen ID. The user can inspect a citation, pivot direction and return. Loading, ambiguity, no result and server errors are distinct. |
| 3 | Before/after comparison | The two API rankings are joined by entity ID. Entrants and exits, missing labels, cutoff changes and unchanged scores are correct. |
| 4 | Recording polish | Test the exact window size and audio, fix truncation, cache models locally, prewarm both queries, record a backup take and confirm the separate result chart comes from the same run. |
| Optional | Method comparison or mechanism search | Add only if the first four pass and the feature helps explain the chosen result. Free text is exploratory. Skip accounts, chat, public hosting, live PubMed fetching and training during the demo. |

**Suggested stack.** Serve a small local HTML/CSS/JavaScript bundle at `/` through [api.py](../../src/drug_repurpose_ir/api.py), with assets under a dedicated static path. Include them as package data in [pyproject.toml](../../pyproject.toml) and test the installed package. This preserves the existing `drugir serve` workflow and avoids a second dev server. A separate client is viable if the team already has one. Keep computation in the Python engine.

### Wire the existing endpoints

| Request | Use | Important limits |
|---|---|---|
| `GET /health` | On load, read `status`, `documents` and `index_hash`. | Index identity alone does not guarantee a matching judgment file, settings or model. Associate the demo with a named run and verify those separately. |
| `GET /entities?kind=disease&q=Migraine&limit=8` | Autocomplete using preferred names and show the canonical choice. Use `kind=drug` for the other direction. | The current handler searches names only. “ALS” and “Alzheimer's” returned no suggestions in testing, but both resolved via search. Permit direct submit or add alias-aware suggestions. Never replace an ambiguous input with the first hit. |
| `POST /search` | Request the same query, direction, method and depth with `feasibility` false and true. | `k` ranges from 1 to 100 and limits entities, not papers. The engine already performs scoring, sorting and truncation. The API serializes searches with a lock. |
| `SearchResponse` | Render `resolved_entity`, `warnings`, ordered `results`, each `entity`, `evidence_count`, `evidence` and numerical components. | The resolved query is an ID. In reverse, the candidate is a disease. Obtain the query drug's BBB state from its catalogue record or extend the response. Never infer its label from a zero adjustment. |

For a top-ten comparison, first request the following pilot example. Repeat it with only `feasibility` changed to `true`.

```json
{
  "query": "disease:migraine",
  "direction": "disease-to-drug",
  "method": "hybrid",
  "k": 20,
  "feasibility": false
}
```

- Fetch more than the visible cutoff so rank 13 → 9 can be observed. Join the complete two responses by `entity.id` while retaining each returned order. Show the union of the two visible top tens in comparison mode. For an item missing from a full depth-20 response, say “outside top 20” and avoid invented ranks. Never sort only the first ten rows or recalculate the weight client-side.
- Render `retrieval_score + feasibility_adjustment = score` using returned values rounded only for display. Use full-precision ordering. Label the individual paper score separately. A candidate can move because another candidate changed score.
- Distinguish **off**, **neutral**, **no CNS disease**, **unavailable** and **adjusted**. If all candidate diseases are CNS, the fixed query drug gives each the same shift. Disable or explain the reverse comparison when that makes the order invariant.
- On submit, cancel stale view updates and key cached responses by run, direction, query, method, depth and switch. Preserve the last valid result with a visible label if comparison fails. Show whether a neural model is warming up. Never silently swap in BM25.
- Keep source text plain and links limited to expected HTTP(S) sources. [Current excerpt selection](../../src/drug_repurpose_ir/engine.py#L469-L490) matches query tokens and may miss the candidate, particularly for ID queries. Verify each recorded snippet. A useful later improvement would prefer a sentence naming both entities, with a clear fallback for metadata-only evidence.
- Use a local, frozen result chart alongside the app in the video. No run-summary endpoint exists today. A separate slide exported from the final per-query results is sufficient. No need to expose arbitrary run files or add a dashboard endpoint.

## Pilot rehearsal checks

The real FastAPI test client returned these ranks on the existing index, whose hash begins `a7a5b46372d7`. The API and saved results agreed on entity order and scores to five decimals for the tested queries. These are regression examples for the old run, **never hard-coded app content**.

| Action | Expectation on pilot |
|---|---|
| Search migraine, hybrid, BBB off | Sumatriptan ranks first, with nine matches and three visible papers. Verify the link and paper count. |
| Select indomethacin and compare | It moves from 2 to 7. Three papers, strongest PMID 25660280. Score 0.9611 − 0.15 = 0.8111. The paper concerns migraine mimics, a reason to inspect evidence. |
| Inspect the cutoff | Lidocaine moves 13 → 9. Acetaminophen moves 10 → 11 while its score stays 0.7264. Timolol has a conflicting label and a neutral score term. |
| Pivot from sumatriptan | Migraine is first of three disease results. A short list should retain its actual length. |
| Search abacavir in reverse | HIV is first of five, and Alzheimer is absent. Use as a coverage example only. It may no longer retrieve HIV in a neurological-only scope. |
| Test unhappy paths | `drug:thalidomide` returned an empty list plus a coverage warning. An unknown disease returned HTTP 422. Also test missing dense index, server unavailable and a slow previous search completing out of order. |

## Recording

**Aim for 2 minutes 55 seconds.** The guidelines mention three minutes in passing and explicitly deduct points beyond four. A narrated screen capture with a few slides is encouraged. A face recording is optional. The following is a shot list, not a script.

| Time | View | Purpose |
|---|---|---|
| 0:00–0:20 | One query and one ranked result | Identify the IR task, audience and two directions. |
| 0:20–0:45 | Frozen dataset counts | Make the units visible. Distinguish a paper, a pair judgment and a drug label. |
| 0:45–1:15 | Team's methodology chart | Locate paper retrieval, aggregation and the optional score adjustment. |
| 1:15–1:55 | Search → select a paper → compare | Keep one example selected. Show score arithmetic and movement. Pivot once only if it remains legible. |
| 1:55–2:45 | One actual analysis visual | Use the same final query subset for both methods. Highlight what changed and the cost or limitation. |
| 2:45–2:55 | Hold the graphic | State the team's takeaway and boundary of the evidence. |

**A possible visual if the final run supports it.** Use two aligned before/after comparisons on the same CNS queries. One shows known BBB− share among returned top-ten positions, the other shows macro Recall@10 for the reviewed pairs. Label the two denominators, query count and unknown share. In the pilot only, BBB− fell from 15/80 to 8/80 positions while CNS macro recall changed from 23.3% to 20.6%. This illustrates a trade-off in the ranking rule. It cannot validate patient outcomes. Recompute both quantities for the selected run, even if the direction reverses. Do not mix the eight-query CNS subset with the twelve-query overall average.

**Final rehearsal.** Check the run name and index, hidden notifications, offline fonts and model cache, largest labels, keyboard operation and playback at small size. Record an uninterrupted local backup of the interaction before editing. If the UI misses the internal deadline, use the team's chart and a legible screen capture of actual search results. Preserve the required insight, audio and time limit.
