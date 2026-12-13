import { pickDefaultSession } from "./helpers.js";
import { $, h } from "./dom.js";
import { fmtWhen } from "./format.js";
import { state } from "./state.js";
import { api, apiRetry } from "./api.js";
import { toast } from "./ui/toast.js";
import { renderContext } from "./status.js";
import { renderLaps } from "./laps.js";
import { renderMinimap, renderZone } from "./map.js";
import { renderPanel } from "./corner.js";
import { resetChat, loadChat } from "./chat.js";
import { loadVersions } from "./versions.js";

export function setupSummary(session) {
  const s = session.setup_laps ?? [];
  if (!s.length) return T.none;
  return s.length === 1 ? (s[0].label ?? T.setupUnknown) : T.setupsMany(s.length);
}

export function renderSessionSetups() {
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

export async function loadSessions() {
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

export function bestLap(overview) {
  const valid = overview.laps.filter((l) => l.valid && l.lap_time != null);
  if (!valid.length) return null;
  return valid.reduce((a, b) => (b.lap_time < a.lap_time ? b : a)).lap;
}

export async function loadSession() {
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

export async function loadLap(my = state.seq) {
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

export function renderAll() {
  const noLap = !state.overview || state.lap == null;
  $("#btn-normalize").disabled = !state.overview || state.overview.laps.filter((l) => l.valid).length < 2;
  for (const id of ["#btn-suggest", "#btn-suggest-ai"]) {
    const b = $(id);
    b.disabled = noLap;
    if (noLap) b.dataset.tip = T.needValidLap; else delete b.dataset.tip;
  }
  renderLaps();
  renderMinimap();
  renderZone();
  renderPanel();
}
