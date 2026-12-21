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

// Check the inputs that the two review pages embed at build time.
const payload = (name, id) => {
  const html = read("tracker/"+name+".html");
  for (const [,body] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
    new Function(body); // Compile only, without executing code or accessing the DOM.
  }
  return JSON.parse(html.match(new RegExp('<script[^>]*id="'+id+'"[^>]*>(.*?)</script>'))[1]);
};
assert.doesNotMatch(read("index.html"), /Team tracker|href="\.\/tracker\/"/i);
assert.doesNotMatch(read("tracker/index.html"), /#tasks|id="work"|taskProgress|STATUS\.md/);
assert.match(read("tracker/index.html"), /href="#evidence"/);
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
console.log("Verified tracker removal, grouped review prompts and paper sample.");

// Only derived IDs, short indication strings, reasons and numbers may be public.
const screenText = read("repurposing.json");
assert.doesNotMatch(screenText, /"(abstract|title|snippet|reviewer|answers|note|email|text|url)"\s*:|\/Users\//i);
const screen = JSON.parse(screenText);
assert.equal(screen.index,health.index_hash);
assert.equal(screen.version,JSON.parse(read("release.json")).screen);
assert.equal(screen.targets.length,health.diseases);
assert.equal(screen.influenza_flags.length,64);
assert.equal(read("tracker/influenza.csv").trim().split("\n").length,65);
assert.equal(read("tracker/held.csv").trim().split("\n").length,53);
assert.match(read("tracker/index.html"),new RegExp('data-version="'+screen.version+'"'));
assert.equal(read("tracker/evidence.mjs"),readFileSync(new URL("../scripts/evidence.mjs",import.meta.url),"utf8"));
const eligible = new Set(data.entities.filter(e=>e.eligible).map(e=>e.id));
const papers = [];
let infectious = 0, candidates = 0;
for (const t of screen.targets) {
  const old = api("/search",{query:t.id, direction:"disease-to-drug", method:"bm25",
    feasibility:false, k:10, aggregation:"max"});
  assert.deepEqual(t.baseline, old.results.map(r=>({
    drug:r.entity.id, pmid:r.evidence[0].document_id.split(":")[1]
  })));
  assert.equal(new Set(t.results.map(r=>r.drug)).size,t.results.length);
  candidates += t.results.length;
  for (const row of t.results) {
    assert.ok(eligible.has(row.drug));
    const drug = screen.drugs[row.drug];
    assert.ok(drug.uses.length>0 && drug.uses.length<=3 && row.papers.length);
    if (drug.infectious) infectious++;
    assert.ok(!review["pair-review"].some(p=>p.drug_id.toLowerCase()===row.drug.slice(5) &&
      "disease:"+p.disease_id.replaceAll("_","-")===t.id && p.primary==="relevant"));
    for (const p of row.papers) {
      assert.match(p.pmid,/^\d+$/);
      assert.ok(["title","sentence","pair","candidate"].includes(p.signal));
      assert.ok(Number.isFinite(p.bm25));
      papers.push(p);
    }
  }
}
assert.equal(candidates,45);
assert.equal(screen.targets.filter(t=>t.results.length).length,9);
assert.equal(infectious,4);
assert.equal(papers.length,52);
assert.equal(papers.filter(p=>!p.in_pool).length,43);
assert.equal(new Set(papers.map(p=>p.pmid)).size,38);
const alzheimer = screen.targets.find(t=>t.id==="disease:alzheimer");
assert.equal(alzheimer.results[0].drug,"drug:db00887");
assert.equal(alzheimer.results[0].papers[0].pmid,"36172600");
assert.equal(alzheimer.results[0].papers[0].in_pool,false);
assert.ok(!papers.some(p=>["19735595","41428676","9270391","41324814"].includes(p.pmid)));
const stroke = screen.targets.find(t=>t.id==="disease:stroke");
assert.ok(stroke.results.some(r=>r.drug==="drug:db00207" && screen.drugs[r.drug].infectious &&
  r.papers.some(p=>p.pmid==="27663279")));

// Synthetic responses exist only in this test. Missing reviews must never score as No.
const {experiment,measure,combine,downloadData,reviewCsv} =
  await import(pathToFileURL(resolve(root,"tracker/evidence.mjs")));
const five = experiment(screen,5), ten = experiment(screen,10);
assert.equal(five.queue.length,91);
assert.equal(ten.queue.length,156);
assert.deepEqual(measure(five,{}),{pending:91});
const mock = Object.fromEntries(five.queue.map(c=>[c.id,{reason:"proposes",note:"=formula"}]));
const complete = combine(screen,{},downloadData(screen,mock));
assert.deepEqual(measure(ten,complete),{pending:65});
assert.deepEqual(measure(five,complete).scores.repurposing,{
  relevant:33, slots:60, returned:33, targets:9, precision:33/60, precisionReturned:1
});
assert.equal(measure(five,complete).scores.baseline.precision,1);
const id = five.queue[0].id;
const different = downloadData(screen,{[id]:{reason:"background",note:"check"}});
const conflict = combine(screen,complete,different);
assert.equal(conflict[id].reason,"conflict");
assert.deepEqual(measure(five,conflict),{pending:1});
assert.throws(()=>combine(screen,{}, {...different,version:"stale"}));
assert.throws(()=>combine(screen,{},downloadData(screen,{unknown:{reason:"proposes",note:""}})));
assert.throws(()=>combine(screen,{},downloadData(screen,{[id]:{reason:"bad",note:""}})));
assert.match(reviewCsv(screen,mock),/"'=formula"/);
console.log("Verified 12 BM25 lead lists, the repurposing export and both review cutoffs.");
