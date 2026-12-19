"use strict";

// FastAPI computes the same lists that Pages reads from a frozen export.
// Leave the original two-way explorer and its search controls independent.
function repurposingView(health, edition, esc) {
  const el = id => document.getElementById(id);
  const target = el("target"), origin = el("origin");
  const reasons = {
    title: "The title names the drug, target and a possible change of use.",
    sentence: "The abstract names the drug alongside a change of use. The target appears in that sentence or the title.",
    pair: "The title names this drug and target. The abstract discusses repurposing.",
    candidate: "The title signals a change of use. A sentence about possible candidates names this drug."
  };
  const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
  const incoming = new URLSearchParams(location.search);
  let data, loading, confirmed;
  let choice = incoming.get("candidate");

  function draw() {
    const current = data.targets.find(t => t.id === target.value);
    const restricted = origin.value === "infectious";
    let results = current.results.filter(r => !restricted || data.drugs[r.drug].infectious);
    if (confirmed) {
      // Filter copies of the rows, never mutate the frozen list being evaluated.
      results = results.map(row=>({...row, papers:row.papers.filter(p=>
        confirmed.has([current.id,row.drug,p.pmid].join("/")))})).filter(r=>r.papers.length);
    }
    const papers = new Set(results.flatMap(r => r.papers.map(p => p.pmid)));
    const active = results.find(r => r.drug === choice) || results[0];
    choice = active?.drug;
    // Keep links to a particular candidate reproducible after reload.
    const params = new URLSearchParams({view:"repurposing", target:current.id.slice(8)});
    if (restricted) params.set("origin","infectious");
    if (choice) params.set("candidate", choice);
    if (!el("screen").hidden) history.replaceState(null, "", "?" + params);
    el("baselineLink").href = "?" + new URLSearchParams({disease:current.name,method:"bm25",k:"10"});
    el("screenCount").textContent = plural(results.length,"candidate") + " · " +
      plural(papers.size,"distinct paper") + (confirmed ? " · Marked Yes in your file" : " · Awaiting human review");
    el("reviewToggle").textContent = confirmed ? "Clear review filter" : "Use review JSON";
    const {ingredient=0, missing=0, known=0} = current.skipped;
    el("screenPath").innerHTML = `<p>We searched all ${health.documents.toLocaleString("en-US")} papers. ${current.intent_papers} linked to ${esc(current.name)} contain phrases about repurposing, repositioning or a change of use. One paper can mention several drugs.</p>
      <p>Before the indication filter above, we set aside ${ingredient} drug–paper links without a verified ingredient, ${missing} without a recorded use, ${known} with a known target match and ${current.held.length} with ambiguous context.</p>
      <p>We rank each drug by its strongest paper. A title naming the pair and intent comes first, followed by a sentence match, a title naming the pair, then a candidate sentence with an intent title. BM25 with extra repurposing terms breaks ties within each tier. BBB is a label only.</p>
      <p>The infectious filter looks for terms in recorded indications, such as “bacterial” or “infection”. It can miss uses. Only neurological target collections are loaded. A paper may discuss failed studies or several drugs. Verify the role of each drug on PubMed.</p>`;

    const list = el("drugList"), lead = el("lead");
    lead.hidden = !active;
    list.parentElement.classList.toggle("empty", !active);
    if (!active) {
      lead.replaceChildren();
      if (confirmed) {
        list.innerHTML = '<div class="pad noHits"><h2>No matching Yes decisions</h2><p>Check another target or clear the review filter to see all automatic matches.</p></div>';
        return;
      }
      list.innerHTML = `<div class="pad noHits"><h2>No papers passed this screen</h2>
        <p>${restricted ? "No candidate matched the infectious indication filter for this target." :
          "We found no clear match under these rules. There may be other papers outside this collection or using different language."}</p>
        ${restricted ? '<button id="allUses" class="link">Show all other uses →</button>' :
          '<button id="strokeExample" class="link">Try the Stroke example →</button>'}</div>`;
      if (restricted) el("allUses").onclick = () => {origin.value = "all"; draw();};
      else el("strokeExample").onclick = () => {target.value = data.targets.find(t=>t.id==="disease:stroke")?.id || current.id; draw();};
      return;
    }
    list.innerHTML = `<div class="minor drugsHead"><span>Ranked drugs</span><span>Papers</span></div>` +
      results.map((row, i) => {
        const item = data.drugs[row.drug];
        return `<button class="drugRow" aria-pressed="${choice === row.drug}" data-key="${esc(row.drug)}">
          <span>${i+1}</span><span>${esc(item.name)}<small>${esc(item.uses[0])}</small></span>
          <span>${row.papers.length}</span></button>`;
      }).join("") + `<p class="note">Each row shows one indication marked approved in repoDB. The order reflects text matches. Treatment effects require separate evidence.</p>`;
    list.querySelectorAll("button.drugRow").forEach(button => button.onclick = () => {
      choice = button.dataset.key;
      draw();
      el("drugList").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
      if (window.matchMedia("(max-width: 820px)").matches) lead.scrollIntoView({block:"start"});
    });

    const item = data.drugs[choice];
    const badge = {positive:"BBB+",negative:"BBB−",conflicting:"BBB conflict"}[item.bbb] || "BBB unknown";
    lead.innerHTML = `<div class="summary pad">
      <div class="flex"><span class="overline">${item.infectious ? "Infectious indication → Neurology" : "Possible change of use"}</span>
        <span class="tag neutral" title="Blood–brain barrier label">${badge}</span></div>
      <h2>${esc(item.name)}</h2>
      <div class="route"><div><small>Recorded use · repoDB</small>${esc(item.uses[0])}</div><span aria-hidden="true">→</span>
        <div><small>Research target</small>${esc(current.name)}</div></div>
      <details><summary>${esc(choice.slice(5).toUpperCase())} · ${plural(item.total, "recorded use")}</summary>
      <p>${item.uses.map(esc).join(" · ")}${item.total > item.uses.length ? " · plus " + (item.total-item.uses.length) + " more" : ""}</p>
      <p>Uses are examples, with infectious terms first. The data do not establish which use came first or whether the target is new.</p></details></div>
      <div class="pad"><div class="flex"><h3>Why these papers?</h3>${confirmed ? '<span class="tag positive">Marked Yes</span>' : '<span class="tag negative">Unreviewed</span>'}</div>
      ${active.papers.map((p,i) => `<article class="leadPaper">
        <a href="https://pubmed.ncbi.nlm.nih.gov/${esc(p.pmid)}/" target="_blank" rel="noopener noreferrer">${esc(p.title || "Read PMID " + p.pmid + " on PubMed")} ↗</a>
        ${i && p.signal===active.papers[i-1].signal ? "" : `<p>${esc(reasons[p.signal])}</p>`}
        <p class="small">${esc(p.year || "Year unknown")} · ${p.in_pool ? "Also in" : "Outside"} the baseline BM25 top ${health.depth}</p>
      </article>`).join("")}
      <p class="paperHint">Check the paper for the drug’s role and study type. A match can include early research, a review or a negative result.</p></div>`;
  }

  // Only the public snapshot carries the review version. Keep decisions
  // private and transient. No notes are displayed or transferred to a URL.
  el("reviewToggle").onclick = () => {
    if (!confirmed) {el("reviewFile").click(); return;}
    confirmed = null;
    el("reviewFilter").hidden = true;
    draw();
  };
  el("reviewFile").onchange = async event => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    const status = el("reviewFilter");
    status.hidden = false;
    try {
      if (file.size > 4000000) throw new Error("File too large");
      const {combine,verdict} = await import("../tracker/evidence.mjs?v="+edition);
      const answers = combine(data, {}, JSON.parse(await file.text()));
      confirmed = new Set(Object.keys(answers).filter(key=>verdict(answers[key].reason)==="yes"));
      status.textContent = "Showing only papers marked Yes in this review. Missing and disputed cases are hidden. This filter stays in this tab until refresh.";
      draw();
    } catch {
      status.textContent = "Use a JSON downloaded from Paper review for this exact search version. Your search is unchanged.";
    }
  };

  async function load() {
    const url = edition ? "./repurposing.json?v=" + edition : "/repurposing";
    const res = await fetch(url);
    if (!res.ok) throw new Error("Screen unavailable");
    const result = await res.json();
    if (result.schema !== 1 || result.index !== health.index_hash) throw new Error("Index mismatch");
    data = result;
    const option = t => new Option(t.name + " (" + t.results.length + ")", t.id);
    target.replaceChildren(...data.targets.map(option));
    const desired = "disease:" + (incoming.get("target") || "stroke");
    target.value = data.targets.find(t => t.id === desired)?.id || data.targets[0].id;
    origin.value = incoming.get("origin") === "infectious" ? "infectious" : "all";
    target.disabled = origin.disabled = false;
    el("reviewToggle").hidden = !edition;
    target.onchange = origin.onchange = () => {choice = null; draw();};
    el("screenStatus").hidden = true;
    el("screenBody").hidden = false;
  }

  return async () => {
    try {
      loading ??= load();
      await loading;
      draw();
    } catch {
      loading = undefined;
      el("screenStatus").hidden = false;
      el("screenStatus").textContent = edition ? "This screen could not load. Refresh the page or open Baseline." :
        "Check the team CSVs, prepare and index the collection again, then restart the server. Baseline is still available.";
    }
  };
}
