import { $ } from "./dom.js";
import { state } from "./state.js";
import { api, guarded } from "./api.js";
import { renderStatus, connectEvents } from "./status.js";
import { renderSessionSetups, loadSessions, loadSession } from "./sessions.js";
import { renderLaps, normalize } from "./laps.js";
import { setupCalibration } from "./map.js";
import { runSuggest, renderSuggestions } from "./suggestions.js";
import { resetChat } from "./chat.js";
import { renderVersions } from "./versions.js";
import { bindPopover } from "./ui/popover.js";
import { setupSettings } from "./settings.js";

export function init() {
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = T[el.dataset.t];
  document.title = T.appTitle;
  $("#btn-settings").setAttribute("aria-label", T.settings);
  $("#btn-settings").dataset.tip = T.settings;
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
  // a pílula só abre o popover quando há ajuda a mostrar (LMU não encontrado)
  $("#conn").addEventListener("click", (e) => { if ($("#conn").dataset.help !== "1") e.stopImmediatePropagation(); });
  bindPopover($("#conn"), $("#conn-pop"));
  setupSettings();
  connectEvents();
  guarded(async () => {
    renderStatus(await api("GET", "/api/status"));
    await loadSessions();
  });
}

document.addEventListener("DOMContentLoaded", init);
