// The public site reuses the FastAPI client's interface. Only the first-stage
// paper rankings are frozen. Candidate ranking and pair checks run in the browser.
const normalize = s => s.normalize("NFKD").replace(/[^\x00-\x7F]/g, "")
  .toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
const source = id => ({
  document_id: "pubmed:" + id, title: "Open PMID " + id + " on PubMed",
  url: "https://pubmed.ncbi.nlm.nih.gov/" + id + "/"
});

export function createAPI({health, entities, shared, pools}, study) {
  if (study.index_hash !== health.index_hash || study.judgments_sha256 !== health.labels ||
      study.run !== health.run || pools.length !== entities.length) {
    throw new Error("Inconsistent search snapshot. Refresh to load the current edition.");
  }
  const names = entities.map(e => {
    const identifiers = Object.entries(e.identifiers).flatMap(([k,v]) => v.map(id => k + ":" + id));
    return [e.name, e.id, ...e.aliases, ...identifiers].map(normalize);
  });
  const lookup = new Map();
  entities.forEach((e, i) => {
    for (const name of new Set(names[i])) {
      const key = e.kind + "/" + name;
      lookup.set(key, lookup.has(key) ? null : i);
    }
  });
  function resolve(text, kind) {
    const id = lookup.get(kind + "/" + normalize(text));
    if (id == null) throw new Error("Choose a " + kind + " from the suggestions or enter a catalogue ID.");
    return id;
  }
  function suggest(params) {
    const query = normalize(params.get("q") || "");
    const groups = [[], [], []];
    entities.forEach((e,i) => {
      if (params.get("kind") !== e.kind || !names[i].some(n => n.includes(query))) return;
      groups[names[i].includes(query) ? 0 : names[i][0].startsWith(query) ? 1 : 2].push(e);
    });
    return groups.flat().slice(0, Number(params.get("limit") || 20));
  }

  function search(req, trace) {
    const forward = req.direction === "disease-to-drug";
    const index = resolve(req.query, forward ? "disease" : "drug");
    const q = entities[index];
    const [retrieved, papers] = pools[index][req.method];
    const matches = new Map();
    for (const [rank, score, row, id, year, targets] of papers) {
      for (const target of targets) {
        if (!matches.has(target)) matches.set(target, []);
        matches.get(target).push({rank, score, row, id, year});
      }
    }
    // Keep blocked matches for diagnostics. Only eligible targets enter scoring.
    const results = [];
    for (const [target, hits] of matches) {
      const entity = entities[target];
      if (!entity.eligible) continue;
      hits.sort((a,b) => b.score - a.score || a.row - b.row);
      const n = req.aggregation === "top-mean" ? Math.min(hits.length, health.top_n) : hits.length;
      const total = hits.slice(0,n).reduce((sum,p) => sum + p.score, 0);
      const raw = req.aggregation === "max" ? hits[0].score :
        req.aggregation === "sum" ? total : total / n;
      const drug = forward ? entity : q, disease = forward ? q : entity;
      const sign = drug.bbb === "positive" ? 1 : drug.bbb === "negative" ? -1 : 0;
      const adjustment = req.feasibility && disease.cns ? sign * health.weight : 0;
      const evidence = hits.slice(0,health.evidence).map(p => ({
        ...source(p.id), publication_date: String(p.year || ""), paper_rank: p.rank, score: p.score
      }));
      results.push({entity, raw_score:raw, feasibility_adjustment:adjustment, evidence,
        evidence_count:hits.length});
    }
    const scores = results.map(r => r.raw_score);
    const high = scores.length ? Math.max(...scores) : 0, low = scores.length ? Math.min(...scores) : 0;
    for (const r of results) {
      r.retrieval_score = high > 0 ? r.raw_score / high :
        high > low ? (r.raw_score - low) / (high - low) : 1;
      r.score = r.retrieval_score + r.feasibility_adjustment;
    }
    results.sort((a,b) => b.score - a.score || (a.entity.id < b.entity.id ? -1 : 1));
    if (trace) {
      const target = resolve(req.candidate, forward ? "drug" : "disease");
      const candidate = entities[target];
      const [count = 0, example] = shared[forward ? index : target]?.[forward ? target : index] || [];
      const hits = matches.get(target) || [];
      const rank = results.findIndex(r => r.entity === candidate) + 1;
      const reason = !candidate.eligible ? "approval" : !count ? "coverage" :
        !hits.length ? "pool" : rank > req.k ? "cutoff" : "returned";
      return {candidate, query:q, eligible:candidate.eligible, query_papers:q.papers,
        candidate_papers:candidate.papers, shared:count, retrieved, shared_retrieved:hits.length,
        position:rank && rank <= 100 ? rank : null, reason, example:count ? source(hits[0]?.id || example) : null};
    }
    return {query_entity:q, resolved_entity:q.id, aggregation:req.aggregation,
      results:results.slice(0,req.k), max_raw_score:high, min_raw_score:low,
      candidate_count:results.length, warnings:q.papers ? [] : ["No indexed paper contains this query entity."]};
  }
  return (path, body) => {
    const [name, params] = path.split("?");
    switch (name) {
      case "/health": return health;
      case "/study": return study;
      case "/entities": return suggest(new URLSearchParams(params));
      case "/search": return search(body, false);
      case "/trace": return search(body, true);
      default: throw new Error("Unknown explorer operation.");
    }
  };
}

export async function openSnapshot(version) {
  const read = async path => {
    const response = await fetch(path + "?v=" + version);
    if (!response.ok) throw new Error("Could not load the study files.");
    return response.json();
  };
  const [data, study] = await Promise.all([read("./search.json"), read("./results/study.json")]);
  return createAPI(data, study);
}
