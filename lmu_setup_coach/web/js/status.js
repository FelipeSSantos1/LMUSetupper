import { $ } from "./dom.js";
import { state } from "./state.js";
import { guarded } from "./api.js";
import { connectionView } from "./helpers.js";
import { loadSessions } from "./sessions.js";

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
