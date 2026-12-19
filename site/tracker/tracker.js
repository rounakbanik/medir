"use strict";
const byId = id => document.getElementById(id);
const tasks = JSON.parse(byId("work").textContent);
const sectionLinks = [...document.querySelectorAll("nav a")];
const categories = {C:"Code and data", F:"Frontend", R:"Report", V:"Video", S:"Submission"};
const key = "medir.tracker.neuro-v1.drafts";
let edits = {};
let stored = true;
try {
  const previous = JSON.parse(localStorage.getItem(key) || "{}");
  // When a teammate publishes a matching change, discard the now redundant draft.
  for (const {id, done} of tasks) {
    if (typeof previous?.[id] === "boolean" && previous[id] !== done) edits[id] = previous[id];
  }
} catch { stored = false; }
function save() {
  try { localStorage.setItem(key, JSON.stringify(edits)); }
  catch { stored = false; }
}
save();
const isDone = t => edits[t.id] ?? t.done;
const section = t => t.id[0];
const groupTasks = group => tasks.filter(t => section(t) === group);
const label = (group) => group === "C" ? "Code" : categories[group];
const format = n => n.toLocaleString("en-US",{maximumFractionDigits:2}) + "%";
const make = (tag, text="", cls="") => {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
};

function progress() {
  let overall = 0;
  byId("bars").replaceChildren();
  for (const group of ["C","F","R","V"]) {
    const percent = 100 - groupTasks(group).reduce((v,t) => v+(isDone(t)?0:t.weight),0);
    overall += percent/4;
    const line = make("a");
    line.href = "#tasks";
    line.dataset.group = group;
    const bar = make("progress");
    bar.max = 100;
    bar.value = percent;
    bar.setAttribute("aria-label",categories[group]);
    line.append(make("span",label(group)),bar,make("strong",format(percent)));
    byId("bars").append(line);
  }
  const pending = Object.entries(edits);
  const remaining = tasks.filter(t=>!isDone(t)).length;
  byId("overall").textContent = byId("taskProgress").textContent = format(overall);
  byId("left").textContent = remaining;
  byId("edition").textContent = (pending.length ? "Your draft" : "Shared estimate") +
    " · " + remaining + " tasks left, including upload";
  byId("draft").textContent = pending.length ?
    pending.length + (pending.length===1?" unshared change":" unshared changes") +
      (stored?" in this browser":" in this tab only") : "Showing the team’s published checklist";
  byId("pending").hidden = !pending.length;
  byId("pending").textContent = pending.map(([id,done]) => (done?"Complete ":"Reopen ")+id).join("   ·   ");
}

function createTask(t) {
  const row = make("article","","task");
  row.id = "task-" + t.id;
  const box = make("input");
  box.id = t.id;
  box.type = "checkbox";
  box.checked = isDone(t);
  const body = make("div");
  const top = make("div","","taskHead");
  const title = make("label",t.title);
  title.htmlFor = box.id;
  const local = make("span","Draft","local");
  local.hidden = !(t.id in edits);
  top.append(make("span",t.id,"key"),title,local,make("span",t.owner,"owner"));
  const link = make("a",t.linkText + (t.href.startsWith("#")?" →":" ↗"));
  link.href = t.href;
  if (!t.href.startsWith("#")) { link.target="_blank"; link.rel="noopener"; }
  body.append(top, make("p",t.detail),link);
  row.append(box,body);
  box.onchange=()=>{
    if (box.checked === t.done) delete edits[t.id];
    else edits[t.id] = box.checked;
    local.hidden = !(t.id in edits);
    save(); progress(); filterTasks();
  };
  return row;
}
function filterTasks() {
  let count = 0;
  for (const group of Object.keys(categories)) {
    let visible = 0;
    const subset = groupTasks(group);
    for (const t of subset) {
      const hide = (byId("group").value && byId("group").value !== group) ||
        (byId("owner").value && byId("owner").value !== t.owner) ||
        (byId("openOnly").checked && isDone(t));
      byId("task-"+t.id).hidden = !!hide;
      if (!hide) visible++;
    }
    byId("group-"+group).hidden = !visible;
    byId("count-"+group).textContent = subset.filter(isDone).length+" / "+subset.length+" done";
    count += visible;
  }
  byId("shown").textContent = count ? count+" shown" : "No matches. Clear filters to see all tasks.";
}
function setGroup(value="") {
  byId("group").value=value;
  byId("owner").value="";
  byId("openOnly").checked=false;
  filterTasks();
}
function showSection() {
  const active = sectionLinks.find(link=>link.hash===location.hash) || sectionLinks[0];
  for (const link of sectionLinks) {
    byId(link.hash.slice(1)).hidden = link !== active;
    if (link===active) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
  document.title = active.firstChild.textContent.trim() + " · DrugRePurposeIR tracker";
  window.scrollTo(0,0);
}

for (const owner of new Set(tasks.map(t=>t.owner))) byId("owner").add(new Option(owner,owner));
for (const [group,name] of Object.entries(categories)) {
  const wrap = make("div");
  wrap.id = "group-"+group;
  const header = make("div","","line head");
  const count = make("span","","small");
  count.id = "count-"+group;
  header.append(make("h2",name),count);
  wrap.append(header,...groupTasks(group).map(createTask));
  byId("list").append(wrap);
}
for (const id of ["group","owner","openOnly"]) byId(id).onchange=filterTasks;
byId("reset").onclick=()=>setGroup();
document.addEventListener("click",event=>{
  const a=event.target.closest('a[href="#tasks"]');
  if (a) setGroup(a.dataset.group || "");
});
window.addEventListener("hashchange",showSection);
progress(); filterTasks(); showSection();
