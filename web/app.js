(() => {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const state = { catalog: [], saved: new Set(), compare: new Set(), savedOnly: false };
  const storageKey = "devpilot:saved:v1";
  const taskLabels = {
    debugging:"Debugging",architecture:"Architecture", "code-generation":"Code generation",
    review:"Code review",learning:"Learning",testing:"Testing",refactoring:"Refactoring",
    research:"Research",documentation:"Documentation","ui-generation":"UI generation",
    frontend:"Frontend",prototyping:"Prototyping",completion:"Code completion"
  };
  const safeLoad = () => {
    try {
      const parsed = JSON.parse(localStorage.getItem(storageKey) || "[]");
      if (Array.isArray(parsed)) state.saved = new Set(parsed.filter(x => typeof x === "string"));
    } catch { state.saved = new Set(); }
  };
  const persist = () => {
    try { localStorage.setItem(storageKey, JSON.stringify([...state.saved])); }
    catch { /* Saving is optional; the directory remains usable in private browsing. */ }
  };
  const normalise = (value) => String(value || "").trim().toLowerCase().replace(/\.js\b/g, "js");
  const tokenise = (value) => normalise(value).match(/[a-z0-9+#.-]+/g) || [];
  const score = (tool, query, task, language, framework) => {
    let points = 0;
    const reasons = [];
    if (task && tool.tasks.includes(task)) { points += 5; reasons.push("Matches " + (taskLabels[task] || task)); }
    if (language && tool.languages.includes(language)) { points += 3; reasons.push("Supports " + language); }
    if (framework && tool.frameworks.includes(framework)) { points += 3; reasons.push("Relevant to " + framework); }
    const haystack = tokenise([tool.name,tool.provider,tool.description,...tool.tasks,...tool.languages,...tool.frameworks,...tool.strengths].join(" "));
    const overlap = [...new Set(tokenise(query).filter(token => haystack.includes(token)))];
    if (overlap.length) { points += Math.min(4, overlap.length); reasons.push("Query match: " + overlap.slice(0,4).join(", ")); }
    return { points, reasons };
  };
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
  const label = (value) => taskLabels[value] || value.replace(/-/g," ");
  const matchesFilters = (tool, query, task, language, framework) => {
    if (task && !tool.tasks.includes(task)) return false;
    if (language && !tool.languages.includes(language)) return false;
    if (framework && !tool.frameworks.includes(framework)) return false;
    const queryTokens = [...new Set(tokenise(query))];
    if (queryTokens.length) {
      const metadata = new Set(tokenise([tool.name,tool.provider,tool.description,...tool.tasks,...tool.languages,...tool.frameworks,...tool.strengths].join(" ")));
      if (!queryTokens.some(token => metadata.has(token))) return false;
    }
    return true;
  };
  const card = (tool, match) => {
    const initial = escapeHtml(tool.name.slice(0,1).toUpperCase());
    const tags = [...tool.tasks.slice(0,2), ...tool.strengths.slice(0,1)].map(item => '<span class="tag">'+escapeHtml(label(item))+'</span>').join("");
    const reasons = match.reasons.length ? '<p class="match-reasons">'+match.reasons.map(escapeHtml).join(" · ")+'</p>' : '<p class="match-reasons">Catalog entry · explore official details</p>';
    const saved = state.saved.has(tool.id);
    const checked = state.compare.has(tool.id);
    return '<article class="tool-card"><div class="card-top"><div class="provider-mark" aria-hidden="true">'+initial+'</div><div class="card-actions"><button class="icon-button '+(saved?'active':'')+'" data-save="'+escapeHtml(tool.id)+'" aria-label="'+(saved?'Remove from saved':'Save')+' '+escapeHtml(tool.name)+'" aria-pressed="'+saved+'">'+(saved?'♥':'♡')+'</button></div></div><h3>'+escapeHtml(tool.name)+'</h3><div class="provider">'+escapeHtml(tool.provider)+' · '+escapeHtml(tool.access)+'</div><p class="tool-description">'+escapeHtml(tool.description)+'</p><div class="tag-row">'+tags+'</div>'+reasons+'<div class="card-bottom"><label class="compare-check"><input type="checkbox" data-compare="'+escapeHtml(tool.id)+'" '+(checked?'checked':'')+'> Compare</label><a class="official-link" href="'+escapeHtml(tool.url)+'" target="_blank" rel="noopener noreferrer">Official site ↗</a></div></article>';
  };
  const render = () => {
    const query = $("#query").value;
    const task = $("#task").value;
    const language = normalise($("#language").value);
    const framework = $("#framework").value;
    let results = state.catalog.filter(tool => matchesFilters(tool,query,task,language,framework)).map(tool => ({tool,...score(tool,query,task,language,framework)}));
    if (state.savedOnly) results = results.filter(item => state.saved.has(item.tool.id));
    if ($("#sort").value === "name") results.sort((a,b) => a.tool.name.localeCompare(b.tool.name));
    else results.sort((a,b) => b.points-a.points || a.tool.name.localeCompare(b.tool.name));
    $("#catalog-count").textContent = String(state.catalog.length).padStart(2,"0");
    $("#saved-count").textContent = state.saved.size;
    $("#saved-toggle").setAttribute("aria-pressed",String(state.savedOnly));
    $("#results-summary").textContent = results.length+" matching "+(results.length===1?"tool":"tools")+(state.savedOnly?" in your saved list":"");
    $("#results").innerHTML = results.map(item => card(item.tool,item)).join("");
    $("#empty-state").hidden = results.length !== 0;
    $("#results").hidden = results.length === 0;
    $("#compare-count").textContent = String(state.compare.size);
    $("#compare-tray").hidden = state.compare.size === 0;
  };
  const updateCompare = () => {
    const selected = state.catalog.filter(tool => state.compare.has(tool.id));
    const host = $("#compare-content");
    if (!selected.length) { host.innerHTML = '<p class="compare-empty">Select up to three tools from the directory to compare their focus, strengths, and access model.</p>'; return; }
    const rows = [
      ["Provider",tool=>tool.provider],
      ["Best for",tool=>tool.tasks.map(label).join(", ")],
      ["Languages",tool=>tool.languages.join(", ")],
      ["Frameworks",tool=>tool.frameworks.join(", ")],
      ["Strengths",tool=>tool.strengths.join(", ")],
      ["Access",tool=>tool.access],
      ["Pricing model",tool=>tool.pricing],
      ["Notes",tool=>tool.notes || "—"]
    ];
    host.innerHTML = '<table class="compare-table"><thead><tr><th>Attribute</th>'+selected.map(tool=>'<th>'+escapeHtml(tool.name)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(([name,get])=>'<tr><td>'+escapeHtml(name)+'</td>'+selected.map(tool=>'<td>'+escapeHtml(get(tool))+'</td>').join("")+'</tr>').join("")+'</tbody></table>';
  };
  const reset = () => { $("#query").value="";$("#task").value="";$("#language").value="";$("#framework").value="";state.savedOnly=false;render(); };
  document.addEventListener("click", event => {
    const saveButton = event.target.closest("[data-save]");
    if (saveButton) { const id=saveButton.dataset.save;state.saved.has(id)?state.saved.delete(id):state.saved.add(id);persist();render();return; }
    if (event.target.closest("#clear-filters") || event.target.closest("#empty-reset")) reset();
    if (event.target.closest("#saved-toggle")) { state.savedOnly=!state.savedOnly;render(); }
    if (event.target.closest("#close-compare")) $("#compare-dialog").close();
    if (event.target.closest("#open-compare")) { updateCompare(); $("#compare-dialog").showModal(); }
    if (event.target.closest("#clear-compare")) { state.compare.clear(); updateCompare(); render(); }
  });
  document.addEventListener("change", event => {
    if (event.target.matches("#task,#language,#framework,#sort")) render();
    if (event.target.matches("[data-compare]")) {
      const id=event.target.dataset.compare;
      if (event.target.checked && state.compare.size>=3) { event.target.checked=false;$("#results-summary").textContent="Compare up to three tools at a time.";return; }
      event.target.checked?state.compare.add(id):state.compare.delete(id);
      updateCompare();
      render();
    }
  });
  $("#query").addEventListener("input",render);
  $("#query").addEventListener("keydown",event=>{if(event.key==="Enter"){$("#results").scrollIntoView({behavior:"smooth",block:"start"});}});
  safeLoad();
  fetch("catalog.json").then(response=>{if(!response.ok)throw new Error("Catalog request failed");return response.json();}).then(data=>{
    if(!Array.isArray(data))throw new Error("Catalog format is invalid");
    state.catalog=data.filter(item=>item&&typeof item.id==="string"&&typeof item.name==="string"&&typeof item.url==="string"&&/^https:\/\//.test(item.url));
    render();
  }).catch(()=>{
    $("#results-summary").textContent="The directory data could not be loaded.";
    $("#results").innerHTML='<div class="empty-state"><h3>Unable to load the catalog</h3><p>Open this page through a local web server or a static hosting URL. The browser cannot fetch catalog.json when opened directly as a file.</p></div>';
  });
})();
