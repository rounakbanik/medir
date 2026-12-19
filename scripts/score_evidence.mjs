// Usage: node scripts/score_evidence.mjs SCREEN.json REVIEW.json [SECOND.json ...]
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {combine, experiment, measure} from "./evidence.mjs";

const [screen, ...files] = process.argv.slice(2);
if (!screen || !files.length) throw new Error("Supply the screen JSON and at least one review JSON.");
const read = path => JSON.parse(readFileSync(path, "utf8"));
const data = read(screen);
let answers = {};
for (const file of files) answers = combine(data, answers, read(file));
console.log(JSON.stringify({
  version:data.version, screen_sha256:createHash("sha256").update(readFileSync(screen)).digest("hex"),
  at5:measure(experiment(data,5),answers), at10:measure(experiment(data,10),answers)
}, null, 2));
