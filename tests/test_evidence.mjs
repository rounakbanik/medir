import test from "node:test";
import assert from "node:assert/strict";

import {
  experiment,
  measure,
  combine,
} from "../scripts/evidence.mjs";

const data = {
  version: "synthetic-test",
  targets: [
    {
      id: "target1",
      name: "Example disease",
      baseline: [
        { drug: "Alpha", pmid: "101" },
        { drug: "Beta", pmid: "102" },
      ],
      results: [
        { drug: "Alpha", pmid: "101" },
        { drug: "Gamma", pmid: "103" },
      ],
    },
  ],
};

test("shared evidence cases are deduplicated", () => {
  const run = experiment(data, 5);

  assert.equal(run.queue.length, 3);
  assert.equal(run.lists.baseline[0].length, 2);
  assert.equal(run.lists.repurposing[0].length, 2);
});

test("incomplete judgments prevent precision scoring", () => {
  const result = measure(experiment(data, 5), {});

  assert.equal(result.pending, 3);
  assert.equal(result.scores, undefined);
});

test("precision distinguishes requested slots from returned results", () => {
  const answers = {
    "target1/Alpha/101": {
      reason: "investigates", note: ""
    },
    "target1/Beta/102": {
      reason: "background", note: ""
    },
    "target1/Gamma/103": {
      reason: "unrelated", note: ""
    },
  };

  const result = measure(experiment(data, 5), answers);

  assert.equal(result.pending, 0);
  assert.equal(result.scores.baseline.relevant, 1);
  assert.equal(result.scores.baseline.slots, 5);
  assert.equal(result.scores.baseline.returned, 2);
  assert.equal(result.scores.baseline.precision, 0.2);
  assert.equal(result.scores.baseline.precisionReturned, 0.5);
  assert.equal(result.scores.repurposing.precision, 0.2);
});

test("conflicting reviews require reconciliation", () => {
  const id = "target1/Alpha/101";

  const first = combine(data, {}, {
    version: data.version,
    answers: [{ id, reason: "proposes", note: "Reviewer A" }],
  });

  const merged = combine(data, first, {
    version: data.version,
    answers: [{ id, reason: "background", note: "Reviewer B" }],
  });

  assert.equal(merged[id].reason, "conflict");
  assert.match(merged[id].note, /Reviewer A/);
  assert.match(merged[id].note, /Reviewer B/);
});

test("review files from another version are rejected", () => {
  assert.throws(() => {
    combine(data, {}, {
      version: "wrong-version",
      answers: [],
    });
  });
});
