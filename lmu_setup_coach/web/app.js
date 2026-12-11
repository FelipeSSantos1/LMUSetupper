"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";
const PHASES = ["entrada", "meio", "saida"];
const TOKEN = document.querySelector('meta[name="coach-token"]')?.content ?? "";
const $ = (sel) => document.querySelector(sel);

const state = {
  status: null,
  sessions: [],
  sessionId: null,
  overview: null,
  lap: null,
  detail: null,
  corner: null,
  seq: 0,
  statusVersion: null,
};

// ---------- utilidades ----------

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat().filter((c) => c != null));
  return el;
}

function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v != null) el.setAttribute(k, v);
  }
  el.append(...children.flat().filter((c) => c != null));
  return el;
}

function fmtTime(sec) {
  if (sec == null) return T.none;
  const m = Math.floor(sec / 60);
  const rest = (sec - m * 60).toFixed(3).padStart(6, "0");
  return `${m}:${rest}`;
}

function fmtNum(v, digits, suffix = "") {
  return v == null ? T.none : `${v.toFixed(digits)}${suffix}`;
}

function fmtWhen(iso) {
  if (!iso) return T.none;
  const d = new Date(iso);
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

let toastTimer = null;
function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 6000);
}

async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (method !== "GET") {
    opts.headers["Content-Type"] = "application/json";
    opts.headers["X-Coach-Token"] = TOKEN;
    opts.body = JSON.stringify(body ?? {});
  }
  const r = await fetch(path, opts);
  let data = null;
  try { data = await r.json(); } catch { /* corpo vazio */ }
  if (!r.ok) {
    const err = new Error(data?.error ?? `${T.errGeneric} (${r.status})`);
    err.status = r.status;
    throw err;
  }
  return data;
}

// Tenta de novo uma vez quando a sessão está sendo reescrita pelo gravador (503).
async function apiRetry(method, path, body) {
  try {
    return await api(method, path, body);
  } catch (e) {
    if (e.status !== 503) throw e;
    toast(T.busy);
    await new Promise((resolve) => setTimeout(resolve, 1500));
    return api(method, path, body);
  }
}

async function guarded(fn) {
  try { await fn(); } catch (e) { toast(e.message); }
}

// ---------- barra de estado ----------

function statusText(st) {
  switch (st.state) {
    case "gravando":
      return [
        T.connected, st.car, st.track,
        `${T.setup}: ${st.setup_label ?? T.setupUnknown}`,
        T.recordingLap(st.current_lap),
      ].filter(Boolean).join(" · ");
    case "aguardando_carro": return T.waitingCar;
    case "sem_jogo": return T.noGame;
    default: return T.stopped;
  }
}

function renderStatus(st) {
  state.status = st;
  $("#state-text").textContent = statusText(st);
  const dot = $("#state-dot");
  dot.className = "dot" + (st.state === "gravando" ? " rec" : st.state === "aguardando_carro" ? " wait" : "");
}

function onStatus(st) {
  const first = state.statusVersion === null;
  const changed = st.version !== state.statusVersion;
  state.statusVersion = st.version;
  renderStatus(st);
  if (first || !changed) return;
  guarded(async () => {
    await loadSessions();
  });
}

function connectEvents() {
  const es = new EventSource("/api/events");
  es.addEventListener("status", (e) => onStatus(JSON.parse(e.data)));
}

// ---------- sessões e voltas ----------

async function loadSessions() {
  state.sessions = await api("GET", "/api/sessions");
  const select = $("#session-select");
  select.replaceChildren(
    ...state.sessions.map((x) => h("option", { value: x.id },
      T.sessionOption(fmtWhen(x.started), x.track ?? T.none, x.car ?? T.none, x.laps_valid, x.laps_total))),
  );
  if (!state.sessions.length) {
    state.sessionId = null;
    state.overview = null;
    renderAll();
    $("#laps").replaceChildren(h("li", { class: "invalid" }, T.noSessions));
    return;
  }
  if (!state.sessions.some((x) => x.id === state.sessionId)) state.sessionId = state.sessions[0].id;
  select.value = state.sessionId;
  await loadSession();
}

function bestLap(overview) {
  const valid = overview.laps.filter((l) => l.valid && l.lap_time != null);
  if (!valid.length) return null;
  return valid.reduce((a, b) => (b.lap_time < a.lap_time ? b : a)).lap;
}

async function loadSession() {
  const my = ++state.seq;
  const ov = await apiRetry("GET", `/api/sessions/${encodeURIComponent(state.sessionId)}`);
  if (my !== state.seq) return;
  state.overview = ov;
  const stillValid = ov.laps.some((l) => l.lap === state.lap && l.valid);
  if (!stillValid) state.lap = bestLap(ov);
  await loadLap(my);
}

async function loadLap(my = state.seq) {
  state.detail = null;
  if (state.lap != null) {
    const detail = await apiRetry("GET", `/api/sessions/${encodeURIComponent(state.sessionId)}/laps/${state.lap}`);
    if (my !== state.seq) return;
    state.detail = detail;
  }
  renderAll();
}

// ---------- desenho ----------

function renderAll() {
  renderLaps();
  renderMinimap();
  renderZone();
  renderPanel();
}

function renderLaps() {
  const ov = state.overview;
  const list = $("#laps");
  const warnings = $("#warnings");
  if (!ov) { list.replaceChildren(); warnings.replaceChildren(); return; }
  list.replaceChildren(...ov.laps.map((l) => {
    const li = h("li", {
      class: l.valid ? "" : "invalid",
      "aria-selected": String(l.lap === state.lap),
      tabindex: l.valid ? "0" : null,
    },
    h("span", { class: "time" }, `${T.lapLabel(l.lap)} · ${fmtTime(l.lap_time)}`),
    h("span", { class: "sub" }, l.valid ? (l.setup_label ?? T.setupUnknown) : (l.lap_time == null ? T.lapIncomplete : T.lapInvalid)));
    if (l.valid) {
      const pick = () => guarded(async () => { state.lap = l.lap; await loadLap(); });
      li.addEventListener("click", pick);
      li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    }
    return li;
  }));
  warnings.replaceChildren(...ov.warnings.map((w) => h("li", {}, w)));
}

function worstSide(corner) {
  // Fase com o maior desvio fora da zona; sem zona o lado é desconhecido.
  let best = null;
  for (const name of PHASES) {
    const p = corner.phases[name];
    if (p.side == null) return "none";
    if (p.side !== "neutro" && (best === null || Math.abs(p.balance_deg) > Math.abs(best.balance_deg))) best = p;
  }
  return best ? best.side : "neutro";
}

function hasFeeling(corner) {
  return PHASES.some((name) => corner.phases[name].feeling != null);
}

function renderMinimap() {
  const svg = $("#minimap");
  const title = svg.querySelector("title");
  const mm = state.overview?.minimap;
  svg.replaceChildren(title);
  if (!mm || !mm.points.length) {
    svg.append(s("text", { x: 500, y: 500, "text-anchor": "middle", fill: "#9aa4b2", "font-size": 32 }, T.noMap));
    return;
  }
  svg.append(s("polyline", { class: "track", points: mm.points.map((p) => p.join(",")).join(" ") }));
  const byNumber = new Map((state.detail?.corners ?? []).map((c) => [c.n, c]));
  for (const c of mm.corners) {
    const data = byNumber.get(c.n);
    const side = data ? worstSide(data) : "none";
    const cls = { understeer: "under", oversteer: "over", neutro: "neutro", none: "none" }[side];
    const select = () => { state.corner = c.n; renderMinimap(); renderPanel(); };
    const g = s("g", {
      class: `corner ${cls}${state.corner === c.n ? " selected" : ""}`,
      transform: `translate(${c.x} ${c.y})`, role: "button", tabindex: "0",
      "aria-label": `${T.corner(c.n)}: ${T.side[side] ?? T.sideLetter.none}`,
      onclick: select,
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(); } },
    },
    s("circle", { class: "fill", r: 34 }),
    state.corner === c.n ? s("circle", { class: "sel", r: 42 }) : null,
    data && hasFeeling(data) ? s("circle", { class: "ring", r: 50 }) : null,
    s("text", { class: "num", y: -2 }, String(c.n)),
    s("text", { class: "badge", y: 64 }, T.sideLetter[side]));
    svg.append(g);
  }
}

function renderZone() {
  const z = state.overview?.zone;
  $("#zone-line").textContent = z ? T.zoneLine(z.text) : T.zoneNone;
  $("#calibrate").disabled = !state.overview;
}

function renderPanel() {
  const panel = $("#corner-panel");
  const detail = state.detail;
  if (!detail) { panel.replaceChildren(h("p", { class: "muted" }, T.noLap)); return; }
  const corner = detail.corners.find((c) => c.n === state.corner);
  if (!corner) { panel.replaceChildren(h("p", { class: "muted" }, T.cornerHint)); return; }
  const head = [h("h2", {}, T.corner(corner.n))];
  if (corner.brake_point_m != null) head.push(h("p", { class: "muted" }, T.brakePoint(corner.brake_point_m)));
  const rows = PHASES.map((name) => {
    const p = corner.phases[name];
    return h("tr", {},
      h("th", { scope: "row" }, T.phase[name]),
      h("td", {}, fmtNum(p.balance_deg, 2, "°"),
        p.side ? h("span", { class: `side-${p.side}` }, ` ${T.side[p.side]}`) : null),
      h("td", {}, fmtNum(p.min_speed_kmh, 0, " km/h")),
      h("td", {}, p.wheelspin_max == null ? T.none : `${(p.wheelspin_max * 100).toFixed(0)}%`),
      h("td", {}, fmtNum(p.floor_clearance_mm, 0, " mm")),
      h("td", {}, feelButtons(corner.n, name, p.feeling)));
  });
  panel.replaceChildren(...head, h("table", {},
    h("thead", {}, h("tr", {},
      h("th", {}, ""), h("th", {}, T.balance), h("th", {}, T.minSpeed),
      h("th", {}, T.wheelspin), h("th", {}, T.floor), h("th", {}, T.feel))),
    h("tbody", {}, rows)));
}

function feelButtons(cornerNumber, phase, current) {
  const button = (label, value, cls) => h("button", {
    type: "button", class: cls, "aria-pressed": String(current === value && value !== null),
    onclick: () => setFeeling(cornerNumber, phase, current === value ? null : value),
  }, label);
  return h("div", { class: "feel-buttons" },
    button(T.feelUnder, "understeer", "under"),
    button(T.feelOk, null, "ok"),
    button(T.feelOver, "oversteer", "over"));
}

function setFeeling(cornerNumber, phase, feeling) {
  return guarded(async () => {
    await api("PUT", `/api/sessions/${encodeURIComponent(state.sessionId)}/feelings`,
      { lap: state.lap, corner: cornerNumber, phase, feeling });
    const corner = state.detail.corners.find((c) => c.n === cornerNumber);
    corner.phases[phase].feeling = feeling;
    renderMinimap();
    renderPanel();
  });
}

// ---------- calibrar zona ----------

function setupCalibration() {
  const box = $("#calibrate-box");
  $("#calibrate").addEventListener("click", () => { box.hidden = !box.hidden; });
  $("#calibrate-cancel").addEventListener("click", () => { box.hidden = true; });
  $("#calibrate-go").addEventListener("click", () => guarded(async () => {
    const zone = await api("POST", `/api/sessions/${encodeURIComponent(state.sessionId)}/calibrate`);
    box.hidden = true;
    toast(T.calibrated(zone.text));
    await loadSession();
  }));
}

// ---------- início ----------

function init() {
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = T[el.dataset.t];
  document.title = T.appTitle;
  $("#session-select").addEventListener("change", (e) => guarded(async () => {
    state.sessionId = e.target.value;
    state.lap = null;
    state.corner = null;
    await loadSession();
  }));
  setupCalibration();
  connectEvents();
  guarded(async () => {
    renderStatus(await api("GET", "/api/status"));
    await loadSessions();
  });
}

document.addEventListener("DOMContentLoaded", init);
