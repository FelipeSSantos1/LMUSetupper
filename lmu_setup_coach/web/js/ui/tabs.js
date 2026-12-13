import { $ } from "../dom.js";
import { state } from "../state.js";
import { isWide } from "../viewport.js";
import { TAB_IDS, resolveTab, tabLabels, visibleTabs } from "../helpers.js";


// Liga clique e teclado de uma lista de abas; não guarda estado (quem escolhe é setTab).
export function bindTabs(tablist, onSelect) {
  const tabs = () => [...tablist.querySelectorAll('[role="tab"]')].filter((b) => !b.hidden);
  tablist.addEventListener("click", (e) => {
    const tab = e.target.closest('[role="tab"]');
    if (tab && !tab.hidden) onSelect(tab.dataset.tab, false);
  });
  tablist.addEventListener("keydown", (e) => {
    const list = tabs();
    const i = list.indexOf(document.activeElement);
    if (i < 0) return;
    let next = null;
    if (e.key === "ArrowRight") next = list[(i + 1) % list.length];
    else if (e.key === "ArrowLeft") next = list[(i - 1 + list.length) % list.length];
    else if (e.key === "Home") next = list[0];
    else if (e.key === "End") next = list[list.length - 1];
    if (!next) return;
    e.preventDefault();
    onSelect(next.dataset.tab, true);
  });
}

export function renderTabs() {
  const wide = isWide();
  const tab = resolveTab(state.tab, wide);
  state.tab = tab;
  const shown = visibleTabs(wide);
  const labels = tabLabels({
    corner: state.corner,
    proposals: state.suggestion ? state.suggestion.proposals.length : null,
    versions: state.versions ? state.versions.length : null,
  }, {
    tabCorner: T.tabCorner, tabCornerN: T.tabCornerN, tabSuggestions: T.tabSuggestions, tabSuggestionsN: T.tabSuggestionsN,
    tabChat: T.tabChat, tabVersions: T.tabVersions, tabVersionsN: T.tabVersionsN,
  });
  for (const id of TAB_IDS) {
    const btn = $(`#tab-${id}`);
    const on = id === tab;
    btn.textContent = labels[id];
    btn.hidden = !shown.includes(id);
    btn.setAttribute("aria-selected", String(on));
    btn.tabIndex = on ? 0 : -1;
    // na faixa larga o Chat é a coluna fixa: o painel fica sempre à vista
    $(`#panel-${id}`).hidden = id === "chat" && wide ? false : !on;
  }
}

export function setTab(id, { focus = false } = {}) {
  state.tab = resolveTab(id, isWide());
  renderTabs();
  if (focus) $(`#tab-${state.tab}`).focus();
}

export function setupTabs() {
  $("#tabs").setAttribute("aria-label", T.tabsLabel);
  bindTabs($("#tabs"), (id, byKeyboard) => setTab(id, { focus: byKeyboard }));
  renderTabs();
}
