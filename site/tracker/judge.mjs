// Every note stays on the reviewing device. Only the static prompts are fetched.
const el = id => document.getElementById(id);
const version = el("evidence").dataset.version;
const revision = el("evidence").dataset.revision;
const storageKey = "medir.evidence." + version;
const message = text => { el("reviewMessage").textContent = text; };
const fileStatus = text => { el("fileStatus").textContent = text; };
const pct = v => v === null ? "—" : (v*100).toFixed(1)+"%";

async function start() {
  const {reasons, verdict, experiment, measure, combine, downloadData, reviewCsv} =
    await import("./evidence.mjs?v="+revision);
  const response = await fetch("../repurposing.json?v="+revision);
  const data = await response.json();
  if (data.version !== version) throw new Error("Review version mismatch");
  el("reviewVersion").textContent = version.slice(0,12);
  const rounds = [experiment(data,5), experiment(data,10)];
  let answers = {}, rows = [], index = 0, dirty = false;
  let persisted = true;
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved) answers = combine(data,{},JSON.parse(saved));
  } catch {
    persisted = false;
    message("Browser storage unavailable or invalid. Download a JSON before leaving this tab.");
  }
  const current = () => rounds[el("reviewK").value === "5" ? 0 : 1];
  const pending = c => verdict(answers[c.id]?.reason)==="pending";
  for (const t of data.targets) el("reviewTarget").add(new Option(t.name,t.id));
  for (const [value,label] of Object.entries(reasons)) {
    if (value !== "conflict") el("reason").add(new Option(label,value));
  }

  function showCase() {
    dirty = false;
    el("decision").hidden = !rows.length;
    el("noCase").hidden = !!rows.length;
    el("subset").textContent = rows.length ? `${index+1} of ${rows.length} in this filter` : "No matching cases";
    el("storage").textContent = persisted ? "Saved decisions stay in this browser" : "Tab only · download JSON";
    if (!rows.length) return;
    const c = rows[index], drug = data.drugs[c.drug], answer = answers[c.id];
    const id = c.drug.slice(5).toUpperCase();
    el("caseNumber").textContent = `${id} · ${answer ? reasons[answer.reason] : "Pending"}`;
    el("caseNames").textContent = drug.name + " → " + c.name;
    el("caseUses").textContent = drug.uses.length ?
      "Examples from repoDB · " + drug.uses.join(" · ") : "No recorded use available";
    el("caseLink").href = "https://pubmed.ncbi.nlm.nih.gov/"+c.pmid+"/";
    el("caseLink").textContent = "PMID "+c.pmid+" ↗";
    el("reason").value = answer && answer.reason !== "conflict" ? answer.reason : "";
    el("annotation").value = answer?.note || "";
    el("clearCase").disabled = !answer;
  }

  function refresh() {
    const target = el("reviewTarget").value, state = el("reviewState").value;
    rows = current().queue.filter(c=>{
      if (target && c.target!==target) return false;
      const reason = answers[c.id]?.reason;
      if (state==="pending") return pending(c);
      if (state==="decided") return !pending(c);
      if (state==="unsure") return reason==="unsure" || reason==="conflict";
      return state==="all" || reason==="conflict";
    });
    if (index>=rows.length) index=0;
    const total = current().queue.length;
    el("reviewCount").textContent = `${total-current().queue.filter(pending).length} / ${total} decided overall`;
    const scores = el("paperScores");
    scores.replaceChildren();
    for (const round of rounds) {
      const result = measure(round,answers);
      const title = document.createElement("strong");
      title.textContent = `Top ${round.k} · ${result.pending ? result.pending+" unresolved cases" : "Provisional human judgments"}`;
      scores.append(title);
      for (const [method,s] of Object.entries(result.scores || {})) {
        const row = document.createElement("p");
        row.textContent = `${method==="baseline" ? "BM25" : "Repurposing"} · P@${round.k} = ${s.relevant}/${s.slots} (${pct(s.precision)}) · ${s.relevant}/${s.returned} returned (${pct(s.precisionReturned)}) · ${s.targets}/${data.targets.length} targets covered`;
        scores.append(row);
      }
    }
    const count = Object.keys(answers).length;
    const conflicts = Object.values(answers).filter(a=>a.reason==="conflict").length;
    fileStatus(`${count} saved across both queues · ${conflicts} conflicts · Private to this device`);
    el("jsonExport").disabled = el("csvExport").disabled = !count;
    showCase();
  }

  function save() {
    if (persisted) {
      try { localStorage.setItem(storageKey,JSON.stringify(downloadData(data,answers))); }
      catch { persisted = false; }
    }
    if (!persisted) message("Tab only. Download your JSON now to keep this work.");
    refresh();
  }
  function mayLeave() {
    return !dirty || window.confirm("Discard the unsaved change to this case?");
  }
  el("decision").oninput = () => { dirty=true; };
  window.addEventListener("beforeunload",e=>{
    if (dirty) {e.preventDefault(); e.returnValue = true;}
  });
  for (const id of ["reviewK","reviewTarget","reviewState"]) {
    let previous=el(id).value;
    el(id).onchange=()=>{
      if (!mayLeave()) {el(id).value=previous; return;}
      previous=el(id).value;
      index=0; refresh();
    };
  }
  el("decision").onsubmit = event=>{
    event.preventDefault();
    const c = rows[index];
    answers[c.id] = {reason:el("reason").value, note:el("annotation").value.trim()};
    save();
    if (rows[index]?.id===c.id) {index=(index+1)%rows.length; showCase();}
    message(`Saved ${data.drugs[c.drug].name} · PMID ${c.pmid}. Download your JSON before you leave.`);
  };
  el("clearCase").onclick = ()=>{
    if (!window.confirm("Remove this saved decision and its note?")) return;
    delete answers[rows[index].id];
    save();
    message("Reopened the case.");
  };
  function move(by) {
    if (!mayLeave()) return;
    index=(index+by+rows.length)%rows.length;
    showCase();
  }
  el("nextCase").onclick=()=>move(1);
  el("prevCase").onclick=()=>move(-1);

  function download(format) {
    if (dirty) {fileStatus("Save the current case before downloading."); return;}
    const json = format==="json";
    const contents = json ? JSON.stringify(downloadData(data,answers),null,2) : reviewCsv(data,answers);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([contents],{type:json?"application/json":"text/csv;charset=utf-8"}));
    link.download = "paper-review-"+version.slice(0,12)+"."+format;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    fileStatus("Check your Downloads folder. Keep this file in the private team folder.");
  }
  el("jsonExport").onclick = ()=>download("json");
  el("csvExport").onclick = ()=>download("csv");
  el("importReview").onchange = async event=>{
    const file = event.target.files[0];
    event.target.value="";
    if (!file) return;
    if (dirty) {fileStatus("Save the current case before importing."); return;}
    try {
      if (file.size>4000000) throw new Error("Use a JSON downloaded by this form.");
      const incoming=JSON.parse(await file.text());
      answers = combine(data,answers,incoming);
      index=0;
      save();
      fileStatus("Imported. " + el("fileStatus").textContent);
    } catch (error) {
      fileStatus(error instanceof SyntaxError ? "Could not read a JSON file. Existing work was kept." : error.message);
    }
  };
  refresh();
  if (persisted) message("Start with one case. Save each decision, then download the JSON for your team.");
  el("reviewApp").hidden = false;
}

start().catch(()=>message("Could not load the matching screen. Refresh the page before judging papers."));
