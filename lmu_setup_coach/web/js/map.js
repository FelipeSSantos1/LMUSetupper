import { $, h, s } from "./dom.js";
import { fmtTime } from "./format.js";
import { PHASES, state } from "./state.js";
import { api, guarded } from "./api.js";
import { toast } from "./ui/toast.js";
import { withBusy } from "./ui/busy.js";
import { loadSession } from "./sessions.js";
import { renderPanel } from "./corner.js";
import { setTab } from "./ui/tabs.js";
import { lapTitle } from "./helpers.js";
import { bestLap } from "./sessions.js";
import { renderLapPicker } from "./layout.js";

export function worstSide(corner) {
  // Fase com o maior desvio fora da zona; sem zona o lado é desconhecido.
  let best = null;
  for (const name of PHASES) {
    const p = corner.phases[name];
    if (p.side == null) return "none";
    if (p.side !== "neutro" && (best === null || Math.abs(p.balance_deg) > Math.abs(best.balance_deg))) best = p;
  }
  return best ? best.side : "neutro";
}

export function hasFeeling(corner) {
  return PHASES.some((name) => corner.phases[name].feeling != null) || corner.zebra_feeling != null;
}

export function renderSummary() {
  const box = $("#lap-summary");
  const d = state.detail;
  const title = lapTitle(d, state.overview ? bestLap(state.overview) : null, { noLapTitle: T.noLapTitle, summaryVirtual: T.summaryVirtual, summaryLap: T.summaryLap, fmtTime });
  renderLapPicker(title.text);
  if (!d) { box.replaceChildren(); return; }
  const sides = { understeer: 0, oversteer: 0, neutro: 0, none: 0 };
  for (const c of d.corners) sides[worstSide(c)] += 1;
  const head = h("div", { class: "summary-head" },
    h("span", { class: "summary-title" },
      ...(d.virtual ? [title.text] : [`${T.lapLabel(d.lap)} · `, h("span", { class: "mono" }, fmtTime(d.lap_time))])),
    title.best ? h("span", { class: "badge badge-best" }, T.bestOfSession) : null);
  const parts = [head];
  if (d.setup_label) parts.push(h("div", { class: "summary-counts" }, d.setup_label));
  parts.push(h("div", { class: "summary-counts" },
    sides.none === d.corners.length ? T.summaryNoZone : T.summaryCounts(sides.understeer, sides.oversteer, sides.neutro)));
  box.replaceChildren(...parts);
}

export function renderMinimap() {
  renderSummary();
  const svg = $("#minimap");
  const title = svg.querySelector("title");
  const mm = state.overview?.minimap;
  svg.replaceChildren(title);
  if (!mm || !mm.points.length) {
    svg.append(s("text", { x: 500, y: 500, class: "map-empty", "text-anchor": "middle", "font-size": 32 }, T.noMap));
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
    const select = () => { state.corner = c.n; renderMinimap(); renderPanel(); setTab("curva"); };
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
    s("text", { class: "num", y: -2, "font-size": 30 }, String(c.n)),
    s("text", { class: "badge", y: 64, "font-size": 22 }, T.sideLetter[side]));
    svg.append(g);
  }
}

export function renderZone() {
  const z = state.overview?.zone;
  $("#zone-line").textContent = z ? T.zoneLine(z.text) : T.zoneNone;
  $("#calibrate").disabled = !state.overview;
  const c = state.overview?.calibration;
  let text = "", ok = false;
  if (c?.error) text = c.error;
  else if (c && c.laps < 2) text = T.calibrateFew;
  else if (c) { text = T.calibrateUses(c.setup, c.laps); ok = true; }
  $("#calibrate-uses").textContent = text;
  $("#calibrate-go").disabled = !ok;
}

export function setupCalibration() {
  const box = $("#calibrate-box");
  $("#calibrate").addEventListener("click", () => { box.hidden = !box.hidden; });
  $("#calibrate-cancel").addEventListener("click", () => { box.hidden = true; });
  $("#calibrate-go").addEventListener("click", (e) => withBusy(e.currentTarget, () => guarded(async () => {
    const zone = await api("POST", `/api/sessions/${encodeURIComponent(state.sessionId)}/calibrate`);
    box.hidden = true;
    toast(T.calibrated(zone.text), { kind: "info" });
    await loadSession();
  })));
}
