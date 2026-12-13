import { balanceText, zoneGap, rulerScale, rulerPct, rulerAriaLabel, cardHasFeelingButtons } from "./helpers.js";
import { $, h, s } from "./dom.js";
import { fmtNum } from "./format.js";
import { PHASES, state } from "./state.js";
import { api, guarded } from "./api.js";
import { loadLap } from "./sessions.js";
import { renderMinimap } from "./map.js";
import { renderTabs } from "./ui/tabs.js";

export function renderPanel() {
  const panel = $("#corner-panel");
  const detail = state.detail;
  if (!detail) { panel.replaceChildren(h("p", { class: "muted" }, T.noLap)); return; }
  const corner = detail.corners.find((c) => c.n === state.corner);
  if (!corner) { panel.replaceChildren(emptyHint()); return; }
  const zone = state.overview?.zone ?? null;
  const scale = rulerScale(PHASES.map((k) => corner.phases[k].balance_deg), zone);
  const lim = detail.kerb_limits ?? {};
  const strongAxles = ["front", "rear"].filter((a) => {
    const k = corner.kerb?.[a];
    return k && ((lim.vel != null && k.vel >= lim.vel) || (lim.vert != null && k.vert >= lim.vert));
  });
  const crossed = (k) => [
    lim.vert != null && k.vert >= lim.vert ? T.kerbStrongVert(fmtNum(k.vert, 1)) : null,
    lim.vel != null && k.vel >= lim.vel ? T.kerbStrongVel(fmtNum(k.vel, 2)) : null,
  ].filter(Boolean);
  const calmLines = ["front", "rear"].filter((a) => corner.kerb?.[a] && !strongAxles.includes(a)).map((a) =>
    h("p", { class: "kerb muted" }, T.kerbLine(T.kerbAxle[a], fmtNum(corner.kerb[a].vel, 2), fmtNum(corner.kerb[a].vert, 1))));
  const head = h("div", { class: "corner-head" },
    h("div", { class: "corner-title" },
      h("h2", {}, T.corner(corner.n)),
      ...strongAxles.map((a) => h("span", { class: "badge badge-warn" },
        T.kerbStrongBadge(T.kerbAxle[a], crossed(corner.kerb[a]))))),
    corner.brake_point_m != null ? h("p", { class: "muted" }, T.brakePoint(corner.brake_point_m)) : null,
    detail.virtual ? h("p", { class: "muted" }, T.virtualNote(detail.laps.length)) : null);
  const cards = PHASES.map((name) => phaseCard(corner, name, detail, zone, scale));
  const kerbInfo = calmLines.length || strongAxles.length ? calmLines : [h("p", { class: "kerb muted" }, T.kerbNone)];
  panel.replaceChildren(head, h("div", { class: "phase-cards" }, cards), ...kerbInfo,
    h("div", { class: "zebra-feel" },
      h("span", { class: "muted" }, T.zebraFeelTitle),
      cardHasFeelingButtons(detail)
        ? zebraButtons(corner.n, corner.zebra_feeling)
        : h("span", {}, corner.zebra_feeling ? T.feelingShown(T.zebraFeelName[corner.zebra_feeling]) : T.none)));
}

function emptyHint() {
  return h("div", { class: "corner-empty" },
    s("svg", { viewBox: "0 0 120 80", width: "120", height: "80", "aria-hidden": "true" },
      s("path", { class: "empty-track", d: "M8 70 C 50 70, 60 62, 62 42 S 80 10, 112 10", fill: "none" }),
      s("circle", { class: "empty-marker", cx: "62", cy: "42", r: "9" })),
    h("p", { class: "muted" }, T.cornerHint));
}

function phaseCard(corner, name, detail, zone, scale) {
  const p = corner.phases[name];
  const gap = zoneGap(p.balance_deg, zone?.low, zone?.high);
  const side = p.side ?? "none";
  const lowFloor = p.floor_clearance_mm != null && detail.floor_min_mm != null && p.floor_clearance_mm <= detail.floor_min_mm;
  const ruler = h("div", { class: "ruler", role: "img", "aria-label": rulerAriaLabel(T.phase[name], p.balance_deg, p.side, gap, T) },
    h("span", { class: "ruler-axis" }),
    zone ? h("span", { class: "ruler-zone",
      style: `left:${rulerPct(zone.low, scale)}%;width:${rulerPct(zone.high, scale) - rulerPct(zone.low, scale)}%` }) : null,
    h("span", { class: "ruler-zero", style: `left:${rulerPct(0, scale)}%` }),
    p.balance_deg == null ? null : h("span", { class: `ruler-dot dot-${side}`, style: `left:${rulerPct(p.balance_deg, scale)}%` }));
  return h("section", { class: "phase-card" },
    h("div", { class: "phase-head" },
      h("b", {}, T.phase[name]),
      h("span", { class: "phase-value mono" }, balanceText(p.balance_deg) ?? T.none),
      p.side ? h("span", { class: `side-${p.side} phase-side` }, T.side[p.side]) : null,
      gap ? h("span", { class: "phase-gap" }, T.zoneGap(gap.dir, gap.text)) : null),
    ruler,
    h("div", { class: "ruler-legend" }, T.rulerLegend.map((t) => h("span", {}, t))),
    h("div", { class: "phase-foot" },
      h("div", { class: "phase-metrics" },
        metric(fmtNum(p.min_speed_kmh, 0, " km/h"), T.metricMinSpeed),
        metric(fmtNum(p.floor_clearance_mm, 0, " mm"), T.metricFloor, lowFloor),
        metric(p.wheelspin_max == null ? T.none : `${(p.wheelspin_max * 100).toFixed(0)}%`, T.metricWheelspin)),
      cardHasFeelingButtons(detail)
        ? feelButtons(corner.n, name, p.feeling)
        : h("div", { class: "phase-votes" },
          p.votes ? h("span", { class: "sub" }, T.votes(p.votes.understeer, p.votes.oversteer, p.votes.neutro)) : null,
          h("span", { class: "muted" }, p.feeling ? T.feelingShown(p.feeling) : T.none))));
}

function metric(value, label, warn = false) {
  return h("span", { class: warn ? "metric metric-low" : "metric" },
    h("span", { class: "mono" }, value), h("small", {}, label));
}

export function zebraButtons(cornerNumber, current) {
  const button = (label, value, cls) => h("button", {
    type: "button", class: cls, "aria-pressed": String(current === value),
    onclick: () => setFeeling(cornerNumber, "zebra", current === value ? null : value),
  }, label);
  return h("div", { class: "segmented", role: "group", "aria-label": T.zebraFeelTitle },
    button(T.zebraFeelUnstable, "instavel", "unstable"),
    button(T.feelOk, "neutro", "ok"));
}

export function feelButtons(cornerNumber, phase, current) {
  const button = (label, value, cls) => h("button", {
    type: "button", class: cls, "aria-pressed": String(current === value),
    onclick: () => setFeeling(cornerNumber, phase, current === value ? null : value),
  }, label);
  return h("div", { class: "segmented", role: "group", "aria-label": T.feel },
    button(T.feelUnder, "understeer", "under"),
    button(T.feelOk, "neutro", "ok"),
    button(T.feelOver, "oversteer", "over"));
}

export function setFeeling(cornerNumber, phase, feeling) {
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

export function selectCornerByRef(ref) {
  const n = Number(/^C(\d+)/.exec(ref)?.[1]);
  if (!n) return;
  state.corner = n;
  renderMinimap();
  renderPanel();
  renderTabs();  // a aba Curva passa a "Curva N"; a aba escolhida não muda
}
