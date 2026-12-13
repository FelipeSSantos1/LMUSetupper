import { cornerRefLabel, suggestButtonsState, suggestingShown, saveFooterState, savingShown, suggestLabelPlan } from "./helpers.js";
import { $, h } from "./dom.js";
import { state } from "./state.js";
import { api, apiRetry } from "./api.js";
import { toast } from "./ui/toast.js";
import { withBusy } from "./ui/busy.js";
import { selectCornerByRef } from "./corner.js";
import { setTab, renderTabs } from "./ui/tabs.js";

const SUGGEST_BUTTONS = [["#btn-suggest", "suggestGo"], ["#btn-suggest-ai", "suggestAi"]];

// Único lugar que liga/desliga os dois botões de sugestão da barra.
export function syncSuggestButtons() {
  const noLap = !state.overview || state.lap == null;
  const busy = SUGGEST_BUTTONS.some(([id]) => $(id).getAttribute("aria-busy") === "true");
  for (const [id, key] of SUGGEST_BUTTONS) {
    const b = $(id);
    const s = suggestButtonsState({ noLap, busy }, { name: T[key], needLap: T.needValidLap });
    b.disabled = s.disabled;
    b.dataset.tip = s.tip;
  }
}

const inFlight = { regras: false, ia: false };  // pedidos de sugestão em andamento, por modo

function suggestNoLap() { return !state.overview || state.lap == null; }

export async function runSuggest(base = null, mode = "regras") {
  if (!state.sessionId || suggestNoLap() || inFlight.regras || inFlight.ia) return;  // mesmas travas da barra
  inFlight[mode] = true;
  try {
    await runSuggestNow(base, mode);
  } finally {
    inFlight[mode] = false;
    renderSuggestions();  // o estado vazio vê o pedido já encerrado: os botões dele não ficam desligados
  }
}

async function runSuggestNow(base, mode) {
  setTab("sugestoes");
  const btn = $(mode === "ia" ? "#btn-suggest-ai" : "#btn-suggest");
  let mine = null;
  await withBusy(btn, async () => {
    const sid = state.sessionId;
    state.suggestMode = mode;
    mine = { sid };
    state.suggesting = mine;
    renderSuggestions();
    syncSuggestButtons();  // o outro botão também fica desligado enquanto este trabalha
    // o texto vai só no rótulo: o ícone do botão fica
    $(`${mode === "ia" ? "#btn-suggest-ai" : "#btn-suggest"} .label`).textContent = mode === "ia" ? T.suggestingAi : T.suggesting;
    try {
      const body = mode === "ia" ? { mode: "ia" } : {};
      if (base) body.base = base;
      const r = await apiRetry("POST", `/api/sessions/${encodeURIComponent(sid)}/suggest`, body);
      if (sid !== state.sessionId) return;  // o piloto trocou de sessão no meio
      state.baseChoice = null;
      state.suggestion = r;
      state.accept = new Set(r.proposals.map((p) => p.index));
      state.saved = null;
      state.saveError = null;
      renderSuggestions();
    } catch (e) {
      if (e.status === 422 && sid === state.sessionId) await offerBaseChoice(sid, e.message);
      else toast(e.message);
    } finally {
      if (state.suggesting === mine) state.suggesting = null;  // um pedido mais novo mantém a sua marca
      renderSuggestions();
      // o rótulo do próprio botão sempre volta; o do outro só se ele não tem pedido em andamento
      const plan = suggestLabelPlan({ mode, inFlight });
      const own = mode === "ia" ? 1 : 0;
      SUGGEST_BUTTONS.forEach(([id, key], i) => {
        if (i === own ? plan.own : plan.other) $(`${id} .label`).textContent = T[key];
      });
    }
  });
  syncSuggestButtons();  // depois do finally do withBusy: vale a sessão aberta agora
}

export async function offerBaseChoice(sid, message) {
  // Setup sem arquivo identificado, ambíguo ou alterado: o piloto escolhe o .svm base na tela.
  const { files } = await api("GET", `/api/sessions/${encodeURIComponent(sid)}/bases`);
  if (sid !== state.sessionId) return;
  state.suggestion = null;
  state.baseChoice = { message, files };
  setTab("sugestoes");
  renderSuggestions();
}

export function renderBaseChoice(box) {
  const { message, files } = state.baseChoice;
  const parts = [h("h2", {}, T.baseTitle), h("p", { class: "error", role: "alert" }, message)];
  if (!files.length) {
    parts.push(h("p", {}, T.baseNone));
  } else {
    const select = h("select", { id: "base-select", "aria-label": T.baseTitle },
      files.map((f) => h("option", { value: f }, f)));
    parts.push(h("p", { class: "muted" }, T.baseHelp), select,
      h("button", { type: "button", class: "btn btn-primary", onclick: () => runSuggest(select.value, state.suggestMode) }, T.baseUse));
  }
  box.hidden = false;
  box.replaceChildren(...parts);
}

export function proposalItem(p) {
  const pick = h("input", {
    type: "checkbox", checked: state.accept.has(p.index), disabled: state.saved != null,
    "aria-label": T.proposalPick,
    onchange: (e) => {
      if (e.target.checked) state.accept.add(p.index); else state.accept.delete(p.index);
      renderFooter(state.suggestion);
    },
  });
  const head = h("label", { class: "proposal-head" }, pick,
    h("span", { class: "proposal-name" }, p.label),
    h("span", { class: "proposal-change mono" }, h("span", { class: "from" }, String(p.old)),
      h("span", { class: "arrow", "aria-hidden": "true" }, "→"), h("span", { class: "to" }, String(p.new))),
    h("span", { class: "chip proposal-clicks mono" }, T.proposalClicks(p.delta)));
  const parts = [head];
  if (p.reasons.length) {
    parts.push(h("details", { class: "reasons", open: p.reasons.length <= 3 },
      h("summary", {}, T.reasonsSummary(p.reasons.length)),
      h("ul", {}, p.reasons.map((r) => h("li", {}, r)))));
  }
  if (p.corners.length) {
    parts.push(h("p", { class: "chips" }, p.corners.map((c) => h("button", {
      type: "button", class: "chip", onclick: () => selectCornerByRef(c),
    }, cornerRefLabel(c, T.phase)))));
  }
  return h("li", { class: "proposal card" }, ...parts);
}

// "Claude CLI (assinatura do seu Claude)" -> "Claude CLI": evita parênteses dentro de parênteses
export function shortProvider(label) {
  return String(label ?? "").replace(/\s*\(.*\)\s*$/, "");
}

export function opportunitiesBlock(r) {
  const m = r.margins;
  const mm = (v) => (v == null ? T.none : `${v.toFixed(0)}`);
  const big = (label, v) => h("div", { class: "margin" },
    h("span", { class: "margin-num mono" }, mm(v), v == null ? null : h("small", {}, " mm")),
    h("span", { class: "margin-label" }, label));
  const parts = [
    h("h3", {}, T.opportunitiesTitle),
    h("div", { class: "margins" }, big(T.marginFront, m.front_mm), big(T.marginRear, m.rear_mm)),
    h("p", { class: "muted margin-needed" }, T.marginNeeded(m.needed_mm == null ? T.none : `${m.needed_mm.toFixed(0)} mm`)),
  ];
  if (r.opportunities.length) {
    parts.push(h("p", { class: "muted" }, T.opportunitiesHint));
    parts.push(h("ul", { class: "proposals" }, r.opportunities.map(proposalItem)));
  } else {
    parts.push(h("p", { class: "muted" }, T.opportunitiesEmpty));
  }
  return h("section", { id: "opportunities" }, ...parts);
}

function foldedList(summary, note, items) {
  return h("details", { class: "folded" }, h("summary", {}, summary),
    note ? h("p", { class: "muted" }, note) : null, h("ul", {}, items.map((t) => h("li", {}, t))));
}

function emptyState(box) {
  const busy = inFlight.regras || inFlight.ia;
  const st = suggestButtonsState({ noLap: suggestNoLap(), busy }, { name: "", needLap: T.needValidLap });
  const btn = (cls, label, run) => h("button", {
    type: "button", class: `btn ${cls}`, disabled: st.disabled, "data-tip": st.tip || null, onclick: run,
  }, label);
  box.replaceChildren(h("div", { class: "suggest-empty" },
    h("p", { class: "muted" }, T.suggestionsEmpty),
    h("div", { class: "suggest-empty-actions" },
      btn("btn-secondary", T.suggestAi, () => runSuggest(null, "ia")),
      btn("btn-primary", T.suggestGo, () => runSuggest()))));
}

let shownFor = null;  // a sugestão já desenhada: só uma nova leva a lista ao topo
let savingFor = null;  // a sugestão que está sendo salva: só o rodapé dela fica em "Salvando"

function renderFooter(r) {
  const saving = savingShown(savingFor, r);
  const foot = $("#suggest-footer");
  const f = saveFooterState({
    hasProposals: !!r && !state.baseChoice && ((r.proposals.length && !r.nothing_to_change) || r.opportunities.length > 0),
    accepted: r ? state.accept.size : 0, saved: state.saved, saving,
  });
  foot.hidden = !f.show;
  if (!f.show) { foot.replaceChildren(); return; }
  const parts = [];
  if (f.savedName != null) {
    parts.push(h("p", { class: "ok", role: "status" }, T.saved(f.savedName), " ", T.loadInGame));
  } else {
    parts.push(h("button", {
      id: "btn-save", type: "button", class: "btn btn-primary", disabled: f.disabled, onclick: saveSuggestion,
    }, h("span", { class: "label" }, saving ? T.saving : T.saveVersionN(f.text))));
  }
  if (state.saveError) parts.push(h("p", { class: "error", role: "alert" }, state.saveError));
  foot.replaceChildren(...parts);
}

export function renderSuggestions() {
  const box = $("#suggestions");
  const progress = $("#suggest-progress");
  const shown = suggestingShown(state.suggesting, state.sessionId);
  progress.hidden = !shown;
  progress.textContent = shown ? (state.suggestMode === "ia" ? T.suggestingAi : T.suggesting) : "";
  renderTabs();
  const r = state.suggestion;
  renderFooter(r);
  if (state.baseChoice) { renderBaseChoice(box); return; }
  if (!r) { emptyState(box); return; }
  const same = shownFor === r;
  const keep = same ? box.scrollTop : 0;  // marcar/desmarcar não joga a lista de volta ao topo
  shownFor = r;
  const origin = r.origin === "ia" ? T.originAi(shortProvider(r.provider)) : r.origin === "chat" ? T.originChat : T.originRules;
  const parts = [h("header", { class: "suggest-head" },
    h("h2", {}, r.setup_label ?? r.base_file),
    h("span", { class: "badge" }, origin),
    h("p", { class: "muted" }, T.lapsUsed(r.laps_used), " · ", T.zoneNeutral(r.zone.text)))];
  if (r.proposals.length || r.opportunities.length) parts.push(h("p", { class: "origin" }, T.clicksHint));
  if (r.ai_note) parts.push(h("p", { class: r.origin === "ia" ? "muted" : "warn-note", role: "status" }, r.ai_note));
  if (r.warnings.length) parts.push(h("ul", { class: "warn" }, r.warnings.map((w) => h("li", {}, w))));
  if (r.nothing_to_change) {
    parts.push(h("p", {}, T.nothingToChange(r.quiet.join(" · "))));
  } else {
    if (r.proposals.length) parts.push(h("ul", { class: "proposals" }, r.proposals.map(proposalItem)));
    else if (r.origin !== "ia") parts.push(h("p", {}, T.noViable));  // com IA vazia, a nota já explica
    if (r.quiet.length) parts.push(foldedList(T.quietSummary(r.quiet.length), null, r.quiet));
    if (r.unaddressed.length) {
      const items = r.unaddressed.map((u) => `C${u.corner} ${(T.phase[u.phase] ?? u.phase).toLowerCase()} (${u.text})`);
      parts.push(foldedList(T.unaddressedSummary(r.unaddressed.length), T.unaddressedNote, items));
    }
  }
  parts.push(opportunitiesBlock(r));
  box.replaceChildren(...parts);
  if (same) box.scrollTop = keep;  // só refaz a posição onde ela já valia; painel escondido não é tocado
}

export async function saveSuggestion() {
  const r = state.suggestion;
  if (!r || savingFor === r) return;  // a mesma sugestão não é salva duas vezes ao mesmo tempo
  const accept = [...state.accept].sort((a, b) => a - b);
  savingFor = r;
  renderSuggestions();
  try {
    const saved = await api("POST", `/api/suggestions/${encodeURIComponent(r.id)}/save`, { accept });
    if (state.suggestion !== r) return;  // outra sugestão tomou o lugar no meio
    state.saved = saved;
    state.saveError = null;
  } catch (e) {
    if (state.suggestion !== r) return;
    const stale = e.status === 404 || e.status === 409;
    state.saveError = stale ? `${T.saveFailed(e.message)} ${T.regenerate}` : T.saveFailed(e.message);
  } finally {
    if (savingFor === r) savingFor = null;  // um salvamento mais novo mantém a sua marca
    renderSuggestions();
  }
}
