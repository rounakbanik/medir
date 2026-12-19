// No test server, packages, model weights, or private inputs are needed in CI.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const root = resolve(process.argv[2] || "_site");
const read = path => readFileSync(resolve(root, path), "utf8");
const lines = name => read("results/" + name).trim().split("\n").map(JSON.parse);
const {createAPI} = await import(pathToFileURL(resolve(root, "assets/snapshot.mjs")));
const raw = read("search.json");
assert.doesNotMatch(raw, /"(abstract|title|snippet|reviewer|reason|email|source_names)"\s*:|\/Users\//i);
const data = JSON.parse(raw), study = JSON.parse(read("results/study.json"));
const api = createAPI(data, study);
const health = api("/health");
assert.equal(data.entities.length, health.drugs + health.diseases);
assert.equal(api("/entities?kind=disease&limit=100").length, health.diseases);
assert.equal(api("/entities?kind=drug&q=db00843")[0].name, "Donepezil");
assert.doesNotMatch(read("index.html"), /(?:href|src)="\/|127\.0\.0\.1|localhost/);
assert.match(read("index.html"), /data-snapshot=/);
let checks = 0;
function compare({query_id:query, direction}, key, ids, aggregation) {
  const [method, adjustment] = key.split("+");
  const request = {query, direction, method, feasibility:!!adjustment, k:20, aggregation};
  const {results} = api("/search", request);
  assert.deepEqual(results.map(r=>r.entity.id), ids, JSON.stringify(request));
  checks++;
}
for (const row of lines("replay.jsonl")) {
  for (const method of ["bm25","bm25+feasibility","dense","hybrid","hybrid+feasibility"]) {
    compare(row, method, row.rankings[method], "max");
  }
}
for (const row of lines("sum-rankings.jsonl")) compare(row, row.method, row.ranked, "sum");
for (const e of data.entities) {
  const direction = e.kind === "disease" ? "disease-to-drug" : "drug-to-disease";
  for (const method of ["bm25","dense","hybrid"]) {
    const req = {query:e.id, direction, method, feasibility:true, k:20, aggregation:"top-mean"};
    const found = api("/search",req);
    assert.equal(found.resolved_entity,e.id);
    for (const item of found.results) {
      assert.ok(Number.isFinite(item.score) && item.entity.eligible && item.evidence.length);
      assert.match(item.evidence[0].url, /^https:\/\/pubmed\.ncbi\.nlm\.nih\.gov\/\d+\/$/);
    }
  }
}
const request = {query:"disease:alzheimer", direction:"disease-to-drug", method:"bm25",
  candidate:"DB00843", k:10, aggregation:"max"};
const blocked = api("/trace",request);
assert.equal(blocked.reason,"approval");
assert.equal(blocked.shared,424);
assert.equal(blocked.shared_retrieved,19);
const migraine = {...request, query:"disease:migraine", candidate:"Sumatriptan"};
assert.equal(api("/trace",migraine).position,5);
assert.equal(api("/trace",{...migraine,feasibility:true}).position,4);
assert.throws(()=>api("/search",{...migraine,query:"Missing name"}));
console.log("Verified",checks,"rankings and searched",data.entities.length,"queries across three methods.");
