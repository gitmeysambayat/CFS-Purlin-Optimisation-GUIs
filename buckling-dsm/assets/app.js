/* CFS buckling and DSM GUI. All numerical work happens in the Python worker (cfsdsm). */
"use strict";

const $ = (id) => document.getElementById(id);
const fmt = (v, d = 3) => (v === null || v === undefined || !isFinite(v)) ? "–" : Number(v).toPrecision(d);
const fx = (v, d = 1) => (v === null || v === undefined || !isFinite(v)) ? "–" : Number(v).toFixed(d);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const COL = { conv: "#0f172a", L: "#2563eb", D: "#d97706", G: "#16a34a", O: "#94a3b8" };
const ACT = { P: { name: "Compression", unit: "kN", div: 1e3, sym: "P" }, Mxx: { name: "Major-axis bending", unit: "kN·m", div: 1e6, sym: "M" }, Myy: { name: "Minor-axis bending", unit: "kN·m", div: 1e6, sym: "M" } };
const PARAM_LABELS = {
  H: "Depth H", B: "Flange B", D: "Lip D", B2: "Second flange B2", D2: "Second lip D2",
  lip_angle: "Lip angle (° from perpendicular, + outward)", S1: "Straight web at flanges S1", S2: "Web indentation S2",
  F: "Outstand flange F", Sw: "Web stiffener height Sw", Sd: "Web stiffener depth Sd", Sp: "Stiffener centre from bottom Sp",
  Fw: "Flange stiffener width Fw", Fd: "Flange stiffener depth Fd", E: "Return lip E", A: "Web stiffener indentation A",
  Zd: "Stiffener zone from flange Zd", Zr: "Return fold height Zr",
};

// slider ranges for family parameters (mm, lip angle in degrees)
const PARAM_RANGES = {
  H: [40, 400], B: [20, 160], D: [0, 50], B2: [20, 160], D2: [0, 50], lip_angle: [-30, 60, 1],
  S1: [10, 150], S2: [0, 60], F: [10, 80], Sw: [10, 120], Sd: [2, 30], Sp: [20, 380],
  Fw: [5, 80], Fd: [2, 25], E: [2, 40], A: [2, 30], Zd: [10, 60], Zr: [1, 25],
};
const STATIC_SLIDERS = { t: [0.4, 4, 0.05], r: [0, 10, 0.5], fy: [200, 700, 5], memL: [300, 12000, 10], Cb: [1, 2.3, 0.01],
  Pu: [0, 300, 1], Mu: [0, 40, 0.1], Myu: [0, 10, 0.1] };

/* Put a horizontal slider next to a number input (both stay in step). */
function attachSlider(inp, min, max, step) {
  const field = inp.closest(".field");
  if (!field || field.querySelector("input[type=range]")) return;
  field.classList.add("sl");
  const row = document.createElement("div");
  row.className = "slRow";
  const rg = document.createElement("input");
  rg.type = "range"; rg.min = min; rg.max = max; rg.step = step; rg.value = inp.value;
  rg.setAttribute("aria-label", (field.querySelector("label") || {}).textContent || "slider");
  inp.parentNode.insertBefore(row, inp);
  row.appendChild(rg); row.appendChild(inp);
  inp.step = step;
  const foot = document.createElement("div");
  foot.className = "range-foot"; foot.innerHTML = `<span>${min}</span><span>${max}</span>`;
  field.appendChild(foot);
  rg.addEventListener("input", () => { inp.value = rg.value; inp.dispatchEvent(new Event("input", { bubbles: true })); });
  inp.addEventListener("input", () => { const v = parseFloat(inp.value); if (isFinite(v)) { if (v > +rg.max) rg.max = v; if (v < +rg.min) rg.min = v; rg.value = v; } });
  inp._range = rg;
}
function syncSlider(id) { const i = $(id); if (i && i._range) { const v = parseFloat(i.value); if (isFinite(v)) { if (v > +i._range.max) i._range.max = v; if (v < +i._range.min) i._range.min = v; i._range.value = v; } } }

const state = {
  families: null, defaultSpec: null, custom: null, section: null, result: null, act: "P", y: "lf",
  sel: null, view: "2d", animating: false, phase: Math.PI / 2, mfgRules: null, cmpAct: "P",
};

/* ------------------------------------------------------------------ worker RPC */
const worker = new Worker("assets/worker.js");
let nextId = 1;
const pending = new Map();
worker.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === "status") return setEngine(m.msg === "ready" ? "ok" : "", m.msg === "ready" ? "Python engine ready" : m.msg);
  if (m.type === "fatal") return setEngine("err", "Engine failed to load: " + m.msg);
  if (m.type === "progress") return setProgress(m.frac, m.msg);
  const p = pending.get(m.id);
  if (!p) return;
  pending.delete(m.id);
  if (m.type === "error") p.reject(new Error(m.msg));
  else p.resolve(m.json !== undefined ? JSON.parse(m.json) : m.text);
};
function call(cmd, payload = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => { pending.set(id, { resolve, reject }); worker.postMessage({ id, cmd, ...payload }); });
}
function setEngine(cls, msg) { const e = $("engineStatus"); e.className = "engine " + cls; $("engineMsg").textContent = msg; }
function setProgress(frac, msg) { $("progBar").style.width = Math.round(100 * Math.max(0, Math.min(1, frac || 0))) + "%"; if (msg) $("progMsg").textContent = msg; }

/* ------------------------------------------------------------------ inputs <-> spec */
const NUM = (id) => { const v = parseFloat($(id).value); return isFinite(v) ? v : null; };

function buildParamFields(fam, values) {
  const box = $("paramFields");
  box.innerHTML = "";
  if (fam === "custom") { $("customBox").open = true; return; }
  const def = state.families[fam].params;
  const wrap = document.createElement("div");
  wrap.className = "grid2";
  for (const k of Object.keys(def)) {
    const v = values && values[k] !== undefined ? values[k] : def[k];
    const d = document.createElement("div");
    d.className = "field";
    d.innerHTML = `<label for="p_${k}">${esc(PARAM_LABELS[k] || k)} ${k === "lip_angle" ? "" : "(mm)"}</label><input id="p_${k}" data-param="${k}" type="number" step="1" value="${v}">`;
    wrap.appendChild(d);
    const rr = PARAM_RANGES[k] || [0, Math.max(10, 3 * v)];
    attachSlider(d.querySelector("input"), Math.min(rr[0], v), Math.max(rr[1], v), rr[2] || 1);
  }
  box.appendChild(wrap);
  $("oto").disabled = !state.families[fam].oto;
  if ($("oto").disabled) $("oto").checked = false;
  box.querySelectorAll("input").forEach((i) => i.addEventListener("input", schedulePreview));
}

const DEFAULT_CUSTOM = () => ({ nodes: [[65, 182], [65, 200], [0, 200], [0, 0], [65, 0], [65, 18]], elements: [[0, 1, null], [1, 2, null], [2, 3, null], [3, 4, null], [4, 5, null]] });
function ensureCustom() {
  if (state.custom && state.custom.nodes && state.custom.nodes.length) return;
  const s = state.section && state.section.section;
  state.custom = s ? { nodes: s.nodes.map((p) => [+p[0].toFixed(3), +p[1].toFixed(3)]), elements: s.elements.map((e) => [e[0], e[1], e[2]]) } : DEFAULT_CUSTOM();
  if (!s) $("maxEl").value = 10;
}

function readSpec() {
  const fam = $("family").value;
  const sec = { family: fam, t: NUM("t"), r: NUM("r") ?? 0, out_to_out: $("oto").checked,
    mesh: { flat_size: NUM("flat_size") || 10, min_flat: Math.max(1, NUM("min_flat") || 2), arc: Math.max(0, NUM("arc") ?? 4) } };
  if (fam === "custom") {
    ensureCustom();
    sec.custom = { nodes: state.custom.nodes, elements: state.custom.elements.map((e) => [e[0], e[1], e[2] ?? sec.t]), max_element: NUM("maxEl") || null, name: "custom" };
  } else {
    sec.params = {};
    document.querySelectorAll("[data-param]").forEach((i) => { const v = parseFloat(i.value); if (isFinite(v)) sec.params[i.dataset.param] = v; });
  }
  const actions = ["P", "Mxx", "Myy"].filter((a) => $("act" + a).checked);
  const spec = {
    section: sec,
    material: { E: NUM("E"), nu: NUM("nu"), fy: NUM("fy"), density: NUM("density") ?? 7850, name: `steel fy ${NUM("fy")} MPa` },
    analysis: { n_lengths: Math.round(NUM("n_lengths") || 50), lmin: NUM("lmin"), lmax: NUM("lmax"), n_eigs: 3, pure_modes: $("pure").checked ? "LDG" : "", classify: $("pure").checked },
    member: { length: NUM("memL"), bc: $("bc").value, Cb: NUM("Cb") ?? 1, braced: $("braced").checked, global_source: $("gsrc").value, distortional_brace: NUM("distBrace") },
    actions,
    bending: { restrained: $("restrained").checked, sign: $("flip").checked ? -1 : 1 },
    dsm: { edition: $("edition").value },
  };
  if (state.mfgRules) spec.manufacturing = state.mfgRules;
  return spec;
}

function writeSpec(spec) {
  const s = spec.section || {};
  const fam = s.family || "lipped_c";
  $("family").value = fam;
  if (fam === "custom") { if (s.custom && s.custom.nodes) state.custom = { nodes: s.custom.nodes, elements: s.custom.elements }; else ensureCustom(); }
  buildParamFields(fam, s.params);
  const set = (id, v) => { if (v !== undefined && v !== null) $(id).value = v; };
  set("t", s.t); set("r", s.r); $("oto").checked = !!s.out_to_out;
  if (s.mesh) { set("flat_size", s.mesh.flat_size); set("min_flat", s.mesh.min_flat); set("arc", s.mesh.arc); }
  const m = spec.material || {}; set("E", m.E); set("nu", m.nu); set("fy", m.fy); set("density", m.density);
  const a = spec.analysis || {}; set("n_lengths", a.n_lengths); $("lmin").value = a.lmin ?? ""; $("lmax").value = a.lmax ?? "";
  if (a.pure_modes !== undefined) $("pure").checked = !!a.pure_modes;
  const mem = spec.member || {}; set("memL", mem.length); set("bc", mem.bc); set("Cb", mem.Cb); $("braced").checked = !!mem.braced; set("gsrc", mem.global_source); $("distBrace").value = mem.distortional_brace ?? "";
  if (spec.actions) ["P", "Mxx", "Myy"].forEach((k) => { $("act" + k).checked = spec.actions.includes(k); });
  if (spec.bending) { $("restrained").checked = spec.bending.restrained !== false; $("flip").checked = spec.bending.sign === -1; }
  if (spec.dsm) set("edition", spec.dsm.edition);
  if (spec.manufacturing) state.mfgRules = spec.manufacturing;
  Object.keys(STATIC_SLIDERS).forEach(syncSlider);
  renderCustomTables();
}

/* ------------------------------------------------------------------ live section preview */
let previewTimer = null;
let previewSeq = 0;
function schedulePreview() { markStale(); clearTimeout(previewTimer); previewTimer = setTimeout(preview, 220); }
function markStale() {
  if (!state.result || state.stale) return;
  state.stale = true;
  ["sigPlot", "partPlot", "modePlot", "critBox", "dsmBox", "passBox"].forEach((id) => $(id).classList.add("stale"));
  $("progMsg").innerHTML = `<div class="warnbox">Inputs changed: press <b>Run analysis</b> to update the curves, DSM and pass/fail.</div>`;
}
async function preview() {
  const seq = ++previewSeq;
  let spec;
  try { spec = readSpec(); } catch (e) { state.section = { ok: false, error: "Input error: " + e.message }; renderSection(); return; }
  try { localStorage.setItem("cfsdsm.spec", JSON.stringify(spec)); } catch (e) { /* storage may be blocked */ }
  try {
    const r = await call("section", { spec });
    if (seq !== previewSeq) return;
    state.section = r;
    renderSection();
  } catch (e) {
    if (seq !== previewSeq) return;
    state.section = { ok: false, error: e.message };
    renderSection();
  }
}

function renderSection() {
  const r = state.section;
  const svg = $("secSvg");
  if (!r || !r.section) {
    svg.innerHTML = `<text x="20" y="40">${esc(r && r.error ? "Geometry error: " + r.error : "Waiting for the engine…")}</text>`;
    $("checkList").innerHTML = r && r.error ? `<div class="errbox">${esc(r.error)}</div>` : "";
    $("propTable").innerHTML = "";
    return;
  }
  drawSectionSvg(svg, r.section, r.properties, $("family").value === "custom");
  const fam = state.families[r.section.family];
  $("secInfo").textContent = `${fam ? fam.label : "Custom"} · ${r.section.nodes.length} nodes · ${r.section.elements.length} strips`;
  const ch = r.checks || [];
  $("checkList").innerHTML = ch.length ? ch.map((c) => `<div class="${c.level === "error" ? "errbox" : "warnbox"}"><b>${esc(c.level)}</b>: ${esc(c.message)}</div>`).join("")
    : `<span class="badge good">Geometry checks passed</span> <span class="muted">(connectivity, overlaps, lengths, thickness, slenderness)</span>`;
  renderProps();
  renderMfg();
  $("run").disabled = !r.ok;
}

function drawSectionSvg(svg, sec, props, editable, opts = {}) {
  const N = sec.nodes, E = sec.elements;
  const xs = N.map((p) => p[0]), ys = N.map((p) => p[1]);
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const span = Math.max(x1 - x0, y1 - y0, 1);
  const bw = svg.clientWidth, bh = svg.clientHeight;
  const W = bw > 200 ? bw : 400, H = bh > 150 ? bh : 300, pad = 46;
  const s = Math.min((W - 2 * pad) / Math.max(x1 - x0, span * 0.2), (H - 2 * pad) / Math.max(y1 - y0, span * 0.2));
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  const X = (x) => W / 2 + (x - cx) * s, Y = (y) => H / 2 - (y - cy) * s;
  let g = "";
  const t = E.length ? E[0][2] : 1;
  for (const e of E) g += `<line x1="${X(N[e[0]][0])}" y1="${Y(N[e[0]][1])}" x2="${X(N[e[1]][0])}" y2="${Y(N[e[1]][1])}" stroke="#334155" stroke-width="${Math.max(1.5, e[2] * s)}" stroke-linecap="round"/>`;
  for (const e of E) g += `<line x1="${X(N[e[0]][0])}" y1="${Y(N[e[0]][1])}" x2="${X(N[e[1]][0])}" y2="${Y(N[e[1]][1])}" stroke="#93c5fd" stroke-width="0.6"/>`;
  // overall dimensions (centreline bounding box)
  const sx = props && props.single_branch && props.x0 !== null && props.x0 !== undefined ? Math.min(X(x0), X(props.x0)) : X(x0);
  const dy = Y(y0) + 22, dx = sx - 22;
  g += `<path class="dim" d="M${X(x0)},${dy} L${X(x1)},${dy} M${X(x0)},${dy - 4} L${X(x0)},${dy + 4} M${X(x1)},${dy - 4} L${X(x1)},${dy + 4}"/>`;
  g += `<text x="${(X(x0) + X(x1)) / 2}" y="${dy + 13}" text-anchor="middle">${fx(x1 - x0)} mm</text>`;
  g += `<path class="dim" d="M${dx},${Y(y0)} L${dx},${Y(y1)} M${dx - 4},${Y(y0)} L${dx + 4},${Y(y0)} M${dx - 4},${Y(y1)} L${dx + 4},${Y(y1)}"/>`;
  g += `<text x="${dx - 6}" y="${(Y(y0) + Y(y1)) / 2}" text-anchor="middle" transform="rotate(-90 ${dx - 6} ${(Y(y0) + Y(y1)) / 2})">${fx(y1 - y0)} mm</text>`;
  if (props) {
    g += `<g><circle cx="${X(props.cx)}" cy="${Y(props.cy)}" r="4" fill="none" stroke="#dc2626"/><line x1="${X(props.cx) - 6}" y1="${Y(props.cy)}" x2="${X(props.cx) + 6}" y2="${Y(props.cy)}" stroke="#dc2626"/><line x1="${X(props.cx)}" y1="${Y(props.cy) - 6}" x2="${X(props.cx)}" y2="${Y(props.cy) + 6}" stroke="#dc2626"/></g>`;
    if (props.x0 !== null && props.x0 !== undefined && props.single_branch) {
      g += `<rect x="${X(props.x0) - 3.5}" y="${Y(props.y0) - 3.5}" width="7" height="7" fill="#16a34a" transform="rotate(45 ${X(props.x0)} ${Y(props.y0)})"/>`;
    }
    g += `<text x="8" y="12"><tspan fill="#dc2626">⊕ centroid</tspan>  <tspan fill="#16a34a">◆ shear centre</tspan>  centreline dimensions</text>`;
  }
  if (editable) N.forEach((p, k) => { g += `<circle class="node" data-k="${k}" cx="${X(p[0])}" cy="${Y(p[1])}" r="4.5"/><text x="${X(p[0]) + 6}" y="${Y(p[1]) - 5}">${k}</text>`; });
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = g;
  svg._map = { X, Y, s, cx, cy, W, H };
}

/* drag nodes in custom mode */
(function enableDrag() {
  const svg = $("secSvg");
  let k = null;
  const toModel = (ev) => {
    const r = svg.getBoundingClientRect(), m = svg._map;
    const px = (ev.clientX - r.left) * m.W / r.width, py = (ev.clientY - r.top) * m.H / r.height;
    return [m.cx + (px - m.W / 2) / m.s, m.cy - (py - m.H / 2) / m.s];
  };
  svg.addEventListener("pointerdown", (ev) => { if (ev.target.classList.contains("node")) { k = +ev.target.dataset.k; svg.setPointerCapture(ev.pointerId); } });
  svg.addEventListener("pointermove", (ev) => {
    if (k === null) return;
    const [x, y] = toModel(ev);
    state.custom.nodes[k] = [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
    ev.target.setAttribute && ev.target.classList.contains("node") && (ev.target.setAttribute("cx", (ev.clientX - svg.getBoundingClientRect().left) * svg._map.W / svg.getBoundingClientRect().width), ev.target.setAttribute("cy", (ev.clientY - svg.getBoundingClientRect().top) * svg._map.H / svg.getBoundingClientRect().height));
  });
  svg.addEventListener("pointerup", () => { if (k !== null) { k = null; renderCustomTables(); schedulePreview(); } });
})();

function renderCustomTables() {
  const c = state.custom;
  const nb = $("nodeTable").querySelector("tbody"), eb = $("elemTable").querySelector("tbody");
  if (!c) { nb.innerHTML = eb.innerHTML = ""; return; }
  nb.innerHTML = c.nodes.map((p, k) => `<tr><td>${k}</td><td><input data-n="${k}" data-c="0" type="number" step="0.5" value="${p[0]}"></td><td><input data-n="${k}" data-c="1" type="number" step="0.5" value="${p[1]}"></td></tr>`).join("");
  eb.innerHTML = c.elements.map((e, k) => `<tr><td>${k}</td><td><input data-e="${k}" data-c="0" type="number" step="1" value="${e[0]}"></td><td><input data-e="${k}" data-c="1" type="number" step="1" value="${e[1]}"></td><td><input data-e="${k}" data-c="2" type="number" step="0.05" value="${e[2] ?? ""}"></td></tr>`).join("");
  nb.querySelectorAll("input").forEach((i) => i.addEventListener("change", () => { c.nodes[+i.dataset.n][+i.dataset.c] = parseFloat(i.value); schedulePreview(); }));
  eb.querySelectorAll("input").forEach((i) => i.addEventListener("change", () => { c.elements[+i.dataset.e][+i.dataset.c] = parseFloat(i.value); schedulePreview(); }));
}

/* ------------------------------------------------------------------ outputs */
function renderProps() {
  const r = state.section, p = r && r.properties;
  if (!p) { $("propTable").innerHTML = ""; return; }
  const rows = [
    ["Area A", fmt(p.A, 4), "mm²"], ["Mass", fmt(r.mass_per_m, 4), "kg/m"], ["Developed width", fx(r.developed_width), "mm"],
    ["Centroid x, y", `${fx(p.cx)}, ${fx(p.cy)}`, "mm"], ["I<sub>xx</sub>", fmt(p.Ixx / 1e6, 4), "×10⁶ mm⁴"], ["I<sub>yy</sub>", fmt(p.Iyy / 1e6, 4), "×10⁶ mm⁴"],
    ["I<sub>xy</sub>", fmt(p.Ixy / 1e6, 4), "×10⁶ mm⁴"], ["I<sub>11</sub>, I<sub>22</sub>", `${fmt(p.I11 / 1e6, 4)}, ${fmt(p.I22 / 1e6, 4)}`, "×10⁶ mm⁴"],
    ["Principal angle θ", fx(p.phi_deg, 2), "°"], ["S<sub>x</sub> (top, bottom)", `${fmt(p.Sx_top / 1e3, 4)}, ${fmt(p.Sx_bot / 1e3, 4)}`, "×10³ mm³"],
    ["J", fmt(p.J, 4), "mm⁴"], ["C<sub>w</sub>", p.single_branch ? fmt(p.Cw / 1e9, 4) : "n/a", "×10⁹ mm⁶"],
    ["Shear centre x<sub>o</sub>, y<sub>o</sub> (from centroid)", p.single_branch ? `${fx(p.xo)}, ${fx(p.yo)}` : "n/a", "mm"],
    ["r<sub>x</sub>, r<sub>y</sub>, r<sub>o</sub>", `${fx(p.rx)}, ${fx(p.ry)}, ${fx(p.ro)}`, "mm"],
    ["Bends", r.bends, ""],
  ];
  if (r.yield) rows.push(["P<sub>y</sub> = A f<sub>y</sub>", fmt(r.yield.P / 1e3, 4), "kN"], ["M<sub>y</sub> (x, first yield)", fmt(r.yield.Mxx / 1e6, 4), "kN·m"]);
  $("propTable").innerHTML = rows.map((x) => `<tr><td>${x[0]}</td><td class="num">${x[1]}</td><td class="muted">${x[2]}</td></tr>`).join("");
}

function renderMfg() {
  const m = state.section && state.section.manufacturing;
  if (!m) { $("mfgBox").innerHTML = ""; return; }
  const badge = (f) => f.ok === null ? `<span class="badge info">info</span>` : f.ok ? `<span class="badge good">pass</span>` : `<span class="badge bad">fail</span>`;
  const basis = (f) => `<span class="badge ${f.basis === "assumption" ? "warn" : "info"}">${esc(f.basis)}${f.confirmed ? "" : ", unconfirmed"}</span>`;
  $("mfgBox").innerHTML = `<table>${m.findings.map((f) => `<tr><td>${esc(f.check)}<br>${basis(f)}</td><td class="num">${f.value === null ? "" : fmt(f.value, 4)}${f.limit !== null && f.limit !== undefined ? " / " + fmt(f.limit, 4) : ""} ${esc(f.unit || "")}</td><td>${badge(f)}</td></tr>`).join("")}</table>
    <div class="${m.summary.all_ok ? "infobox" : "warnbox"}">${esc(m.summary.message)}</div>`;
  if (!$("mfgRules").value) $("mfgRules").value = JSON.stringify(m.rules, null, 1);
}

/* ------------------------------------------------------------------ analysis */
async function runAnalysis() {
  const spec = readSpec();
  if (!spec.actions.length) { alertBox("Select at least one action."); return; }
  $("run").disabled = true;
  setProgress(0.01, "Queued…");
  const t0 = performance.now();
  try {
    const r = await call("analyse", { spec });
    if (r.ok === false) throw new Error(r.error || "Section failed the geometry checks.");
    state.result = r;
    state.act = spec.actions.includes(state.act) ? state.act : spec.actions[0];
    state.sel = null;
    setProgress(1, `Done in ${((performance.now() - t0) / 1000).toFixed(1)} s (engine ${fx(r.runtime_s)} s).`);
    $("addCmp").disabled = false;
    renderResults();
    if (JSON.stringify(readSpec()) !== JSON.stringify(spec)) markStale();
  } catch (e) {
    setProgress(0, "");
    $("progMsg").innerHTML = `<div class="errbox">${esc(e.message)}</div>`;
  } finally {
    $("run").disabled = false;
  }
}
function alertBox(msg) { $("progMsg").innerHTML = `<div class="warnbox">${esc(msg)}</div>`; }

function renderResults() {
  const r = state.result;
  if (!r) return;
  state.stale = false;
  ["sigPlot", "partPlot", "modePlot", "critBox", "dsmBox", "passBox"].forEach((id) => $(id).classList.remove("stale"));
  $("sigEmpty").classList.add("hide"); $("modeEmpty").classList.add("hide");
  renderPass();
  const acts = Object.keys(r.actions);
  $("actSeg").innerHTML = acts.map((a) => `<button data-a="${a}" class="${a === state.act ? "active" : ""}">${ACT[a].name}</button>`).join("");
  $("actSeg").querySelectorAll("button").forEach((b) => b.onclick = () => { state.act = b.dataset.a; state.sel = null; renderResults(); });
  plotSignature();
  renderCritical();
  renderDSM();
  const ar = r.actions[state.act];
  const crit = ar.critical;
  const i0 = crit && crit.L && crit.L.index !== undefined ? crit.L.index : nearestIndex(ar.signature.lengths, crit && crit.L ? crit.L.length : ar.signature.lengths[0]);
  selectMode(state.sel ?? i0);
}

function nearestIndex(arr, v) { let b = 0; arr.forEach((x, i) => { if (Math.abs(Math.log(x / v)) < Math.abs(Math.log(arr[b] / v))) b = i; }); return b; }

function plotSignature() {
  if (!window.Plotly) { $("sigPlot").innerHTML = `<div class="errbox">Plotly could not be loaded (check the network connection).</div>`; return; }
  const ar = state.result.actions[state.act], s = ar.signature;
  const k = state.y === "lf" ? 1 : ar.ref_load / ACT[state.act].div;
  const ylab = state.y === "lf" ? "Load factor (critical / yield)" : `Critical ${ACT[state.act].sym}<sub>cr</sub> (${ACT[state.act].unit})`;
  const L = s.lengths;
  const tr = [{ x: L, y: s.load_factor.map((v) => v * k), name: "Conventional FSM (mode 1)", mode: "lines+markers", line: { color: COL.conv, width: 2 }, marker: { size: 4 },
    hovertemplate: "L = %{x:.1f} mm<br>%{y:.4g}<extra>conventional</extra>" }];
  for (const m of ["L", "D", "G"]) if (s.pure && s.pure[m]) tr.push({ x: L, y: s.pure[m].map((v) => v * k), name: `cFSM pure ${m}`, mode: "lines", line: { color: COL[m], dash: "dash", width: 1.5 }, hovertemplate: `%{y:.4g}<extra>pure ${m}</extra>` });
  const c = ar.critical, pts = [];
  for (const m of ["L", "D"]) if (c[m]) pts.push({ m, x: c[m].length, y: c[m].load_factor * k, txt: `${m === "L" ? "Local" : "Distortional"}: ${fmt(c[m].load_factor * k, 3)} at ${fx(c[m].length, 0)} mm` });
  const g = ar.global;
  const gl = g.fsm && g.fsm.load_factor_global;
  if (gl) pts.push({ m: "G", x: g.length, y: gl * k, txt: `Global (member ${fx(g.length, 0)} mm, ${g.bc}): ${fmt(gl * k, 3)}` });
  tr.push({ x: pts.map((p) => p.x), y: pts.map((p) => p.y), mode: "markers+text", text: pts.map((p) => p.m), textposition: "top center", name: "Critical points",
    marker: { size: 11, symbol: "diamond", color: pts.map((p) => COL[p.m]), line: { color: "#fff", width: 1 } }, hovertext: pts.map((p) => p.txt), hoverinfo: "text" });
  const yc = pts.length ? Math.max(...pts.map((p) => p.y)) : Math.min(...s.load_factor) * k;
  const lay = { margin: { l: 56, r: 8, t: 8, b: 40 }, xaxis: { type: "log", title: "Half-wavelength (mm)", gridcolor: "#eef2f7" },
    yaxis: { title: ylab, range: [0, Math.max(yc * 2.2, Math.min(...s.load_factor) * k * 3)], gridcolor: "#eef2f7" },
    legend: { orientation: "v", x: 1, xanchor: "right", y: 1, bgcolor: "rgba(255,255,255,0.85)", bordercolor: "#e2e8f0", borderwidth: 1, font: { size: 9.5 } }, hovermode: "closest", plot_bgcolor: "#fff", paper_bgcolor: "#fff", font: { size: 11 },
    shapes: [{ type: "line", x0: g.length, x1: g.length, yref: "paper", y0: 0, y1: 1, line: { color: COL.G, width: 1, dash: "dot" } }] };
  Plotly.react("sigPlot", tr, lay, { responsive: true, displaylogo: false });
  const el = $("sigPlot");
  el.removeAllListeners && el.removeAllListeners("plotly_click");
  el.on("plotly_click", (d) => { const p = d.points[0]; if (p.curveNumber === 0 || (p.data.name || "").startsWith("cFSM")) selectMode(nearestIndex(L, p.x)); });
  if (s.participation) {
    const P = s.participation, names = ["G", "D", "L", "O"];
    Plotly.react("partPlot", names.map((n, j) => ({ x: L, y: P.map((r) => r[j]), name: n, stackgroup: "one", line: { width: 0.5, color: COL[n] }, hovertemplate: `${n}: %{y:.0f}%<extra></extra>` })),
      { margin: { l: 60, r: 10, t: 4, b: 30 }, xaxis: { type: "log", gridcolor: "#eef2f7" }, yaxis: { range: [0, 100], title: "%" }, showlegend: true, legend: { orientation: "h", x: 0, y: 1.25, font: { size: 10 } }, font: { size: 10 } },
      { responsive: true, displaylogo: false, displayModeBar: false });
  } else Plotly.purge("partPlot");
}

function renderPass() {
  const r = state.result, box = $("passBox");
  if (!r) return;
  const basis = $("basis").value;
  const acts = { P: NUM("Pu") || 0, Mxx: NUM("Mu") || 0, Myy: NUM("Myu") || 0 };
  const rows = [];
  let allOk = true, any = false;
  for (const [a, applied] of Object.entries(acts)) {
    if (applied <= 0) continue;
    const ar = r.actions[a], u = ACT[a];
    if (!ar) { rows.push(`<tr><td>${u.name}</td><td colspan="3" class="muted">not analysed: tick this action and run again</td></tr>`); allOk = false; continue; }
    const d = ar.dsm;
    if (d.error) { rows.push(`<tr><td>${u.name}</td><td colspan="3"><span class="badge bad">no result</span> ${esc(d.error)}</td></tr>`); allOk = false; continue; }
    any = true;
    const res = d.design[basis].value / u.div, ut = applied / res, ok = ut <= 1;
    allOk = allOk && ok;
    const col = ut <= 0.8 ? "var(--good)" : ut <= 1 ? "var(--warn)" : "var(--bad)";
    rows.push(`<tr><td>${u.name}<div class="util"><div style="width:${Math.min(100, ut * 100)}%;background:${col}"></div></div></td><td class="num">${fmt(applied, 4)} / ${fmt(res, 4)} ${u.unit}</td><td class="num"><b>${fx(ut * 100, 0)}%</b></td><td><span class="badge ${ok ? "good" : "bad"}">${ok ? "PASS" : "FAIL"}</span></td></tr>`);
  }
  const geomOk = r.ok && !(r.checks || []).some((c) => c.level === "error");
  const mf = r.manufacturing && r.manufacturing.summary;
  rows.push(`<tr><td>Geometry checks</td><td></td><td></td><td><span class="badge ${geomOk ? "good" : "bad"}">${geomOk ? "PASS" : "FAIL"}</span></td></tr>`);
  if (mf) rows.push(`<tr><td>Manufacturing screen <span class="badge warn">placeholder limits</span></td><td></td><td></td><td><span class="badge ${mf.all_ok ? "good" : "bad"}">${mf.all_ok ? "PASS" : "FAIL"}</span></td></tr>`);
  const comb = acts.P > 0 && (acts.Mxx > 0 || acts.Myy > 0);
  box.innerHTML = `<div class="verdict">${any ? `<span class="badge big ${allOk ? "good" : "bad"}">${allOk ? "PASS" : "FAIL"}</span> ${allOk ? "All checked actions are within the design resistance" : "At least one check fails"}` : "Enter a design action above zero to check it."}</div>
    <table><tr><th>Check</th><th class="num">Action / resistance</th><th class="num">Utilisation</th><th></th></tr>${rows.join("")}</table>
    <div class="small muted">${basis} resistances from AISI S100-16 DSM at the member length and end conditions above. Each action is checked on its own.</div>
    ${comb ? `<div class="warnbox">Combined compression and bending (AISI H1.2 interaction) is not checked yet: each action is checked separately.</div>` : ""}`;
  box.classList.remove("muted");
}

function renderCritical() {
  const ar = state.result.actions[state.act], c = ar.critical, g = ar.global, u = ACT[state.act];
  const ref = ar.ref_load / u.div;
  const pt = (p) => p ? `${fx(p.G, 0)}/${fx(p.D, 0)}/${fx(p.L, 0)}` : "";
  const row = (name, lf, L, short, long, p) => `<tr title="${esc(long || short)}"><td>${name}</td><td class="num">${fmt(lf, 4)}</td><td class="num">${fmt(lf * ref, 4)}</td><td class="num">${L === null ? "" : fx(L, 0)}</td><td class="num small muted">${pt(p)}</td><td class="small muted">${short}</td></tr>`;
  const src = (x) => x && x.startsWith("conventional FSM at") ? "FSM at pure-mode L<sub>cr</sub> ⚠" : "FSM minimum";
  let h = `<table><tr><th>Mode</th><th class="num">Load factor</th><th class="num">${u.sym}<sub>cr</sub> (${u.unit})</th><th class="num">L<sub>cr</sub> (mm)</th><th class="num" title="Modal participation: global / distortional / local (%)">G/D/L %</th><th>Source</th></tr>`;
  if (c.L) h += row("<b>Local</b>", c.L.load_factor, c.L.length, src(c.L.source), c.L.source, c.L.participation);
  if (c.D) h += row("<b>Distortional</b>", c.D.load_factor, c.D.length, src(c.D.source), c.D.source, c.D.participation);
  if (g.fsm && g.fsm.load_factor_global) h += row(`<b>Global</b> (FSM, ${g.bc})`, g.fsm.load_factor_global, g.length, "FSM at member length", `mode ${g.fsm.global_mode_index + 1} at member length; classified on ${g.fsm.classified_on}`, arrPart(g.fsm.global_mode_participation));
  if (g.analytical && g.analytical.load_factor) h += row("Global (closed form)", g.analytical.load_factor, g.length, "AISI closed form", (g.analytical.equation || "") + (g.analytical.mode ? `; ${g.analytical.mode}` : ""), null);
  if (c.L_pure) h += row("Pure local (cFSM)", c.L_pure.load_factor, c.L_pure.length, "information", "cFSM pure local mode, for information", null);
  if (c.D_pure) h += row("Pure distortional (cFSM)", c.D_pure.load_factor, c.D_pure.length, "information", "cFSM pure distortional mode, for information", null);
  h += `</table><div class="small muted">Reference (yield) ${u.sym}<sub>y</sub> = ${fmt(ref, 4)} ${u.unit}. Critical = load factor × reference.</div>`;
  const w = (c.warnings || []);
  if (w.length) h += w.map((x) => `<div class="warnbox">${esc(x)}</div>`).join("");
  $("critBox").innerHTML = h;
  $("critBox").classList.remove("muted");
}
const SLN = { lambda_c: "λc", lambda_l: "λℓ", lambda_d: "λd", "Mcre/My": "Mcre/My", "Pcre/Py": "Pcre/Py" };
const partTxt = (p) => p ? ` <span class="muted">(G ${fx(p.G, 0)}, D ${fx(p.D, 0)}, L ${fx(p.L, 0)}, O ${fx(p.O, 0)} %)</span>` : "";
const arrPart = (a) => a ? { G: a[0], D: a[1], L: a[2], O: a[3] } : null;

function renderDSM() {
  const ar = state.result.actions[state.act], d = ar.dsm, u = ACT[state.act];
  if (d.error) { $("dsmBox").innerHTML = `<div class="errbox">${esc(d.error)}</div>`; return; }
  const isP = d.action === "compression", S = isP ? "P" : "M", div = u.div;
  const el = d.elastic;
  const crit = isP ? [el.Pcrl, el.Pcrd, el.Pcre] : [el.Mcrl, el.Mcrd, el.Mcre];
  const nom = [d.nominal.local, d.nominal.distortional, d.nominal.global];
  const names = ["Local (local-global interaction)", "Distortional", "Global"];
  const keys = ["local", "distortional", "global"];
  let h = `<div class="small"><b>${esc(d.standard)}</b>${d.edition !== "S100-16" ? ' <span class="badge warn">experimental</span>' : ""}</div>
  <table><tr><th>Mode</th><th class="num">${S}<sub>cr</sub></th><th class="num">${S}<sub>cr</sub>/${S}<sub>y</sub></th><th class="num">Nominal ${S}<sub>n</sub></th></tr>`;
  keys.forEach((k, j) => { h += `<tr class="${d.governing_mode === k ? "gov" : ""}"><td>${names[j]}</td><td class="num">${crit[j] === null || !isFinite(crit[j]) ? "∞ (braced)" : fmt(crit[j] / div, 4)}</td><td class="num">${crit[j] === null || !isFinite(crit[j]) ? "–" : fmt(crit[j] / d.yield, 3)}</td><td class="num">${fmt(nom[j] / div, 4)}</td></tr>`; });
  h += `</table>
  <table style="margin-top:6px"><tr><td>Yield ${S}<sub>y</sub></td><td class="num">${fmt(d.yield / div, 4)} ${u.unit}</td></tr>
  <tr class="gov"><td>Nominal ${S}<sub>n</sub> (governed by ${esc(d.governing_mode)})</td><td class="num">${fmt(d.Rn / div, 4)} ${u.unit}</td></tr>
  <tr><td>LRFD φ${S}<sub>n</sub> (φ = ${d.design.LRFD.phi})</td><td class="num">${fmt(d.design.LRFD.value / div, 4)} ${u.unit}</td></tr>
  <tr><td>ASD ${S}<sub>n</sub>/Ω (Ω = ${d.design.ASD.Omega})</td><td class="num">${fmt(d.design.ASD.value / div, 4)} ${u.unit}</td></tr>
  <tr><td>${S}<sub>n</sub>/${S}<sub>y</sub></td><td class="num">${fmt(d.Rn / d.yield, 3)}</td></tr></table>
  <div class="small muted">Slenderness: ${Object.entries(d.slenderness).map(([k, v]) => `${esc(SLN[k] || k)} = ${fmt(v, 3)}`).join("; ")}</div>
  <details><summary>Equations and intermediate values</summary><table>${d.steps.map((s) => `<tr><td>${esc(s.name)}<br><span class="eq">${esc(s.equation)}</span>${s.note ? `<br><span class="muted">${esc(s.note)}</span>` : ""}</td><td class="num">${s.value === null ? "" : fmt(s.value, 5)}</td><td class="muted">${esc(s.clause)}</td></tr>`).join("")}</table></details>`;
  const notes = (d.notes || []).concat(d.warnings || []);
  if (notes.length) h += notes.map((x) => `<div class="infobox">${esc(x)}</div>`).join("");
  h += `<div class="warnbox">AISI S100 DSM, not EN 1993-1-3. No inelastic reserve, shear, web crippling, combined actions or connection checks.</div>`;
  $("dsmBox").innerHTML = h;
  $("dsmBox").classList.remove("muted");
}

/* ------------------------------------------------------------------ mode shapes */
function modeAt(i) {
  const r = state.result, ar = r.actions[state.act], s = ar.signature, n = r.section.nodes.length;
  const d = s.shapes[i][0];
  const u = [], v = [], w = [], th = [];
  for (let k = 0; k < n; k++) { u.push(d[2 * k]); v.push(d[2 * k + 1]); w.push(d[2 * n + 2 * k]); th.push(d[2 * n + 2 * k + 1]); }
  const sc = Math.max(...u.map(Math.abs), ...w.map(Math.abs), 1e-30);
  return { L: s.lengths[i], lf: s.load_factor[i], u: u.map((x) => x / sc), v: v.map((x) => x / sc), w: w.map((x) => x / sc), part: s.participation ? s.participation[i] : null };
}

function selectMode(i) {
  state.sel = i;
  state.camera = null;
  const m = modeAt(i), u = ACT[state.act], ref = state.result.actions[state.act].ref_load / u.div;
  $("modeInfo").innerHTML = `L = ${fx(m.L, 1)} mm · load factor ${fmt(m.lf, 4)} (${fmt(m.lf * ref, 4)} ${u.unit})` + (m.part ? ` · G ${fx(m.part[0], 0)} D ${fx(m.part[1], 0)} L ${fx(m.part[2], 0)} O ${fx(m.part[3], 0)} %` : "");
  drawMode(1);
}

function drawMode(f) {
  if (!window.Plotly || state.sel === null) return;
  const r = state.result, N = r.section.nodes, E = r.section.elements, m = modeAt(state.sel);
  const xs = N.map((p) => p[0]), ys = N.map((p) => p[1]);
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  const a = parseFloat($("amp").value) * span * f;
  if (state.view === "2d") {
    const und = { x: [], y: [] }, def = { x: [], y: [] };
    for (const e of E) { und.x.push(N[e[0]][0], N[e[1]][0], null); und.y.push(N[e[0]][1], N[e[1]][1], null); def.x.push(N[e[0]][0] + a * m.u[e[0]], N[e[1]][0] + a * m.u[e[1]], null); def.y.push(N[e[0]][1] + a * m.w[e[0]], N[e[1]][1] + a * m.w[e[1]], null); }
    Plotly.react("modePlot", [
      { ...und, mode: "lines", line: { color: "#cbd5e1", width: 3 }, name: "Undeformed", hoverinfo: "skip" },
      { ...def, mode: "lines", line: { color: COL.L, width: 2.5 }, name: "Buckled (mid half-wave)", hoverinfo: "skip" },
    ], { margin: { l: 40, r: 10, t: 10, b: 30 }, xaxis: { scaleanchor: "y", gridcolor: "#eef2f7", title: "x (mm)" }, yaxis: { gridcolor: "#eef2f7", title: "y (mm)" }, showlegend: true, legend: { x: 1, xanchor: "right", y: 1, bgcolor: "rgba(255,255,255,0.85)" }, font: { size: 10 } }, { responsive: true, displaylogo: false });
  } else {
    const nhw = Math.max(1, Math.min(10, parseInt($("nhw").value) || 1));
    const Lm = m.L * nhw, ns = Math.max(12, 10 * nhw);
    const X = [], Y = [], Z = [], C = [], I = [], J = [], K = [];
    const nn = N.length;
    for (let s = 0; s <= ns; s++) {
      const z = Lm * s / ns, sn = Math.sin(Math.PI * z / m.L), cs = Math.cos(Math.PI * z / m.L);
      for (let k = 0; k < nn; k++) {
        X.push(N[k][0] + a * m.u[k] * sn); Y.push(N[k][1] + a * m.w[k] * sn); Z.push(z + a * m.v[k] * cs);
        C.push(Math.hypot(m.u[k] * sn, m.w[k] * sn));
      }
    }
    for (let s = 0; s < ns; s++) for (const e of E) {
      const p = s * nn + e[0], q = s * nn + e[1], p2 = p + nn, q2 = q + nn;
      I.push(p, q); J.push(q, q2); K.push(p2, p2);
    }
    const wx = Math.max(...xs) - Math.min(...xs), wy = Math.max(...ys) - Math.min(...ys), dm = Math.max(wx, wy, 1);
    const ar3 = { x: Math.min(Lm / dm, 3.5), y: Math.max(wx / dm, 0.15), z: Math.max(wy / dm, 0.15) };
    const eye = { x: 0.5 * ar3.x + 0.7, y: -(0.55 * ar3.x + 1.5), z: 0.8 + 0.2 * ar3.x };
    Plotly.react("modePlot", [{ type: "mesh3d", x: Z, y: X, z: Y, i: I, j: J, k: K, intensity: C, colorscale: "Viridis", showscale: false, flatshading: true, hoverinfo: "skip",
      lighting: { ambient: 0.65, diffuse: 0.6, specular: 0.1 } }],
      { margin: { l: 0, r: 0, t: 0, b: 0 }, scene: { aspectmode: "manual", aspectratio: ar3, xaxis: { title: "along member (mm)" }, yaxis: { title: "x" }, zaxis: { title: "y" }, camera: state.camera || { eye } } },
      { responsive: true, displaylogo: false });
    const el = $("modePlot");
    el.removeAllListeners && el.removeAllListeners("plotly_relayout");
    el.on && el.on("plotly_relayout", (ev) => { if (ev["scene.camera"]) state.camera = ev["scene.camera"]; });
  }
}

let animT = null;
function toggleAnim() {
  state.animating = !state.animating;
  $("anim").textContent = state.animating ? "Stop" : "Animate";
  if (!state.animating) { clearTimeout(animT); drawMode(1); return; }
  const step = () => { if (!state.animating) return; state.phase += 0.35; drawMode(Math.sin(state.phase)); animT = setTimeout(step, state.view === "3d" ? 90 : 50); };
  step();
}

/* ------------------------------------------------------------------ comparison */
function loadCmp() { try { return JSON.parse(localStorage.getItem("cfsdsm.compare") || "[]"); } catch (e) { return []; } }
function saveCmp(list) { try { localStorage.setItem("cfsdsm.compare", JSON.stringify(list)); } catch (e) { alertBox("Comparison could not be stored (browser storage full or blocked)."); } }
function addToComparison(label) {
  const r = state.result; if (!r) return;
  const fam = state.families[r.section.family];
  const sp = r.input.section;
  const name = (typeof label === "string" && label) ? label : (fam ? fam.label : "Custom") + (sp.params ? " " + Object.entries(sp.params).filter(([k]) => k !== "lip_angle" || sp.params[k]).map(([k, v]) => `${k}${v}`).join(" ") : "") + ` t${sp.t}`;
  const entry = { name, when: new Date().toISOString(), spec: r.input, section: { nodes: r.section.nodes, elements: r.section.elements }, mass: r.mass_per_m, A: r.properties.A, Ixx: r.properties.Ixx, actions: {} };
  for (const [a, ar] of Object.entries(r.actions)) {
    const d = ar.dsm, c = ar.critical, gl = ar.global.fsm && ar.global.fsm.load_factor_global;
    entry.actions[a] = { ref: ar.ref_load, Rn: d.Rn ?? null, LRFD: d.design ? d.design.LRFD.value : null, ASD: d.design ? d.design.ASD.value : null, gov: d.governing_mode || d.error,
      crL: c.L ? c.L.load_factor * ar.ref_load : null, crD: c.D ? c.D.load_factor * ar.ref_load : null, crG: gl ? gl * ar.ref_load : null,
      el: d.elastic || null, nom: d.nominal || null, slender: d.slenderness || null, hw: d.critical_half_wavelengths || null, brace: d.distortional_brace ? d.distortional_brace.length : null,
      lengths: ar.signature.lengths, cr: ar.signature.load_factor.map((v) => v * ar.ref_load) };
  }
  const list = loadCmp(); list.push(entry); saveCmp(list);
  $("progMsg").innerHTML = `<span class="badge good">Added</span> ${esc(name)} (${list.length} in comparison)`;
  renderCompare();
}
function renderCompare() {
  const list = loadCmp();
  const acts = ["P", "Mxx", "Myy"].filter((a) => list.some((e) => e.actions[a]));
  if (!acts.includes(state.cmpAct)) state.cmpAct = acts[0] || "P";
  $("cmpAct").innerHTML = acts.map((a) => `<button data-a="${a}" class="${a === state.cmpAct ? "active" : ""}">${a}</button>`).join("");
  $("cmpAct").querySelectorAll("button").forEach((b) => b.onclick = () => { state.cmpAct = b.dataset.a; renderCompare(); });
  if (!list.length) { $("cmpTable").innerHTML = `<tr><td class="muted">No sections added yet.</td></tr>`; if (window.Plotly) { Plotly.purge("cmpShapes"); Plotly.purge("cmpSig"); } return; }
  let h = `<tr><th>#</th><th>Section</th><th class="num">Mass (kg/m)</th><th class="num">A (mm²)</th>`;
  for (const a of acts) h += `<th class="num">${a}: ${ACT[a].sym}<sub>n</sub> (${ACT[a].unit})</th><th class="num">${a}: LRFD</th><th>${a}: governs</th><th class="num">${a}: ${ACT[a].sym}<sub>n</sub> per kg/m</th>`;
  h += `<th></th></tr>`;
  const best = {};
  for (const a of acts) best[a] = Math.max(...list.map((e) => e.actions[a] && e.actions[a].Rn ? e.actions[a].Rn / e.mass : 0));
  list.forEach((e, k) => {
    h += `<tr><td>${k + 1}</td><td>${esc(e.name)}</td><td class="num">${fmt(e.mass, 4)}</td><td class="num">${fmt(e.A, 4)}</td>`;
    for (const a of acts) { const x = e.actions[a]; const eff = x && x.Rn ? x.Rn / e.mass : null;
      h += x ? `<td class="num">${fmt(x.Rn / ACT[a].div, 4)}</td><td class="num">${fmt(x.LRFD / ACT[a].div, 4)}</td><td>${esc(x.gov || "")}</td><td class="num">${eff ? fmt(eff / ACT[a].div, 4) : "–"}${eff && eff === best[a] ? ' <span class="badge good">best</span>' : ""}</td>` : `<td></td><td></td><td></td><td></td>`; }
    h += `<td><button data-del="${k}" type="button">Remove</button> <button data-load="${k}" type="button">Load</button></td></tr>`;
  });
  $("cmpTable").innerHTML = h;
  renderCmpDetail(list, acts);
  $("cmpTable").querySelectorAll("[data-del]").forEach((b) => b.onclick = () => { const l = loadCmp(); l.splice(+b.dataset.del, 1); saveCmp(l); renderCompare(); });
  $("cmpTable").querySelectorAll("[data-load]").forEach((b) => b.onclick = () => { writeSpec(loadCmp()[+b.dataset.load].spec); switchTab("design"); schedulePreview(); });
  if (!window.Plotly) return;
  const palette = ["#2563eb", "#d97706", "#16a34a", "#dc2626", "#7c3aed", "#0891b2", "#be185d", "#4d7c0f"];
  Plotly.react("cmpShapes", list.map((e, k) => { const x = [], y = []; e.section.elements.forEach((el) => { x.push(e.section.nodes[el[0]][0], e.section.nodes[el[1]][0], null); y.push(e.section.nodes[el[0]][1], e.section.nodes[el[1]][1], null); }); return { x, y, mode: "lines", name: `${k + 1}`, line: { color: palette[k % 8], width: 2 } }; }),
    { margin: { l: 40, r: 10, t: 10, b: 30 }, xaxis: { scaleanchor: "y" }, legend: { orientation: "h" }, font: { size: 10 } }, { responsive: true, displaylogo: false });
  const a = state.cmpAct;
  const ents = list.filter((e) => e.actions[a]);
  // scale to the buckling range of interest: the long-wave tail of a braced member tends to zero, so
  // 3 x min(curve) flattens everything; use the local/distortional critical values where available
  const crit = ents.map((e) => Math.max(e.actions[a].crL || 0, e.actions[a].crD || 0)).filter((v) => v > 0);
  const ymax = (crit.length ? 1.8 * Math.max(...crit) : 3 * Math.max(...ents.map((e) => Math.min(...e.actions[a].cr)))) / ACT[a].div;
  Plotly.react("cmpSig", ents.map((e, k) => ({ x: e.actions[a].lengths, y: e.actions[a].cr.map((v) => v / ACT[a].div), mode: "lines", name: `${list.indexOf(e) + 1}`, line: { color: palette[list.indexOf(e) % 8] } })),
    { margin: { l: 60, r: 10, t: 10, b: 40 }, xaxis: { type: "log", title: "Half-wavelength (mm)" }, yaxis: { title: `${ACT[a].sym}cr (${ACT[a].unit})`, range: [0, ymax] }, legend: { orientation: "h" }, font: { size: 10 } }, { responsive: true, displaylogo: false });
}
/* side-by-side DSM detail: every entry against entry 1 (the reference) */
const pct = (a, b) => (a == null || b == null || !b) ? null : 100 * (a / b - 1);
const sgn = (v, d = 1) => v == null || !isFinite(v) ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d) + "%";
function cmpRows(e, a) {
  const x = e.actions[a]; if (!x) return null;
  const div = ACT[a].div, s = ACT[a].sym, el = x.el || {}, nom = x.nom || {}, sl = x.slender || {}, hw = x.hw || {};
  const ec = a === "P" ? [el.Pcrl, el.Pcrd, el.Pcre] : [el.Mcrl, el.Mcrd, el.Mcre];
  return [
    ["Mass (kg/m)", e.mass, 4, true],
    [`${s}<sub>y</sub> (${ACT[a].unit})`, x.ref / div, 4],
    [`${s}<sub>crℓ</sub> / ${s}<sub>y</sub>`, ec[0] != null ? ec[0] / x.ref : null, 3],
    [`${s}<sub>crd</sub> / ${s}<sub>y</sub>`, ec[1] != null ? ec[1] / x.ref : null, 3],
    ["Distortional half-wavelength used (mm)", hw.distortional, 4, false, x.brace ? " (brace L<sub>m</sub>)" : " (free minimum)"],
    ["λ<sub>ℓ</sub>", sl.lambda_l, 3, true],
    ["λ<sub>d</sub>", sl.lambda_d, 3, true],
    [`${s}<sub>nℓ</sub> local (${ACT[a].unit})`, nom.local != null ? nom.local / div : null, 4],
    [`${s}<sub>nd</sub> distortional (${ACT[a].unit})`, nom.distortional != null ? nom.distortional / div : null, 4],
    [`${s}<sub>n</sub> DSM (${ACT[a].unit})`, x.Rn != null ? x.Rn / div : null, 4],
    ["Governing mode", x.gov, 0],
    [`${s}<sub>n</sub> per kg/m`, x.Rn != null ? x.Rn / div / e.mass : null, 4],
  ];
}
function renderCmpDetail(list, acts) {
  const box = $("cmpVerdict"); if (!box) return;
  const a = acts.includes("Mxx") ? "Mxx" : acts[0];
  if (list.length < 2 || !a || !list[0].actions[a]) { box.innerHTML = ""; return; }
  const ref = list[0], rr = cmpRows(ref, a);
  let h = `<div class="tableWrap"><table class="cmpDetail"><tr><th>${a}: DSM detail</th>`;
  list.forEach((e, k) => { h += `<th class="num">${k + 1}. ${esc(e.name)}</th>` + (k ? `<th class="num">Δ vs 1</th>` : ""); });
  h += `</tr>`;
  const rows = list.map((e) => cmpRows(e, a));
  rr.forEach((row, i) => {
    h += `<tr><td>${row[0]}</td>`;
    rows.forEach((r, k) => {
      const v = r ? r[i][1] : null;
      h += `<td class="num">${row[2] === 0 ? esc(v || "–") : fmt(v, row[2])}${r && r[i][4] ? `<span class="small muted">${r[i][4]}</span>` : ""}</td>`;
      if (k) h += `<td class="num">${row[2] === 0 ? "" : sgn(pct(v, row[1]))}</td>`;
    });
    h += `</tr>`;
  });
  h += `</table></div>`;
  const lines = list.slice(1).map((e, k) => {
    const x = e.actions[a], x0 = ref.actions[a]; if (!x || !x0 || x.Rn == null || x0.Rn == null) return "";
    const dm = pct(e.mass, ref.mass), dr = pct(x.Rn, x0.Rn), ok = x.Rn >= x0.Rn;
    return `<div class="${ok ? "okbox" : "warnbox"}"><span class="badge ${ok ? "good" : "bad"}">${ok ? "DSM confirms" : "DSM does not confirm"}</span> `
      + `${k + 2}. ${esc(e.name)} is ${sgn(dm)} in mass and ${sgn(dr)} in DSM ${ACT[a].sym}<sub>n</sub> against 1. ${esc(ref.name)} `
      + `(${fmt(x.Rn / ACT[a].div, 4)} vs ${fmt(x0.Rn / ACT[a].div, 4)} ${ACT[a].unit}, ${esc(x.gov)} vs ${esc(x0.gov)} governs).</div>`;
  }).join("");
  const braces = new Set(list.map((e) => e.actions[a] ? e.actions[a].brace : null));
  const note = braces.size > 1 ? `<div class="warnbox">The entries do not all use the same distortional brace spacing, so the comparison is not like for like.</div>` : "";
  box.innerHTML = lines + note + h;
}
async function loadComparisonSet(file) {
  let set;
  try { set = JSON.parse(await file.text()); } catch (e) { alertBox("Comparison set is not valid JSON: " + e.message); return; }
  const entries = Array.isArray(set) ? set : set.entries;
  if (!Array.isArray(entries) || !entries.length) { alertBox("Comparison set has no entries (expected {\"entries\": [{\"label\", \"spec\"}]})."); return; }
  saveCmp([]); renderCompare(); switchTab("design");
  for (const [k, en] of entries.entries()) {
    writeSpec(en.spec || en.input || en); schedulePreview();
    $("progMsg").textContent = `Comparison set: analysing ${k + 1} of ${entries.length} (${en.label || "section"})…`;
    state.result = null;
    await runAnalysis();
    if (!state.result) { alertBox(`Entry ${k + 1} (${en.label || "section"}) could not be analysed; the set was stopped.`); return; }
    addToComparison(en.label);
  }
  switchTab("compare");
}
function saveComparisonSet() {
  const list = loadCmp();
  if (!list.length) { alertBox("Nothing to save: the comparison is empty."); return; }
  download("comparison_set.json", JSON.stringify({ title: "cfsdsm comparison set", entries: list.map((e) => ({ label: e.name, spec: e.spec })) }, null, 1), "application/json");
}
function compareCsv() {
  const list = loadCmp();
  const rows = [["section", "mass_kg_per_m", "A_mm2", "action", "Rn", "LRFD", "ASD", "governing", "cr_local", "cr_distortional", "cr_global", "units"]];
  list.forEach((e) => Object.entries(e.actions).forEach(([a, x]) => rows.push([e.name, e.mass, e.A, a, x.Rn, x.LRFD, x.ASD, x.gov, x.crL, x.crD, x.crG, a === "P" ? "N" : "N mm"])));
  download("comparison.csv", rows.map((r) => r.map(csvCell).join(",")).join("\n"), "text/csv");
}

/* ------------------------------------------------------------------ export and report */
const csvCell = (v) => v === null || v === undefined ? "" : /[,"\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
function download(name, text, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function need() { if (!state.result) { $("reportMsg").textContent = "Run an analysis first."; return false; } $("reportMsg").textContent = ""; return true; }
async function exportSection(fmt) {
  try { const txt = await call("export", { spec: readSpec(), fmt }); download(`section.${fmt}`, txt, fmt === "json" ? "application/json" : "text/plain"); }
  catch (e) { alertBox(e.message); }
}
async function curvesCsv() {
  if (!need()) return;
  for (const [a, ar] of Object.entries(state.result.actions)) download(`signature_${a}.csv`, await call("curves_csv", { result: { signature: ar.signature, ref_load: ar.ref_load } }), "text/csv");
}
function dsmCsv() {
  if (!need()) return;
  const rows = [["action", "edition", "yield", "cr_local", "cr_distortional", "cr_global", "Rn_local", "Rn_distortional", "Rn_global", "Rn", "governing", "LRFD", "ASD", "units"]];
  for (const [a, ar] of Object.entries(state.result.actions)) { const d = ar.dsm; if (d.error) { rows.push([a, d.error]); continue; } const e = d.elastic; const c = a === "P" ? [e.Pcrl, e.Pcrd, e.Pcre] : [e.Mcrl, e.Mcrd, e.Mcre];
    rows.push([a, d.edition, d.yield, ...c, d.nominal.local, d.nominal.distortional, d.nominal.global, d.Rn, d.governing_mode, d.design.LRFD.value, d.design.ASD.value, a === "P" ? "N" : "N mm"]); }
  download("dsm_summary.csv", rows.map((r) => r.map(csvCell).join(",")).join("\n"), "text/csv");
}
function modeCsv() {
  if (!need() || state.sel === null) return;
  const m = modeAt(state.sel), N = state.result.section.nodes;
  const rows = [["# action " + state.act + ", half-wavelength " + m.L + " mm, load factor " + m.lf + "; displacements normalised to max in-plane = 1"], ["node", "x", "y", "u_x", "u_y", "v_longitudinal"]];
  N.forEach((p, k) => rows.push([k, p[0], p[1], m.u[k], m.w[k], m.v[k]]));
  download(`mode_${state.act}_L${Math.round(m.L)}.csv`, rows.map((r) => r.join(",")).join("\n"), "text/csv");
}
async function sigImage(format) {
  if (!need() || !window.Plotly) return;
  await Plotly.downloadImage("sigPlot", { format, filename: `signature_${state.act}`, width: 1000, height: 600, scale: format === "png" ? 2 : 1 });
}
function sectionSvgText() {
  const svg = $("secSvg").cloneNode(true);
  svg.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  svg.querySelectorAll(".dim").forEach((p) => { p.setAttribute("stroke", "#64748b"); p.setAttribute("fill", "none"); });
  svg.querySelectorAll("text").forEach((t) => t.setAttribute("style", "font:10px Arial,sans-serif;fill:#334155"));
  svg.setAttribute("width", "600"); svg.setAttribute("height", "450");
  return svg.outerHTML;
}
async function htmlReport() {
  if (!need()) return;
  const r = state.result, imgs = {};
  const saveAct = state.act;
  if (window.Plotly) for (const a of Object.keys(r.actions)) { state.act = a; plotSignature(); imgs[a] = await Plotly.toImage("sigPlot", { format: "svg", width: 900, height: 480 }); }
  state.act = saveAct; renderResults();
  const p = r.properties, sp = r.input;
  const T = (rows) => `<table>${rows.map((x) => `<tr>${x.map((c, j) => `<td${j ? ' class="num"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</table>`;
  let acts = "";
  for (const [a, ar] of Object.entries(r.actions)) {
    const d = ar.dsm, u = ACT[a], c = ar.critical, g = ar.global;
    acts += `<h2>${u.name} (${a})</h2>${imgs[a] ? `<img src="${imgs[a]}" alt="Signature curve ${a}" style="max-width:100%">` : ""}`;
    acts += `<h3>Elastic buckling</h3>` + T([["Mode", "Load factor", `Critical (${u.unit})`, "Half-wavelength (mm)", "Source"],
      ...(["L", "D"].filter((m) => c[m]).map((m) => [m === "L" ? "Local" : "Distortional", fmt(c[m].load_factor, 4), fmt(c[m].load_factor * ar.ref_load / u.div, 4), fx(c[m].length, 0), esc(c[m].source)])),
      ...(g.fsm && g.fsm.load_factor_global ? [["Global (FSM)", fmt(g.fsm.load_factor_global, 4), fmt(g.fsm.load_factor_global * ar.ref_load / u.div, 4), fx(g.length, 0), `member length, ${g.bc}`]] : []),
      ...(g.analytical && g.analytical.load_factor ? [["Global (closed form)", fmt(g.analytical.load_factor, 4), fmt(g.analytical.load_factor * ar.ref_load / u.div, 4), fx(g.length, 0), esc(g.analytical.equation)]] : [])]);
    if ((c.warnings || []).length) acts += `<p class="note">${c.warnings.map(esc).join("<br>")}</p>`;
    if (d.error) { acts += `<p class="note">DSM: ${esc(d.error)}</p>`; continue; }
    acts += `<h3>DSM (${esc(d.standard)})</h3>` + T([["Quantity", `Value (${u.unit})`], ["Yield", fmt(d.yield / u.div, 4)], ["Nominal, local", fmt(d.nominal.local / u.div, 4)], ["Nominal, distortional", fmt(d.nominal.distortional / u.div, 4)], ["Nominal, global", fmt(d.nominal.global / u.div, 4)],
      [`<b>Nominal R<sub>n</sub> (${esc(d.governing_mode)})</b>`, `<b>${fmt(d.Rn / u.div, 4)}</b>`], [`LRFD (φ = ${d.design.LRFD.phi})`, fmt(d.design.LRFD.value / u.div, 4)], [`ASD (Ω = ${d.design.ASD.Omega})`, fmt(d.design.ASD.value / u.div, 4)]]);
    acts += `<h3>Equations</h3>` + T([["Step", "Value", "Clause"], ...d.steps.map((s) => [`${esc(s.name)}: <i>${esc(s.equation)}</i>`, s.value === null ? "" : fmt(s.value, 5), esc(s.clause)])]);
    if ((d.notes || []).length) acts += `<p class="note">${d.notes.map(esc).join("<br>")}</p>`;
  }
  const m = r.manufacturing;
  const html = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>CFS buckling and DSM report</title><style>
body{font:13px/1.5 Arial,sans-serif;color:#0f172a;max-width:960px;margin:24px auto;padding:0 16px}h1{font-size:20px}h2{font-size:15px;border-bottom:1px solid #cbd5e1;padding-bottom:3px;margin-top:28px}h3{font-size:13px;margin:14px 0 4px}
table{border-collapse:collapse;width:100%;margin:4px 0}td{border-bottom:1px solid #e2e8f0;padding:3px 6px;vertical-align:top}td.num{text-align:right;font-variant-numeric:tabular-nums}.note{background:#fff7ed;border:1px solid #fed7aa;padding:6px 8px;border-radius:6px;font-size:12px}pre{background:#f8fafc;border:1px solid #e2e8f0;padding:8px;font-size:11px;overflow:auto}</style></head><body>
<h1>Cold-formed steel section: elastic buckling and DSM report</h1>
<p>Generated ${esc(new Date().toLocaleString("en-GB"))} with cfsdsm ${esc(r.versions.cfsdsm)}, pyCUFSM ${esc(r.versions.pycufsm)}, NumPy ${esc(r.versions.numpy)} (browser, Pyodide).</p>
<p class="note">Research tool output. AISI S100 Direct Strength Method results are not Eurocode EN 1993-1-3 resistances. Manufacturing limits are placeholders unless marked confirmed. Check every input before use.</p>
<h2>Section</h2>${sectionSvgText()}
${T([["Family", esc((state.families[r.section.family] || {}).label || "custom")], ["Thickness t", `${sp.section.t} mm`], ["Inside radius r", `${sp.section.r} mm`], ...(sp.section.params ? Object.entries(sp.section.params).map(([k, v]) => [esc(PARAM_LABELS[k] || k), String(v)]) : []), ["Dimension basis", sp.section.out_to_out ? "out-to-out" : "centreline"],
  ["Material", `E = ${sp.material.E} MPa, ν = ${sp.material.nu}, fy = ${sp.material.fy} MPa`], ["Member", `L = ${sp.member.length} mm, ${sp.member.bc}, Cb = ${sp.member.Cb}${sp.member.braced ? ", braced" : ""}`]])}
<h3>Properties (centreline, rounded corners as meshed)</h3>${T([["A", `${fmt(p.A, 5)} mm²`], ["Mass", `${fmt(r.mass_per_m, 4)} kg/m`], ["Ixx, Iyy", `${fmt(p.Ixx, 5)}, ${fmt(p.Iyy, 5)} mm⁴`], ["J", `${fmt(p.J, 5)} mm⁴`], ["Cw", p.single_branch ? `${fmt(p.Cw, 5)} mm⁶` : "n/a"], ["Shear centre from centroid", p.single_branch ? `${fx(p.xo, 2)}, ${fx(p.yo, 2)} mm` : "n/a"]])}
${acts}
<h2>Manufacturing screen</h2>${T([["Check", "Value", "Limit", "Result", "Basis"], ...m.findings.map((f) => [esc(f.check), f.value === null ? "" : fmt(f.value, 4) + " " + esc(f.unit || ""), f.limit === null || f.limit === undefined ? "" : fmt(f.limit, 4), f.ok === null ? "info" : f.ok ? "pass" : "FAIL", esc(f.basis + (f.confirmed ? "" : ", unconfirmed"))])])}
<h2>Reproducibility</h2><p>Load this specification in the browser tool (Export and report, Load analysis spec) or run <code>python -m cfsdsm spec.json</code>.</p><pre>${esc(JSON.stringify(sp, null, 1))}</pre>
</body></html>`;
  download("cfs_buckling_dsm_report.html", html, "text/html");
}

/* ------------------------------------------------------------------ tabs, events, start-up */
function switchTab(t) {
  document.querySelectorAll("#mainTabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
  document.querySelectorAll("main.tab").forEach((m) => m.classList.toggle("hide", m.id !== "tab-" + t));
  if (t === "compare") renderCompare();
  if (t === "design" && window.Plotly) setTimeout(() => window.dispatchEvent(new Event("resize")), 50);
}

async function importFile(file) {
  const text = await file.text();
  const ext = file.name.split(".").pop().toLowerCase();
  const fmtName = ext === "txt" ? "csv" : ext;
  try {
    const r = await call("import", { text, fmt: fmtName, t: NUM("t") || 1.5 });
    if (r.spec) { writeSpec(r.spec); }
    else { state.custom = { nodes: r.custom.nodes, elements: r.custom.elements }; $("family").value = "custom"; buildParamFields("custom"); renderCustomTables(); }
    schedulePreview();
  } catch (e) { alertBox("Import failed: " + e.message); }
}

function setPane(group, attr, pane) {
  document.querySelectorAll(`#${group} button`).forEach((b) => b.classList.toggle("active", b.dataset.pane === pane));
  document.querySelectorAll(`[${attr}]`).forEach((c) => c.classList.toggle("off", c.getAttribute(attr) !== pane));
}
function wire() {
  document.querySelectorAll("#inTabs button").forEach((b) => b.onclick = () => setPane("inTabs", "data-in", b.dataset.pane));
  document.querySelectorAll("#outTabs button").forEach((b) => b.onclick = () => setPane("outTabs", "data-out", b.dataset.pane));
  setPane("inTabs", "data-in", "sec"); setPane("outTabs", "data-out", "chk");
  for (const [id, r] of Object.entries(STATIC_SLIDERS)) attachSlider($(id), r[0], r[1], r[2]);
  ["Pu", "Mu", "Myu", "basis"].forEach((id) => $(id).addEventListener("input", renderPass));
  document.querySelectorAll("#mainTabs button").forEach((b) => b.onclick = () => switchTab(b.dataset.tab));
  $("lnkMethods").onclick = (e) => { e.preventDefault(); switchTab("methods"); };
  $("family").onchange = () => {
    const f = $("family").value;
    if (f === "custom") ensureCustom();
    buildParamFields(f); renderCustomTables(); schedulePreview();
  };
  ["t", "r", "oto", "flat_size", "min_flat", "arc", "E", "nu", "fy", "density", "restrained", "flip", "maxEl"].forEach((id) => $(id).addEventListener("input", schedulePreview));
  ["memL", "bc", "Cb", "distBrace", "gsrc", "edition", "braced", "actP", "actMxx", "actMyy", "n_lengths", "lmin", "lmax", "pure"].forEach((id) => $(id).addEventListener("input", markStale));
  $("toCustom").onclick = () => { if (!state.section || !state.section.section) return; state.custom = { nodes: state.section.section.nodes.map((p) => [+p[0].toFixed(3), +p[1].toFixed(3)]), elements: state.section.section.elements.map((e) => [e[0], e[1], e[2]]) }; $("family").value = "custom"; $("maxEl").value = 0; buildParamFields("custom"); renderCustomTables(); schedulePreview(); };
  $("addNode").onclick = () => { const c = state.custom; if (!c) return; const n = c.nodes.length, last = c.nodes[n - 1]; c.nodes.push([last[0] + 10, last[1]]); c.elements.push([n - 1, n, NUM("t")]); renderCustomTables(); schedulePreview(); };
  $("delNode").onclick = () => { const c = state.custom; if (!c || c.nodes.length < 3) return; const n = c.nodes.length - 1; c.nodes.pop(); c.elements = c.elements.filter((e) => e[0] !== n && e[1] !== n); renderCustomTables(); schedulePreview(); };
  $("importFile").onchange = (e) => { if (e.target.files[0]) importFile(e.target.files[0]); e.target.value = ""; };
  $("specFile").onchange = async (e) => { const f = e.target.files[0]; if (!f) return; try { const d = JSON.parse(await f.text()); writeSpec(d.input || d); switchTab("design"); schedulePreview(); } catch (err) { $("reportMsg").textContent = "Could not read spec: " + err.message; } e.target.value = ""; };
  $("expJson").onclick = () => exportSection("json"); $("expCsv").onclick = () => exportSection("csv"); $("expDxf").onclick = () => exportSection("dxf");
  $("run").onclick = runAnalysis;
  $("addCmp").onclick = () => addToComparison();
  $("reset").onclick = () => { state.custom = null; state.mfgRules = null; $("mfgRules").value = ""; writeSpec(state.defaultSpec); schedulePreview(); };
  $("ySeg").querySelectorAll("button").forEach((b) => b.onclick = () => { $("ySeg").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b)); state.y = b.dataset.y; if (state.result) plotSignature(); });
  $("viewSeg").querySelectorAll("button").forEach((b) => b.onclick = () => { $("viewSeg").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b)); state.view = b.dataset.v; if (window.Plotly) Plotly.purge("modePlot"); drawMode(1); });
  $("amp").oninput = () => { if (!state.animating) drawMode(1); };
  $("nhw").oninput = () => { if (!state.animating) drawMode(1); };
  $("anim").onclick = toggleAnim;
  $("mfgApply").onclick = () => { try { state.mfgRules = JSON.parse($("mfgRules").value); schedulePreview(); } catch (e) { alertBox("Rules JSON is not valid: " + e.message); } };
  $("mfgDefault").onclick = () => { state.mfgRules = null; $("mfgRules").value = ""; schedulePreview(); };
  $("cmpClear").onclick = () => { saveCmp([]); renderCompare(); };
  $("cmpCsv").onclick = compareCsv;
  $("cmpSetFile").onchange = (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) loadComparisonSet(f); };
  $("cmpSetSave").onclick = saveComparisonSet;
  $("xReport").onclick = htmlReport;
  $("xJson").onclick = () => need() && download("cfsdsm_result.json", JSON.stringify(state.result), "application/json");
  $("xSpec").onclick = () => download("cfsdsm_spec.json", JSON.stringify(state.result ? state.result.input : readSpec(), null, 1), "application/json");
  $("xCurves").onclick = curvesCsv; $("xDsm").onclick = dsmCsv; $("xMode").onclick = modeCsv;
  $("xSigSvg").onclick = () => sigImage("svg"); $("xSigPng").onclick = () => sigImage("png");
  $("xSecSvg").onclick = () => download("section.svg", sectionSvgText(), "image/svg+xml");
}

async function start() {
  let rT = null;
  window.addEventListener("resize", () => { clearTimeout(rT); rT = setTimeout(() => { if (state.section && state.section.section) renderSection(); }, 150); });
  $("methods").innerHTML = window.METHODS_HTML || "";
  wire();
  try {
    const f = await call("families");
    state.families = f.families; state.defaultSpec = f.default_spec;
    $("ver").textContent = f.version;
    $("family").innerHTML = Object.entries(f.families).map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("") + `<option value="custom">Custom (nodes and elements)</option>`;
    let spec = f.default_spec;
    try { const s = JSON.parse(localStorage.getItem("cfsdsm.spec") || "null"); if (s && s.section) spec = s; } catch (e) { /* ignore */ }
    try { writeSpec(spec); } catch (e) { try { localStorage.removeItem("cfsdsm.spec"); } catch (e2) { /* ignore */ } writeSpec(f.default_spec); }
    await preview();
    window.cfsdsmReady = true;
    if (state.section && state.section.ok) runAnalysis();
  } catch (e) {
    setEngine("err", "Engine error: " + e.message + " (try Reset, or reload the page)");
    console.error(e);
  }
}
start();
