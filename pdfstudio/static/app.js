/* PDF Studio front end: tool grid, upload, option forms and the visual editors. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const h = (tag, attrs = {}, ...children) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") {
      for (const [prop, val] of Object.entries(v)) prop.startsWith("--") ? el.style.setProperty(prop, val) : (el.style[prop] = val);
    }
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c.nodeType ? c : String(c));
  return el;
};
const svg = (paths) => `<svg viewBox="0 0 24 24">${paths}</svg>`;

/* ---------- icons ---------- */
const ICONS = {
  file: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5"/>',
  word: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5"/><path d="m8 12 1.5 5 2.5-4 2.5 4 1.5-5"/>',
  excel: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5"/><path d="m9 12 6 6m0-6-6 6"/>',
  ppt: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5"/><path d="M10 18v-6h2.5a2 2 0 0 1 0 4H10"/>',
  office: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  archive: '<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/>',
  markdown: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 15V9l3 3 3-3v6M17 9v6m-2-2 2 2 2-2"/>',
  merge: '<path d="M8 3v5a4 4 0 0 0 4 4h0a4 4 0 0 1 4 4v5M16 3v5a4 4 0 0 1-4 4"/><path d="m5 18 3 3 3-3"/>',
  split: '<path d="M12 3v7l-6 6v5M12 10l6 6v5"/><path d="m9 6 3-3 3 3"/>',
  compress: '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/>',
  extract: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h5"/><path d="M14 3v5h5v4M15 19h6m-3-3 3 3-3 3"/>',
  repair: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4L15 12l-3-3z"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  form: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h4"/>',
  stamp: '<path d="M5 21h14M6 17h12v-3a2 2 0 0 0-2-2h-2l-1-4a2 2 0 1 0-2 0l-1 4H8a2 2 0 0 0-2 2z"/>',
  numbers: '<path d="M4 6h2v6M4 12h4M14 6h4a2 2 0 0 1 0 4h-2a2 2 0 0 0-2 2v2h6M4 18h16"/>',
  rotate: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
  crop: '<path d="M6 2v14a2 2 0 0 0 2 2h14M18 22V8a2 2 0 0 0-2-2H2"/>',
  sign: '<path d="M3 17c3-1 4-8 6-8s0 7 2 7 3-4 4-4 1 3 3 3 3-1 3-1M3 21h18"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  unlock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>',
  redact: '<rect x="3" y="5" width="18" height="4" rx="1" fill="currentColor"/><path d="M3 13h10M3 17h14"/><rect x="14" y="11" width="7" height="4" rx="1" fill="currentColor"/>',
  compare: '<rect x="3" y="4" width="7" height="16" rx="1"/><rect x="14" y="4" width="7" height="16" rx="1"/><path d="M10 9h4M10 15h4"/>',
  ocr: '<path d="M3 7V4h3M21 7V4h-3M3 17v3h3M21 17v3h-3M7 9h10M7 12h10M7 15h6"/>',
  scan: '<rect x="6" y="2" width="12" height="20" rx="2"/><path d="M11 18h2"/><path d="M9 8h6v5H9z"/>',
  sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
  translate: '<path d="M4 5h8M8 3v2m3 0c-1 4-4 7-7 8m2-5c1 2 3 4 6 5"/><path d="m12 21 4-9 4 9m-6.5-3h5"/>',
  resize: '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>',
  // editor tools
  select: '<path d="m4 4 7 16 2-7 7-2z"/>',
  text: '<path d="M4 7V4h16v3M9 20h6M12 4v16"/>',
  textedit: '<path d="M4 7V4h10v3M9 20h3M9 4v16"/><path d="M14 20h6M17 11l3 3-5 5h-3v-3z"/>',
  rect: '<rect x="4" y="5" width="16" height="14" rx="1"/>',
  ellipse: '<ellipse cx="12" cy="12" rx="9" ry="7"/>',
  line: '<path d="M5 19 19 5"/>',
  draw: '<path d="M3 17c3-4 5-11 8-11s-1 12 2 12 4-6 8-6"/>',
  highlight: '<path d="m9 11-6 6v3h9l3-3M22 12l-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4"/>',
  whiteout: '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 12h10" stroke-dasharray="2 2"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  checkbox: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="m8 12 3 3 5-6"/>',
  textfield: '<rect x="2" y="7" width="20" height="10" rx="2"/><path d="M6 10v4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  grip: '<circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/>',
  rotl: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  download: '<path d="M12 4v12m0 0-4-4m4 4 4-4M4 20h16"/>',
};
const icon = (name) => svg(ICONS[name] || ICONS.file);
const CAT_COLOR = { convert: "var(--c-convert)", organize: "var(--c-organize)", edit: "var(--c-edit)",
                    security: "var(--c-security)", ai: "var(--c-ai)", image: "var(--c-image)" };

/* ---------- state ---------- */
const S = { tools: [], categories: [], caps: {}, tool: null, files: [], filter: "all", editor: null };
const inspectCache = new WeakMap(); // File -> Promise<{token, pages}>

function toast(msg, ms = 3500) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), ms);
}
const fmtSize = (n) => n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1048576).toFixed(1)} MB`;
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(url, opts) {
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({ error: `Server error (${r.status})` }));
  if (!r.ok || data.error) throw new Error(data.error || `Server error (${r.status})`);
  return data;
}

function inspect(file) {
  if (!inspectCache.has(file)) {
    const fd = new FormData();
    fd.append("file", file);
    const p = api("/api/inspect", { method: "POST", body: fd });
    p.catch(() => inspectCache.delete(file));
    inspectCache.set(file, p);
  }
  return inspectCache.get(file);
}
const pageUrl = (token, i, w = 300) => `/api/page/${token}/${i}?w=${w}`;

/* ---------- theme ---------- */
(function theme() {
  let saved = null;
  try { saved = localStorage.getItem("theme"); } catch (e) { /* storage unavailable */ }
  if (saved) document.documentElement.dataset.theme = saved;
  $("#theme-btn").onclick = () => {
    const dark = document.documentElement.dataset.theme === "dark" ||
      (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", document.documentElement.dataset.theme); } catch (e) { /* ignore */ }
  };
})();

/* ---------- home ---------- */
function renderHome() {
  const q = $("#search").value.trim().toLowerCase();
  const filters = $("#filters");
  filters.replaceChildren(
    ...[["all", "All"], ...S.categories].map(([id, label]) =>
      h("button", { class: S.filter === id ? "active" : "", onclick: () => { S.filter = id; renderHome(); } }, label)));
  const grid = $("#grid");
  grid.replaceChildren();
  for (const [cat, label] of S.categories) {
    if (S.filter !== "all" && S.filter !== cat) continue;
    const tools = S.tools.filter((t) => t.category === cat &&
      (!q || (t.name + " " + t.description).toLowerCase().includes(q)));
    if (!tools.length) continue;
    if (S.filter === "all") grid.append(h("h2", { class: "section-title" }, label));
    for (const t of tools) {
      grid.append(h("a", { class: "card", href: `#/${t.id}`, style: { "--cat": CAT_COLOR[t.category] } },
        h("span", { class: "tool-icon", html: icon(t.icon) }),
        h("h3", {}, t.name),
        h("p", {}, t.description)));
    }
  }
  if (!grid.children.length) grid.append(h("p", { class: "foot" }, "No tools match your search."));
  const caps = Object.entries(S.caps).map(([k, ok]) =>
    `<span class="badge ${ok ? "ok" : "missing"}">${ok ? "✓" : "✗"} ${k === "Claude" ? "Claude API key" : k}</span>`).join(" ");
  $("#capabilities").innerHTML = `Optional helpers: ${caps}`;
}

/* ---------- routing ---------- */
function route() {
  const id = location.hash.replace(/^#\/?/, "");
  const t = S.tools.find((x) => x.id === id);
  if (t) openTool(t);
  else {
    S.tool = null;
    $("#tool").hidden = true;
    $("#home").hidden = false;
    document.title = "PDF Studio";
    renderHome();
  }
  scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
$$("[data-home]").forEach((el) => (el.onclick = (e) => { e.preventDefault(); location.hash = ""; }));
$("#search").addEventListener("input", () => {
  if (S.tool) location.hash = "";
  renderHome();
});

/* ---------- tool page ---------- */
function openTool(t) {
  S.tool = t;
  S.files = [];
  S.editor = null;
  document.title = `${t.name} - PDF Studio`;
  $("#home").hidden = true;
  $("#tool").hidden = false;
  $("#tool").style.setProperty("--cat", CAT_COLOR[t.category]);
  $("#tool-icon").innerHTML = icon(t.icon);
  $("#tool-name").textContent = t.name;
  $("#tool-desc").textContent = t.description;
  const needs = $("#tool-needs");
  if (t.needs) {
    const key = t.needs.startsWith("Claude") ? "Claude" : t.needs.split(",")[0].split(" ")[0];
    const ok = S.caps[key];
    needs.hidden = false;
    needs.innerHTML = `Uses <b>${esc(t.needs)}</b> ` + (ok === undefined ? "" :
      ok ? '<span class="badge ok">✓ available</span>' :
        `<span class="badge missing">✗ not found</span>${key === "Claude" ? ' - add your key in <a href="#" id="open-settings">Settings</a>' : ""}`);
    const os = $("#open-settings");
    if (os) os.onclick = (e) => { e.preventDefault(); openSettings(); };
  } else needs.hidden = true;

  const input = $("#file-input");
  input.accept = t.accept || "";
  input.multiple = t.multiple;
  input.value = "";
  const exts = (t.accept || "").split(",").filter(Boolean);
  const kind = t.accept === ".pdf" ? "PDF" : exts.every((e) => /jpe?g|png|gif|bmp|tiff?|webp|heic/.test(e)) ? "image" :
    t.accept.includes(".docx") ? "Office" : t.accept.includes(".html") ? "HTML" : "";
  $("#drop-label").textContent = `Select ${kind} file${t.multiple ? "s" : ""}`.replace("  ", " ");
  $("#dropzone").hidden = !t.accept;
  $("#dropzone").classList.remove("compact");
  $("#result").hidden = true;
  $("#result").replaceChildren();
  $("#run-label").textContent = t.name;
  renderOptions();
  renderFiles();
  renderEditor();
}

/* ---------- files ---------- */
function addFiles(list) {
  const t = S.tool;
  if (!t) return;
  const accepted = [...list].filter((f) => {
    if (!t.accept) return false;
    const ext = "." + f.name.split(".").pop().toLowerCase();
    return t.accept.split(",").includes(ext) || (t.accept.includes(".jpg") && f.type.startsWith("image/"));
  });
  if (accepted.length < list.length) toast(`Skipped ${list.length - accepted.length} file(s) of the wrong type.`);
  if (!accepted.length) return;
  S.files = t.multiple ? S.files.concat(accepted) : [accepted[0]];
  $("#result").hidden = true;
  renderFiles();
  renderEditor();
}

const input = $("#file-input");
input.addEventListener("change", () => { addFiles(input.files); input.value = ""; });
const dz = $("#dropzone");
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, () => dz.classList.remove("over")));
dz.addEventListener("drop", (e) => { e.preventDefault(); addFiles(e.dataTransfer.files); });
// Dropping anywhere on the tool page works too.
document.addEventListener("dragover", (e) => { if (S.tool && e.dataTransfer.types.includes("Files")) e.preventDefault(); });
document.addEventListener("drop", (e) => {
  if (S.tool && e.dataTransfer.files.length && !dz.contains(e.target)) { e.preventDefault(); addFiles(e.dataTransfer.files); }
});

function renderFiles() {
  const ul = $("#file-list");
  ul.replaceChildren();
  let dragIdx = null;
  S.files.forEach((f, i) => {
    const li = h("li", { draggable: S.files.length > 1 },
      S.files.length > 1 ? h("span", { class: "grip", html: icon("grip"), title: "Drag to reorder" }) : null,
      h("span", { class: "fname", title: f.name }, f.name),
      h("span", { class: "fsize" }, fmtSize(f.size)),
      h("button", { type: "button", title: "Remove", html: icon("x"),
        onclick: () => { S.files.splice(i, 1); renderFiles(); renderEditor(); } }));
    li.addEventListener("dragstart", () => { dragIdx = i; li.classList.add("dragging"); });
    li.addEventListener("dragend", () => li.classList.remove("dragging"));
    li.addEventListener("dragover", (e) => e.preventDefault());
    li.addEventListener("drop", (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (dragIdx === null || dragIdx === i) return;
      const [m] = S.files.splice(dragIdx, 1);
      S.files.splice(i, 0, m);
      renderFiles();
      renderEditor();
    });
    ul.append(li);
  });
  if (S.files.length) $("#dropzone").classList.add("compact");
  else $("#dropzone").classList.remove("compact");
  if (S.tool) $("#drop-label").textContent = S.files.length ? (S.tool.multiple ? "Add more files" : "Choose another file") :
    $("#drop-label").textContent.replace(/^Add more files|^Choose another file/, "Select file");
  updateRunState();
}

function updateRunState() {
  const t = S.tool;
  if (!t) return;
  const scanCount = S.editor?.scanFiles?.length || 0;
  const n = S.files.length + scanCount;
  let ok = n >= t.min_files;
  if (t.id === "html-to-pdf") ok = n > 0 || !!$("#options [name=url]")?.value.trim();
  $("#run-btn").disabled = !ok;
}

/* ---------- options ---------- */
function renderOptions() {
  const form = $("#options");
  form.replaceChildren();
  for (const o of S.tool.options) {
    let control;
    const id = `opt-${o.name}`;
    if (o.kind === "checkbox") {
      control = h("label", { class: "check" }, h("input", { type: "checkbox", name: o.name, id, checked: !!o.default }), h("span", {}, o.label));
    } else if (o.kind === "multicheck") {
      control = h("div", { class: "field" }, h("span", {}, o.label),
        h("div", { class: "multicheck" }, o.choices.map(([v, l]) =>
          h("label", { class: "check" }, h("input", { type: "checkbox", name: o.name, value: v, checked: (o.default || []).includes(v) }), h("span", {}, l)))));
    } else {
      let el;
      if (o.kind === "select") {
        el = h("select", { name: o.name, id }, o.choices.map(([v, l]) => h("option", { value: v, selected: String(v) === String(o.default) }, l)));
      } else if (o.kind === "textarea") {
        el = h("textarea", { name: o.name, id, placeholder: o.placeholder || "" }, o.default || "");
      } else if (o.kind === "file") {
        el = h("input", { type: "file", name: o.name, id, accept: o.accept || "" });
      } else {
        el = h("input", { type: o.kind, name: o.name, id, value: o.default ?? "", placeholder: o.placeholder || "", min: o.min });
      }
      control = h("label", { class: "field", for: id }, h("span", {}, o.label), el, o.help ? h("small", {}, o.help) : null);
    }
    control.dataset.opt = o.name;
    form.append(control);
  }
  form.oninput = form.onchange = (e) => {
    applyShowIf();
    updateRunState();
    if (S.editor?.onOption) S.editor.onOption(e);
  };
  form.onsubmit = (e) => e.preventDefault();
  applyShowIf();
}

function optValue(name) {
  const els = $$(`#options [name="${name}"]`);
  if (!els.length) return undefined;
  if (els[0].type === "checkbox" && els.length === 1) return els[0].checked;
  if (els[0].type === "checkbox") return els.filter((e) => e.checked).map((e) => e.value);
  return els[0].value;
}
function setOpt(name, value) {
  const el = $(`#options [name="${name}"]`);
  if (!el) return;
  if (el.type === "checkbox") el.checked = !!value;
  else el.value = value;
  applyShowIf();
}

function applyShowIf() {
  for (const o of S.tool.options) {
    if (!o.show_if) continue;
    const visible = Object.entries(o.show_if).every(([k, vals]) => vals.map(String).includes(String(optValue(k))));
    $(`#options [data-opt="${o.name}"]`).hidden = !visible;
  }
}

/* ---------- run ---------- */
$("#run-btn").addEventListener("click", async () => {
  const t = S.tool;
  const btn = $("#run-btn");
  const fd = new FormData();
  try {
    if (S.editor?.usesInspect) {
      for (const f of S.files) fd.append("uploaded", (await inspect(f)).token);
    } else {
      for (const f of S.files) fd.append("files", f);
    }
    for (const o of t.options) {
      if ($(`#options [data-opt="${o.name}"]`)?.hidden) continue;
      const v = optValue(o.name);
      if (o.kind === "file") {
        const f = $(`#options [name="${o.name}"]`).files[0];
        if (f) fd.append(o.name, f);
      } else if (Array.isArray(v)) v.forEach((x) => fd.append(o.name, x));
      else if (v !== undefined) fd.append(o.name, typeof v === "boolean" ? String(v) : v);
    }
    if (S.editor?.payload) {
      const extra = S.editor.payload();
      for (const [k, v] of Object.entries(extra)) fd.set(k, typeof v === "string" ? v : JSON.stringify(v));
    }
  } catch (e) {
    return showError(e.message);
  }
  btn.disabled = true;
  btn.classList.add("busy");
  $("#run-label").textContent = "Working…";
  btn.querySelector("svg").innerHTML = '<path d="M12 3a9 9 0 1 0 9 9"/>';
  try {
    const res = await api(`/api/run/${t.id}`, { method: "POST", body: fd });
    showResult(res);
  } catch (e) {
    showError(e.message);
  } finally {
    btn.classList.remove("busy");
    btn.querySelector("svg").innerHTML = '<path d="M5 12h14m-6-6 6 6-6 6"/>';
    $("#run-label").textContent = t.name;
    updateRunState();
  }
});

function showError(msg) {
  const r = $("#result");
  r.hidden = false;
  r.className = "result error";
  r.replaceChildren(h("h4", {}, "Couldn't finish"), h("p", { class: "msg" }, msg));
}

function showResult(res) {
  const r = $("#result");
  r.hidden = false;
  r.className = "result";
  const heading = !res.files.length ? "Done" : res.files.length > 1 ? "Done! Your files are ready" : "Done! Your file is ready";
  r.replaceChildren(h("h4", {}, heading));
  if (res.message) r.append(h("p", { class: "msg" }, res.message));
  for (const f of res.files) {
    const viewable = /\.(pdf|png|jpe?g|webp|gif|txt|md)$/i.test(f.name);
    r.append(h("div", { style: { display: "flex", gap: "6px" } },
      h("a", { class: "dl", href: f.url, download: f.name, style: { flex: 1 } },
        h("span", { html: icon("download") }), h("span", { class: "fname" }, f.name), h("small", {}, fmtSize(f.size))),
      viewable ? h("a", { class: "dl", href: f.url + "?inline=1", target: "_blank", title: "Open in a new tab" }, "Open") : null));
  }
  // Text/markdown/HTML output goes in the main column where there's room to read it.
  $("#text-out")?.remove();
  if (res.text || res.html) {
    const box = h("div", { class: "text-out", id: "text-out" });
    if (res.html) box.innerHTML = res.html;
    else box.innerHTML = /^(#|- |\* |\d+\. )/m.test(res.text) ? markdown(res.text) : `<pre>${esc(res.text)}</pre>`;
    $("#editor").before(box);
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  r.append(h("button", { type: "button", class: "secondary", onclick: () => { $("#text-out")?.remove(); openTool(S.tool); } }, "Start over"));
}

/* tiny markdown renderer for summaries (headings, lists, bold/italic, code, tables, paragraphs) */
function markdown(md) {
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|\W)[*_](.+?)[*_](?=\W|$)/g, "$1<i>$2</i>").replace(/`(.+?)`/g, "<code>$1</code>");
  const out = [];
  let list = null;
  const lines = md.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i];
    let m;
    if (/^\s*\|.*\|\s*$/.test(ln) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
      if (list) { out.push(`</${list}>`); list = null; }
      const row = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      let t = "<table class='diff'><tr>" + row(ln).map((c) => `<th>${inline(c)}</th>`).join("") + "</tr>";
      i += 2;
      while (i < lines.length && /^\s*\|/.test(lines[i])) t += "<tr>" + row(lines[i++]).map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>";
      i--;
      out.push(t + "</table>");
      continue;
    }
    if ((m = ln.match(/^(#{1,6})\s+(.*)/))) {
      if (list) { out.push(`</${list}>`); list = null; }
      out.push(`<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`);
    } else if ((m = ln.match(/^\s*(?:[-*•]|(\d+)\.)\s+(.*)/))) {
      const type = m[1] ? "ol" : "ul";
      if (list !== type) { if (list) out.push(`</${list}>`); out.push(`<${type}>`); list = type; }
      out.push(`<li>${inline(m[2])}</li>`);
    } else if (!ln.trim()) {
      if (list) { out.push(`</${list}>`); list = null; }
    } else {
      if (list) { out.push(`</${list}>`); list = null; }
      out.push(`<p>${inline(ln)}</p>`);
    }
  }
  if (list) out.push(`</${list}>`);
  return out.join("\n");
}

/* =====================================================================
   Editors
   ===================================================================== */
function renderEditor() {
  const box = $("#editor");
  if (S.editor?.destroy) S.editor.destroy();
  box.replaceChildren();
  $("#text-out")?.remove();
  S.editor = null;
  const t = S.tool;
  const kind = t.editor;
  if (kind === "scan") { S.editor = scanEditor(box); updateRunState(); return; }
  if (!kind || !S.files.length) { updateRunState(); return; }
  if (kind === "organize") S.editor = organizeEditor(box);
  else if (kind === "select-pages") S.editor = S.files.length === 1 ? selectPagesEditor(box) : null;
  else if (kind === "forms") S.editor = formsEditor(box);
  else S.editor = canvasEditor(box, kind);
  updateRunState();
}

const loading = () => h("p", { class: "msg", style: { color: "var(--muted)" } }, "Loading pages…");

/* ---------- organize: drag & drop pages across files ---------- */
function organizeEditor(box) {
  const ed = { usesInspect: true, pages: [] };
  box.append(loading());
  Promise.all(S.files.map(inspect)).then((infos) => {
    ed.infos = infos;
    ed.pages = infos.flatMap((info, fi) => info.pages.map((p, pi) => ({ file: fi, page: pi, rotate: 0 })));
    draw();
  }).catch((e) => { box.replaceChildren(); showError(e.message); });

  function draw() {
    let dragFrom = null;
    const grid = h("div", { class: "thumbs" });
    ed.pages.forEach((p, i) => {
      const img = p.blank ? h("div", { class: "blank" }) :
        h("img", { src: pageUrl(ed.infos[p.file].token, p.page, 220), loading: "lazy", style: { transform: `rotate(${p.rotate}deg)` } });
      const el = h("div", { class: "thumb", draggable: true },
        h("div", { class: "pg" }, img),
        h("span", { class: "label" }, p.blank ? "Blank page" : (S.files.length > 1 ? `${S.files[p.file].name.slice(0, 14)} · ` : "") + `p.${p.page + 1}`),
        h("div", { class: "tools" },
          !p.blank ? h("button", { type: "button", title: "Rotate left", html: icon("rotl"), onclick: () => { p.rotate = (p.rotate + 270) % 360; draw(); } }) : null,
          !p.blank ? h("button", { type: "button", title: "Rotate right", html: icon("rotate"), onclick: () => { p.rotate = (p.rotate + 90) % 360; draw(); } }) : null,
          h("button", { type: "button", title: "Insert blank page after", html: icon("plus"), onclick: () => { ed.pages.splice(i + 1, 0, { blank: true }); draw(); } }),
          h("button", { type: "button", title: "Delete page", html: icon("trash"), onclick: () => { ed.pages.splice(i, 1); draw(); } })));
      el.addEventListener("dragstart", (e) => { dragFrom = i; el.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; });
      el.addEventListener("dragend", () => el.classList.remove("dragging"));
      el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("drop-before"); });
      el.addEventListener("dragleave", () => el.classList.remove("drop-before"));
      el.addEventListener("drop", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (dragFrom === null || dragFrom === i) return draw();
        const [m] = ed.pages.splice(dragFrom, 1);
        ed.pages.splice(dragFrom < i ? i - 1 : i, 0, m);
        draw();
      });
      grid.append(el);
    });
    const bar = h("div", { class: "thumbs-bar" },
      h("span", { class: "hint" }, `${ed.pages.length} pages - drag to reorder, hover a page for rotate / delete`),
      h("button", { type: "button", class: "btn", onclick: () => { ed.pages.forEach((p) => (p.rotate = (p.rotate + 90) % 360)); draw(); } }, "Rotate all"),
      h("button", { type: "button", class: "btn", onclick: () => { ed.pages.reverse(); draw(); } }, "Reverse order"),
      h("button", { type: "button", class: "btn", onclick: () => {
        ed.pages = ed.infos.flatMap((info, fi) => info.pages.map((p, pi) => ({ file: fi, page: pi, rotate: 0 }))); draw(); } }, "Reset"));
    box.replaceChildren(bar, grid);
  }
  ed.payload = () => ({ layout: ed.pages });
  return ed;
}

/* ---------- select pages (remove / extract / rotate) ---------- */
function selectPagesEditor(box) {
  const ed = { usesInspect: true, selected: new Set() };
  box.append(loading());
  inspect(S.files[0]).then((info) => {
    ed.info = info;
    const syncFromText = () => {
      ed.selected = new Set(parseRanges(optValue("pages") || "", info.pages.length));
      $$(".thumb", box).forEach((el, i) => el.classList.toggle("selected", ed.selected.has(i)));
    };
    const grid = h("div", { class: "thumbs" }, info.pages.map((p, i) => {
      const el = h("div", { class: "thumb" },
        h("div", { class: "pg" }, h("img", { src: pageUrl(info.token, i, 220), loading: "lazy" })),
        h("span", { class: "label" }, `Page ${i + 1}`));
      el.onclick = () => {
        ed.selected.has(i) ? ed.selected.delete(i) : ed.selected.add(i);
        el.classList.toggle("selected");
        setOpt("pages", toRanges([...ed.selected]));
      };
      return el;
    }));
    const hint = { "remove-pages": "Click the pages you want to remove.", "extract-pages": "Click the pages you want to extract.",
                   rotate: "Click pages to rotate only those (none selected = all pages)." }[S.tool.id];
    box.replaceChildren(h("div", { class: "thumbs-bar" }, h("span", { class: "hint" }, hint),
      h("button", { type: "button", class: "btn", onclick: () => { setOpt("pages", ""); syncFromText(); } }, "Clear selection")), grid);
    ed.onOption = (e) => { if (e.target.name === "pages") syncFromText(); };
    syncFromText();
  }).catch((e) => { box.replaceChildren(); showError(e.message); });
  return ed;
}

function parseRanges(spec, n) {
  const out = [];
  for (const part of spec.split(/[,\s;]+/).filter(Boolean)) {
    const m = part.match(/^(\d*)-(\d*)$/);
    if (m) { const a = +(m[1] || 1), b = +(m[2] || n); for (let i = a; i <= b; i++) if (i >= 1 && i <= n) out.push(i - 1); }
    else if (/^\d+$/.test(part) && +part >= 1 && +part <= n) out.push(+part - 1);
  }
  return out;
}
function toRanges(idx) {
  const s = [...new Set(idx)].sort((a, b) => a - b).map((i) => i + 1);
  const parts = [];
  for (let i = 0; i < s.length; i++) {
    let j = i;
    while (j + 1 < s.length && s[j + 1] === s[j] + 1) j++;
    parts.push(j > i ? `${s[i]}-${s[j]}` : `${s[i]}`);
    i = j;
  }
  return parts.join(", ");
}

/* ---------- forms: fill existing fields, or place new ones ---------- */
function formsEditor(box) {
  const wrapper = { usesInspect: true };
  let inner = null;
  const build = () => {
    if (inner?.destroy) inner.destroy();
    box.replaceChildren();
    if (optValue("mode") === "create") {
      inner = canvasEditor(box, "forms-create");
    } else {
      inner = { values: {} };
      box.append(loading());
      inspect(S.files[0]).then(async (info) => {
        const fields = await api(`/api/fields/${info.token}`);
        if (!fields.length) {
          box.replaceChildren(h("div", { class: "options" },
            h("p", {}, "This PDF has no fillable fields."),
            h("button", { type: "button", class: "btn", onclick: () => { setOpt("mode", "create"); build(); } }, "Create a fillable form from it")));
          return;
        }
        const form = h("div", { class: "options" }, h("h4", { style: { margin: 0 } }, `${fields.length} field(s) found`));
        for (const f of fields) {
          let el;
          if (f.type === "CheckBox" || f.type === "RadioButton") {
            el = h("label", { class: "check" }, h("input", { type: "checkbox", checked: f.value && f.value !== "Off",
              onchange: (e) => (inner.values[f.name] = e.target.checked) }), h("span", {}, `${f.label} (p.${f.page + 1})`));
          } else {
            const control = f.choices?.length
              ? h("select", { onchange: (e) => (inner.values[f.name] = e.target.value) }, h("option", { value: "" }, "—"),
                  f.choices.map((c) => h("option", { selected: c === f.value }, Array.isArray(c) ? c[1] : c)))
              : h("input", { type: "text", value: f.value || "", oninput: (e) => (inner.values[f.name] = e.target.value) });
            el = h("label", { class: "field" }, h("span", {}, `${f.label} `, h("small", {}, `p.${f.page + 1}`)), control);
          }
          form.append(el);
        }
        box.replaceChildren(form);
      }).catch((e) => { box.replaceChildren(); showError(e.message); });
    }
  };
  wrapper.onOption = (e) => { if (e.target.name === "mode") build(); };
  wrapper.payload = () => (optValue("mode") === "create" ? inner.payload() : { values: inner.values });
  wrapper.destroy = () => inner?.destroy?.();
  build();
  return wrapper;
}

/* ---------- canvas editor: edit / sign / redact / forms-create / crop ---------- */
const TOOLSETS = {
  canvas: [["select", "Select / move", "select"], ["text", "Add text", "text"], ["edittext", "Edit existing text", "textedit"],
           ["image", "Image", "image"], ["rect", "Rectangle", "rect"], ["ellipse", "Ellipse", "ellipse"], ["line", "Line", "line"],
           ["draw", "Freehand", "draw"], ["highlight", "Highlight", "highlight"], ["whiteout", "White-out", "whiteout"]],
  sign: [["select", "Select / move", "select"], ["signature", "Signature", "sign"], ["initials", "Initials", "edit"],
         ["name", "Name", "user"], ["date", "Date", "calendar"], ["text", "Text", "text"]],
  redact: [["select", "Select / move", "select"], ["redact", "Draw redaction box", "redact"]],
  "forms-create": [["select", "Select / move", "select"], ["field-text", "Text field", "textfield"], ["field-check", "Checkbox", "checkbox"]],
  crop: [["cropbox", "Draw crop area", "crop"]],
};

function canvasEditor(box, kind) {
  const ed = { usesInspect: true, items: [], mode: kind === "crop" ? "cropbox" : kind === "redact" ? "redact" : "select",
               selected: null, sigs: {}, style: { color: "#000000", size: 14, font: "helv", width: 2, bold: false } };
  const tools = TOOLSETS[kind] || TOOLSETS.canvas;
  box.append(loading());

  const toolbar = h("div", { class: "toolbar" });
  const pagesEl = h("div", { class: "pages" });
  const imgInput = h("input", { type: "file", accept: "image/*", hidden: true });
  let pendingImage = null;

  inspect(S.files[0]).then((info) => {
    ed.info = info;
    buildToolbar();
    info.pages.forEach((p, i) => {
      const page = h("div", { class: "page", style: { aspectRatio: `${p.w} / ${p.h}` }, "data-i": i },
        h("img", { src: pageUrl(info.token, i, 1400), loading: i < 2 ? "eager" : "lazy", draggable: false }),
        h("span", { class: "num" }, `${i + 1} / ${info.pages.length}`));
      page.innerHTML += '<svg class="ink" viewBox="0 0 1 1" preserveAspectRatio="none"></svg>';
      page.addEventListener("pointerdown", (e) => onPagePointer(e, page, i));
      pagesEl.append(page);
    });
    ed.ro = new ResizeObserver((entries) => entries.forEach((en) => {
      const i = +en.target.dataset.i;
      en.target.style.setProperty("--scale", en.contentRect.width / info.pages[i].w);
    }));
    $$(".page", pagesEl).forEach((p) => ed.ro.observe(p));
    box.replaceChildren(toolbar, pagesEl, imgInput);
    setMode(ed.mode);
  }).catch((e) => { box.replaceChildren(); showError(e.message); });

  function buildToolbar() {
    toolbar.replaceChildren(...[
      ...tools.map(([mode, title, ic]) => h("button", { type: "button", class: "btn", "data-mode": mode, title, html: icon(ic) + `<span>${title.split(" /")[0]}</span>`,
        onclick: () => setMode(mode) })),
      kind === "crop" ? null : h("span", { class: "sep" }),
      ["canvas", "sign"].includes(kind) ? [
        h("label", {}, "Color", h("input", { type: "color", value: ed.style.color, oninput: (e) => styleChange("color", e.target.value) })),
        h("label", {}, "Size", h("input", { type: "number", min: 4, max: 200, value: ed.style.size, oninput: (e) => styleChange("size", +e.target.value) })),
        kind === "canvas" ? h("select", { title: "Font", onchange: (e) => styleChange("font", e.target.value) },
          h("option", { value: "helv" }, "Sans"), h("option", { value: "times" }, "Serif"), h("option", { value: "courier" }, "Mono")) : null,
        h("button", { type: "button", class: "btn", title: "Bold", html: "<b>B</b>", onclick: (e) => { styleChange("bold", !ed.style.bold); e.currentTarget.classList.toggle("active", ed.style.bold); } }),
        kind === "canvas" ? h("label", {}, "Line", h("input", { type: "number", min: 0, max: 30, value: ed.style.width, oninput: (e) => styleChange("width", +e.target.value) })) : null,
        kind === "canvas" ? h("label", {}, "Fill", h("input", { type: "checkbox", onchange: (e) => styleChange("fill", e.target.checked ? ed.style.color : null) })) : null,
      ] : null,
      kind === "crop" ? h("span", { class: "hint", style: { color: "var(--muted)", fontSize: "13px" } }, "Draw the area to keep on any page; it's applied to the pages chosen on the right.") : null,
      kind !== "crop" ? h("button", { type: "button", class: "btn", title: "Undo", html: icon("undo"), onclick: undo, style: { marginLeft: "auto" } }) : null,
    ].flat().filter(Boolean));
  }

  function styleChange(k, v) {
    ed.style[k] = v;
    const it = ed.selected;
    if (it) {
      if (k === "color" && ["text", "replace", "rect", "ellipse", "line", "draw", "name", "date"].includes(it.type)) it.color = v;
      if (k === "size" && it.size !== undefined) it.size = v;
      if (k === "font" && it.type === "text") it.font = v;
      if (k === "bold" && it.bold !== undefined) it.bold = v;
      if (k === "width" && it.width !== undefined) it.width = v;
      if (k === "fill" && ["rect", "ellipse"].includes(it.type)) it.fill = v;
      renderItems();
    }
  }

  function setMode(mode) {
    if (mode === "image") { imgInput.click(); }
    if ((mode === "signature" || mode === "initials") && !ed.sigs[mode]) {
      openSignatureDialog(mode).then((url) => { if (url) { ed.sigs[mode] = url; setMode(mode); } else setMode("select"); });
      return;
    }
    if (mode === "name" && !optValue("name")) toast("Tip: type your name in the Signer name box on the right first.");
    ed.mode = mode;
    $$("[data-mode]", toolbar).forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    $$(".page", pagesEl).forEach((p) => p.classList.toggle("mode-place", mode !== "select" && mode !== "edittext"));
    if (mode === "edittext") showSpans(); else $$(".span-box", pagesEl).forEach((s) => s.remove());
    if (mode !== "select") select(null);
  }
  imgInput.onchange = () => {
    const f = imgInput.files[0];
    imgInput.value = "";
    if (!f) return setMode("select");
    readImage(f).then((img) => { pendingImage = img; toast("Click on a page to place the image."); });
  };

  async function showSpans() {
    for (const page of $$(".page", pagesEl)) {
      const i = +page.dataset.i;
      const spans = await api(`/api/spans/${ed.info.token}/${i}`);
      for (const s of spans) {
        const el = h("div", { class: "span-box", title: "Click to edit this text",
          style: { left: `${s.x * 100}%`, top: `${s.y * 100}%`, width: `${s.w * 100}%`, height: `${s.h * 100}%` } });
        el.addEventListener("pointerdown", (e) => {
          e.preventDefault(); // keep focus in the text box we're about to create
          e.stopPropagation();
          const it = { type: "replace", page: i, x: s.x, y: s.y, w: Math.max(s.w, 0.05) + 0.02, h: s.h + 0.004, text: s.text, size: s.size, color: s.color, bold: s.bold };
          ed.items.push(it);
          el.remove();
          renderItems();
          select(it, true);
        });
        page.append(el);
      }
    }
  }

  /* pointer handling: create items by click/drag, or draw freehand */
  function frac(e, page) {
    const r = page.getBoundingClientRect();
    return [Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1), Math.min(Math.max((e.clientY - r.top) / r.height, 0), 1)];
  }
  function onPagePointer(e, page, i) {
    if (e.target.closest(".item") || e.target.closest(".span-box")) return;
    if (ed.mode === "select" || ed.mode === "edittext") { select(null); return; }
    e.preventDefault();
    const [x0, y0] = frac(e, page);
    const ratio = ed.info.pages[i].w / ed.info.pages[i].h; // width / height
    if (ed.mode === "draw") {
      const it = { type: "draw", page: i, points: [[x0, y0]], color: ed.style.color, width: ed.style.width };
      ed.items.push(it);
      const move = (ev) => { it.points.push(frac(ev, page)); renderInk(); };
      const up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); };
      addEventListener("pointermove", move);
      addEventListener("pointerup", up);
      return;
    }
    const ghost = h("div", { class: `item ${ed.mode === "cropbox" ? "cropbox" : "rect"}`, style: { borderColor: "#2f80ed", left: `${x0 * 100}%`, top: `${y0 * 100}%` } });
    page.append(ghost);
    let x1 = x0, y1 = y0;
    const move = (ev) => {
      [x1, y1] = frac(ev, page);
      Object.assign(ghost.style, { left: `${Math.min(x0, x1) * 100}%`, top: `${Math.min(y0, y1) * 100}%`, width: `${Math.abs(x1 - x0) * 100}%`, height: `${Math.abs(y1 - y0) * 100}%` });
    };
    const up = () => {
      removeEventListener("pointermove", move);
      removeEventListener("pointerup", up);
      ghost.remove();
      const dragged = Math.abs(x1 - x0) > 0.01 || Math.abs(y1 - y0) > 0.01;
      createItem(i, x0, y0, x1, y1, dragged, ratio);
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", up);
  }

  function createItem(page, x0, y0, x1, y1, dragged, ratio) {
    const st = ed.style;
    let x = Math.min(x0, x1), y = Math.min(y0, y1), w = Math.abs(x1 - x0), hh = Math.abs(y1 - y0);
    const box = (dw, dh) => { if (!dragged) { w = dw; hh = dh; } };
    let it;
    const today = new Date().toLocaleDateString();
    switch (ed.mode) {
      case "text": box(0.3, 0.035); it = { type: "text", text: "", size: st.size, color: st.color, font: st.font, bold: st.bold }; break;
      case "name": box(0.3, 0.035); it = { type: "text", text: optValue("name") || "Your name", size: st.size, color: st.color, bold: st.bold }; break;
      case "date": box(0.2, 0.03); it = { type: "text", text: today, size: Math.min(st.size, 12), color: st.color }; break;
      case "rect": case "ellipse": box(0.2, 0.1); it = { type: ed.mode, color: st.color, width: st.width, fill: st.fill || null }; break;
      case "line": it = { type: "line", color: st.color, width: st.width, x: x0, y: y0, w: dragged ? x1 - x0 : 0.2, h: dragged ? y1 - y0 : 0 }; break;
      case "highlight": box(0.25, 0.025); it = { type: "highlight" }; break;
      case "whiteout": box(0.2, 0.04); it = { type: "whiteout" }; break;
      case "redact": box(0.25, 0.025); it = { type: "redact" }; break;
      case "field-text": box(0.3, 0.03); it = { type: "field-text" }; break;
      case "field-check": box(0.025 , 0.025 * ratio); it = { type: "field-check" }; break;
      case "cropbox":
        if (!dragged) return;
        ed.items = ed.items.filter((x) => x.type !== "cropbox");
        it = { type: "cropbox" };
        setOpt("mode", "box");
        break;
      case "image": case "signature": case "initials": {
        const src = ed.mode === "image" ? pendingImage : ed.sigs[ed.mode];
        if (!src) return;
        const aspect = src.h / src.w * ratio; // in page fractions
        const ww = ed.mode === "initials" ? 0.1 : ed.mode === "signature" ? 0.25 : 0.3;
        if (!dragged) { w = ww; hh = ww * aspect; x -= w / 2; y -= hh / 2; }
        it = { type: ed.mode === "image" ? "image" : "signature", src: src.url, aspect };
        if (ed.mode === "image") pendingImage = null;
        break;
      }
      default: return;
    }
    if (it.type !== "line") Object.assign(it, { x: Math.max(0, x), y: Math.max(0, y), w, h: hh });
    it.page = page;
    ed.items.push(it);
    renderItems();
    if (it.type !== "line") select(it, it.type === "text");
    if (["image", "text", "name", "date"].includes(ed.mode) || ed.mode === "cropbox") setMode(ed.mode === "cropbox" ? "cropbox" : "select");
  }

  /* rendering */
  function renderInk() {
    $$(".page", pagesEl).forEach((page) => {
      const i = +page.dataset.i;
      const ink = $("svg.ink", page);
      const r = page.getBoundingClientRect();
      const scale = r.width / ed.info.pages[i].w;
      ink.innerHTML = ed.items.filter((it) => it.page === i && (it.type === "draw" || it.type === "line")).map((it) => {
        const pts = it.type === "draw" ? it.points : [[it.x, it.y], [it.x + it.w, it.y + it.h]];
        return `<polyline points="${pts.map((p) => p.join(",")).join(" ")}" fill="none" stroke="${it.color}" stroke-width="${it.width * scale}" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
      }).join("");
    });
  }

  function renderItems() {
    $$(".item", pagesEl).forEach((el) => el.remove());
    for (const it of ed.items) {
      if (it.type === "draw" || it.type === "line") continue;
      const page = $(`.page[data-i="${it.page}"]`, pagesEl);
      const el = h("div", { class: `item ${it.type}`, style: { left: `${it.x * 100}%`, top: `${it.y * 100}%`, width: `${it.w * 100}%`, height: `${it.h * 100}%` } });
      if (it.type === "rect" || it.type === "ellipse") {
        el.style.borderColor = it.color;
        el.style.borderWidth = `calc(var(--scale) * ${Math.max(it.width, 0.5)}px)`;
        if (it.fill) el.style.background = it.fill;
      }
      if (it.type === "text" || it.type === "replace") {
        const fam = { helv: "Helvetica, Arial, sans-serif", times: "'Times New Roman', serif", courier: "'Courier New', monospace" }[it.font || "helv"];
        const txt = h("div", { class: "txt", spellcheck: "false", style: { color: it.color, fontSize: `calc(var(--scale) * ${it.size}px)`, fontFamily: fam, fontWeight: it.bold ? 700 : 400 } }, it.text);
        if (it.type === "replace") el.style.background = "#fff";
        txt.addEventListener("input", () => (it.text = txt.innerText));
        txt.addEventListener("dblclick", () => { txt.contentEditable = "true"; txt.focus(); });
        txt.addEventListener("blur", () => { txt.contentEditable = "false"; if (!it.text.trim()) remove(it); });
        el.append(txt);
      }
      if (it.type === "image" || it.type === "signature") el.append(h("img", { src: it.src }));
      el.append(h("button", { type: "button", class: "del-btn", title: "Delete", onclick: (e) => { e.stopPropagation(); remove(it); } }, "×"));
      el.addEventListener("pointerdown", (e) => startDrag(e, it, el, page));
      it.el = el;
      page.append(el);
    }
    if (ed.selected) ed.selected.el?.classList.add("selected");
    renderInk();
  }

  function select(it, edit = false) {
    ed.selected = it;
    $$(".item", pagesEl).forEach((el) => el.classList.remove("selected"));
    if (!it) return;
    it.el?.classList.add("selected");
    if (edit) {
      const txt = $(".txt", it.el);
      if (txt) {
        txt.contentEditable = "true";
        txt.focus();
        document.getSelection().selectAllChildren(txt);
        document.getSelection().collapseToEnd();
      }
    }
  }

  function startDrag(e, it, el, page) {
    if (e.target.classList.contains("del-btn")) return;
    if ($(".txt", el)?.isContentEditable) return; // typing, not moving
    e.preventDefault();
    e.stopPropagation();
    if (ed.mode !== "select" && ed.mode !== "cropbox") setMode("select");
    select(it);
    const r = page.getBoundingClientRect();
    const er = el.getBoundingClientRect();
    const resizing = e.clientX > er.right - 14 && e.clientY > er.bottom - 14;
    const sx = e.clientX, sy = e.clientY, ox = it.x, oy = it.y, ow = it.w, oh = it.h;
    const move = (ev) => {
      const dx = (ev.clientX - sx) / r.width, dy = (ev.clientY - sy) / r.height;
      if (resizing) {
        it.w = Math.max(0.01, ow + dx);
        it.h = it.aspect ? it.w * it.aspect : Math.max(0.008, oh + dy);
      } else {
        it.x = Math.min(Math.max(ox + dx, -it.w / 2), 1 - it.w / 2);
        it.y = Math.min(Math.max(oy + dy, -it.h / 2), 1 - it.h / 2);
      }
      Object.assign(el.style, { left: `${it.x * 100}%`, top: `${it.y * 100}%`, width: `${it.w * 100}%`, height: `${it.h * 100}%` });
    };
    const up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); };
    addEventListener("pointermove", move);
    addEventListener("pointerup", up);
  }

  function remove(it) {
    ed.items = ed.items.filter((x) => x !== it);
    if (ed.selected === it) ed.selected = null;
    if (it.type === "cropbox") setOpt("mode", "auto");
    renderItems();
  }
  function undo() {
    const it = ed.items.pop();
    if (it) remove(it);
  }
  const onKey = (e) => {
    if (!ed.selected || document.activeElement?.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); remove(ed.selected); }
  };
  document.addEventListener("keydown", onKey);
  ed.destroy = () => { document.removeEventListener("keydown", onKey); ed.ro?.disconnect(); };

  ed.payload = () => {
    if (kind === "crop") {
      const c = ed.items.find((x) => x.type === "cropbox");
      return c ? { box: { x: c.x, y: c.y, w: c.w, h: c.h } } : {};
    }
    const clean = ed.items.filter((it) => !((it.type === "text" || it.type === "replace") && !it.text.trim()))
      .map(({ el, aspect, ...rest }) => rest);
    return { items: clean };
  };
  return ed;
}

function readImage(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => {
      const img = new Image();
      img.onload = () => resolve({ url: fr.result, w: img.naturalWidth, h: img.naturalHeight });
      img.onerror = reject;
      img.src = fr.result;
    };
    fr.readAsDataURL(file);
  });
}

/* ---------- signature dialog ---------- */
const SIG_FONTS = ["'Brush Script MT', 'Segoe Script', cursive", "'Lucida Handwriting', 'Apple Chancery', cursive",
                   "'Segoe Print', 'Bradley Hand', cursive", "Georgia, 'Times New Roman', serif"];

function openSignatureDialog(kind) {
  const dlg = $("#sig-dialog");
  $("#sig-title").textContent = kind === "initials" ? "Create your initials" : "Create your signature";
  const canvas = $("#sig-canvas");
  const ctx = canvas.getContext("2d");
  let tab = "draw", fontIdx = 0, uploaded = null, drawn = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const setTab = (t) => {
    tab = t;
    $$("#sig-tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
    $$("[data-pane]", dlg).forEach((p) => (p.hidden = p.dataset.pane !== t));
  };
  $$("#sig-tabs button").forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));
  setTab("draw");
  // drawing
  let last = null;
  const pos = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) * canvas.width / r.width, (e.clientY - r.top) * canvas.height / r.height]; };
  canvas.onpointerdown = (e) => { last = pos(e); canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = (e) => {
    if (!last) return;
    const p = pos(e);
    ctx.strokeStyle = $("#sig-color").value;
    ctx.lineWidth = 3.2;
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.beginPath(); ctx.moveTo(...last); ctx.lineTo(...p); ctx.stroke();
    last = p;
    drawn = true;
  };
  canvas.onpointerup = () => (last = null);
  $("#sig-clear").onclick = () => { ctx.clearRect(0, 0, canvas.width, canvas.height); drawn = false; };
  // typing
  const fonts = $("#sig-fonts");
  const text = $("#sig-text");
  text.value = optValue("name") ? (kind === "initials" ? optValue("name").split(/\s+/).map((w) => w[0]).join("").toUpperCase() : optValue("name")) : "";
  const drawFonts = () => fonts.replaceChildren(...SIG_FONTS.map((f, i) =>
    h("button", { type: "button", class: i === fontIdx ? "active" : "", style: { fontFamily: f, color: $("#sig-color").value }, onclick: () => { fontIdx = i; drawFonts(); } }, text.value || "Your name")));
  text.oninput = drawFonts;
  drawFonts();
  // upload
  $("#sig-file").value = "";
  $("#sig-file").onchange = async (e) => { if (e.target.files[0]) uploaded = await readImage(e.target.files[0]); };

  return new Promise((resolve) => {
    dlg.onclose = async () => {
      if (dlg.returnValue !== "ok") return resolve(null);
      let src;
      if (tab === "draw") { if (!drawn) return resolve(null); src = canvas; }
      else if (tab === "type") {
        if (!text.value.trim()) return resolve(null);
        const c = document.createElement("canvas");
        c.width = 900; c.height = 240;
        const x = c.getContext("2d");
        x.font = `96px ${SIG_FONTS[fontIdx]}`;
        x.fillStyle = $("#sig-color").value;
        x.textBaseline = "middle";
        x.fillText(text.value, 20, 120);
        src = c;
      } else {
        if (!uploaded) return resolve(null);
        const img = await new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.src = uploaded.url; });
        const c = document.createElement("canvas");
        c.width = img.naturalWidth; c.height = img.naturalHeight;
        const x = c.getContext("2d");
        x.drawImage(img, 0, 0);
        // make near-white pixels transparent
        const d = x.getImageData(0, 0, c.width, c.height);
        for (let i = 0; i < d.data.length; i += 4) {
          const v = (d.data[i] + d.data[i + 1] + d.data[i + 2]) / 3;
          if (v > 200) d.data[i + 3] = 0; else if (v > 150) d.data[i + 3] = (200 - v) * 5;
        }
        x.putImageData(d, 0, 0);
        src = c;
      }
      resolve(trimCanvas(src));
    };
    dlg.showModal();
  });
}

function trimCanvas(c) {
  const x = c.getContext("2d");
  const { data, width, height } = x.getImageData(0, 0, c.width, c.height);
  let x0 = width, y0 = height, x1 = 0, y1 = 0;
  for (let y = 0; y < height; y++) for (let xx = 0; xx < width; xx++) {
    if (data[(y * width + xx) * 4 + 3] > 10) { if (xx < x0) x0 = xx; if (xx > x1) x1 = xx; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  }
  if (x1 <= x0 || y1 <= y0) return null;
  const pad = 6;
  x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad); x1 = Math.min(width, x1 + pad); y1 = Math.min(height, y1 + pad);
  const out = document.createElement("canvas");
  out.width = x1 - x0; out.height = y1 - y0;
  out.getContext("2d").drawImage(c, x0, y0, out.width, out.height, 0, 0, out.width, out.height);
  return { url: out.toDataURL("image/png"), w: out.width, h: out.height };
}

/* ---------- scan from phone ---------- */
function scanEditor(box) {
  const ed = { scanFiles: [] };
  const list = h("div", { class: "thumbs", hidden: true });
  const info = h("div", { class: "scan-box" }, h("p", {}, "Loading…"));
  box.append(info, list);
  let timer;
  const poll = async () => {
    try {
      const d = await api("/api/scan");
      if (!info.dataset.ready) {
        info.dataset.ready = 1;
        info.replaceChildren(
          d.lan ? h("img", { class: "qr", src: "/api/scan/qr", alt: "QR code" }) : null,
          h("div", {},
            h("h3", { style: { marginTop: 0 } }, "Scan with your phone"),
            d.lan ? h("ol", {},
              h("li", {}, "Connect your phone to the same Wi-Fi as this computer."),
              h("li", {}, "Scan the QR code with your phone's camera (or open the link below)."),
              h("li", {}, "Take a photo of each page. They appear here instantly."),
              h("li", {}, "Press ", h("b", {}, "Scan to PDF"), " to build the PDF.")) :
              h("p", {}, "Phone scanning is off because PDF Studio was started with --local-only. You can still add photos with the button above."),
            d.lan ? h("code", {}, d.url) : null,
            h("p", { style: { color: "var(--muted)", fontSize: "13px" } }, "If the phone can't connect, allow PDF Studio through your computer's firewall.")));
      }
      const names = d.files.map((f) => f.name);
      if (names.join() !== ed.scanFiles.join()) {
        ed.scanFiles = names;
        list.replaceChildren(...d.files.map((f, i) => h("div", { class: "thumb" },
          h("div", { class: "pg" }, h("img", { src: f.url })),
          h("span", { class: "label" }, `Page ${i + 1}`),
          h("div", { class: "tools", style: { display: "flex" } }, h("button", { type: "button", title: "Delete", html: icon("trash"),
            onclick: async () => { await fetch(f.url, { method: "DELETE" }); poll(); } })))));
        list.hidden = !names.length;
        updateRunState();
      }
    } catch (e) { /* server restarting; try again */ }
  };
  poll();
  timer = setInterval(poll, 2000);
  ed.destroy = () => clearInterval(timer);
  ed.payload = () => (ed.scanFiles.length ? { scan_session: "1", scan_files: ed.scanFiles } : {});
  return ed;
}

/* ---------- settings ---------- */
async function openSettings() {
  const s = await api("/api/settings");
  $("#api-key").value = "";
  $("#api-key-status").textContent = s.has_key ? `Saved key: ${s.anthropic_api_key}. Paste a new one to replace it, or clear and save to remove.` : "No key saved yet.";
  $("#settings").showModal();
}
$("#settings-btn").onclick = openSettings;
$("#settings").addEventListener("close", async () => {
  if ($("#settings").returnValue !== "save") return;
  const key = $("#api-key").value.trim();
  if (!key && !confirm("Remove the saved API key?")) return;
  await api("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ anthropic_api_key: key }) });
  S.caps.Claude = !!key;
  toast(key ? "API key saved." : "API key removed.");
  if (S.tool) openTool(S.tool); else renderHome();
});

/* ---------- boot ---------- */
api("/api/tools").then((d) => {
  S.tools = d.tools;
  S.categories = d.categories;
  S.caps = d.capabilities;
  route();
}).catch((e) => { $("#grid").textContent = `Couldn't load tools: ${e.message}`; });
