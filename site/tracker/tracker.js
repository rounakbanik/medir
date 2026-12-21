"use strict";
const byId = id => document.getElementById(id);
const sectionLinks = [...document.querySelectorAll("nav a")];
function showSection() {
  const active = sectionLinks.find(link=>link.hash===location.hash) || sectionLinks[0];
  for (const link of sectionLinks) {
    byId(link.hash.slice(1)).hidden = link !== active;
    if (link===active) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
  document.title = active.firstChild.textContent.trim() + " · DrugRePurposeIR";
  window.scrollTo(0,0);
}

window.addEventListener("hashchange",showSection);
showSection();
