import test from "node:test";
import assert from "node:assert/strict";

import { reviewAgreement } from "../scripts/review_agreement.mjs";

const rows = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta"]
  .map((drug, i) => ({
    drug,
    pmid: String(101 + i),
  }));

const data = {
  version: "agreement-test",
  targets: [
    {
      id: "target1",
      name: "Example disease",
      baseline: rows,
      results: rows,
    },
  ],
};

function review(reasons) {
  return {
    version: data.version,
    answers: Object.entries(reasons).map(([id, reason]) => ({
      id,
      reason,
      note: "",
    })),
  };
}

const first = review({
  "target1/Alpha/101": "proposes",
  "target1/Beta/102": "established",
  "target1/Gamma/103": "investigates",
  "target1/Delta/104": "unrelated",
  "target1/Epsilon/105": "review",
});

const second = review({
  "target1/Alpha/101": "investigates",
  "target1/Beta/102": "background",
  "target1/Gamma/103": "background",
  "target1/Delta/104": "unrelated",
  "target1/Epsilon/105": "unsure",
  "target1/Zeta/106": "proposes",
});

test("agreement excludes uncertain judgments", () => {
  const result = reviewAgreement(data, 5, first, second);

  assert.equal(result.totalCases, 5);
  assert.equal(result.overlap, 5);
  assert.equal(result.comparable, 4);
  assert.equal(result.pendingOverlap, 1);
  assert.equal(result.agreements, 3);
  assert.equal(result.disagreements, 1);
  assert.equal(result.observedAgreement, 0.75);
});

test("binary and detailed reason agreement are distinct", () => {
  const result = reviewAgreement(data, 5, first, second);

  assert.equal(result.observedAgreement, 0.75);
  assert.equal(result.exactReasonAgreement, 0.25);
});

test("confusion matrix counts directional disagreements", () => {
  const result = reviewAgreement(data, 5, first, second);

  assert.deepEqual(result.matrix, {
    yesYes: 1,
    yesNo: 1,
    noYes: 0,
    noNo: 2,
  });
});

test("review counts respect the requested cutoff", () => {
  const at5 = reviewAgreement(data, 5, first, second);
  const at10 = reviewAgreement(data, 10, first, second);

  assert.equal(at5.totalCases, 5);
  assert.equal(at5.secondReviewed, 5);
  assert.equal(at10.totalCases, 6);
  assert.equal(at10.secondReviewed, 6);
  assert.equal(at10.overlap, 5);
});

test("no overlap returns undefined agreement as null", () => {
  const result = reviewAgreement(
    data, 5, first, review({})
  );

  assert.equal(result.overlap, 0);
  assert.equal(result.comparable, 0);
  assert.equal(result.observedAgreement, null);
  assert.equal(result.exactReasonAgreement, null);
});

test("incompatible review versions are rejected", () => {
  assert.throws(() => {
    reviewAgreement(data, 5, first, {
      version: "incorrect-version",
      answers: [],
    });
  });
});

import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

test("scoring CLI supports agreement and original precision modes", () => {
  const dir = mkdtempSync(join(tmpdir(), "evidence-test-"));

  try {
    const screenPath = join(dir, "screen.json");
    const firstPath = join(dir, "first.json");
    const secondPath = join(dir, "second.json");

    writeFileSync(screenPath, JSON.stringify(data));
    writeFileSync(firstPath, JSON.stringify(first));
    writeFileSync(secondPath, JSON.stringify(second));

    const script = fileURLToPath(
      new URL("../scripts/score_evidence.mjs", import.meta.url)
    );

    const agreement = JSON.parse(execFileSync(
      process.execPath,
      [script, "--agreement", screenPath, firstPath, secondPath],
      { encoding: "utf8" }
    ));

    assert.equal(agreement.agreement.at5.observedAgreement, 0.75);
    assert.equal(agreement.agreement.at5.overlap, 5);
    assert.equal(agreement.screen_sha256.length, 64);

    const original = JSON.parse(execFileSync(
      process.execPath,
      [script, screenPath, firstPath],
      { encoding: "utf8" }
    ));

    assert.equal(original.at5.pending, 0);
    assert.equal(original.at5.scores.baseline.precision, 0.6);
    assert.equal(original.at10.pending, 1);
    assert.equal(original.agreement, undefined);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
