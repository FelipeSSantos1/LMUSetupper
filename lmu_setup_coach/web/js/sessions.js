import { pickDefaultSession, groupLaps, sessionMenuItems, loadingView } from "./helpers.js";
import { $, h, icon } from "./dom.js";
import { fmtWhen } from "./format.js";
import { state } from "./state.js";
import { api, apiRetry, guarded } from "./api.js";
import { toast } from "./ui/toast.js";
import { renderLaps, renderLapsSkeleton } from "./laps.js";
import { renderMinimap, renderZone, renderSummary, showMapSkeleton } from "./map.js";
import { renderPanel } from "./corner.js";
import { resetChat, loadChat } from "./chat.js";
import { loadVersions, renderVersions } from "./versions.js";
import { syncSuggestButtons, renderSuggestions } from "./suggestions.js";
import { bindPopover } from "./ui/popover.js";
import { renderTabs } from "./ui/tabs.js";
import { shouldHandleKey } from "./keys.js";

// Botão da barra: a pista em destaque e, ao lado, quando a sessão começou.
export function renderSessionButton() {
  const btn = $("#session-button");
  const cur = state.sessions.find((x) => x.id === state.sessionId);
  if (!cur) {
    btn.disabled = true;
    btn.title = "";
    btn.replaceChildren(h("span", { class: "session-when" }, T.noSessionsShort));
    return;
  }
  const track = cur.track ?? T.none;
  const when = fmtWhen(cur.started);
  btn.disabled = false;
  btn.title = T.sessionButton(track, when);
  btn.replaceChildren(h("span", { class: "session-track" }, track), h("span", { class: "session-when" }, when), icon("chevron-down"));
}

function sessionCard(it) {
  const shown = it.setups.slice(0, 2);
  const card = h("div", {
    class: `session-card${it.empty ? " empty" : ""}`, role: "option", id: `session-opt-${it.id}`, "data-id": it.id,
    "aria-selected": String(it.current), tabindex: it.current ? "0" : "-1",
  },
  h("span", { class: "session-card-track" }, it.track ?? T.none),
  h("span", { class: "session-card-sub" }, `${it.car ?? T.none} · ${fmtWhen(it.started)}`),
  h("span", { class: "session-card-setups" },
    ...shown.map((label) => h("span", { class: "chip", title: label ?? T.setupUnknown }, label ?? T.setupUnknown)),
    it.setups.length > 2 ? h("span", { class: "chip" }, T.moreSetups(it.setups.length - 2)) : null),
  h("span", { class: "session-card-valid" }, T.validOf(it.valid, it.total)));
  card.addEventListener("click", () => guarded(() => selectSession(it.id)));
  return card;
}

export function renderSessionMenu() {
  const menu = $("#session-menu");
  menu.setAttribute("aria-label", T.sessionsLabel);
  // aberto e com foco num cartão: refaz a lista e devolve o foco ao mesmo cartão (status novo não o tira dali)
  const focusedId = !menu.hidden && menu.contains(document.activeElement) ? document.activeElement.dataset?.id : null;
  menu.replaceChildren(...sessionMenuItems(state.sessions, state.sessionId).map(sessionCard));
  const again = focusedId == null ? null : (cards().find((c) => c.dataset.id === focusedId) ?? cards()[0]);
  if (again) focusCard(again);
}

const menuEl = () => $("#session-menu");
const cards = () => [...menuEl().querySelectorAll('[role="option"]')];

function openSessionMenu() {
  if ($("#session-button").disabled) return;
  menuEl().hidden = false;
  $("#session-button").setAttribute("aria-expanded", "true");
  (cards().find((c) => c.getAttribute("aria-selected") === "true") ?? cards()[0])?.focus();
}

export function closeSessionMenu() {
  menuEl().hidden = true;
  $("#session-button").setAttribute("aria-expanded", "false");
}

function focusCard(card) {
  for (const c of cards()) c.tabIndex = c === card ? 0 : -1;
  card.focus();
}

export function setupSessionMenu() {
  const btn = $("#session-button");
  const menu = menuEl();
  bindPopover(btn, menu);
  btn.addEventListener("click", () => { if (!menu.hidden) openSessionMenu(); });  // depois do toggle: foco no cartão atual
  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey && !e.altKey && !e.shiftKey && !e.metaKey && e.key.toLowerCase() === "k")) return;
    if (!shouldHandleKey(e.target, !!document.querySelector("dialog[open]"))) return;
    e.preventDefault();
    if (menu.hidden) openSessionMenu();
    else { closeSessionMenu(); btn.focus(); }
  });
  // Tab sai do menu: fecha e leva o foco ao botão; foco indo para fora por outro caminho também fecha
  menu.addEventListener("focusout", (e) => {
    const to = e.relatedTarget;
    if (to && !menu.contains(to) && to !== btn) closeSessionMenu();
  });
  menu.addEventListener("keydown", (e) => {
    const list = cards();
    const i = list.indexOf(document.activeElement);
    if (e.key === "Tab") { e.preventDefault(); closeSessionMenu(); btn.focus(); return; }
    if (i < 0) return;
    if (e.key === "ArrowDown") { e.preventDefault(); focusCard(list[(i + 1) % list.length]); }
    else if (e.key === "ArrowUp") { e.preventDefault(); focusCard(list[(i - 1 + list.length) % list.length]); }
    else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      // só devolve o foco ao botão quando a troca deu certo
      selectSession(list[i].dataset.id).then(() => btn.focus(), (err) => toast(err.message));
    }
  });
}

// Enquanto a sessão nova carrega nada da anterior fica à vista nem acionável (resumo, zona, calibrar, sugerir).
function dropStaleSession() {
  state.overview = null;  // nada da sessão anterior fica à vista: entra o esqueleto até a nova chegar
  state.detail = null;
  clearStaleView();
}

function clearStaleView() {
  $("#zone-pop").hidden = true;
  $("#zone-chip").setAttribute("aria-expanded", "false");
  renderSummary();
  renderZone();
  renderPanel();
  renderTabs();  // o rótulo da aba Curva e as demais abas seguem a sessão nova
  syncSuggestButtons();
}

// Troca de sessão: zera o que era da anterior e recarrega. A aba escolhida (state.tab) fica como está.
export async function selectSession(id) {
  closeSessionMenu();
  if (id === state.sessionId) return;
  state.sessionId = id;
  state.lap = null;
  state.virtual = false;
  state.corner = null;
  state.suggestion = null;
  state.baseChoice = null;
  state.versions = null;
  state.compare = null;
  state.compareError = null;
  resetChat();
  dropStaleSession();
  renderSessionButton();
  renderSessionMenu();
  renderVersions();
  renderSuggestions();
  await loadSession();
}

export async function loadSessions() {
  state.sessions = await api("GET", "/api/sessions");
  if (!state.sessions.length) {
    ++state.seq;  // uma carga em andamento da sessão excluída não pode mais escrever nem desenhar
    state.sessionId = null;
    state.overview = null;
    resetChat();
    closeSessionMenu();
    renderSessionButton();
    renderSessionMenu();
    renderAll();
    $("#laps").replaceChildren(h("p", { class: "muted laps-empty" }, T.noSessions));
    state.sessionsEmpty = true;
    renderMinimap();
    return;
  }
  state.sessionsEmpty = false;
  if (!state.sessions.some((x) => x.id === state.sessionId)) {
    state.sessionId = pickDefaultSession(state.sessions).id;
    state.virtual = false;
    state.lap = null;
    resetChat();
    dropStaleSession();
  }
  renderSessionButton();
  renderSessionMenu();
  await loadSession();
}

export function bestLap(overview) {
  return groupLaps(overview.laps).best;
}

// Carga visível: barra fina na coluna que carrega e, sem nada a mostrar, esqueletos. Só a carga mais nova a desliga.
function startLoading(my, scope) {
  if (state.loading?.seq === my) return false;  // loadSession já abriu; loadLap(my) só continua
  state.loading = { seq: my, scope };
  paintLoading();
  return true;
}

function endLoading(my) {
  if (state.loading?.seq === my) {
    state.loading = null;
    paintLoading();
  }
}

function paintLoading() {
  const v = loadingView(state);
  const main = document.querySelector("main");
  if (v.bar) main.dataset.loading = v.bar; else delete main.dataset.loading;
  if (v.skeletonLaps) renderLapsSkeleton();
  if (v.skeletonMap) showMapSkeleton();
  else if (!state.loading && !$("#map-skeleton").hidden) { renderLaps(); renderMinimap(); }  // erro sem dados: sai o esqueleto
}

export async function loadSession() {
  const my = ++state.seq;
  startLoading(my, "session");
  try {
    const ov = await apiRetry("GET", `/api/sessions/${encodeURIComponent(state.sessionId)}`);
    if (my !== state.seq) return;
    state.overview = ov;
    loadVersions();
    loadChat();
    const stillValid = ov.laps.some((l) => l.lap === state.lap && l.valid);
    if (!stillValid) state.lap = bestLap(ov);
    await loadLap(my);
  } finally {
    endLoading(my);
  }
}

export async function loadLap(my = state.seq) {
  const owns = startLoading(my, "lap");
  try {
    await loadLapBody(my);
  } finally {
    if (owns) endLoading(my);
  }
}

async function loadLapBody(my) {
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
  syncSuggestButtons();
  renderLaps();
  renderMinimap();
  renderZone();
  renderPanel();
  renderTabs();
}
