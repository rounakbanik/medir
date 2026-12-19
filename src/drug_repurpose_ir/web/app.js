"use strict";
const $ = id => document.getElementById(id);
const edition = document.body.dataset.snapshot;
let readSnapshot;
const controls = {direction:"disease-to-drug", method:"bm25"};
let health, study, view, selected, sequence=0, pending, choices=[], active=-1, suggestId=0;
const cache = new Map();
let diseases = [];
const canonical = (text,isDisease) => {
  if(!isDisease) return text;
  const key=text.trim().toLowerCase().replace(/[ _]+/g,"-");
  return diseases.find(e=>e.id==="disease:"+key)?.id ?? text;
};
const number = n => n.toLocaleString("en-US");
const fixed = n => n.toFixed(3);
const esc = v => String(v ?? "").replace(/[&<>"']/g, s => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[s]);
const labels = {bm25:"BM25", dense:"Dense", hybrid:"Hybrid", abc:"ABC", random:"Random", "cross-encoder":"Cross-encoder"};
const methodName = m => (labels[m.split("+")[0]] ?? m.split("+")[0]) + (m.includes("+") ? " + BBB" : "");
const forward = () => controls.direction === "disease-to-drug";
const kind = () => forward() ? "disease" : "drug";
const limit = () => +$("depth").value;
const trigger = (id, fn) => $(id).addEventListener("click", fn);
const setStatus = (msg="", error=false) => {
  $("status").textContent=msg;
  $("status").hidden=!msg;
  $("status").classList.toggle("alert",error);
};
async function api(path, body, signal) {
  if (edition) {
    if (!readSnapshot) {
      const module = await import("./snapshot.mjs?v=" + edition);
      readSnapshot = await module.openSnapshot(edition);
    }
    signal?.throwIfAborted();
    return readSnapshot(path, body);
  }
  const response = await fetch(path, body ? {method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(body),signal} : {signal});
  const data = await response.json();
  if(!response.ok) throw new Error(typeof data.detail==="string" ? data.detail : "Check the query and try again.");
  return data;
}
function paperLink(p, text) {
  const safe = /^https?:\/\/[^\s]+$/.test(p.url || "");
  return safe ? `<a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(text)} ↗</a>` : esc(text);
}
function highlight(snippet, entities) {
  const names = entities.flatMap(e=>[e.name,...e.aliases]).filter(n=>n.length>2).sort((a,b)=>b.length-a.length);
  if(!names.length)return esc(snippet);
  const pattern = new RegExp("\\b("+names.map(n=>n.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("|")+")\\b","ig");
  return snippet.split(pattern).map((t,i)=>i%2 ? "<mark>"+esc(t)+"</mark>" : esc(t)).join("");
}
function choose(group, value) {
  controls[group]=value;
  $(group).querySelectorAll("button").forEach(el=>el.setAttribute("aria-pressed", el.dataset.value===value));
}
function hideSuggestions() {
  suggestId++;
  choices=[];
  active=-1;
  $("suggestions").hidden=true;
  $("query").setAttribute("aria-expanded","false");
  $("query").removeAttribute("aria-activedescendant");
}
function pick(i) {
  if(!choices[i]) return;
  $("query").value=choices[i].name;
  hideSuggestions();
  search();
}
async function suggest() {
  const serial=++suggestId;
  const text=$("query").value.trim();
  if(!text){hideSuggestions();return;}
  try {
    const items=await api("/entities?kind="+kind()+"&limit=12&q="+encodeURIComponent(text));
    if(serial!==suggestId || document.activeElement!==$("query")) return;
    choices=items;
    active=-1;
    $("suggestions").innerHTML=items.map((e,i)=>`<button type="button" role="option" aria-selected="false" tabindex="-1" id="option${i}" data-index="${i}">${esc(e.name)}</button>`).join("");
    $("suggestions").hidden=!items.length;
    $("query").setAttribute("aria-expanded",!!items.length);
  } catch { hideSuggestions(); }
}
$("query").addEventListener("input",suggest);
$("query").addEventListener("focus",()=>{$("query").select();suggest();});
$("query").addEventListener("blur",hideSuggestions);
$("suggestions").addEventListener("pointerdown",e=>{if(e.target.dataset.index!=null){e.preventDefault();pick(+e.target.dataset.index);}});
$("query").addEventListener("keydown", e=>{
  if(e.key==="Escape") hideSuggestions();
  if(e.key==="Enter" && active>=0){e.preventDefault();pick(active);}
  if(!["ArrowDown","ArrowUp"].includes(e.key) || !choices.length) return;
  e.preventDefault();
  const n=choices.length;
  active=e.key==="ArrowDown" ? (active+1)%n : (active<1?n-1:active-1);
  $("suggestions").querySelectorAll("button").forEach((el,i)=>el.setAttribute("aria-selected",i===active));
  $("query").setAttribute("aria-activedescendant","option"+active);
  $("option"+active).scrollIntoView({block:"nearest"});
});
function changeDirection(direction, name="") {
  choose("direction",direction);
  $("query").placeholder="Search by "+kind()+" name or ID";
  $("query").value=name;
  if(!name) {
    sequence++;pending?.abort();view=null;selected=null;
    $("results").hidden=true;
    $("inspect").disabled=true;
    setStatus();
    $("query").focus();
  }
}
$("direction").querySelectorAll("button").forEach(b=>b.onclick=()=>{
  if(controls.direction!==b.dataset.value) changeDirection(b.dataset.value);
});
$("method").querySelectorAll("button").forEach(b=>b.onclick=()=>{
  choose("method",b.dataset.value);
  if($("query").value.trim()) search();
});
$("compare").onchange=()=>{if($("query").value.trim()) search();};
$("aggregation").onchange=()=>{if($("query").value.trim()) search();};
$("depth").onchange=()=>{if(view) render();};
$("searchForm").onsubmit=e=>{e.preventDefault();search();};
async function search() {
  hideSuggestions();
  const query=canonical($("query").value.trim(),forward());
  const {direction, method}=controls;
  const compare=$("compare").checked, aggregation=$("aggregation").value;
  if(!query || !health) return;
  const serial=++sequence;
  pending?.abort();
  pending=new AbortController();
  const signal=pending.signal;
  const fetchRank=async feasibility=>{
    const body={query, direction,method,feasibility,aggregation,k:100};
    const key=JSON.stringify([health.index_hash,body]);
    if(cache.has(key))return cache.get(key);
    const data=await api("/search",body,signal);
    if(cache.size>=24)cache.delete(cache.keys().next().value);
    cache.set(key,data);
    return data;
  };
  setStatus(edition?"Ranking the saved paper matches…":method==="bm25"?"Searching indexed papers…":"Searching with PubMedBERT. The first query can take a moment…");
  $("results").setAttribute("aria-busy","true");
  try {
    const base=await fetchRank(false);
    const result=compare?await fetchRank(true):base;
    if(serial!==sequence)return;
    if(view?.result.resolved_entity!==result.resolved_entity) selected=null;
    view={base,result,compare,method,direction,forward:direction==="disease-to-drug"};
    $("query").value=result.query_entity.name;
    $("inspect").disabled=false;
    setStatus(result.warnings.filter(w=>!w.startsWith("BBB labels")).join(" "));
    render();
  } catch(e) {
    if(serial!==sequence)return;
    const message=!edition && e instanceof TypeError?"Cannot reach the local server.":e.message.replace(/[.]?$/,".");
    setStatus(message+(view?" Showing the previous successful search below.":""), true);
  } finally {
    if(serial===sequence)$("results").setAttribute("aria-busy","false");
  }
}
function tag(state) {
  const [cls,text]=({positive:["positive","BBB+"],negative:["negative","BBB−"],
    conflicting:["neutral","Conflict"]})[state] || ["neutral","Unknown"];
  return `<span class="tag ${cls}">${text}</span>`;
}
const ranks = r => new Map(r.results.map((item,i)=>[item.entity.id,i+1]));
function render() {
  const {result,base,compare,method,forward}=view;
  const q=result.query_entity, old=ranks(base), now=ranks(result);
  const k=limit(), top=result.results.slice(0,k);
  const exits=compare ? base.results.slice(0,k).filter(r=>(now.get(r.entity.id)??Infinity)>k) : [];
  const visible=[...top,...exits.map(x=>result.results.find(r=>r.entity.id===x.entity.id) || x)];
  if(!visible.some(r=>r.entity.id===selected)) selected=visible[0]?.entity.id;
  $("results").hidden=false;
  $("heading").textContent=(forward?"Drug candidates":"Disease candidates")+"  /  "+methodName(method)+(compare?" + BBB":"")+(result.aggregation==="max"?"":" · "+result.aggregation);
  $("subject").textContent=q.name;
  $("count").textContent=`${top.length} of ${result.candidate_count} candidates · ${compare?"Ranked with BBB adjustment":"Ranked by retrieval score"}`;
  const badge=r=>tag(forward?r.entity.bbb:q.bbb);
  function row(r) {
    const id=r.entity.id, a=old.get(id), b=now.get(id);
    const change=!compare||a===b ? "" : a==null ? "↑" : b==null ? "↓" : a>b?"↑"+(a-b):"↓"+(b-a);
    return `<button class="rank" aria-pressed="${id===selected}" data-id="${esc(id)}">
      <span class="num">${b??">100"} <span class="${a>b?"rise":"fall"}">${change}</span></span>
      <span>${esc(r.entity.name)}</span><span>${r.evidence_count}</span><span>${badge(r)}</span>
      <span>${b?fixed(r.score):"—"}</span></button>`;
  }
  $("ranked").innerHTML=`<div class="rank rankHead"><span>Rank</span><span>${forward?"Drug":"Disease"}</span><span>Papers</span><span>${forward?"BBB":"Drug BBB"}</span><span>Score</span></div>`
    +top.map(row).join("")+(exits.length?`<div class="minor">Moved outside top ${k}</div>`+visible.slice(top.length).map(row).join(""):"");
  $("note").textContent=compare && !forward && health.all_cns ?
    "All diseases in this index are CNS conditions. Each receives the same adjustment for this drug, so the order stays fixed." :
    compare && forward && !q.cns ? "The BBB rule is off for non-CNS conditions." :
    compare?"Arrows show movement from the original rank. Unknown and conflicting labels add zero." :
    "Paper counts include only links in the retrieved pool. Click a row to inspect the evidence.";
  $("ranked").querySelectorAll("button").forEach(btn=>btn.onclick=()=>{
    selected=btn.dataset.id;
    render();
    $("ranked").querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    if(matchMedia("(max-width:890px)").matches)$("evidence").scrollIntoView({block:"start"});
  });
  const item=visible.find(r=>r.entity.id===selected);
  if(!item){
    $("evidence").innerHTML='<div class="pad"><h2>No linked candidates</h2><p>Check a pair to inspect coverage and eligibility, or try another search.</p></div>';
    return;
  }
  const a=old.get(selected), b=now.get(selected);
  const delta=item.feasibility_adjustment;
  const move=compare?`Rank ${a??">100"} → ${b??">100"}`:`Rank ${b}`;
  const drug=forward?item.entity:q;
  const id=drug.identifiers.drugbank?.[0];
  const metric=result.aggregation==="max"?"Best paper":result.aggregation==="sum"?"Paper sum":"Top mean";
  const max=result.max_raw_score;
  const formula=max>0?`${metric} ${item.raw_score.toFixed(6)} ÷ highest candidate ${max.toFixed(6)} = ${fixed(item.retrieval_score)}.`:"Scaled across candidate scores.";
  $("evidence").innerHTML=`<div class="summary pad">
    <div class="flex"><div class="overline">Evidence &nbsp; / &nbsp; ${move}</div>
    <button id="pivot" class="link">Search this ${forward?"drug":"disease"} →</button></div>
    <h2>${esc(item.entity.name)}</h2>
    <div class="small">${id?esc(id)+" · ":""}${forward?"":esc(drug.name)+" · "}${badge(item)} &nbsp; ${item.evidence_count} linked ${item.evidence_count===1?"paper":"papers"}</div>
    ${b?`<div class="math"><b><small>Retrieval</small>${fixed(item.retrieval_score)}</b><span>${delta<0?"−":"+"}</span>
    <b><small>BBB ${compare?"adjustment":"off"}</small>${fixed(Math.abs(delta))}</b><span>=</span><b><small>Final score</small>${fixed(item.score)}</b></div>`:""}
    <details><summary>How was this ranked?</summary><p>${formula} ${compare?"The CNS rule adds or subtracts "+health.weight+" for a known BBB+ or BBB− label.":"The BBB rule is off."} Scores are relative to this query and can exceed one. Ties use the canonical ID.</p></details></div>
    <div class="papers pad"><div class="flex"><h3>Source papers</h3><div class="segment" role="group" aria-label="Paper selection">${item.evidence.map((_,i)=>`<button data-i="${i}">${i+1}</button>`).join("")}</div></div><article id="excerpt"></article></div>`;
  trigger("pivot",()=>{
    changeDirection(forward?"drug-to-disease":"disease-to-drug",item.entity.name);
    window.scrollTo(0,0);search();
  });
  function showPaper(i) {
    const p=item.evidence[i];
    if(!p)return;
    $("evidence").querySelectorAll(".segment button").forEach(b=>b.setAttribute("aria-pressed",+b.dataset.i===i));
    const pmid=p.document_id.replace("pubmed:","PMID ");
    if (edition) {
      $("excerpt").innerHTML=`${paperLink(p,p.title)}
        <div class="small">${[p.publication_date,"Paper rank "+p.paper_rank,methodName(method)+" "+p.score.toFixed(5)].filter(Boolean).map(esc).join(" · ")}</div>
        <p class="paperHint">The index linked <strong>${esc(q.name)}</strong> and <strong>${esc(item.entity.name)}</strong> to this paper. Open PubMed to check whether the authors studied the pair together or only mentioned them separately.</p>`;
      return;
    }
    const match={both:"Both names appear in this excerpt.",query:"Only the query name appears here.",
      candidate:"Only the candidate name appears here.",neither:"Neither name appears in this excerpt. Inspect the title and indexing terms."};
    $("excerpt").innerHTML=`${paperLink(p,p.title||pmid)}
      <div class="small">${[p.publication_date?.slice(0,4),pmid,p.paper_rank?"Paper rank "+p.paper_rank:"",methodName(method)+" "+p.score.toFixed(5)].filter(Boolean).map(esc).join(" · ")}</div>
      <blockquote>${highlight(p.snippet,[q,item.entity])}</blockquote><div class="small">${match[p.excerpt_match]}</div>`;
  }
  $("evidence").querySelectorAll(".segment button").forEach(b=>b.onclick=()=>showPaper(+b.dataset.i));
  showPaper(0);
}
function modal(html) {
  $("content").innerHTML=html;
  $("modal").showModal();
}
trigger("close",()=>$("modal").close());
trigger("guide",()=>{
  if(!health)return;
  if(!$("screen").hidden) {
    modal(`<div class="overline">Repurposing search</div><h2>From an existing use to a new question</h2>
      <h3>1. Choose a target</h3><p>The numbers count candidates before filtering by indication. Try Stroke, then select Infectious disease to find drugs with an infection-related term in a recorded use.</p>
      <h3>2. Read the evidence</h3><p>We look for repurposing language across the collection, check drug and disease mentions and exclude known approval matches for the target. A missing match can reflect an incomplete mapping. No claim of novelty follows from it.</p>
      <h3>3. Compare</h3><p>Baseline searches for general associations in either direction. Benchmark measures recovery of known pairs. Repurposing needs separate human judgments of each drug, target and paper.</p>`);
    return;
  }
  modal(`<div class="overline">DrugRePurposeIR</div><h2>How to read a result</h2>
    <h3>1. Find papers</h3><p>BM25 matches words. Dense compares the query with PubMedBERT representations of titles and abstracts. Hybrid combines the two rank lists using reciprocal rank fusion with an offset of ${health.rrf}.</p>
    <h3>2. Group evidence</h3><p>Each search considers up to ${health.depth} retrieved papers. A paper must link both entities. ${health.team?"Disease links come from the original search or an exact MeSH heading. Drug links use a catalogue name in the title or abstract.":""} Only ${number(health.eligible)} of ${number(health.drugs)} drugs are eligible as candidates. You can search any catalogue drug in reverse.</p>
    <h3>3. Compare rankings</h3><p>The benchmark uses ${esc(health.aggregation)} aggregation and within-query normalization. The optional blood–brain barrier (BBB) rule shifts CNS scores by ±${health.weight}. Unknown and conflicting labels are neutral. These labels are a ranking heuristic.</p>
    <p class="small">Select “Check a pair” to investigate a missing candidate. A paper can discuss two entities independently or as part of a combination.</p>`);
});
trigger("inspect",()=>{
  const {result,direction,method,compare,forward}=view;
  const target=forward?"drug":"disease";
  modal(`<div class="overline">Pair check · ${methodName(method)}</div>
    <h2>${esc(result.query_entity.name)}</h2>
    <p>Check any ${target} in the catalogue, including one missing from the top ${limit()}.</p>
    <form id="pairForm"><input type="text" required id="pair" aria-label="Candidate name" placeholder="Enter a ${target}" list="candidates" autocomplete="off"><datalist id="candidates"></datalist><button class="primary">Check</button></form>
    <div id="check" role="status"></div>`);
  $("pair").value=result.results.find(r=>r.entity.id===selected)?.entity.name || "";
  $("pair").focus();$("pair").select();
  let version=0;
  $("pair").oninput=async()=>{
    const v=++version;
    const data=await api("/entities?kind="+target+"&q="+encodeURIComponent($("pair").value)).catch(()=>[]);
    if(version===v && $("candidates"))$("candidates").innerHTML=data.map(e=>`<option value="${esc(e.name)}">`).join("");
  };
  $("pairForm").onsubmit=async e=>{
    e.preventDefault();
    const check=$("check"), ticket=++version;
    check.textContent="Checking…";
    try {
      const t=await api("/trace",{query:result.resolved_entity,candidate:canonical($("pair").value.trim(),!forward),direction,method,feasibility:compare,aggregation:result.aggregation,k:limit()});
      if(ticket!==version)return;
      const message={coverage:"No shared paper in this collection.",approval:"The ingredient has no verified approval match in this index.",
        pool:"Shared papers exist but fell outside the retrieved pool.",
        cutoff:"The candidate was ranked below the selected cutoff.",returned:"The pair is in the selected results."};
      const rows=[["Query papers",t.query_papers],["Candidate papers",t.candidate_papers],["Shared in corpus",t.shared],
        ["Shared in retrieved "+number(t.retrieved),t.shared_retrieved],["Eligible",t.eligible?"Yes":"Unknown approval"],
        ["Final rank",t.position??(t.reason==="cutoff"?">100":"—")]];
      check.innerHTML=`<h3>${esc(t.candidate.name)}</h3><p>${message[t.reason]}</p>${rows.map(([k,v])=>`<div class="row"><span>${k}</span><strong>${number(v)}</strong></div>`).join("")}
        ${t.example?`<p class="small">Example from the shared papers</p>${paperLink(t.example,t.example.title)}`:""}`;
    } catch(err){check.textContent=err.message;}
  };
  if($("pair").value)$("pairForm").requestSubmit();
});
let showScreen;
function displayView(name){
  for (const [button, panel] of [["explore","explorer"],["benchmark","study"],["repurpose","screen"]]) {
    $(panel).hidden=name!==button;
    $(button).classList.toggle("current",name===button);
    $(button).setAttribute("aria-pressed",name===button);
  }
  if(name!=="repurpose" && (edition || health?.repurposing))
    history.replaceState(null, "", "?view="+name);
}
trigger("repurpose",()=>{
  displayView("repurpose");
  showScreen();
});
trigger("explore",()=>{
  // On the first switch keep the target in view for a like-for-like comparison.
  if(!$("screen").hidden && !view && $("target").value){
    choose("method","bm25");
    changeDirection("disease-to-drug",$("target").value);
  }
  displayView("explore");
  if(!view && $("query").value.trim())search();
});
trigger("benchmark",()=>{
  displayView("benchmark");
  $("study").innerHTML=`<div class="box pad"><div class="overline">Indication recovery · provisional mappings</div>
    <div class="flex"><h1>Known pairs recovered · baseline</h1>
    <div class="flex"><select id="metric" aria-label="Metric"><option value="recall">Recall</option><option value="mrr">MRR</option><option value="ndcg">nDCG</option></select>
    <select id="cut" aria-label="Cutoff">${study.ks.map(k=>`<option value="${k}" ${k===10?"selected":""}>Top ${k}</option>`).join("")}</select></div></div>
    <p class="small">${study.positives} positive pairs · ${study.negatives} judged negatives · macro average by query · run ${esc(study.run)} · labels ${esc(study.judgments_sha256.slice(0,10))}</p></div>
    <div class="charts" id="charts"></div><div class="charts" id="rollup"></div><div class="charts" id="exploratory"></div>`;
  if(study.aggregation) {
    $("exploratory").innerHTML=["disease-to-drug","drug-to-disease"].map((d,i)=>`<section class="box pad">
      <div class="overline">Exploratory · ${i?"drug queries":"disease queries"}</div>
      <h2>Combining evidence across papers</h2>
      <div class="segline muted"><span>Recall@10</span><strong class="push">Best paper</strong><b>Sum</b></div>
      ${study.aggregation.filter(r=>r.direction===d).map(r=>`<div class="segline"><span>${methodName(r.method)}</span><b>${fixed(r.best_paper)}</b><b>${fixed(r.sum_papers)}</b></div>`).join("")}
      <p class="small">Both settings use the same paper pool and approval filter. These queries also informed the comparison. There is no held-out test set.</p></section>`).join("");
  }
  function draw() {
    const metric=$("metric").value+"@"+$("cut").value;
    const bar=(key,value,color)=>`<div class="segline"><span>${esc(key)}</span><div class="bar"><span style="width:${value*100}%;background:${color}"></span></div><b>${fixed(value)}</b></div>`;
    $("charts").innerHTML=["disease-to-drug","drug-to-disease"].map((d,i)=>`<section class="box pad">
      <div class="overline">${study.sizes[d]} queries · ${esc(metric)}</div><h2>${i===0?"Disease → drugs":"Drug → diseases"}</h2>
      ${Object.entries(study.metrics).map(([m,v])=>bar(methodName(m),v[d][metric],m.includes("+")?"#107464":m==="hybrid"?"#143f57":"#7995a5")).join("")}
      <div class="note">${i===0?"All known positive pairs stay in the denominator for recall, including those lost to the approval filter.":"Only "+health.diseases+" disease candidates are available. Compare early ranks to see which method puts the known disease first."}</div></section>`).join("");
    const entries=Object.entries(study.bbb);
    $("rollup").innerHTML=`<section class="box pad"><div class="overline">BBB labels · forward top 10</div><h2>Who moves into the list?</h2>
      ${entries.map(([m,v])=>`<div class="row"><strong>${methodName(m)}</strong><span>${v.positive} BBB+ · ${v.negative} BBB− · ${v.neutral} neutral</span></div>`).join("")}
      <p class="small">Counts are returned positions. The adjustment uses these same labels, so this comparison measures a change in composition.</p></section>
      <section class="box pad"><div class="overline">Forward eligibility</div><h2>Where coverage is lost</h2>
      ${Object.entries(study.coverage).map(([k,v])=>`<div class="row"><span>${esc(k)}</span><strong>${v}</strong></div>`).join("")}
      <p class="small">Open the explorer and check an individual pair to see its path.</p></section>`;
  }
  $("cut").onchange=$("metric").onchange=draw;
  draw();
});
async function init(){
  try {
    if(edition) $("corpus").textContent="Opening saved search results…";
    health=await api("/health");
    const label=edition?"Saved study · "+health.run:health.demo?"Synthetic demo":health.team?"Neurology":"Literature";
    $("corpus").textContent=`${label} · ${number(health.documents)} papers · ${health.diseases} diseases · ${number(health.drugs)} drugs`;
    $("snapshot").textContent="INDEX "+health.index_hash.slice(0,10);
    $("method").querySelectorAll("[disabled]").forEach(b=>{
      b.disabled=!health.dense;
      if(!health.dense)b.title="Build the matching dense index to enable this method.";
    });
    $("aggregation").value=health.aggregation;
    if(health.dense)choose("method","hybrid");
    const items=await api("/entities?kind=disease&limit=100");
    diseases=items;
    const first=items.find(e=>e.id==="disease:migraine")||items[0];
    const link=new URLSearchParams(location.search);
    const hasScreen=edition || health.repurposing;
    if(hasScreen){
      showScreen=repurposingView(health,edition,esc);
      $("repurpose").hidden=false;
      $("explore").textContent="Baseline";
    }
    if(edition || health.repurposing) {
      if(["bm25","hybrid","dense"].includes(link.get("method")))choose("method",link.get("method"));
      if(["5","10","20"].includes(link.get("k")))$("depth").value=link.get("k");
      if(["max","sum","top-mean"].includes(link.get("combine")))$("aggregation").value=link.get("combine");
      $("compare").checked=link.get("bbb")==="1";
    }
    changeDirection(hasScreen && link.has("drug")?"drug-to-disease":"disease-to-drug",
      (hasScreen && (link.get("drug") || link.get("disease"))) || first?.name);
    // Existing links and bookmarked examples still open their original search.
    const legacy=["drug","disease","method","k","select","bbb","combine"].some(k=>link.has(k));
    if(hasScreen && (link.get("view")==="repurposing" || (!legacy && !link.has("view")))){
      $("repurpose").click();
    } else if(first) {
      const initialSearch=search();
      if(hasScreen) {
        await initialSearch;
        const target=link.get("select");
        if(target && view) {
          selected=view.result.results.find(r=>r.entity.name===target)?.entity.id;
          render();
        }
      }
    }
    study=await api("/study").catch(()=>null);
    $("benchmark").disabled=!study;
    if(study && link.get("view")==="benchmark")$("benchmark").click();
    if(!study)$("benchmark").title="No evaluation matching this index and label set.";
  } catch {
    setStatus(edition?"Could not load the saved study. Refresh this page or open the benchmark replay in the footer.":"The local index is unavailable. Check the server and reload this page.",true);
  }
}
init();
