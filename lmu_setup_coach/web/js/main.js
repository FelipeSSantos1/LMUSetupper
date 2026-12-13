import { $ } from "./dom.js";
import { state } from "./state.js";
import { api, guarded } from "./api.js";
import { renderStatus, connectEvents } from "./status.js";
import { renderSessionSetups, loadSessions, loadSession } from "./sessions.js";
import { renderLaps, normalize } from "./laps.js";
import { setupCalibration } from "./map.js";
import { runSuggest, renderSuggestions, syncSuggestButtons } from "./suggestions.js";
import { resetChat } from "./chat.js";
import { renderVersions } from "./versions.js";
import { bindPopover } from "./ui/popover.js";
import { setupSettings } from "./settings.js";
import { setupTabs } from "./ui/tabs.js";
import { setupLayout, setupLapPicker } from "./layout.js";

export function init() {
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = T[el.dataset.t];
  document.title = T.appTitle;
  $("#btn-settings").setAttribute("aria-label", T.settings);
  $("#btn-settings").dataset.tip = T.settings;
  // abaixo de 1100 px o rótulo some e só o ícone fica: o nome continua no aria-label e na dica
  $("#btn-suggest").setAttribute("aria-label", T.suggestGo);
  $("#btn-suggest-ai").setAttribute("aria-label", T.suggestAi);
  syncSuggestButtons();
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
  setupTabs();
  setupLayout();
  setupLapPicker();
  renderSuggestions();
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
