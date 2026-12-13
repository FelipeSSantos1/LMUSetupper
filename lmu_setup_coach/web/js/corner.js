import { balanceText, zoneGap } from "./helpers.js";
import { $, h } from "./dom.js";
import { fmtNum } from "./format.js";
import { PHASES, state } from "./state.js";
import { api, guarded } from "./api.js";
import { loadLap } from "./sessions.js";
import { renderMinimap } from "./map.js";
import { renderTabs } from "./ui/tabs.js";

export function renderPanel() {
  renderTabs();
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
