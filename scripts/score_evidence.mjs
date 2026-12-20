// Usage:
// node scripts/score_evidence.mjs SCREEN.json REVIEW.json [SECOND.json ...]
// node scripts/score_evidence.mjs --agreement SCREEN.json FIRST.json SECOND.json

import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { combine, experiment, measure } from "./evidence.mjs";
import { reviewAgreement } from "./review_agreement.mjs";

const args = process.argv.slice(2);
const agreementMode = args[0] === "--agreement";

if (agreementMode) args.shift();

const [screen, ...files] = args;

if (!screen || !files.length) {
  throw new Error("Supply the screen JSON and at least one review JSON.");
}

if (agreementMode && files.length !== 2) {
  throw new Error("Agreement requires exactly two independent review JSON files.");
}

const read = path => JSON.parse(readFileSync(path, "utf8"));
const data = read(screen);

const metadata = {
  version: data.version,
  screen_sha256: createHash("sha256")
    .update(readFileSync(screen))
    .digest("hex"),
};

if (agreementMode) {
  const [first, second] = files.map(read);

  console.log(JSON.stringify({
    ...metadata,
    agreement: {
      at5: reviewAgreement(data, 5, first, second),
      at10: reviewAgreement(data, 10, first, second),
    },
  }, null, 2));
} else {
  let answers = {};

  for (const file of files) {
    answers = combine(data, answers, read(file));
  }

  console.log(JSON.stringify({
    ...metadata,
    at5: measure(experiment(data, 5), answers),
    at10: measure(experiment(data, 10), answers),
  }, null, 2));
}
