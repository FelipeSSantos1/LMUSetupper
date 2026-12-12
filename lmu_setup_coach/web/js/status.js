import { $ } from "./dom.js";
import { state } from "./state.js";
import { guarded } from "./api.js";
import { setupSummary, loadSessions } from "./sessions.js";

export function statusText(st) {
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
export function renderContext() {
  const el = $("#state-context");
  const cur = state.sessions.find((x) => x.id === state.sessionId);
  if (state.status?.state === "gravando" || !cur) { el.textContent = ""; el.title = ""; return; }
  el.textContent = T.lastSession(cur.car, cur.track, setupSummary(cur) === T.none ? null : setupSummary(cur));
  el.title = el.textContent;
}

export function renderStatus(st) {
  state.status = st;
  const text = $("#state-text");
  text.textContent = statusText(st);
  text.title = text.textContent;
  renderContext();
  const dot = $("#state-dot");
  dot.className = "dot" + (st.state === "gravando" ? " rec" : st.state === "aguardando_carro" ? " wait" : "");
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
