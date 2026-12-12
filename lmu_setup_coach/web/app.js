import { pickDefaultSession, balanceText, zoneGap, cornerRefLabel } from "./js/helpers.js";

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
  virtual: false,       // a volta virtual está selecionada
  virtualShown: false,  // a entrada da volta virtual está na lista
  detail: null,
  corner: null,
  seq: 0,
  statusVersion: null,
  suggestion: null,
  baseChoice: null,
  accept: new Set(),
  saved: null,
  saveError: null,
  suggestMode: "regras",
  ai: null,
  versions: null,
  compare: null,
  compareError: null,
  compareIds: null,
  onlyValid: false,
  chat: null,
};

const SETTINGS_FIELDS = [
  { key: "floor_min_mm", type: "number", step: "0.5" },
  { key: "wheelspin_max", type: "number", step: "0.01" },
  { key: "neutral_k", type: "number", step: "0.1" },
  { key: "neutral_min_halfwidth_deg", type: "number", step: "0.05" },
  { key: "max_changes", type: "number", step: "1" },
  { key: "high_speed_kmh", type: "number", step: "5" },
  { key: "compare_min_laps", type: "number", step: "1" },
  { key: "compare_std_drop_frac", type: "number", step: "0.01" },
  { key: "compare_tol_fuel_l", type: "number", step: "1" },
  { key: "compare_tol_track_c", type: "number", step: "1" },
  { key: "compare_tol_press_kpa", type: "number", step: "1" },
  { key: "compare_kerb_tol_frac", type: "number", step: "0.01" },
  { key: "kerb_vert_max", type: "number", step: "0.1" },
  { key: "kerb_vel_max", type: "number", step: "0.01" },
  { key: "kerb_min_laps", type: "number", step: "1" },
  { key: "kerb_calm_factor", type: "number", step: "0.05" },
  { key: "opportunity_margin_mm", type: "number", step: "0.5" },
  { key: "setups_root", type: "text" },
];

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
function toast(message, info = false) {
  const el = $("#toast");
  el.textContent = message;
  el.className = info ? "info" : "";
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

// Fora da gravação a barra mostra carro, pista e setup da sessão aberta (o que foi gravado por último).
function renderContext() {
  const el = $("#state-context");
  const cur = state.sessions.find((x) => x.id === state.sessionId);
  if (state.status?.state === "gravando" || !cur) { el.textContent = ""; el.title = ""; return; }
  el.textContent = T.lastSession(cur.car, cur.track, setupSummary(cur) === T.none ? null : setupSummary(cur));
  el.title = el.textContent;
}

function renderStatus(st) {
  state.status = st;
  const text = $("#state-text");
  text.textContent = statusText(st);
  text.title = text.textContent;
  renderContext();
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

function setupSummary(session) {
  const s = session.setup_laps ?? [];
  if (!s.length) return T.none;
  return s.length === 1 ? (s[0].label ?? T.setupUnknown) : T.setupsMany(s.length);
}

function renderSessionSetups() {
  renderContext();
  const cur = state.sessions.find((x) => x.id === state.sessionId);
  const items = cur?.setup_laps ?? [];
  $("#session-setups").replaceChildren(
    h("span", { class: "muted" }, T.sessionSetups),
    ...(items.length
      ? items.map((s) => h("div", { class: "setup-line" }, T.setupLine(s.label ?? T.setupUnknown, s.laps)))
      : [h("div", { class: "setup-line muted" }, T.none)]),
  );
}

async function loadSessions() {
  state.sessions = await api("GET", "/api/sessions");
  const select = $("#session-select");
  select.replaceChildren(
    ...state.sessions.map((x) => h("option", { value: x.id },
      T.sessionOption(fmtWhen(x.started), setupSummary(x), x.track ?? T.none, x.car ?? T.none, x.laps_valid, x.laps_total))),
  );
  if (!state.sessions.length) {
    state.sessionId = null;
    state.overview = null;
    resetChat();
    renderSessionSetups();
    renderAll();
    $("#laps").replaceChildren(h("li", { class: "invalid" }, T.noSessions));
    return;
  }
  if (!state.sessions.some((x) => x.id === state.sessionId)) {
    state.sessionId = pickDefaultSession(state.sessions).id;
    state.virtual = false;
    state.virtualShown = false;
    resetChat();
  }
  select.value = state.sessionId;
  renderSessionSetups();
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
  loadVersions();
  loadChat();
  const stillValid = ov.laps.some((l) => l.lap === state.lap && l.valid);
  if (!stillValid) state.lap = bestLap(ov);
  await loadLap(my);
}

async function loadLap(my = state.seq) {
  // O painel só troca quando a resposta nova chega: assim ele nunca fica vazio no meio de uma marcação.
  if (state.virtual) {
    try {
      const detail = await apiRetry("GET", `/api/sessions/${encodeURIComponent(state.sessionId)}/virtual`);
      if (my !== state.seq) return;
      state.detail = detail;
      renderAll();
      return;
    } catch (e) {  // ex.: voltas excluídas demais: a virtual deixa de existir
      if (my !== state.seq) return;
      state.virtual = false;
      state.virtualShown = false;
      toast(e.message);
    }
  }
  if (state.lap == null) state.detail = null;
  else {
    const detail = await apiRetry("GET", `/api/sessions/${encodeURIComponent(state.sessionId)}/laps/${state.lap}`);
    if (my !== state.seq) return;
    state.detail = detail;
  }
  renderAll();
}

// ---------- desenho ----------

function renderAll() {
  const noLap = !state.overview || state.lap == null;
  $("#btn-normalize").disabled = !state.overview || state.overview.laps.filter((l) => l.valid).length < 2;
  $("#btn-suggest").disabled = noLap;
  $("#btn-suggest-ai").disabled = noLap;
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
  const virtualItem = state.virtualShown ? [virtualEntry()] : [];
  // O nome do setup só aparece por volta quando a sessão teve mais de um (senão ele já está acima da lista).
  const severalSetups = new Set(ov.laps.filter((l) => l.valid).map((l) => l.setup_label ?? "")).size > 1;
  const timed = ov.laps.filter((l) => l.valid && l.lap_time != null);
  const bestLap = timed.length ? timed.reduce((a, b) => (b.lap_time < a.lap_time ? b : a)).lap : null;
  const shown = state.onlyValid ? ov.laps.filter((l) => l.valid) : ov.laps;
  list.replaceChildren(...virtualItem, ...shown.map((l) => {
    const reason = l.invalid_reason ?? (l.lap_time == null ? T.lapIncomplete : T.lapInvalid);
    const li = h("li", {
      class: l.valid ? (l.lap === bestLap ? "best" : "") : "invalid",
      title: l.lap === bestLap ? T.bestLap : null,
      "aria-selected": String(l.lap === state.lap && !state.virtual),
      tabindex: l.valid ? "0" : null,
    },
    ...(l.valid
      ? [h("span", { class: "time" }, `${T.lapLabel(l.lap)} · ${fmtTime(l.lap_time)}`),
        severalSetups ? h("span", { class: "sub" }, l.setup_label ?? T.setupUnknown) : null]
      : [h("span", { class: "lap-bad", title: reason }, `${T.lapLabel(l.lap)} · ${reason}`)]));
    if (l.valid) {
      li.append(h("button", {
        type: "button", class: "lap-x", title: T.excludeLap(l.lap), "aria-label": T.excludeLap(l.lap),
        onclick: (e) => { e.stopPropagation(); setLapExcluded(l.lap, true); },
        onkeydown: (e) => e.stopPropagation(),
      }, T.excludeGlyph));
    } else if (l.excluded) {
      li.append(h("button", {
        type: "button", class: "lap-restore", "aria-label": T.restoreLap(l.lap),
        onclick: () => setLapExcluded(l.lap, false),
      }, T.restoreLap(l.lap)));
    }
    if (l.valid) {
      const pick = () => guarded(async () => { state.lap = l.lap; state.virtual = false; await loadLap(++state.seq); });
      li.addEventListener("click", pick);
      li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    }
    return li;
  }));
  warnings.replaceChildren(...ov.warnings.map((w) => h("li", {}, w)));
}

function virtualEntry() {
  const n = state.detail?.virtual ? state.detail.laps.length : null;
  const pick = () => guarded(async () => { state.virtual = true; await loadLap(++state.seq); });
  const li = h("li", { class: "virtual", "aria-selected": String(state.virtual), tabindex: "0" },
    h("span", { class: "time" }, T.virtualLap),
    h("span", { class: "sub" }, n == null ? "" : T.virtualSub(n, state.detail.setup_label)));
  li.addEventListener("click", pick);
  li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
  return li;
}

async function normalize() {
  if (!state.sessionId) return;
  state.virtual = true;
  state.virtualShown = true;
  await guarded(async () => { await loadLap(++state.seq); });
  if (!state.virtual) renderLaps();  // não deu (menos de 2 voltas): a entrada some
}

async function setLapExcluded(lap, excluded) {
  const sid = state.sessionId;
  try {
    await api("PUT", `/api/sessions/${encodeURIComponent(sid)}/laps/${lap}/excluded`, { excluded });
    toast(excluded ? T.lapExcluded(lap) : T.lapRestored(lap), true);
    if (sid === state.sessionId) await guarded(() => loadSession());
  } catch (e) {
    toast(e.message);
  }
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
  return PHASES.some((name) => corner.phases[name].feeling != null) || corner.zebra_feeling != null;
}

function renderSummary() {
  const box = $("#lap-summary");
  const d = state.detail;
  if (!d) { box.replaceChildren(); return; }
  const title = d.virtual ? T.summaryVirtual(d.laps.length) : T.summaryLap(d.lap, fmtTime(d.lap_time));
  const sides = { understeer: 0, oversteer: 0, neutro: 0, none: 0 };
  for (const c of d.corners) sides[worstSide(c)] += 1;
  const parts = [h("div", { class: "summary-title" }, title)];
  if (d.setup_label) parts.push(h("div", { class: "summary-counts" }, d.setup_label));
  parts.push(h("div", { class: "summary-counts" },
    sides.none === d.corners.length ? T.summaryNoZone : T.summaryCounts(sides.understeer, sides.oversteer, sides.neutro)));
  box.replaceChildren(...parts);
}

function renderMinimap() {
  renderSummary();
  const svg = $("#minimap");
  const title = svg.querySelector("title");
  const mm = state.overview?.minimap;
  svg.replaceChildren(title);
  if (!mm || !mm.points.length) {
    svg.append(s("text", { x: 500, y: 500, "text-anchor": "middle", fill: "#9aa4b2", "font-size": 32 }, T.noMap));
    return;
  }
  // Enquadra o mapa pela caixa da pista (+ o que as curvas desenham em volta) e deixa a coluna do tamanho dele.
  const xs = [...mm.points.map((p) => p[0]), ...mm.corners.map((c) => c.x)];
  const ys = [...mm.points.map((p) => p[1]), ...mm.corners.map((c) => c.y)];
  const pad = 80;
  const x0 = Math.min(...xs) - pad, y0 = Math.min(...ys) - pad;
  const w = Math.max(...xs) + pad - x0, hgt = Math.max(...ys) + pad - y0;
  svg.setAttribute("viewBox", `${x0} ${y0} ${w} ${hgt}`);
  document.documentElement.style.setProperty("--map-ratio", String((w / hgt).toFixed(4)));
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
  if (detail.virtual) head.push(h("p", { class: "muted" }, T.virtualNote(detail.laps.length)));
  if (corner.brake_point_m != null) head.push(h("p", { class: "muted" }, T.brakePoint(corner.brake_point_m)));
  const zone = state.overview?.zone;
  const rows = PHASES.map((name) => {
    const p = corner.phases[name];
    const gap = zoneGap(p.balance_deg, zone?.low, zone?.high);
    return h("tr", {},
      h("th", { scope: "row" }, T.phase[name]),
      h("td", {}, balanceText(p.balance_deg) ?? T.none,
        p.side ? h("span", { class: `side-${p.side}` }, ` ${T.side[p.side]}`) : null,
        gap ? ` · ${T.zoneGap(gap.dir, gap.text)}` : null,
        p.votes ? h("span", { class: "sub" }, T.votes(p.votes.understeer, p.votes.oversteer, p.votes.neutro)) : null),
      h("td", {}, fmtNum(p.min_speed_kmh, 0, " km/h")),
      h("td", {}, p.wheelspin_max == null ? T.none : `${(p.wheelspin_max * 100).toFixed(0)}%`),
      h("td", {}, fmtNum(p.floor_clearance_mm, 0, " mm")),
      h("td", {}, detail.virtual
        ? (p.feeling ? T.feelingShown(p.feeling) : T.none)
        : feelButtons(corner.n, name, p.feeling)));
  });
  const lim = detail.kerb_limits ?? {};
  const kerbLines = ["front", "rear"].filter((a) => corner.kerb?.[a]).map((a) => {
    const k = corner.kerb[a];
    const strong = (lim.vel != null && k.vel >= lim.vel) || (lim.vert != null && k.vert >= lim.vert);
    return h("p", { class: strong ? "kerb strong" : "kerb muted" },
      T.kerbLine(T.kerbAxle[a], fmtNum(k.vel, 2), fmtNum(k.vert, 1)), strong ? ` · ${T.kerbStrong}` : "");
  });
  panel.replaceChildren(...head, h("table", {},
    h("thead", {}, h("tr", {},
      h("th", {}, ""), h("th", {}, T.balance), h("th", {}, T.minSpeed),
      h("th", {}, T.wheelspin), h("th", {}, T.floor), h("th", {}, T.feel))),
    h("tbody", {}, rows)),
    ...(kerbLines.length ? kerbLines : [h("p", { class: "kerb muted" }, T.kerbNone)]),
    h("div", { class: "zebra-feel" },
      h("span", { class: "muted" }, T.zebraFeelTitle),
      detail.virtual
        ? h("span", {}, corner.zebra_feeling ? T.feelingShown(T.zebraFeelName[corner.zebra_feeling]) : T.none)
        : zebraButtons(corner.n, corner.zebra_feeling)));
}

function zebraButtons(cornerNumber, current) {
  const button = (label, value, cls) => h("button", {
    type: "button", class: cls, "aria-pressed": String(current === value),
    onclick: () => setFeeling(cornerNumber, "zebra", current === value ? null : value),
  }, label);
  return h("div", { class: "feel-buttons" },
    button(T.zebraFeelUnstable, "instavel", "unstable"),
    button(T.feelOk, "neutro", "ok"));
}

function feelButtons(cornerNumber, phase, current) {
  const button = (label, value, cls) => h("button", {
    type: "button", class: cls, "aria-pressed": String(current === value),
    onclick: () => setFeeling(cornerNumber, phase, current === value ? null : value),
  }, label);
  return h("div", { class: "feel-buttons" },
    button(T.feelUnder, "understeer", "under"),
    button(T.feelOk, "neutro", "ok"),
    button(T.feelOver, "oversteer", "over"));
}

function setFeeling(cornerNumber, phase, feeling) {
  return guarded(async () => {
    // A marcação vale para a volta que está na tela, não para a que acabou de ser clicada.
    const shown = state.detail;
    if (!shown || shown.virtual) return;
    const lap = shown.lap;
    const sid = state.sessionId;
    await api("PUT", `/api/sessions/${encodeURIComponent(sid)}/feelings`,
      { lap, corner: cornerNumber, phase, feeling });
    if (sid !== state.sessionId) return;
    const now = state.detail;
    if (now !== shown) {
      await loadLap(++state.seq);  // o painel foi recarregado no meio: confere o que o servidor gravou
      return;
    }
    const corner = now.corners.find((c) => c.n === cornerNumber);
    if (corner && phase === "zebra") corner.zebra_feeling = feeling;
    else if (corner) corner.phases[phase].feeling = feeling;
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
    toast(T.calibrated(zone.text), true);
    await loadSession();
  }));
}

// ---------- sugestões ----------

async function runSuggest(base = null, mode = "regras") {
  if (!state.sessionId) return;
  const sid = state.sessionId;
  const btn = $(mode === "ia" ? "#btn-suggest-ai" : "#btn-suggest");
  const buttons = [$("#btn-suggest"), $("#btn-suggest-ai")];
  state.suggestMode = mode;
  for (const b of buttons) b.disabled = true;
  btn.textContent = mode === "ia" ? T.suggestingAi : T.suggesting;
  try {
    const body = mode === "ia" ? { mode: "ia" } : {};
    if (base) body.base = base;
    const r = await apiRetry("POST", `/api/sessions/${encodeURIComponent(sid)}/suggest`, body);
    if (sid !== state.sessionId) return;  // o piloto trocou de sessão no meio
    state.baseChoice = null;
    state.suggestion = r;
    state.accept = new Set(r.proposals.map((p) => p.index));
    state.saved = null;
    state.saveError = null;
    renderSuggestions();
  } catch (e) {
    if (e.status === 422 && sid === state.sessionId) await offerBaseChoice(sid, e.message);
    else toast(e.message);
  } finally {
    for (const b of buttons) b.disabled = false;
    $("#btn-suggest").textContent = T.suggest;
    $("#btn-suggest-ai").textContent = T.suggestAi;
  }
}

async function offerBaseChoice(sid, message) {
  // Setup sem arquivo identificado, ambíguo ou alterado: o piloto escolhe o .svm base na tela.
  const { files } = await api("GET", `/api/sessions/${encodeURIComponent(sid)}/bases`);
  if (sid !== state.sessionId) return;
  state.suggestion = null;
  state.baseChoice = { message, files };
  renderSuggestions();
}

function renderBaseChoice(box) {
  const { message, files } = state.baseChoice;
  const parts = [h("h2", {}, T.baseTitle), h("p", { class: "error", role: "alert" }, message)];
  if (!files.length) {
    parts.push(h("p", {}, T.baseNone));
  } else {
    const select = h("select", { id: "base-select", "aria-label": T.baseTitle },
      files.map((f) => h("option", { value: f }, f)));
    parts.push(h("p", { class: "muted" }, T.baseHelp), select,
      h("button", { type: "button", onclick: () => runSuggest(select.value, state.suggestMode) }, T.baseUse));
  }
  box.hidden = false;
  box.replaceChildren(...parts);
}

function selectCornerByRef(ref) {
  const n = Number(/^C(\d+)/.exec(ref)?.[1]);
  if (!n) return;
  state.corner = n;
  renderMinimap();
  renderPanel();
}

function proposalItem(p) {
  const pick = h("input", {
    type: "checkbox", checked: state.accept.has(p.index), disabled: state.saved != null,
    "aria-label": T.proposalPick,
    onchange: (e) => {
      if (e.target.checked) state.accept.add(p.index); else state.accept.delete(p.index);
      renderSuggestions();
    },
  });
  return h("li", { class: "proposal" },
    h("label", {}, pick, h("strong", {}, T.proposalLine(p.label, p.old, p.new)),
      h("span", { class: "clicks" }, T.proposalClicks(p.delta))),
    h("ul", { class: "reasons" }, p.reasons.map((r) => h("li", {}, r))),
    h("p", { class: "chips" }, p.corners.map((c) => h("button", {
      type: "button", class: "chip", onclick: () => selectCornerByRef(c),
    }, cornerRefLabel(c, T.phase)))));
}

// "Claude CLI (assinatura do seu Claude)" -> "Claude CLI": evita parênteses dentro de parênteses
function shortProvider(label) {
  return String(label ?? "").replace(/\s*\(.*\)\s*$/, "");
}

function opportunitiesBlock(r) {
  const m = r.margins;
  const mm = (v) => (v == null ? T.none : `${v.toFixed(0)} mm`);
  const parts = [
    h("h3", {}, T.opportunitiesTitle),
    h("p", { class: "muted" }, T.marginLine(mm(m.front_mm), mm(m.rear_mm), mm(m.needed_mm))),
  ];
  if (r.opportunities.length) {
    parts.push(h("p", { class: "muted" }, T.opportunitiesHint));
    parts.push(h("ul", { class: "proposals" }, r.opportunities.map(proposalItem)));
  } else {
    parts.push(h("p", { class: "muted" }, T.opportunitiesEmpty));
  }
  return h("section", { id: "opportunities" }, ...parts);
}

function renderSuggestions() {
  const box = $("#suggestions");
  if (state.baseChoice) { renderBaseChoice(box); return; }
  const r = state.suggestion;
  if (!r) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  $("#right").scrollTop = 0;
  const parts = [h("h2", {}, T.suggestionsTitle(r.setup_label ?? r.base_file, r.laps_used, r.zone.text))];
  parts.push(h("p", { class: "origin" },
    r.origin === "ia" ? T.originAi(shortProvider(r.provider)) : r.origin === "chat" ? T.originChat : T.originRules));
  if (r.proposals.length || r.opportunities.length) parts.push(h("p", { class: "origin" }, T.clicksHint));
  if (r.ai_note) parts.push(h("p", { class: r.origin === "ia" ? "muted" : "warn-note", role: "status" }, r.ai_note));
  if (r.warnings.length) parts.push(h("ul", { class: "warn" }, r.warnings.map((w) => h("li", {}, w))));
  if (r.nothing_to_change) {
    parts.push(h("p", {}, T.nothingToChange(r.quiet.join(" · "))));
  } else {
    if (r.proposals.length) parts.push(h("ul", { class: "proposals" }, r.proposals.map(proposalItem)));
    else if (r.origin !== "ia") parts.push(h("p", {}, T.noViable));  // com IA vazia, a nota já explica
    if (r.quiet.length) parts.push(h("p", { class: "muted" }, T.quietLine(r.quiet.join(" · "))));
    if (r.unaddressed.length) {
      const items = r.unaddressed.map((u) => `C${u.corner} ${(T.phase[u.phase] ?? u.phase).toLowerCase()} (${u.text})`);
      parts.push(h("p", { class: "muted" }, T.unaddressedLine(items.join(", "))));
    }
  }
  parts.push(opportunitiesBlock(r));
  if ((r.proposals.length && !r.nothing_to_change) || r.opportunities.length) {
    if (state.saved) {
      parts.push(h("p", { class: "ok" }, T.saved(state.saved.name), " ", T.loadInGame));
    } else {
      parts.push(h("button", {
        id: "btn-save", type: "button", disabled: state.accept.size === 0, onclick: saveSuggestion,
      }, T.saveVersion));
      if (state.accept.size === 0) parts.push(h("p", { class: "muted" }, T.pickOne));
    }
    if (state.saveError) parts.push(h("p", { class: "error", role: "alert" }, state.saveError));
  }
  box.replaceChildren(...parts);
}

async function saveSuggestion() {
  const r = state.suggestion;
  const accept = [...state.accept].sort((a, b) => a - b);
  const btn = $("#btn-save");
  if (btn) { btn.disabled = true; btn.textContent = T.saving; }
  try {
    state.saved = await api("POST", `/api/suggestions/${encodeURIComponent(r.id)}/save`, { accept });
    state.saveError = null;
  } catch (e) {
    const stale = e.status === 404 || e.status === 409;
    state.saveError = stale ? `${T.saveFailed(e.message)} ${T.regenerate}` : T.saveFailed(e.message);
  }
  renderSuggestions();
}

// ---------- chat com a IA ----------

function newChatState() {
  return { messages: [], archived: [], busy: false, startedAt: null, viewing: null, draft: "", timer: null };
}

function stopChatTimer(chat) {
  if (chat?.timer) { clearInterval(chat.timer); chat.timer = null; }
}

function startChatTimer(chat) {
  stopChatTimer(chat);
  chat.timer = setInterval(() => {
    const el = $("#chat-secs");
    if (el && chat.startedAt) el.textContent = T.chatThinking(Math.floor((Date.now() - chat.startedAt) / 1000));
  }, 1000);
}

function resetChat() {
  stopChatTimer(state.chat);
  state.chat = newChatState();
  renderChat();
}

function applyChatPayload(chat, r) {
  chat.messages = r.messages;
  chat.archived = r.archived;
}

async function loadChat() {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!sid || !chat || chat.busy) return;
  try {
    const r = await apiRetry("GET", `/api/sessions/${encodeURIComponent(sid)}/chat`);
    if (state.chat !== chat) return;  // o piloto trocou de sessão no meio
    applyChatPayload(chat, r);
    renderChat();
  } catch (e) {
    toast(e.message);
  }
}

function chatActionCard(message, a) {
  const refused = a.status === "recusada";
  const done = a.status === "confirmada";
  const card = h("div", { class: `chat-action${refused ? " refused" : ""}${done ? " done" : ""}` });
  if (refused) {
    card.append(h("p", {}, T.chatRefused(a.error ?? "")));
    return card;
  }
  if (a.kind === "feeling") {
    const x = a.args;
    card.append(h("p", {}, h("strong", {}, T.chatActionFeeling(x.lap, x.corner, T.phase[x.phase]?.toLowerCase() ?? x.phase,
      T.chatFeelName[x.feeling] ?? x.feeling))));
  } else {
    const x = a.args;
    card.append(
      h("p", {}, h("strong", {}, T.proposalLine(x.label, x.old, x.new)), h("span", { class: "clicks" }, T.proposalClicks(x.delta))),
      x.reason ? h("p", { class: "muted" }, x.reason) : null);
  }
  card.append(done
    ? h("p", { class: "ok" }, T.chatConfirmed)
    : h("button", {
      type: "button", disabled: state.chat.busy || state.chat.viewing != null,
      onclick: (e) => { e.currentTarget.disabled = true; applyAction(message.id, a.id); },
    }, T.chatConfirm));
  return card;
}

function chatMessage(m, isLast) {
  const who = m.role === "user" ? T.chatYou : m.role === "assistant" ? T.chatAi : null;
  const node = h("div", { class: `chat-msg ${m.role}` }, who ? h("span", { class: "chat-who" }, who) : null, m.text);
  for (const a of m.actions ?? []) node.append(chatActionCard(m, a));
  if (m.role === "error" && isLast && !state.chat.viewing) {
    node.append(h("div", {}, h("button", {
      type: "button", disabled: state.chat.busy, onclick: () => sendChat(true),
    }, T.chatRetry)));
  }
  return node;
}

function renderChat() {
  const box = $("#chat");
  const chat = state.chat;
  if (!chat || !state.sessionId) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  const viewing = chat.viewing;
  const messages = viewing ? viewing.messages : chat.messages;
  const parts = [h("div", { class: "chat-head" },
    h("h2", {}, T.chatTitle),
    h("button", {
      id: "btn-chat-new", type: "button", onclick: newChat,
      disabled: chat.busy || viewing != null || chat.messages.length === 0,
    }, T.chatNew))];
  if (viewing) {
    parts.push(h("p", { class: "muted" }, T.chatReadOnly),
      h("button", { type: "button", onclick: () => { chat.viewing = null; renderChat(); } }, T.chatBack));
  }
  const log = h("div", { class: "chat-log", id: "chat-log", "aria-live": "polite" });
  if (!messages.length && !chat.busy) log.append(h("p", { class: "muted" }, T.chatEmpty));
  messages.forEach((m, i) => log.append(chatMessage(m, i === messages.length - 1)));
  if (chat.busy) {
    const secs = chat.startedAt ? Math.floor((Date.now() - chat.startedAt) / 1000) : 0;
    log.append(h("div", { class: "chat-thinking", role: "status" },
      h("span", { class: "chat-spinner", "aria-hidden": "true" }),
      h("span", { id: "chat-secs" }, T.chatThinking(secs))));
  }
  parts.push(log);
  if (!viewing) {
    const input = h("textarea", {
      id: "chat-input", rows: "2", maxlength: "4000", placeholder: T.chatPlaceholder, disabled: chat.busy,
      oninput: (e) => { chat.draft = e.target.value; },
      onkeydown: (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendChat(); }
      },
    });
    input.value = chat.draft;
    parts.push(h("div", { class: "chat-form" }, input,
      h("button", { id: "btn-chat-send", type: "button", disabled: chat.busy, onclick: () => sendChat() }, T.chatSend)),
      h("p", { class: "origin" }, T.chatPrivacy));
  }
  const rows = chat.archived.map((a) => h("div", { class: "chat-archive-row" },
    h("span", {}, T.chatArchivedLine(fmtWhen(a.started), a.count)),
    h("span", {},
      h("button", { type: "button", disabled: chat.busy, onclick: () => openArchived(a.id) }, T.chatOpen), " ",
      h("button", { type: "button", onclick: () => deleteArchived(a.id) }, T.chatDeleteForever))));
  parts.push(h("details", {}, h("summary", {}, T.chatArchived),
    rows.length ? rows : h("p", { class: "muted" }, T.chatArchivedNone)));
  box.replaceChildren(...parts);
  log.scrollTop = log.scrollHeight;
}

async function sendChat(retry = false) {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!sid || !chat || chat.busy) return;
  const text = retry ? null : chat.draft.trim();
  if (!retry && !text) return;
  chat.busy = true;
  chat.startedAt = Date.now();
  if (retry) chat.messages = chat.messages.filter((m) => m.role !== "error");
  else {
    chat.messages = [...chat.messages, { id: "pendente", role: "user", text, actions: [] }];
    chat.draft = "";
  }
  renderChat();
  startChatTimer(chat);
  const lap = state.virtual ? undefined : (state.detail?.lap ?? undefined);
  try {
    const body = retry ? { retry: true } : { text, lap };
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/chat`, body);
    if (state.chat !== chat) return;
    applyChatPayload(chat, r);
  } catch (e) {
    if (state.chat !== chat) return;
    toast(e.message);
    if (!retry && text && !chat.draft) chat.draft = text;  // a pergunta não foi enviada: volta para a caixa
    if (e.status === 409) await loadChatQuiet(chat, sid);
  } finally {
    stopChatTimer(chat);
    chat.busy = false;
    if (state.chat === chat) {
      renderChat();
      $("#chat-input")?.focus();
    }
  }
}

async function loadChatQuiet(chat, sid) {
  try {
    applyChatPayload(chat, await api("GET", `/api/sessions/${encodeURIComponent(sid)}/chat`));
  } catch { /* o aviso já foi mostrado */ }
}

async function applyAction(messageId, actionId) {
  const sid = state.sessionId;
  const chat = state.chat;
  try {
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/chat/actions/${encodeURIComponent(messageId)}/${encodeURIComponent(actionId)}/apply`, {});
    if (state.chat !== chat) return;
    for (const m of chat.messages) for (const a of m.actions ?? []) if (a.id === actionId) a.status = r.action.status;
    if (r.suggestion) {
      state.suggestion = r.suggestion;
      state.accept = new Set(r.suggestion.proposals.map((p) => p.index));
      state.saved = null;
      state.saveError = null;
      state.baseChoice = null;
      renderSuggestions();
    }
    if (r.feelings) await loadLap(++state.seq);  // a sensação confirmada aparece no painel e no mapa
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

function confirmDialog(message, okLabel) {
  const dialog = $("#confirm-dialog");
  $("#confirm-text").textContent = message;
  $("#confirm-ok").textContent = okLabel;
  return new Promise((resolve) => {
    let result = false;
    const ok = () => { result = true; dialog.close(); };
    const cancel = () => dialog.close();
    $("#confirm-ok").addEventListener("click", ok, { once: true });
    $("#confirm-cancel").addEventListener("click", cancel, { once: true });
    dialog.addEventListener("close", () => {
      $("#confirm-ok").removeEventListener("click", ok);
      $("#confirm-cancel").removeEventListener("click", cancel);
      resolve(result);
    }, { once: true });
    dialog.showModal();
    $("#confirm-cancel").focus();
  });
}

async function newChat() {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!(await confirmDialog(T.chatNewConfirm, T.chatNew))) return;
  if (state.chat !== chat) return;
  try {
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/chat/new`, {});
    if (state.chat !== chat) return;
    applyChatPayload(chat, r);
    chat.viewing = null;
    chat.draft = "";
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

async function openArchived(id) {
  const sid = state.sessionId;
  const chat = state.chat;
  try {
    const r = await api("GET", `/api/sessions/${encodeURIComponent(sid)}/chat/archive/${encodeURIComponent(id)}`);
    if (state.chat !== chat) return;
    chat.viewing = { id: r.id, messages: r.messages };
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

async function deleteArchived(id) {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!(await confirmDialog(T.chatDeleteConfirm, T.chatDeleteForever))) return;
  if (state.chat !== chat) return;
  try {
    const r = await api("DELETE", `/api/sessions/${encodeURIComponent(sid)}/chat/archive/${encodeURIComponent(id)}`, {});
    if (state.chat !== chat) return;
    chat.archived = r.archived;
    if (chat.viewing?.id === id) chat.viewing = null;
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

// ---------- versões e comparação ----------

async function loadVersions() {
  const sid = state.sessionId;
  if (!sid) { state.versions = null; state.compare = null; renderVersions(); return; }
  try {
    const r = await apiRetry("GET", `/api/sessions/${encodeURIComponent(sid)}/versions`);
    if (sid !== state.sessionId) return;
    state.versions = r.versions;
  } catch (e) {
    if (sid !== state.sessionId) return;
    state.versions = [];
    toast(e.message);
  }
  renderVersions();
}

function versionItem(v) {
  const label = v.named ? v.label : (v.ambiguous ? T.versionAmbiguous(v.label) : T.versionUnnamed);
  const parts = [
    h("span", { class: "vlabel" }, label),
    h("span", { class: "sub" }, T.versionLine(v.valid_laps, fmtTime(v.best_lap), v.excluded_laps)),
  ];
  if (v.named && v.previous_id) {
    parts.push(h("button", {
      type: "button", onclick: () => runCompare(v.previous_id, v.setup_id),
    }, T.compareWithPrev(v.previous_label)));
  } else if (v.ambiguous) {
    parts.push(h("span", { class: "sub" }, T.versionAmbiguousHelp));
  } else if (!v.named) {
    parts.push(h("button", {
      type: "button", onclick: (e) => saveUnnamed(v.setup_id, e.currentTarget),
    }, T.saveUnnamed));
  }
  return h("li", {}, ...parts);
}

function renderVersions() {
  const list = $("#version-list");
  if (state.versions == null) { list.replaceChildren(); renderCompare(); return; }
  list.replaceChildren(...(state.versions.length
    ? state.versions.map(versionItem)
    : [h("li", { class: "muted" }, T.noVersions)]));
  renderCompare();
}

async function runCompare(oldId, newId) {
  const sid = state.sessionId;
  const panel = $("#compare-panel");
  $("#versions").open = true;
  panel.hidden = false;
  panel.replaceChildren(h("p", { class: "muted" }, T.comparing));
  try {
    const r = await apiRetry(
      "GET",
      `/api/sessions/${encodeURIComponent(sid)}/compare?old=${encodeURIComponent(oldId)}&new=${encodeURIComponent(newId)}`,
    );
    if (sid !== state.sessionId) return;
    state.compare = r;
    state.compareIds = { old: oldId, new: newId };
    state.compareError = null;
  } catch (e) {
    if (sid !== state.sessionId) return;
    state.compare = null;
    state.compareError = e.message;
  }
  renderCompare();
}

function excludedOf(setupId) {
  return (state.versions ?? []).find((v) => v.setup_id === setupId)?.excluded_laps ?? 0;
}

function pairCell(a, b, digits) {
  return T.compareArrow(fmtNum(a, digits), fmtNum(b, digits));
}

function renderCompare() {
  const panel = $("#compare-panel");
  if (state.compareError) {
    panel.hidden = false;
    panel.replaceChildren(h("p", { class: "error", role: "alert" }, state.compareError));
    return;
  }
  const r = state.compare;
  if (!r) { panel.hidden = true; panel.replaceChildren(); return; }
  panel.hidden = false;
  const parts = [
    h("h3", {}, T.compareTitle(r.new_label, r.old_label)),
    h("span", { class: `verdict verdict-${r.verdict}` }, T.verdict[r.verdict] ?? r.verdict),
    h("p", { class: "muted" }, T.compareLaps(r.old.laps, r.new.laps, excludedOf(state.compareIds?.old), excludedOf(state.compareIds?.new))),
    h("ul", {}, r.reasons.map((x) => h("li", {}, x))),
  ];
  if (r.warnings.length) parts.push(h("ul", { class: "warn" }, r.warnings.map((w) => h("li", { class: "warn-note" }, w))));
  const numbers = [...new Set([...Object.keys(r.old.corners), ...Object.keys(r.new.corners)].map(Number))].sort((a, b) => a - b);
  if (numbers.length) {
    const head = h("tr", {}, h("th", {}, T.compareCorner), h("th", {}, T.compareMinSpeedStd), h("th", {}, T.compareBrakeStd),
      ...PHASES.map((p) => h("th", {}, `${T.compareBalance} · ${T.phase[p]}`)));
    const rows = numbers.map((n) => {
      const o = r.old.corners[n] ?? {};
      const c = r.new.corners[n] ?? {};
      return h("tr", {},
        h("td", {}, `C${n}`),
        h("td", {}, pairCell(o.min_speed_std_kmh, c.min_speed_std_kmh, 1)),
        h("td", {}, pairCell(o.brake_point_std_m, c.brake_point_std_m, 1)),
        ...PHASES.map((p) => h("td", {}, pairCell(o.balance_by_phase?.[p], c.balance_by_phase?.[p], 2))));
    });
    parts.push(h("table", {}, h("thead", {}, head), h("tbody", {}, rows)));
  }
  if (r.kerb_checks?.length) {
    parts.push(h("h4", {}, T.kerbTitle));
    parts.push(h("table", {},
      h("thead", {}, h("tr", {}, ...T.kerbCheckHead.map((x) => h("th", {}, x)))),
      h("tbody", {}, r.kerb_checks.map((k) => h("tr", {},
        h("td", {}, `C${k.corner}`), h("td", {}, T.kerbAxle[k.axle]),
        h("td", {}, pairCell(k.old_vert, k.new_vert, 1)),
        h("td", { class: k.ok === false ? "kerb strong" : "" }, T.kerbOk[String(k.ok)]))))));
  }
  panel.replaceChildren(...parts);
}

async function saveUnnamed(setupId, btn) {
  const sid = state.sessionId;
  btn.disabled = true;
  btn.textContent = T.savingUnnamed;
  try {
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/versions/${encodeURIComponent(setupId)}/save`, {});
    toast(T.savedUnnamed(r.name), true);
    await loadVersions();
  } catch (e) {
    toast(e.message);
    btn.disabled = false;
    btn.textContent = T.saveUnnamed;
  }
}

// ---------- IA (provedor, chave, teste) ----------

function aiProvider(id = $("#ai-provider").value) {
  return state.ai?.providers.find((p) => p.id === id);
}

function aiSettingsBody() {
  return {
    ai_provider: $("#ai-provider").value,
    ai_model: $("#ai-model").value,
    ai_timeout_s: Number($("#ai-timeout").value),
  };
}

function renderAiSection() {
  const info = aiProvider();
  const needsKey = info?.needs_key ?? false;
  const stateEl = $("#ai-key-state");
  if (needsKey) stateEl.textContent = info.has_key ? T.aiKeySaved : T.aiKeyMissing;
  else stateEl.textContent = T.aiNoKeyNeeded;
  $("#ai-key").closest("label").hidden = !needsKey;
  $("#ai-key-save").hidden = !needsKey;
  $("#ai-key-delete").hidden = !needsKey || !info.has_key;
  const unavailable = info && !info.available ? ` — ${T.aiUnavailable}` : "";
  $("#ai-privacy").replaceChildren(
    h("span", {}, `${info?.privacy ?? ""}${unavailable}`), h("br"), h("span", {}, T.aiPrivacyCommon));
  $("#ai-test-result").textContent = "";
}

async function loadAiSection() {
  state.ai = await api("GET", "/api/ai");
  $("#ai-provider").replaceChildren(...state.ai.providers.map((p) => h("option", {
    value: p.id, selected: p.id === state.ai.provider,
  }, p.label)));
  $("#ai-model").value = state.ai.model;
  $("#ai-timeout").value = String(state.ai.timeout_s);
  $("#ai-key").value = "";
  renderAiSection();
}

async function saveAiKey(clear = false) {
  const provider = $("#ai-provider").value;
  const typed = $("#ai-key").value.trim();
  if (!clear && !typed) { toast(T.aiKeyEmpty); return; }
  state.ai = await api("PUT", "/api/ai/key", { provider, key: clear ? "" : typed });
  $("#ai-key").value = "";  // a chave nunca volta da API; o campo só serve para digitar
  renderAiSection();
  toast(clear ? T.aiKeyDeleted : T.aiKeyStored, true);
}

async function testAi() {
  const out = $("#ai-test-result");
  const btn = $("#ai-test");
  btn.disabled = true;
  btn.textContent = T.aiTesting;
  out.textContent = "";
  try {
    // o teste usa o provedor salvo; grava só os campos de IA antes, para testar o que está na tela
    await api("PUT", "/api/settings", aiSettingsBody());
    const r = await api("POST", "/api/ai/test", {});
    out.className = r.ok ? "ok" : "error";
    out.textContent = r.message;
  } catch (e) {
    out.className = "error";
    out.textContent = e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = T.aiTest;
  }
}

function setupAiSection() {
  $("#ai-provider").addEventListener("change", renderAiSection);
  $("#ai-key-save").addEventListener("click", () => guarded(() => saveAiKey(false)));
  $("#ai-key-delete").addEventListener("click", () => guarded(() => saveAiKey(true)));
  $("#ai-test").addEventListener("click", testAi);
}

// ---------- configurações ----------

function setupSettings() {
  const dialog = $("#settings-dialog");
  $("#btn-settings").addEventListener("click", () => guarded(async () => {
    const values = await api("GET", "/api/settings");
    $("#settings-fields").replaceChildren(...SETTINGS_FIELDS.map((f) => h("label", { class: "field" },
      h("span", {}, T.settingLabel[f.key]),
      h("input", { name: f.key, type: f.type, step: f.step, value: String(values[f.key]), required: true }),
      h("small", { class: "error", "data-field": f.key }))));
    $("#settings-error").hidden = true;
    await loadAiSection();
    dialog.showModal();
  }));
  $("#settings-cancel").addEventListener("click", () => dialog.close());
  setupAiSection();
  $("#settings-save").addEventListener("click", async () => {
    const body = {};
    for (const f of SETTINGS_FIELDS) {
      const raw = $(`#settings-fields [name="${f.key}"]`).value;
      body[f.key] = f.type === "number" ? Number(raw) : raw;
    }
    Object.assign(body, aiSettingsBody());
    for (const el of dialog.querySelectorAll("small[data-field]")) el.textContent = "";
    $("#settings-error").hidden = true;
    try {
      const saved = await api("PUT", "/api/settings", body);
      dialog.close();
      toast(saved.restart_needed ? T.settingsSavedRestart : T.settingsSaved, true);
    } catch (e) {
      const m = /^(\w+):\s*(.*)$/.exec(e.message);
      const small = m && dialog.querySelector(`small[data-field="${m[1]}"]`);
      if (small) {
        small.textContent = m[2];
      } else {
        $("#settings-error").textContent = e.message;
        $("#settings-error").hidden = false;
      }
    }
  });
}

// ---------- início ----------

function init() {
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = T[el.dataset.t];
  document.title = T.appTitle;
  $("#session-select").addEventListener("change", (e) => guarded(async () => {
    state.sessionId = e.target.value;
    renderSessionSetups();
    state.lap = null;
    state.virtual = false;
    state.virtualShown = false;
    state.corner = null;
    state.suggestion = null;
    state.baseChoice = null;
    state.versions = null;
    state.compare = null;
    state.compareError = null;
    resetChat();
    renderVersions();
    renderSuggestions();
    await loadSession();
  }));
  setupCalibration();
  $("#btn-normalize").title = T.normalizeHelp;
  $("#btn-normalize").addEventListener("click", () => normalize());
  $("#only-valid").addEventListener("change", (e) => { state.onlyValid = e.currentTarget.checked; renderLaps(); });
  $("#btn-suggest").addEventListener("click", () => runSuggest());
  $("#btn-suggest-ai").addEventListener("click", () => runSuggest(null, "ia"));
  setupSettings();
  connectEvents();
  guarded(async () => {
    renderStatus(await api("GET", "/api/status"));
    await loadSessions();
  });
}

document.addEventListener("DOMContentLoaded", init);
