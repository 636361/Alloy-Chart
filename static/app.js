/* Alloy Chart front end.
 * All calculations are done by the Python back end (/api/calculate, /api/suggest).
 * This file only collects inputs, validates them for the user, and displays results. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const PALETTE = ["#d9480f", "#1c7ed6", "#2f9e44", "#ae3ec9", "#f08c00", "#0c8599", "#e64980", "#5f3dc4", "#74b816", "#c2255c", "#1098ad", "#862e9c"];
const BASE_COLOR = "#9aa5b1";
const OTHERS_COLOR = "#cfc8bb";
const STORE_KEY = "alloycharge.v1";
const Z = { H: 1, Li: 3, Be: 4, B: 5, C: 6, N: 7, Na: 11, Mg: 12, Al: 13, Si: 14, P: 15, S: 16, Ca: 20, Sc: 21, Ti: 22, V: 23, Cr: 24, Mn: 25, Fe: 26, Co: 27, Ni: 28, Cu: 29, Zn: 30, Ga: 31, Ge: 32, As: 33, Se: 34, Sr: 38, Y: 39, Zr: 40, Nb: 41, Mo: 42, Pd: 46, Ag: 47, Cd: 48, In: 49, Sn: 50, Sb: 51, Te: 52, Ba: 56, La: 57, Ce: 58, Pr: 59, Nd: 60, Gd: 64, Er: 68, Hf: 72, Ta: 73, W: 74, Pt: 78, Au: 79, Pb: 82, Bi: 83 };

let LIB = null;
let uidSeq = 1;

const DEFAULT_STATE = () => ({
  step: 1,
  base: { element: "Al", purity: 99.7, impurities: [] },
  targets: [{ el: "", pct: "" }],
  preset: "",
  selected: [],
  weight: { value: 1000, unit: "g" },
  allowance: 0,
  precision: 0.01,
  recovery: {},
  suggestion: null,
  libFilter: "relevant",
});
let S = DEFAULT_STATE();

/* ------------------------------------------------------------ utils */
function toast(msg, ms = 2600) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), ms);
}
function num(v) {
  if (v === "" || v === null || v === undefined) return NaN;
  const n = Number(String(v).replace(",", "."));
  return Number.isFinite(n) ? n : NaN;
}
function trim(v, maxDec = 4) {
  if (!Number.isFinite(v)) return "—";
  return String(Number(v.toFixed(maxDec)));
}
function decimalsFor(p) { return p >= 1 ? 0 : p >= 0.1 ? 1 : p >= 0.01 ? 2 : 3; }
function fmtW(v, p) { return Number(v).toFixed(decimalsFor(p)); }
function elName(sym) { return (LIB && LIB.elements[sym]) || sym; }
function save() { try { localStorage.setItem(STORE_KEY, JSON.stringify(S)); } catch (e) { /* storage unavailable */ } }
function load() {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (!raw) return;
    const s = JSON.parse(raw);
    S = Object.assign(DEFAULT_STATE(), s);
    S.selected.forEach((x) => { x.uid = uidSeq++; });
    if (S.step === 5) S.step = 4;
  } catch (e) { S = DEFAULT_STATE(); }
}
async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  if (!r.ok && r.status !== 200) {
    let msg = `Server error (${r.status})`;
    try { msg = (await r.json()).message || msg; } catch (e) { /* ignore */ }
    throw new Error(msg);
  }
  return r.json();
}
function elementOptions(selected, exclude = []) {
  const syms = Object.keys(LIB.elements).sort();
  let html = `<option value="">Select element…</option>`;
  for (const s of syms) {
    if (exclude.includes(s) && s !== selected) continue;
    html += `<option value="${s}" ${s === selected ? "selected" : ""}>${s} — ${esc(LIB.elements[s])}</option>`;
  }
  return html;
}
function gramsWeight() {
  const v = num(S.weight.value);
  return S.weight.unit === "kg" ? v * 1000 : v;
}
function validTargets() {
  const out = {};
  for (const t of S.targets) {
    const v = num(t.pct);
    if (t.el && Number.isFinite(v) && v > 0) out[t.el] = (out[t.el] || 0) + v;
  }
  return out;
}
function designation() {
  const t = validTargets();
  const parts = Object.entries(t).sort((a, b) => b[1] - a[1]).map(([e, v]) => `${trim(v, 3)}${e}`);
  return parts.length ? `${S.base.element}-${parts.join("-")}` : "—";
}
function colorFor(el) {
  const keys = Object.keys(validTargets());
  const i = keys.indexOf(el);
  return i >= 0 ? PALETTE[i % PALETTE.length] : "#adb5bd";
}
function supplyPct(add, el) {
  if (el === add.balance) {
    const listed = Object.entries(add.composition).filter(([e]) => e !== add.balance).reduce((s, [, v]) => s + (num(v) || 0), 0);
    return 100 - listed;
  }
  return num(add.composition[el]) || 0;
}
function balancePct(add) {
  return 100 - Object.entries(add.composition).filter(([e]) => e !== add.balance).reduce((s, [, v]) => s + (num(v) || 0), 0);
}
function basePayload() {
  const imp = {};
  for (const r of S.base.impurities) {
    const v = num(r.pct);
    if (r.el && Number.isFinite(v) && v > 0) imp[r.el] = (imp[r.el] || 0) + v;
  }
  return { element: S.base.element, purity: num(S.base.purity), impurities: imp };
}

/* ------------------------------------------------------------ validation */
function validate(step) {
  const errs = [];
  if (step >= 1) {
    const p = num(S.base.purity);
    if (!S.base.element) errs.push([1, "Choose a base metal."]);
    if (!(p > 0 && p <= 100)) errs.push([1, "Purity must be greater than 0 and at most 100 %."]);
    const impSum = S.base.impurities.reduce((s, r) => s + (num(r.pct) || 0), 0);
    if (p > 0 && impSum > 100 - p + 1e-9) errs.push([1, `Listed impurities (${trim(impSum)} %) exceed what the purity allows (${trim(100 - p)} %).`]);
    for (const r of S.base.impurities) if (r.el === S.base.element) errs.push([1, "An impurity cannot be the base element itself."]);
  }
  if (step >= 2) {
    const seen = new Set();
    let any = false, sum = 0;
    for (const t of S.targets) {
      if (!t.el && (t.pct === "" || t.pct === null)) continue;
      const v = num(t.pct);
      if (!t.el) { errs.push([2, "Choose the element for every row that has a value."]); continue; }
      if (t.el === S.base.element) errs.push([2, `${t.el} is the base metal (balance) — remove it from the target.`]);
      if (seen.has(t.el)) errs.push([2, `${t.el} is entered twice.`]);
      seen.add(t.el);
      if (!Number.isFinite(v) || v < 0) errs.push([2, `Enter a valid wt% for ${t.el}.`]);
      else { sum += v; if (v > 0) any = true; }
    }
    if (!any) errs.push([2, "Enter at least one alloying element with its wt%."]);
    if (sum >= 100) errs.push([2, `Alloying elements add up to ${trim(sum)} % — must be below 100 %.`]);
  }
  if (step >= 3) {
    if (!S.selected.length) errs.push([3, "Select at least one master alloy (or use ‘Suggest master alloys’)."]);
    for (const a of S.selected) {
      if (balancePct(a) < -1e-9) errs.push([3, `${a.name}: composition adds up to more than 100 %.`]);
      if (a.mode === "fixed") {
        const f = num(a.fixed_pct);
        if (!(f >= 0 && f < 100)) errs.push([3, `${a.name}: enter the fixed addition as % of the charge.`]);
      }
    }
  }
  if (step >= 4) {
    const w = gramsWeight();
    if (!(w > 0)) errs.push([4, "Enter the casting weight."]);
    const al = num(S.allowance);
    if (!(al >= 0)) errs.push([4, "Allowance must be 0 or more."]);
    for (const [e, v] of Object.entries(S.recovery)) {
      const r = num(v);
      if (!(r > 0 && r <= 100)) errs.push([4, `Recovery of ${e} must be between 0 and 100 %.`]);
    }
  }
  return errs;
}

/* ------------------------------------------------------------ navigation */
function go(step) {
  S.step = step;
  $$(".panel").forEach((p) => (p.hidden = Number(p.dataset.panel) !== step));
  renderStepper();
  if (step === 3) render3();
  if (step === 4) render4();
  window.scrollTo({ top: 0, behavior: "smooth" });
  save();
}
function tryNext(step) {
  const errs = validate(step - 1).filter(([s]) => s === step - 1);
  if (errs.length) { toast(errs[0][1], 3500); renderStepper(); return; }
  go(step);
}
function renderStepper() {
  const errs = validate(4);
  const bad = new Set(errs.map(([s]) => s));
  const p = num(S.base.purity);
  $("#sum1").textContent = S.base.element ? `${S.base.element} · ${Number.isFinite(p) ? trim(p, 4) + " %" : "?"}` : "—";
  $("#sum2").textContent = designation();
  $("#sum3").textContent = S.selected.length ? S.selected.map((a) => a.name.replace(/ \(.*\)/, "")).join(", ") : "None selected";
  const w = gramsWeight();
  $("#sum4").textContent = w > 0 ? `${trim(w, 3)} g${num(S.allowance) > 0 ? ` + ${trim(num(S.allowance), 2)} %` : ""}` : "—";
  $$(".step").forEach((b) => {
    const n = Number(b.dataset.step);
    b.classList.toggle("active", n === S.step);
    b.classList.toggle("done", n < 5 && n !== S.step && !bad.has(n) && isTouched(n));
    b.classList.toggle("bad", n < 5 && n !== S.step && bad.has(n) && isTouched(n));
  });
}
function isTouched(n) {
  if (n === 1) return true;
  if (n === 2) return S.targets.some((t) => t.el || t.pct !== "");
  if (n === 3) return S.selected.length > 0 || S.step > 3;
  if (n === 4) return S.step > 4 || S.selected.length > 0;
  return false;
}

/* ------------------------------------------------------------ step 1 */
function render1() {
  const tiles = $("#baseTiles");
  const known = LIB.base_metals.map((b) => b.element);
  const isOther = !known.includes(S.base.element);
  tiles.innerHTML = LIB.base_metals.map((b) => `
    <button class="tile ${b.element === S.base.element ? "on" : ""}" data-el="${b.element}">
      <span class="z">${Z[b.element] || ""}</span>
      <div class="sym">${b.element}</div><div class="nm">${esc(b.name)}</div>
    </button>`).join("") + `
    <div class="tile other ${isOther ? "on" : ""}" id="otherTile">
      <div class="sym">Other</div>
      <div class="other-input"><select id="otherEl">${elementOptions(isOther ? S.base.element : "", known)}</select></div>
    </div>`;
  $$(".tile[data-el]", tiles).forEach((t) => t.addEventListener("click", () => setBase(t.dataset.el)));
  $("#otherEl").addEventListener("change", (e) => { if (e.target.value) setBase(e.target.value); });

  const bm = LIB.base_metals.find((b) => b.element === S.base.element);
  const grades = bm ? bm.purities : [99.99, 99.9, 99.5];
  $("#purity").value = S.base.purity;
  $("#purityChips").innerHTML = grades.map((g) => `<button class="chip ${num(S.base.purity) === g ? "on" : ""}" data-p="${g}">${g} %</button>`).join("");
  $$("#purityChips .chip").forEach((c) => c.addEventListener("click", () => { S.base.purity = Number(c.dataset.p); render1(); refresh(); }));

  const rows = $("#impRows");
  rows.innerHTML = S.base.impurities.map((r, i) => `
    <div class="row-inline" data-i="${i}">
      <select class="imp-el">${elementOptions(r.el, [S.base.element])}</select>
      <div class="input-unit"><input class="imp-pct" type="number" min="0" step="any" value="${esc(r.pct)}" placeholder="0.00"><span>%</span></div>
      <button class="icon-btn imp-del" title="Remove">×</button>
    </div>`).join("");
  $$(".row-inline", rows).forEach((row) => {
    const i = Number(row.dataset.i);
    $(".imp-el", row).addEventListener("change", (e) => { S.base.impurities[i].el = e.target.value; baseSummary(); refresh(); });
    $(".imp-pct", row).addEventListener("input", (e) => { S.base.impurities[i].pct = e.target.value; baseSummary(); refresh(); });
    $(".imp-del", row).addEventListener("click", () => { S.base.impurities.splice(i, 1); render1(); refresh(); });
  });
  if (S.base.impurities.length) $("#impDetails").open = true;
  baseSummary();
}
function baseSummary() {
  const p = num(S.base.purity);
  const box = $("#baseSummary");
  $("#purity").classList.toggle("invalid", !(p > 0 && p <= 100));
  if (!(p > 0 && p <= 100)) { box.innerHTML = `<span style="color:var(--bad)">Enter a purity between 0 and 100 %.</span>`; return; }
  const imps = S.base.impurities.filter((r) => r.el && num(r.pct) > 0);
  const listed = imps.reduce((s, r) => s + num(r.pct), 0);
  const rest = 100 - p - listed;
  let txt = `1000 g of this base metal contains <b>${trim(p * 10, 3)} g ${S.base.element}</b>`;
  if (imps.length) txt += `, ${imps.map((r) => `<b>${trim(num(r.pct) * 10, 4)} g ${r.el}</b>`).join(", ")}`;
  if (rest > 1e-9) txt += ` and <b>${trim(rest * 10, 4)} g</b> other impurities`;
  if (rest < -1e-9) txt = `<span style="color:var(--bad)">Listed impurities (${trim(listed)} %) are more than 100 − purity (${trim(100 - p)} %).</span>`;
  box.innerHTML = txt + ".";
}
function setBase(el) {
  if (el === S.base.element) return;
  const bm = LIB.base_metals.find((b) => b.element === el);
  S.base = { element: el, purity: bm ? bm.default : 99.9, impurities: [] };
  S.targets = S.targets.filter((t) => t.el !== el);
  if (!S.targets.length) S.targets = [{ el: "", pct: "" }];
  S.preset = "";
  if (S.selected.length) { S.selected = []; toast("Master alloy selection cleared for the new base metal."); }
  S.suggestion = null;
  render1(); render2(); refresh();
}


/* ------------------------------------------------------------ alloy designation parser
 * Accepts "Al90Si5Mg5", "al90si5mg5", "Al-7Si-0.35Mg", "Al 7 Si 0.35 Mg".
 * Each element symbol is followed by its wt%.  The base element's number (if given) is just the balance. */
function parseDesignation(text) {
  const src = String(text || "").trim().replace(/[,;/+]+/g, " ");
  if (!src) return { error: "Type an alloy, e.g. Al90Si5Mg5." };
  if (/[^A-Za-z0-9.\s\-_]/.test(src)) return { error: "Use only element symbols and numbers, e.g. Al90Si5Mg5." };
  const tokens = [];
  // Foundry style "Al-7Si-0.35Mg": the number comes BEFORE its element (balance element first, no number)
  const pre = src.match(/^([A-Za-z]{1,2})\s*-\s*(\d.*)$/);
  if (pre) {
    tokens.push({ el: pre[1][0].toUpperCase() + pre[1].slice(1).toLowerCase(), pct: null });
    const rest = pre[2], pr = /(\d+(?:\.\d+)?|\.\d+)\s*([A-Za-z]{1,2})[\s\-_]*/g;
    let q, p2 = 0;
    while ((q = pr.exec(rest)) !== null) {
      if (q.index !== p2) return { error: `Could not read “${rest.slice(p2, q.index)}”.` };
      p2 = pr.lastIndex;
      tokens.push({ el: q[2][0].toUpperCase() + q[2].slice(1).toLowerCase(), pct: Number(q[1]) });
    }
    if (p2 !== rest.length) return { error: `Could not read “${rest.slice(p2)}”.` };
    for (const t of tokens) if (!LIB.elements[t.el]) return { error: `“${t.el}” is not a known element symbol.` };
    return { tokens };
  }
  const re = /([A-Za-z]+)[\s\-_]*(\d+(?:\.\d+)?|\.\d+)?[\s\-_]*/g;
  let m, pos = 0;
  while ((m = re.exec(src)) !== null && m[0] !== "") {
    if (m.index !== pos) return { error: `Could not read “${src.slice(pos, m.index)}”.` };
    pos = re.lastIndex;
    const letters = m[1];
    // "Al" / "al" / "AL" = one symbol; "AlSi" (capitals inside) = several symbols without numbers
    const syms = /^[A-Z]?[a-z]*$/.test(letters) ? [letters] : letters.match(/[A-Z][a-z]?/g) || [letters];
    syms.forEach((raw, k) => {
      const el = raw[0].toUpperCase() + raw.slice(1).toLowerCase();
      tokens.push({ el, pct: k === syms.length - 1 && m[2] !== undefined ? Number(m[2]) : null });
    });
  }
  if (pos !== src.length) return { error: `Could not read “${src.slice(pos)}”.` };
  for (const t of tokens) if (!LIB.elements[t.el]) return { error: `“${t.el}” is not a known element symbol.` };
  if (!tokens.length) return { error: "Could not read that alloy. Try Al90Si5Mg5." };
  return { tokens };
}
function applyDesignation() {
  const msg = $("#formulaMsg");
  const setMsg = (t, cls) => { msg.textContent = t; msg.className = "hint " + (cls || ""); };
  const r = parseDesignation($("#formula").value);
  if (r.error) return setMsg(r.error, "err");
  const base = S.base.element;
  const targets = {};
  let baseNum = null;
  for (const t of r.tokens) {
    if (t.el === base) { if (t.pct !== null) baseNum = t.pct; continue; }
    if (t.pct === null || !(t.pct > 0)) return setMsg(`Give a wt% for ${t.el} (e.g. ${t.el}5).`, "err");
    targets[t.el] = (targets[t.el] || 0) + t.pct;
  }
  const first = r.tokens[0].el;
  if (first !== base) {
    // first element names the base metal, e.g. user typed Al90Si5Mg5 while base was Cu
    const bm = LIB.base_metals.find((b) => b.element === first);
    if (!bm) return setMsg(`${first} is not offered as a base metal. Pick the base metal in step 1.`, "err");
    return setMsg(`The alloy starts with ${first} but the base metal is ${base}. Change the base metal in step 1 (or type it as ${base}…).`, "err");
  }
  const sum = Object.values(targets).reduce((a, b) => a + b, 0);
  if (!Object.keys(targets).length) return setMsg("Add at least one alloying element, e.g. Si5.", "err");
  if (sum >= 100) return setMsg(`Alloying elements add up to ${trim(sum, 3)} % — they must be below 100 %.`, "err");
  S.targets = Object.entries(targets).map(([el, pct]) => ({ el, pct: String(pct) }));
  S.preset = ""; S.suggestion = null;
  render2(); refresh();
  let note = `Applied: ${base} ${trim(100 - sum, 3)} % (balance), ` + Object.entries(targets).map(([e, v]) => `${e} ${trim(v, 3)} %`).join(", ") + ".";
  if (baseNum !== null && Math.abs(baseNum - (100 - sum)) > 0.01) note += ` (You typed ${base} ${trim(baseNum, 3)} — the balance is calculated as ${trim(100 - sum, 3)}.)`;
  setMsg(note, "ok");
}

/* ------------------------------------------------------------ step 2 */
function render2() {
  const presets = LIB.presets.filter((p) => p.base === S.base.element);
  $("#preset").innerHTML = `<option value="">${presets.length ? "— Choose a preset (optional) —" : "No presets for this base metal"}</option>` +
    presets.map((p) => `<option value="${p.id}" ${S.preset === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("");
  const tbody = $("#targetTable tbody");
  const used = S.targets.map((t) => t.el).filter(Boolean);
  tbody.innerHTML = S.targets.map((t, i) => `
    <tr data-i="${i}">
      <td><select class="t-el">${elementOptions(t.el, [S.base.element, ...used])}</select></td>
      <td><div class="input-unit"><input class="t-pct" type="number" min="0" step="any" value="${esc(t.pct)}" placeholder="0.00"><span>%</span></div></td>
      <td style="width:40px"><button class="icon-btn t-del" title="Remove">×</button></td>
    </tr>`).join("") + `
    <tr class="balance-row"><td>${S.base.element} — ${esc(elName(S.base.element))} (balance)</td><td class="num" id="balCell"></td><td></td></tr>`;
  $$("tr[data-i]", tbody).forEach((row) => {
    const i = Number(row.dataset.i);
    $(".t-el", row).addEventListener("change", (e) => { S.targets[i].el = e.target.value; S.preset = ""; render2(); refresh(); });
    $(".t-pct", row).addEventListener("input", (e) => { S.targets[i].pct = e.target.value; S.preset = ""; $("#preset").value = ""; targetBar(); refresh(); });
    $(".t-del", row).addEventListener("click", () => { S.targets.splice(i, 1); if (!S.targets.length) S.targets.push({ el: "", pct: "" }); render2(); refresh(); });
  });
  targetBar();
}
function targetBar() {
  const t = validTargets();
  const sum = Object.values(t).reduce((a, b) => a + b, 0);
  const bal = 100 - sum;
  const cell = $("#balCell");
  if (cell) cell.innerHTML = bal > 0 ? `${trim(bal, 4)} %` : `<span style="color:var(--bad)">${trim(bal, 4)} % — too much alloying</span>`;
  const entries = Object.entries(t);
  // use a square-root scale on the bar so small additions stay visible; legend shows true values
  const vis = entries.map(([e, v]) => [e, v, Math.max(Math.sqrt(v), 0.35)]);
  const visBal = Math.sqrt(Math.max(bal, 0)) * 1.0;
  const totalVis = vis.reduce((s, x) => s + x[2], 0) + visBal || 1;
  $("#targetBar").innerHTML = vis.map(([e, v, w]) => `<div title="${e} ${trim(v)} %" style="width:${(100 * w) / totalVis}%;background:${colorFor(e)}"></div>`).join("") +
    `<div title="${S.base.element} balance" style="width:${(100 * visBal) / totalVis}%;background:${BASE_COLOR}"></div>`;
  $("#targetLegend").innerHTML = entries.map(([e, v]) => `<span><i style="background:${colorFor(e)}"></i>${e} <span class="num">${trim(v)} %</span></span>`).join("") +
    `<span><i style="background:${BASE_COLOR}"></i>${S.base.element} balance <span class="num">${trim(bal, 4)} %</span></span>` +
    `<span class="muted">· Designation: <b class="mono">${esc(designation())}</b></span>`;
}

/* ------------------------------------------------------------ step 3 */
function render3() {
  renderCoverage();
  renderSuggestion();
  renderSelected();
  renderLibrary();
}
function renderCoverage() {
  const t = validTargets();
  const box = $("#coverage");
  if (!Object.keys(t).length) { box.innerHTML = `<span class="muted">Enter the target composition first (step 2).</span>`; return; }
  box.innerHTML = `<span class="cov-t">Target elements supplied by:</span>` + Object.keys(t).map((e) => {
    const calc = S.selected.filter((a) => a.mode === "calc" && supplyPct(a, e) > 0);
    const fixed = S.selected.filter((a) => a.mode === "fixed" && supplyPct(a, e) > 0);
    if (calc.length) return `<span class="cov ok"><b>${e}</b> ${calc.map((a) => esc(a.name)).join(" + ")}</span>`;
    if (fixed.length) return `<span class="cov warn" title="Only a fixed addition supplies this element — its level cannot be adjusted"><b>${e}</b> only fixed: ${fixed.map((a) => esc(a.name)).join(", ")}</span>`;
    return `<span class="cov bad"><b>${e}</b> no master alloy yet</span>`;
  }).join("");
}
function renderSuggestion() {
  const box = $("#suggestResult");
  const sg = S.suggestion;
  if (!sg) { box.innerHTML = ""; return; }
  const items = Object.entries(sg.reasons || {}).map(([e, r]) => `
    <li><div class="sugg-el">${e}</div><div><div class="sugg-name">${esc(r.addition)}</div><div class="sugg-why">${esc(r.why)}</div></div></li>`).join("");
  let extra = "";
  if (sg.unavailable && sg.unavailable.length) {
    extra += `<div class="callout bad" style="margin-top:12px">No suitable master alloy in the library for <b>${sg.unavailable.join(", ")}</b>. Add one with “New custom master alloy” (use your supplier’s analysis).
      <div><button class="btn btn-ghost btn-sm" data-act="newCustom">+ New custom master alloy</button></div></div>`;
  }
  if (sg.message && !(sg.unavailable && sg.unavailable.length)) extra += `<div class="callout warn" style="margin-top:12px">${esc(sg.message)}</div>`;
  box.innerHTML = `<div class="card sugg-card"><b>Suggested additions</b> <span class="muted">— now in your selection below; you can edit or replace them.</span><ul class="sugg-list">${items}</ul>${extra}</div>`;
  const b = $("[data-act=newCustom]", box);
  if (b) b.addEventListener("click", () => openCustom());
}
function renderSelected() {
  const list = $("#selectedList");
  $("#selCount").textContent = S.selected.length;
  if (!S.selected.length) {
    list.innerHTML = `<div class="empty">No master alloys selected yet.<br>Use <b>Suggest master alloys</b> above, or open the library below and add them.</div>`;
    return;
  }
  list.innerHTML = S.selected.map((a) => {
    const comp = Object.entries(a.composition).filter(([e]) => e !== a.balance);
    const bal = balancePct(a);
    const tag = a.group === "pure" ? `<span class="tag pure">Pure metal</span>` : a.group === "custom" ? `<span class="tag custom">My alloy</span>` : `<span class="tag">Master alloy</span>`;
    return `
    <div class="sel" data-uid="${a.uid}">
      <div class="sel-head"><span class="sel-name">${esc(a.name)}</span>${tag}${a.edited ? `<span class="tag edited">Analysis edited</span>` : ""}</div>
      <div class="sel-side">
        <div class="mode"><button data-m="calc" class="${a.mode === "calc" ? "on" : ""}" title="Program calculates how much to add">Calculate amount</button><button data-m="fixed" class="${a.mode === "fixed" ? "on" : ""}" title="You fix the amount, e.g. grain refiner at 0.2 %">Fixed addition</button></div>
        ${a.mode === "fixed" ? `<label class="fixed-in"><input class="fx" type="number" min="0" step="any" value="${esc(a.fixed_pct)}"> % of charge</label>` : ""}
        <button class="icon-btn s-del" title="Remove from melt">×</button>
      </div>
      ${a.note ? `<div class="sel-note">${esc(a.note)}</div>` : ""}
      <div class="sel-comp">
        <span class="muted" style="font-size:13px">Analysis (wt%):</span>
        ${comp.map(([e, v]) => `<label class="ce"><span>${e === "Others" ? "Others" : e}</span><input type="number" min="0" step="any" data-e="${e}" value="${esc(v)}"></label>`).join("")}
        <span class="ce bal"><span>${a.balance}</span><em class="bal-v">${bal >= 0 ? trim(bal, 4) : "!"} (bal.)</em></span>
        <button class="btn btn-link btn-sm s-edit">Edit analysis…</button>
      </div>
    </div>`;
  }).join("");
  $$(".sel", list).forEach((card) => {
    const a = S.selected.find((x) => x.uid === Number(card.dataset.uid));
    $$(".mode button", card).forEach((b) => b.addEventListener("click", () => {
      a.mode = b.dataset.m;
      if (a.mode === "fixed" && (a.fixed_pct === undefined || a.fixed_pct === "")) a.fixed_pct = 0.2;
      renderSelected(); renderCoverage(); refresh();
    }));
    const fx = $(".fx", card);
    if (fx) fx.addEventListener("input", (e) => { a.fixed_pct = e.target.value; refresh(); });
    $(".s-del", card).addEventListener("click", () => { S.selected = S.selected.filter((x) => x !== a); render3(); refresh(); });
    $$(".ce input", card).forEach((inp) => inp.addEventListener("input", (e) => {
      a.composition[inp.dataset.e] = e.target.value;
      a.edited = JSON.stringify(a.composition) !== JSON.stringify(a.orig);
      const bal = balancePct(a);
      $(".bal-v", card).textContent = bal >= 0 ? `${trim(bal, 4)} (bal.)` : "over 100 %!";
      inp.classList.toggle("invalid", !(num(e.target.value) >= 0) || bal < 0);
      renderCoverage(); refresh();
    }));
    $(".s-edit", card).addEventListener("click", () => openCustom(a));
  });
}
function libMatches(a, q) {
  if (!q) return true;
  q = q.toLowerCase();
  return a.name.toLowerCase().includes(q) || (a.note || "").toLowerCase().includes(q) ||
    Object.keys(a.composition).some((e) => e.toLowerCase() === q) || a.balance.toLowerCase() === q;
}
function renderLibrary() {
  const q = $("#libSearch").value.trim();
  const t = Object.keys(validTargets());
  $$("#libFilter button").forEach((b) => b.classList.toggle("on", b.dataset.f === S.libFilter));
  let items = LIB.additions.filter((a) => {
    if (a.group === "pure" && a.balance === S.base.element) return false;
    switch (S.libFilter) {
      case "relevant": {
        // supplies a target element and brings in nothing except target elements / the base metal
        const allowed = new Set([...t, S.base.element, "Others"]);
        const brings = Object.keys(a.composition).filter((e) => (num(a.composition[e]) || 0) > 0);
        if (balancePct(a) > 0) brings.push(a.balance);
        return t.some((e) => supplyPct(a, e) > 0) && brings.every((e) => allowed.has(e));
      }
      case "master": return a.group === "master";
      case "pure": return a.group === "pure";
      case "custom": return a.group === "custom";
      default: return true;
    }
  }).filter((a) => libMatches(a, q));
  const grid = $("#libGrid");
  if (!items.length) {
    grid.innerHTML = `<div class="muted" style="padding:10px">${S.libFilter === "custom" ? "You have not saved any custom master alloys yet." : S.libFilter === "relevant" && !t.length ? "Enter target elements in step 2 to see relevant master alloys." : "Nothing matches."}</div>`;
    return;
  }
  const selIds = new Set(S.selected.map((a) => a.id));
  grid.innerHTML = items.map((a) => `
    <div class="lib-item ${selIds.has(a.id) ? "added" : ""}">
      <div class="lib-top"><span class="lib-name">${esc(a.name)}</span>${a.group === "pure" ? `<span class="tag pure">Pure</span>` : a.group === "custom" ? `<span class="tag custom">Mine</span>` : ""}</div>
      <div class="lib-note">${esc(a.note || "")}</div>
      <div class="lib-actions">
        ${selIds.has(a.id) ? `<span class="muted" style="font-size:13px">✓ In melt</span>` : `<button class="btn btn-ghost btn-sm" data-add="${esc(a.id)}">+ Add to melt</button>`}
        ${a.group === "custom" ? `<button class="btn btn-link btn-sm" data-delc="${esc(a.id)}" style="color:var(--bad)">Delete</button>` : ""}
      </div>
    </div>`).join("");
  $$("[data-add]", grid).forEach((b) => b.addEventListener("click", () => { addSelected(LIB.additions.find((x) => x.id === b.dataset.add)); }));
  $$("[data-delc]", grid).forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Delete this custom master alloy from your library?")) return;
    await api("/api/custom/delete", { id: b.dataset.delc });
    await reloadLibrary();
    renderLibrary();
    toast("Custom master alloy deleted.");
  }));
}
function addSelected(a, opts = {}) {
  if (!a) return;
  if (S.selected.some((x) => x.id === a.id)) { toast(`${a.name} is already in the melt.`); return; }
  const comp = {};
  for (const [e, v] of Object.entries(a.composition)) comp[e] = v;
  S.selected.push({ uid: uidSeq++, id: a.id, name: a.name, balance: a.balance, composition: comp, orig: { ...comp },
    note: a.note || "", group: a.group, mode: opts.mode || "calc", fixed_pct: opts.fixed_pct ?? 0.2, edited: false });
  if (!opts.silent) { render3(); refresh(); toast(`${a.name} added.`); }
}
async function doSuggest() {
  const errs = validate(2);
  if (errs.length) { toast(errs[0][1], 3500); return; }
  const btn = $("#suggestBtn");
  btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> Thinking…`;
  try {
    const res = await api("/api/suggest", { base: basePayload(), target: validTargets(), recovery: recoveryPayload() });
    if (res.ok === false && res.error_type === "input") { toast(res.message, 4000); return; }
    // keep fixed additions the user chose deliberately; replace the 'calculate' ones
    S.selected = S.selected.filter((a) => a.mode === "fixed");
    for (const id of res.selected || []) {
      const a = LIB.additions.find((x) => x.id === id);
      if (a && !S.selected.some((x) => x.id === id)) addSelected(a, { silent: true });
    }
    S.suggestion = res;
    render3(); refresh();
  } catch (e) {
    toast("Could not reach the calculator: " + e.message, 4000);
  } finally {
    btn.disabled = false; btn.innerHTML = "✦ Suggest master alloys";
  }
}

/* ---- custom master alloy dialog ---- */
let editing = null;
let cRows = [];
function openCustom(sel = null) {
  editing = sel;
  const dlg = $("#customDlg");
  $("#customTitle").textContent = sel ? `Edit analysis — ${sel.name}` : "New custom master alloy";
  $("#cBalance").innerHTML = elementOptions(sel ? sel.balance : S.base.element).replace(`<option value="">Select element…</option>`, "");
  $("#cName").value = sel ? sel.name : "";
  cRows = sel ? Object.entries(sel.composition).filter(([e]) => e !== sel.balance).map(([el, pct]) => ({ el, pct })) : [{ el: "", pct: "" }];
  $("#cSave").checked = !sel || sel.group === "custom";
  $("#cSave").parentElement.querySelector("input").nextSibling.textContent = sel ? " Also save as a custom alloy in “My alloys”" : " Save to “My alloys” for future melts";
  $("#cOk").textContent = sel ? "Apply" : "Add to melt";
  $("#cErr").textContent = "";
  renderCRows();
  dlg.showModal();
}
function renderCRows() {
  const bal = $("#cBalance").value;
  const tbody = $("#cTable tbody");
  tbody.innerHTML = cRows.map((r, i) => `
    <tr data-i="${i}"><td><select class="c-el"><option value="">Select element…</option><option value="Others" ${r.el === "Others" ? "selected" : ""}>Others — unspecified impurities</option>${elementOptions(r.el, [bal]).replace(`<option value="">Select element…</option>`, "")}</select></td>
    <td><input class="c-pct" type="number" min="0" step="any" value="${esc(r.pct)}" placeholder="0.00"></td>
    <td style="width:40px"><button type="button" class="icon-btn c-del">×</button></td></tr>`).join("");
  $$("tr", tbody).forEach((row) => {
    const i = Number(row.dataset.i);
    $(".c-el", row).addEventListener("change", (e) => { cRows[i].el = e.target.value; autoName(); cBal(); });
    $(".c-pct", row).addEventListener("input", (e) => { cRows[i].pct = e.target.value; autoName(); cBal(); });
    $(".c-del", row).addEventListener("click", () => { cRows.splice(i, 1); renderCRows(); });
  });
  cBal();
}
function cBal() {
  const bal = $("#cBalance").value;
  const sum = cRows.reduce((s, r) => s + (r.el ? num(r.pct) || 0 : 0), 0);
  $("#cBalText").innerHTML = `${bal || "?"} (balance) = <b>${trim(100 - sum, 4)} %</b>` + (100 - sum < 0 ? ` <span style="color:var(--bad)">— over 100 %</span>` : "");
}
function autoName() {
  if (editing) return;
  const bal = $("#cBalance").value;
  const parts = cRows.filter((r) => r.el && r.el !== "Others" && num(r.pct) > 0).map((r) => `-${trim(num(r.pct), 3)}${r.el}`);
  if (!$("#cName").dataset.touched) $("#cName").value = bal + parts.join("");
}
async function saveCustom() {
  const bal = $("#cBalance").value;
  const name = $("#cName").value.trim();
  const comp = {};
  for (const r of cRows) {
    if (!r.el) continue;
    const v = num(r.pct);
    if (!(v >= 0)) { $("#cErr").textContent = `Enter a valid wt% for ${r.el}.`; return; }
    if (comp[r.el] !== undefined) { $("#cErr").textContent = `${r.el} is listed twice.`; return; }
    if (v > 0) comp[r.el] = v;
  }
  const sum = Object.values(comp).reduce((a, b) => a + b, 0);
  if (!bal) { $("#cErr").textContent = "Choose the balance element."; return; }
  if (!name) { $("#cErr").textContent = "Give it a name."; return; }
  if (sum > 100) { $("#cErr").textContent = "The listed elements add up to more than 100 %."; return; }
  if (!Object.keys(comp).length && bal === S.base.element) { $("#cErr").textContent = "Add at least one alloying element."; return; }
  let item = { name, balance: bal, composition: comp, note: editing ? editing.note : "Custom master alloy" };
  if ($("#cSave").checked) {
    const res = await api("/api/custom/save", { item: { ...item, id: editing && editing.group === "custom" ? editing.id : null } });
    if (!res.ok) { $("#cErr").textContent = res.message || "Could not save."; return; }
    item = res.item;
    await reloadLibrary();
  } else {
    item.id = editing ? editing.id : `local-${Date.now()}`;
    item.group = editing ? editing.group : "custom";
  }
  if (editing) {
    Object.assign(editing, { name: item.name, balance: item.balance, composition: { ...item.composition } });
    if ($("#cSave").checked) Object.assign(editing, { id: item.id, group: "custom", orig: { ...item.composition }, edited: false });
    else editing.edited = JSON.stringify(editing.composition) !== JSON.stringify(editing.orig);
  } else {
    addSelected(item, { silent: true });
  }
  $("#customDlg").close();
  render3(); refresh();
  toast(editing ? "Analysis updated." : `${item.name} added to the melt.`);
}
async function reloadLibrary() { LIB = await api("/api/library"); }

/* ------------------------------------------------------------ step 4 */
function recoveryPayload() {
  const out = {};
  for (const e of Object.keys(validTargets())) {
    const v = num(S.recovery[e]);
    if (Number.isFinite(v) && v !== 100) out[e] = v;
  }
  return out;
}
function render4() {
  $("#weight").value = S.weight.value;
  $("#weightUnit").value = S.weight.unit;
  $("#allowance").value = S.allowance;
  $("#precision").value = String(S.precision);
  const chips = [[500, "500 g"], [1000, "1 kg"], [2000, "2 kg"], [5000, "5 kg"], [10000, "10 kg"], [25000, "25 kg"]];
  $("#weightChips").innerHTML = chips.map(([g, l]) => `<button class="chip ${Math.abs(gramsWeight() - g) < 1e-9 ? "on" : ""}" data-g="${g}">${l}</button>`).join("");
  $$("#weightChips .chip").forEach((c) => c.addEventListener("click", () => {
    S.weight = { value: Number(c.dataset.g), unit: "g" }; render4(); refresh();
  }));
  const t = Object.keys(validTargets());
  $("#recGrid").innerHTML = t.map((e) => `<label class="rec-item"><b>${e}</b><div class="input-unit"><input type="number" min="0.1" max="100" step="any" data-e="${e}" value="${esc(S.recovery[e] ?? 100)}"><span>%</span></div></label>`).join("") || `<span class="muted">Enter target elements first.</span>`;
  $$("#recGrid input").forEach((inp) => inp.addEventListener("input", (e) => {
    S.recovery[inp.dataset.e] = e.target.value;
    const v = num(e.target.value);
    inp.classList.toggle("invalid", !(v > 0 && v <= 100));
    refresh();
  }));
  if (Object.values(recoveryPayload()).length) $("#recDetails").open = true;
  chargeReadout();
}
function chargeReadout() {
  const w = gramsWeight();
  const a = num(S.allowance) || 0;
  const el = $("#chargeReadout");
  $("#weight").classList.toggle("invalid", !(w > 0));
  if (!(w > 0)) { el.textContent = "—"; return; }
  const m = w * (1 + a / 100);
  el.innerHTML = `${trim(m, 3)} g <span class="muted" style="font-size:14px">(${trim(m / 1000, 4)} kg)</span>`;
}

/* ------------------------------------------------------------ calculate & results */
async function doCalculate() {
  const errs = validate(4);
  if (errs.length) {
    toast(errs[0][1], 4000);
    go(errs[0][0]);
    return;
  }
  const payload = {
    base: basePayload(),
    target: validTargets(),
    additions: S.selected.map((a) => ({
      id: a.id, name: a.name, balance: a.balance, mode: a.mode, fixed_pct: num(a.fixed_pct),
      composition: Object.fromEntries(Object.entries(a.composition).map(([e, v]) => [e, num(v)])),
    })),
    recovery: recoveryPayload(),
    casting_weight_g: gramsWeight(),
    allowance_pct: num(S.allowance) || 0,
    precision: Number(S.precision),
  };
  const btn = $("#calcBtn");
  btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> Calculating…`;
  try {
    const res = await api("/api/calculate", payload);
    go(5);
    renderResults(res, payload);
  } catch (e) {
    toast("Could not reach the calculator. Is the program window still open? (" + e.message + ")", 5000);
  } finally {
    btn.disabled = false; btn.innerHTML = "Calculate charge ⟶";
  }
}

let LAST = null;
function renderResults(res, payload) {
  LAST = { res, payload };
  const box = $("#results");
  if (!res.ok) {
    const step = res.error_type === "missing" || res.error_type === "too_dilute" ? 3 : 4;
    box.innerHTML = `
      <div class="panel-head"><div class="eyebrow">Charge sheet</div><h1>This charge can’t be calculated yet</h1></div>
      <div class="callout bad">${esc(res.message)}
        <div><button class="btn btn-primary btn-sm" id="fixBtn">Go to ${step === 3 ? "master alloys" : "inputs"} →</button>
        ${res.error_type === "missing" ? `<button class="btn btn-accent btn-sm" id="fixSuggest">✦ Suggest master alloys</button>` : ""}</div>
      </div>`;
    $("#fixBtn").addEventListener("click", () => go(step));
    const fs = $("#fixSuggest");
    if (fs) fs.addEventListener("click", () => { go(3); doSuggest(); });
    $("#sum5").textContent = "Needs attention";
    return;
  }
  const p = res.precision;
  const same = res.same_as_ref;
  const colors = {};
  res.rows.forEach((r, i) => { colors[r.key] = r.key === "__base__" ? BASE_COLOR : PALETTE[(i - 1) % PALETTE.length]; });
  const allOk = res.composition.filter((c) => c.kind === "target").every((c) => c.status === "ok");
  const des = designation();
  const now = new Date();
  $("#sum5").textContent = `${trim(res.charge_weight_g, 2)} g charge`;

  const wHead = same ? "" : `<th class="r">For your ${trim(res.charge_weight_g, 3)} g charge</th>`;
  const rows = res.rows.map((r, i) => `
    <tr>
      <td class="no-print-col"><input type="checkbox" class="tick" title="Tick when weighed"><span class="print-box"></span></td>
      <td><span class="swatch" style="background:${colors[r.key]}"></span><span class="mat">${esc(r.name)}<small>${esc(r.role)}${r.mode === "fixed" ? ` · fixed at ${trim(r.fixed_pct, 4)} % of charge` : ""}</small></span></td>
      <td class="r w ${same ? "main-col" : ""}">${fmtW(r.per_kg, p)}<span class="unit">g</span></td>
      ${same ? "" : `<td class="r w main-col">${fmtW(r.actual, p)}<span class="unit">g</span></td>`}
      <td class="r num">${trim(r.pct_of_charge, 3)} %</td>
    </tr>`).join("");
  const total = `<tr class="total"><td></td><td>Total charge</td><td class="r w">${fmtW(res.totals.per_kg, p)}<span class="unit">g</span></td>${same ? "" : `<td class="r w">${fmtW(res.totals.actual, p)}<span class="unit">g</span></td>`}<td class="r num">100 %</td></tr>`;

  const bar = res.rows.map((r) => `<div title="${esc(r.name)}: ${trim(r.pct_of_charge, 3)} %" style="width:${Math.max(r.pct_of_charge, 0.25)}%;background:${colors[r.key]}"></div>`).join("");
  const legend = res.rows.map((r) => `<span><i style="background:${colors[r.key]}"></i>${esc(r.name)} <span class="num">${trim(r.pct_of_charge, 2)} %</span></span>`).join("");

  const statusLbl = { ok: "✓ Met", check: "Check", not_met: "Not met", info: "" };
  const kindLbl = { impurity: "impurity", incidental: "incidental", balance: "balance" };
  const fmtDev = (d) => { const s = Math.abs(d) < 0.00005 ? "0.0000" : d.toFixed(4); return (d > 0 && s !== "0.0000" ? "+" : s === "0.0000" ? "±" : "") + s; };
  const compRows = res.composition.map((c) => `
    <tr class="kind-${c.kind}">
      <td><b class="mono">${esc(c.element)}</b> <span class="muted">${esc(c.name)}</span></td>
      <td class="r num">${c.target !== null && c.target !== undefined ? trim(c.target, 4) + (c.kind === "balance" ? " (bal.)" : "") : "—"}</td>
      ${res.has_loss ? `<td class="r num">${c.charge_pct.toFixed(4)}</td>` : ""}
      <td class="r num"><b>${c.final_pct.toFixed(4)}</b></td>
      <td class="r num">${c.deviation === null || c.deviation === undefined ? "" : fmtDev(c.deviation)}</td>
      <td>${c.status === "info" ? `<span class="status info">${kindLbl[c.kind] || ""}</span>` : `<span class="status ${c.status}">${statusLbl[c.status]}</span>`}</td>
    </tr>`).join("");

  const mb = res.breakdown.map((b) => {
    const lines = b.parts.map((pt) => `<div class="mb-line">${esc(pt.source)}: ${trim(pt.grams_material, 4)} g × ${trim(pt.fraction_pct, 4)} % = ${trim(pt.grams_element, 4)} g ${b.element}</div>`).join("");
    const lossLine = b.recovery_pct < 100 ? `<div class="mb-line">After melt loss: ${trim(b.charged_g, 4)} g × ${trim(b.recovery_pct, 3)} % recovery = ${trim(b.retained_g, 4)} g ${b.element}, cast weight ${trim(b.cast_weight_g, 3)} g</div>` : "";
    return `<div class="mb"><div class="mb-h"><span class="el">${b.element}</span>target ${trim(b.target_pct, 4)} %</div>${lines}
      <div class="mb-line sum">Total ${b.element} = ${trim(b.charged_g, 4)} g in 1000 g charge</div>${lossLine}
      <div class="mb-line sum">${b.element} = ${trim(b.retained_g, 4)} ÷ ${trim(b.cast_weight_g, 3)} × 100 = ${trim(b.final_pct, 4)} %</div></div>`;
  }).join("");

  const warn = res.warnings.map((w) => `<div class="callout warn">${esc(w)}</div>`).join("");
  const notes = res.notes.map((n) => `<div class="callout note">${esc(n)}</div>`).join("");
  const good = allOk && !res.warnings.length ? `<div class="callout good"><b>All target elements are met.</b> The composition below was re-calculated from the rounded weights you will actually put in the furnace.</div>` : "";

  box.innerHTML = `
    <div class="print-only print-head"><div><h1>Melt charge sheet — ${esc(des)}</h1><div>Base: ${esc(res.base.name)} · Charge: ${trim(res.charge_weight_g, 3)} g</div></div><div style="text-align:right">${now.toLocaleDateString()} ${now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}<br>Alloy Chart</div></div>
    <div class="res-head no-print">
      <div><div class="eyebrow">Charge sheet</div><h1>Weigh out these materials</h1>
      <p class="lead">Charge the base metal first; add master alloys once it is molten, then any fixed additions (e.g. grain refiner, modifier) shortly before casting.</p></div>
      <div class="res-actions">
        <button class="btn btn-ghost" id="editBtn">← Edit inputs</button>
        <button class="btn btn-ghost" id="csvBtn">Export CSV</button>
        <button class="btn btn-primary" id="printBtn">Print charge sheet</button>
      </div>
    </div>
    <div class="summary-strip">
      <div class="kpi"><div class="kpi-l">Alloy</div><div class="kpi-v alloy">${esc(des)}</div></div>
      <div class="kpi"><div class="kpi-l">Base metal</div><div class="kpi-v">${esc(res.base.element)} ${trim(res.base.purity, 4)} %</div></div>
      <div class="kpi"><div class="kpi-l">Casting weight</div><div class="kpi-v">${trim(res.casting_weight_g, 3)} g</div></div>
      <div class="kpi"><div class="kpi-l">Charge weight</div><div class="kpi-v">${trim(res.charge_weight_g, 3)} g</div></div>
    </div>
    ${warn}${good}
    <div class="card sheet">
      <div class="sheet-title"><h2>Charge make-up</h2><span class="muted">Weights rounded to ${p} g · base metal takes up the rounding</span></div>
      <table class="res-table">
        <thead><tr><th style="width:36px"></th><th>Material</th><th class="r">For 1000 g melt</th>${wHead}<th class="r">% of charge</th></tr></thead>
        <tbody>${rows}${total}</tbody>
      </table>
      <div class="bar-wrap"><div class="comp-bar">${bar}</div><div class="comp-legend">${legend}</div></div>
    </div>
    <div class="card sheet">
      <div class="sheet-title"><h2>Composition check</h2><span class="muted">Re-calculated from the ${same ? "" : trim(res.charge_weight_g, 3) + " g "}rounded weights${res.has_loss ? ", after melt losses" : ""}</span></div>
      <table class="res-table">
        <thead><tr><th>Element</th><th class="r">Target wt%</th>${res.has_loss ? `<th class="r">In charge wt%</th>` : ""}<th class="r">${res.has_loss ? "In casting wt%" : "Achieved wt%"}</th><th class="r">Deviation</th><th>Status</th></tr></thead>
        <tbody>${compRows}</tbody>
      </table>
    </div>
    <div class="card">
      <details class="calc-details"><summary>Show the calculation (mass balance for a 1000 g melt)</summary>
        <p class="hint">Exact values from the solution, before rounding to ${p} g. The rounding effect is shown in the composition check above.</p>${mb}
        <div class="mb"><div class="mb-line sum">Base metal = 1000 g − ${trim(res.rows.slice(1).reduce((s, r) => s + r.per_kg_exact, 0), 4)} g of additions = ${trim(res.rows[0].per_kg_exact, 4)} g</div></div>
      </details>
    </div>
    ${notes}
    <div class="print-only sign"><div>Weighed by</div><div>Checked by</div><div>Heat / melt no.</div></div>`;

  $("#editBtn").addEventListener("click", () => go(4));
  $("#printBtn").addEventListener("click", () => window.print());
  $("#csvBtn").addEventListener("click", exportCsv);
  $$(".tick", box).forEach((t) => t.addEventListener("change", () => t.closest("tr").classList.toggle("weighed", t.checked)));
}
function exportCsv() {
  if (!LAST || !LAST.res.ok) return;
  const r = LAST.res;
  const q = (v) => `"${String(v).replace(/"/g, '""')}"`;
  const lines = [];
  lines.push(["Alloy Chart melt charge sheet"].map(q).join(","));
  lines.push([q("Alloy"), q(designation())].join(","));
  lines.push([q("Base metal"), q(r.base.name)].join(","));
  lines.push([q("Casting weight (g)"), r.casting_weight_g].join(","));
  lines.push([q("Allowance (%)"), r.allowance_pct].join(","));
  lines.push([q("Charge weight (g)"), r.charge_weight_g].join(","));
  lines.push("");
  lines.push(["Material", "Type", "For 1000 g melt (g)", `For ${r.charge_weight_g} g charge (g)`, "% of charge"].map(q).join(","));
  for (const row of r.rows) lines.push([q(row.name), q(row.role), fmtW(row.per_kg, r.precision), fmtW(row.actual, r.precision), row.pct_of_charge.toFixed(4)].join(","));
  lines.push([q("Total"), q(""), fmtW(r.totals.per_kg, r.precision), fmtW(r.totals.actual, r.precision), "100"].join(","));
  lines.push("");
  lines.push(["Element", "Target wt%", "Achieved wt%", "Deviation", "Status"].map(q).join(","));
  for (const c of r.composition) lines.push([q(c.element), c.target ?? "", c.final_pct.toFixed(5), c.deviation === null ? "" : c.deviation.toFixed(5), q(c.status === "info" ? c.kind : c.status)].join(","));
  const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `charge_${designation().replace(/[^A-Za-z0-9.-]+/g, "_")}_${Math.round(r.charge_weight_g)}g.csv`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* ------------------------------------------------------------ wiring */
function refresh() { renderStepper(); save(); }

function wire() {
  $$(".step").forEach((b) => b.addEventListener("click", () => {
    const n = Number(b.dataset.step);
    if (n === 5) { doCalculate(); return; }
    go(n);
  }));
  $$("[data-go]").forEach((b) => b.addEventListener("click", () => {
    const n = Number(b.dataset.go);
    if (n > S.step) tryNext(n); else go(n);
  }));
  $("#purity").addEventListener("input", (e) => { S.base.purity = e.target.value; $$("#purityChips .chip").forEach((c) => c.classList.toggle("on", num(c.dataset.p) === num(e.target.value))); baseSummary(); refresh(); });
  $("#addImp").addEventListener("click", () => { S.base.impurities.push({ el: "", pct: "" }); render1(); });
  $("#preset").addEventListener("change", (e) => {
    const p = LIB.presets.find((x) => x.id === e.target.value);
    S.preset = e.target.value;
    if (p) {
      S.targets = Object.entries(p.target).map(([el, pct]) => ({ el, pct: String(pct) }));
      S.suggestion = null;
      render2(); refresh();
    }
  });
  $("#formulaBtn").addEventListener("click", applyDesignation);
  $("#formula").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); applyDesignation(); } });
  $("#addTarget").addEventListener("click", () => { S.targets.push({ el: "", pct: "" }); render2(); const sels = $$("#targetTable .t-el"); sels[sels.length - 1].focus(); });
  $("#suggestBtn").addEventListener("click", doSuggest);
  $("#libSearch").addEventListener("input", renderLibrary);
  $$("#libFilter button").forEach((b) => b.addEventListener("click", () => { S.libFilter = b.dataset.f; renderLibrary(); save(); }));
  $("#newCustom").addEventListener("click", () => openCustom());
  $("#cAdd").addEventListener("click", () => { cRows.push({ el: "", pct: "" }); renderCRows(); });
  $("#cBalance").addEventListener("change", () => { autoName(); renderCRows(); });
  $("#cName").addEventListener("input", () => { $("#cName").dataset.touched = "1"; });
  $("#cCancel").addEventListener("click", () => $("#customDlg").close());
  $("#customDlg").addEventListener("close", () => { delete $("#cName").dataset.touched; });
  $("#cOk").addEventListener("click", saveCustom);
  $("#weight").addEventListener("input", (e) => { S.weight.value = e.target.value; chargeReadout(); $$("#weightChips .chip").forEach((c) => c.classList.toggle("on", Math.abs(gramsWeight() - num(c.dataset.g)) < 1e-9)); refresh(); });
  $("#weightUnit").addEventListener("change", (e) => {
    // the unit applies to the number the user typed (typing 3 then choosing kg = 3 kg)
    S.weight.unit = e.target.value;
    render4(); refresh();
  });
  $("#allowance").addEventListener("input", (e) => { S.allowance = e.target.value; chargeReadout(); refresh(); });
  $("#precision").addEventListener("change", (e) => { S.precision = Number(e.target.value); refresh(); });
  $("#calcBtn").addEventListener("click", doCalculate);
  $("#resetBtn").addEventListener("click", () => {
    if (!confirm("Start a new calculation? All current inputs will be cleared.")) return;
    S = DEFAULT_STATE(); save(); renderAll(); go(1);
  });
}

function renderAll() { render1(); render2(); render3(); render4(); renderStepper(); }

async function init() {
  try {
    LIB = await api("/api/library");
  } catch (e) {
    $("#serverStatus").classList.add("down");
    $("#serverStatus").lastChild.textContent = "Calculator not running";
    document.querySelector(".main").innerHTML = `<div class="callout bad" style="margin-top:20px"><b>The calculation engine is not running.</b><br>Start the program with <span class="mono">python app.py</span> (or double-click <b>Start Alloy Chart</b>) and open the address it shows — don’t open index.html directly.</div>`;
    return;
  }
  load();
  wire();
  renderAll();
  go(S.step || 1);
}
init();
