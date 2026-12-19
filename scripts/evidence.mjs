// Shared by the private browser review and a dependency-free Node replay.
// Key one judgment by target, drug and PMID. The same paper can play
// different roles for two drugs, or appear in both systems' results.
export const reasons = {
  proposes: "Yes · Proposes this drug for a different use",
  investigates: "Yes · Tests or evaluates the different use",
  review: "Yes · Reviews this specific repurposing proposal",
  established: "No · Only describes routine or established use",
  background: "No · Background, comparison or another drug",
  unrelated: "No · Wrong target, harm, diagnosis or cost only",
  unsure: "Unsure · Needs discussion or more evidence",
  conflict: "Conflict · Reconcile the two judgments"
};

export function verdict(reason) {
  if (["proposes","investigates","review"].includes(reason)) return "yes";
  if (["established","background","unrelated"].includes(reason)) return "no";
  return "pending";
}

export function experiment(data, k) {
  if (![5,10].includes(k)) throw new Error("Choose a cutoff of 5 or 10.");
  const cases = new Map();
  const lists = {baseline:[], repurposing:[]};
  for (const t of data.targets) {
    function lead(row) {
      const pmid = row.pmid ?? row.papers[0].pmid;
      const id = [t.id,row.drug,pmid].join("/");
      cases.set(id, {id, target:t.id, name:t.name, drug:row.drug, pmid});
      return id;
    }
    lists.baseline.push(t.baseline.slice(0,k).map(lead));
    lists.repurposing.push(t.results.slice(0,k).map(lead));
  }
  // Shuffle reproducibly so collaborators can refer to the same case number.
  const queue = [...cases.values()];
  let seed = 650;
  for (let i=queue.length-1; i>0; i--) {
    seed = (Math.imul(1664525,seed)+1013904223) >>> 0;
    const j = Math.floor((seed / 2**32)*(i+1));
    [queue[i],queue[j]] = [queue[j],queue[i]];
  }
  return {k,queue,lists};
}

export function measure({k,queue,lists}, answers) {
  const pending = queue.filter(c=>verdict(answers[c.id]?.reason)==="pending").length;
  if (pending) return {pending};  // Never turn missing or disputed answers into negatives.
  const scores = {};
  for (const [name,byTarget] of Object.entries(lists)) {
    const returned = byTarget.flat();
    const relevant = returned.filter(id=>verdict(answers[id].reason)==="yes").length;
    const slots = byTarget.length*k;
    scores[name] = {
      relevant, slots, returned:returned.length, targets:byTarget.filter(t=>t.length).length,
      precision:relevant/slots,
      precisionReturned:returned.length ? relevant/returned.length : null
    };
  }
  return {pending, scores};
}

// Validate the whole download before applying any part of it. Keep each
// conflicting answer visible until a person resolves it in the form.
export function combine(data, current, file) {
  if (file?.version !== data.version || !Array.isArray(file.answers))
    throw new Error("Expected a review JSON for this exact search version.");
  const allowed = new Set(experiment(data,10).queue.map(c=>c.id));
  const next = {...current};
  for (const row of file.answers) {
    if (!row || !allowed.delete(row.id) || !Object.hasOwn(reasons,row.reason) ||
        typeof row.reason !== "string" || typeof row.note !== "string" || row.note.length > 4000)
      throw new Error("Invalid, duplicate or unfamiliar case. No answers imported.");
    const {id,reason,note} = row;
    const old = next[id];
    if (!old || (old.reason===reason && old.note===note)) {
      next[id] = {reason,note};
      continue;
    }
    const conflict = old.reason !== reason;
    const merged = conflict ? `${old.reason} — ${old.note}\n${reason} — ${note}` :
      [...new Set([old.note,note].filter(Boolean))].join("\n");
    if (merged.length > 4000) throw new Error("Shorten the notes before merging these files.");
    next[id] = {reason:conflict ? "conflict" : reason, note:merged};
  }
  return next;
}

export function downloadData(data, answers) {
  return {version:data.version, answers:Object.entries(answers).map(([id,value])=>({id,...value}))};
}

export function reviewCsv(data, answers) {
  // Quote fields and escape spreadsheet formula prefixes in private notes.
  function cell(value) {
    const s = String(value);
    return '"' + (/^\s*[=+\-@]/.test(s) ? "'" : "") + s.replaceAll('"','""') + '"';
  }
  const rows = [["version","target","drug","pmid","judgment","reason","note"]];
  for (const c of experiment(data,10).queue) {
    const r = answers[c.id];
    rows.push([data.version,c.target,c.drug,c.pmid,verdict(r?.reason),r?.reason||"",r?.note||""]);
  }
  return rows.map(row=>row.map(cell).join(",")).join("\r\n") + "\r\n";
}
