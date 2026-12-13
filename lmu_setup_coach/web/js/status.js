import { $ } from "./dom.js";
import { state } from "./state.js";
import { guarded } from "./api.js";
import { connectionView } from "./helpers.js";
import { setupSummary, loadSessions } from "./sessions.js";

// Fora da gravação a barra mostra carro, pista e setup da sessão aberta (o que foi gravado por último).
export function renderContext() {
  const el = $("#state-context");
  const cur = state.sessions.find((x) => x.id === state.sessionId);
  if (state.status?.state === "gravando" || !cur) { el.textContent = ""; el.title = ""; return; }
  el.textContent = T.lastSession(cur.car, cur.track, setupSummary(cur) === T.none ? null : setupSummary(cur));
  el.title = el.textContent;
}

export function renderStatus(st) {
  state.status = st;
  const view = connectionView(st, {
    connNoGame: T.connNoGame, connWaiting: T.connWaiting, connRecording: T.connRecording, connStopped: T.connStopped,
  });
  const text = $("#conn-text");
  text.textContent = view.text;
  const conn = $("#conn");
  conn.title = view.text;
  conn.dataset.help = view.help ? "1" : "0";
  if (view.help) {
    conn.setAttribute("aria-controls", "conn-pop");
    if (!conn.hasAttribute("aria-expanded")) conn.setAttribute("aria-expanded", String(!$("#conn-pop").hidden));
  } else {
    // sem ajuda a pílula não abre nada: fecha o painel e não se anuncia como botão de painel
    $("#conn-pop").hidden = true;
    conn.removeAttribute("aria-expanded");
    conn.removeAttribute("aria-controls");
  }
  $("#conn .dot").dataset.tone = view.tone;
  renderContext();
}

export function onStatus(st) {
  const first = state.statusVersion === null;
  const changed = st.version !== state.statusVersion;
  state.statusVersion = st.version;
  renderStatus(st);
  if (first || !changed) return;
  guarded(async () => {
    await loadSessions();
  });
}

export function connectEvents() {
  const es = new EventSource("/api/events");
  es.addEventListener("status", (e) => onStatus(JSON.parse(e.data)));
}
