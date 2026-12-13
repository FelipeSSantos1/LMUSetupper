import { $ } from "./dom.js";
import { api, guarded } from "./api.js";
import { renderStatus, connectEvents } from "./status.js";
import { loadSessions, setupSessionMenu } from "./sessions.js";
import { setupCalibration, selectCorner, cornerNumbers } from "./map.js";
import { stepLap } from "./laps.js";
import { shouldHandleKey, digitPlan } from "./keys.js";
import { state } from "./state.js";
import { runSuggest, renderSuggestions, syncSuggestButtons } from "./suggestions.js";
import { bindPopover } from "./ui/popover.js";
import { setupSettings } from "./settings.js";
import { setupTabs } from "./ui/tabs.js";
import { setupLayout, setupLapPicker } from "./layout.js";

// Um só keydown global: ↑/↓ trocam de volta e dígitos escolhem a curva. Esc fica com cada camada (popover, gaveta, diálogo).
function setupKeys() {
  let buf = null;
  let timer = null;
  const modalOpen = () => !!document.querySelector("dialog[open]");
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.defaultPrevented) return;
    const arrow = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
    const digit = /^[0-9]$/.test(e.key) ? e.key : null;
    if (!arrow && digit == null) return;
    if (!shouldHandleKey(e.target, modalOpen())) return;
    // tablist, menu de sessão e controles deslizantes têm as setas por conta própria
    if (e.target.closest?.('[role="tablist"], #session-menu, [role="slider"]')) return;
    if (arrow) {
      e.preventDefault();
      guarded(() => stepLap(arrow));
      return;
    }
    if (e.repeat) return;
    clearTimeout(timer);
    const plan = digitPlan(buf, digit, performance.now(), cornerNumbers());
    buf = plan.buffer;
    if (plan.select != null) selectCorner(plan.select);
    if (!plan.wait) return;
    const sid = state.sessionId;
    const digits = buf.digits;
    timer = setTimeout(() => {
      buf = null;
      // o contexto pode ter mudado na espera: outra sessão, foco num campo de texto ou diálogo aberto
      if (sid !== state.sessionId || !shouldHandleKey(document.activeElement, modalOpen())) return;
      selectCorner(Number(digits));
    }, 600);
  });
}

export function init() {
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = T[el.dataset.t];
  document.title = T.appTitle;
  $("#btn-settings").setAttribute("aria-label", T.settings);
  $("#btn-settings").dataset.tip = T.settings;
  // abaixo de 1100 px o rótulo some e só o ícone fica: o nome continua no aria-label e na dica
  $("#btn-suggest").setAttribute("aria-label", T.suggestGo);
  $("#btn-suggest-ai").setAttribute("aria-label", T.suggestAi);
  syncSuggestButtons();
  setupSessionMenu();
  setupKeys();
  setupCalibration();
  setupTabs();
  setupLayout();
  setupLapPicker();
  renderSuggestions();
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
