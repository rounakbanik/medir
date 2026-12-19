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

// Check the inputs that the two review pages and shared checklist embed at build time.
const payload = (name, id) => {
  const html = read("tracker/"+name+".html");
  for (const [,body] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
    new Function(body); // Compile only, without executing code or accessing the DOM.
  }
  return JSON.parse(html.match(new RegExp('<script[^>]*id="'+id+'"[^>]*>(.*?)</script>'))[1]);
};
const tasks = payload("index","work");
assert.equal(tasks.length,22);
assert.equal(new Set(tasks.map(t => t.id)).size,tasks.length);
const review = payload("Review","source");
assert.equal(review.public, true);
const rows = review["pair-review"];
assert.equal(rows.length,139);
assert.equal(rows.filter(r => r.flags.includes("no_exact_FDA_match")).length,42);
assert.equal(rows.filter(r => r.flags.includes("approved_and_stopped")).length,5);
assert.equal(rows.filter(r => r.flags.includes("check_name")).length,12);
assert.equal(rows.filter(r => r.flags.includes("BBB_conflict")).length,13);
assert.equal(rows.filter(r => r.indication_names.includes("|")).length,40);
assert.ok(review.applications["DONEPEZIL HYDROCHLORIDE"].includes("NDA020690"));
for (const r of rows) {
  assert.ok(review.events.some(t=>t.drug_id===r.drug_id && t.disease_id===r.disease_id));
  for (const name of (r.matched||r.possible_ingredients).split("|").filter(Boolean)) {
    assert.ok(review.applications[name]?.length);
  }
}
assert.doesNotMatch(JSON.stringify(review),/"(reviewer|notes|reason|abstract|title|snippet)":/);
const sample = payload("Papers","source");
assert.equal(sample.papers.length,70);
assert.equal(sample.sources,undefined);
assert.ok(sample.papers.every(p=>!p.reviewer&&!p.relation&&!p.context&&!p.notes));
console.log("Verified the team checklist, grouped review prompts and paper sample.");
