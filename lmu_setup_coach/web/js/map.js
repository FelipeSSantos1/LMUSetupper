import { $, h, s } from "./dom.js";
import { fmtTime } from "./format.js";
import { PHASES, state } from "./state.js";
import { api, guarded } from "./api.js";
import { toast } from "./ui/toast.js";
import { withBusy } from "./ui/busy.js";
import { loadSession, selectSession } from "./sessions.js";
import { renderPanel } from "./corner.js";
import { setTab } from "./ui/tabs.js";
import { lastValidSession, mapEmptyKind, lapTitle, sideCounts, cornerTooltip, mapViewBox, markerPlan } from "./helpers.js";
import { phaseSlices, placeMarkers, startMark } from "./mapgeo.js";
import { bindPopover } from "./ui/popover.js";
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
  const n = sideCounts(d.corners, worstSide);
  const head = h("div", { class: "summary-head" },
    h("span", { class: "summary-title" },
      ...(d.virtual ? [title.text] : [`${T.lapLabel(d.lap)} · `, h("span", { class: "mono" }, fmtTime(d.lap_time))])),
    title.best ? h("span", { class: "badge badge-best" }, T.bestOfSession) : null);
  const left = h("div", { class: "summary-left" }, head, d.setup_label ? h("div", { class: "summary-counts" }, d.setup_label) : null);
  const noZone = n.none === d.corners.length;
  const right = h("div", { class: "summary-dist" },
    noZone ? null : h("div", { class: "dist-bar", role: "presentation" },
      ...[["understeer", "us"], ["neutro", "neutral"], ["oversteer", "os"]]
        .filter(([k]) => n[k] > 0)
        .map(([k, c]) => h("span", { class: `dist-seg ${c}`, style: `flex-grow: ${n[k]}` }))),
    h("div", { class: "summary-counts" }, noZone ? T.summaryNoZone : T.summaryCounts(n.understeer, n.oversteer, n.neutro)));
  box.replaceChildren(h("div", { class: "summary-row" }, left, right));
}

const SIDE_CLASS = { understeer: "us", oversteer: "os", neutro: "neutral" };
const MARKER_R = 42, SELECT_RING = 58, HALO_R = 76, FEEL_RING = 52, BADGE_R = 14, BADGE_AT = 30;  // selinho U/O no canto superior direito do marcador

const pts = (list) => list.map((p) => p.join(",")).join(" ");

// Estados vazios da área do mapa: sem sessões (3 passos) ou sessão sem volta válida (atalho para a última com voltas).
function renderMapEmpty() {
  const box = $("#map-empty");
  const svg = $("#minimap");
  let kids = null;
  const kind = mapEmptyKind(state);
  if (kind === "noSessions") {
    kids = [h("h3", {}, T.emptyTitle), h("ol", {}, h("li", {}, T.emptyStep1), h("li", {}, T.emptyStep2), h("li", {}, T.emptyStep3))];
  } else if (kind === "noValid") {
    const other = lastValidSession(state.sessions, state.sessionId);
    kids = [h("p", {}, T.noValidLaps),
      ...(other ? [h("button", { type: "button", class: "btn btn-primary", onclick: () => guarded(async () => { await selectSession(other); $("#session-button").focus(); }) }, T.openLastValid)] : [])];
  }
  box.hidden = !kids;
  svg.hidden = !!kids;
  box.replaceChildren(...(kids ?? []));
  return !!kids;
}

// Sem nada a mostrar ainda: o retângulo com brilho suave ocupa o lugar do mapa.
export function showMapSkeleton() {
  $("#map-empty").hidden = true;
  $("#minimap").hidden = true;
  $("#map-skeleton").hidden = false;
}

export function renderMinimap() {
  $("#map-skeleton").hidden = true;
  renderSummary();
  const svg = $("#minimap");
  const title = svg.querySelector("title");
  const mm = state.overview?.minimap;
  svg.replaceChildren(title);
  if (renderMapEmpty()) return;
  svg.hidden = false;
  if (!mm || !mm.points.length) {
    svg.setAttribute("viewBox", "0 0 1000 1000");
    svg.append(s("text", { x: 500, y: 500, class: "map-empty", "text-anchor": "middle", "font-size": 32 }, T.noMap));
    return;
  }
  const markers = placeMarkers(mm.points, mm.corners, { offset: 110, radius: MARKER_R });
  const vb = mapViewBox(mm.points, markers, { ring: HALO_R, pad: 60 });
  svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);

  const closed = pts([...mm.points, mm.points[0]]);
  svg.append(s("polyline", { class: "track-bed", points: closed }), s("polyline", { class: "track-line", points: closed }));

  const byNumber = new Map((state.detail?.corners ?? []).map((c) => [c.n, c]));
  const paint = s("g", { class: "track-phases" });
  for (const c of mm.corners) {
    const data = byNumber.get(c.n);
    if (!data || !c.phases) continue;
    for (const name of PHASES) {
      const cls = SIDE_CLASS[data.phases[name]?.side];
      if (!cls || !c.phases[name]) continue;
      for (const part of phaseSlices(mm.points, mm.dist, c.phases[name], { closed: true })) paint.append(s("polyline", { class: `phase ${cls}`, points: pts(part) }));
    }
  }
  svg.append(paint);

  const st = startMark(mm.points);
  svg.append(s("g", { class: "start-mark", transform: `translate(${st.x} ${st.y}) rotate(${st.angle})` },
    s("line", { x1: 0, y1: -34, x2: 0, y2: 34 }),
    s("polygon", { points: "22,-16 52,0 22,16" })));

  const guides = s("g", { class: "guides" });
  for (const m of markers) guides.append(s("line", { x1: m.ax, y1: m.ay, x2: m.x, y2: m.y }));
  svg.append(guides);

  const tipText = { corner: T.corner, phase: T.phase, sideWord: T.side, noZone: T.noZoneTip };
  const sideOf = (m) => { const d = byNumber.get(m.n); return d ? worstSide(d) : "none"; };
  // Corpo do marcador (anel de sensação, círculo, número e selinho U/O); a cor nunca vai sozinha: o lado também vai em letra.
  const body = (m) => {
    const data = byNumber.get(m.n), side = sideOf(m);
    return [
      data && hasFeeling(data) ? s("circle", { class: "ring", r: FEEL_RING }) : null,
      s("circle", { class: "fill", r: MARKER_R }),
      s("text", { class: "num", "font-size": 40 }, String(m.n)),
      T.sideLetter[side] ? s("g", { class: "side-badge", transform: `translate(${BADGE_AT} ${-BADGE_AT})` },
        s("circle", { class: "badge-bg", r: BADGE_R }),
        s("text", { class: "badge-letter", "font-size": 18 }, T.sideLetter[side])) : null,
    ];
  };
  const plan = markerPlan(markers, state.corner);
  for (const m of plan.focusable) {
    const data = byNumber.get(m.n);
    const side = sideOf(m);
    const cls = SIDE_CLASS[side] ?? "none";
    const tip = data ? cornerTooltip(m.n, data.phases, tipText) : (state.detail ? `${T.corner(m.n)} · ${T.noZoneTip}` : T.corner(m.n));
    const select = () => selectCorner(m.n);
    svg.append(s("g", {
      class: `corner ${cls}${state.corner === m.n ? " selected" : ""}`,
      transform: `translate(${m.x} ${m.y})`, "data-corner": String(m.n), role: "button", tabindex: "0", "aria-label": tip,
      onclick: select,
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(); } },
    }, s("title", {}, tip), ...body(m)));
  }
  // Camada de cima: halo e anel da curva selecionada por cima dos vizinhos, sem foco nem clique.
  if (plan.overlay) {
    const m = plan.overlay;
    svg.append(s("g", { class: `corner-overlay ${SIDE_CLASS[sideOf(m)] ?? "none"}`, transform: `translate(${m.x} ${m.y})`, "aria-hidden": "true" },
      s("circle", { class: "halo", r: HALO_R }), s("circle", { class: "sel", r: SELECT_RING }), ...body(m)));
  }
}

// Números das curvas desenhadas no mapa desta sessão.
export function cornerNumbers() {
  return (state.overview?.minimap?.corners ?? []).map((c) => c.n);
}

// Seleciona a curva (marcador ou atalho de dígitos) e abre a aba Curva; número que não existe na pista não faz nada.
export function selectCorner(n) {
  if (!cornerNumbers().includes(n)) return false;
  const hadFocus = $("#minimap").contains(document.activeElement);
  state.corner = n;
  renderMinimap();
  renderPanel();
  setTab("curva");
  if (hadFocus) $(`#minimap [data-corner="${n}"]`)?.focus();  // o marcador foi recriado: o foco volta para o de mesmo número
  return true;
}

export function renderZone() {
  const z = state.overview?.zone;
  const chip = $("#zone-chip");
  chip.textContent = z ? T.zoneChip(z.text) : T.zoneChipNone;
  chip.disabled = !state.overview;
  const c = state.overview?.calibration;
  let text = "", ok = false;
  if (c?.error) text = c.error;
  else if (c && c.laps < 2) text = T.calibrateFew;
  else if (c) { text = T.calibrateUses(c.setup, c.laps); ok = true; }
  $("#calibrate-uses").textContent = text;
  $("#calibrate-go").disabled = !ok;
}

export function setupCalibration() {
  const close = bindPopover($("#zone-chip"), $("#zone-pop"), { trap: true });
  $("#calibrate-cancel").addEventListener("click", close);
  $("#calibrate-go").addEventListener("click", (e) => withBusy(e.currentTarget, () => guarded(async () => {
    const zone = await api("POST", `/api/sessions/${encodeURIComponent(state.sessionId)}/calibrate`);
    close();
    toast(T.calibrated(zone.text), { kind: "info" });
    await loadSession();
  })));
}
