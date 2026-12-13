import { cornerRefLabel, suggestButtonsState, suggestingShown } from "./helpers.js";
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

export async function runSuggest(base = null, mode = "regras") {
  if (!state.sessionId) return;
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
      $("#btn-suggest .label").textContent = T.suggestGo;
      $("#btn-suggest-ai .label").textContent = T.suggestAi;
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
      renderSuggestions();
    },
  });
  return h("li", { class: "proposal" },
    h("label", {}, pick, h("strong", {}, T.proposalLine(p.label, p.old, p.new)),
      h("span", { class: "clicks" }, T.proposalClicks(p.delta))),
    h("ul", { class: "reasons" }, p.reasons.map((r) => h("li", {}, r))),
    h("p", { class: "chips" }, p.corners.map((c) => h("button", {
      type: "button", class: "chip", onclick: () => selectCornerByRef(c),
    }, cornerRefLabel(c, T.phase)))));
}

// "Claude CLI (assinatura do seu Claude)" -> "Claude CLI": evita parênteses dentro de parênteses
export function shortProvider(label) {
  return String(label ?? "").replace(/\s*\(.*\)\s*$/, "");
}

export function opportunitiesBlock(r) {
  const m = r.margins;
  const mm = (v) => (v == null ? T.none : `${v.toFixed(0)} mm`);
  const parts = [
    h("h3", {}, T.opportunitiesTitle),
    h("p", { class: "muted" }, T.marginLine(mm(m.front_mm), mm(m.rear_mm), mm(m.needed_mm))),
  ];
  if (r.opportunities.length) {
    parts.push(h("p", { class: "muted" }, T.opportunitiesHint));
    parts.push(h("ul", { class: "proposals" }, r.opportunities.map(proposalItem)));
  } else {
    parts.push(h("p", { class: "muted" }, T.opportunitiesEmpty));
  }
  return h("section", { id: "opportunities" }, ...parts);
}

export function renderSuggestions() {
  const box = $("#suggestions");
  const progress = $("#suggest-progress");
  const shown = suggestingShown(state.suggesting, state.sessionId);
  progress.hidden = !shown;
  progress.textContent = shown ? (state.suggestMode === "ia" ? T.suggestingAi : T.suggesting) : "";
  renderTabs();
  if (state.baseChoice) { renderBaseChoice(box); return; }
  const r = state.suggestion;
  if (!r) { box.replaceChildren(h("p", { class: "muted" }, T.suggestionsEmpty)); return; }
  $("#panel-sugestoes").scrollTop = 0;
  const parts = [h("h2", {}, T.suggestionsTitle(r.setup_label ?? r.base_file, r.laps_used, r.zone.text))];
  parts.push(h("p", { class: "origin" },
    r.origin === "ia" ? T.originAi(shortProvider(r.provider)) : r.origin === "chat" ? T.originChat : T.originRules));
  if (r.proposals.length || r.opportunities.length) parts.push(h("p", { class: "origin" }, T.clicksHint));
  if (r.ai_note) parts.push(h("p", { class: r.origin === "ia" ? "muted" : "warn-note", role: "status" }, r.ai_note));
  if (r.warnings.length) parts.push(h("ul", { class: "warn" }, r.warnings.map((w) => h("li", {}, w))));
  if (r.nothing_to_change) {
    parts.push(h("p", {}, T.nothingToChange(r.quiet.join(" · "))));
  } else {
    if (r.proposals.length) parts.push(h("ul", { class: "proposals" }, r.proposals.map(proposalItem)));
    else if (r.origin !== "ia") parts.push(h("p", {}, T.noViable));  // com IA vazia, a nota já explica
    if (r.quiet.length) parts.push(h("p", { class: "muted" }, T.quietLine(r.quiet.join(" · "))));
    if (r.unaddressed.length) {
      const items = r.unaddressed.map((u) => `C${u.corner} ${(T.phase[u.phase] ?? u.phase).toLowerCase()} (${u.text})`);
      parts.push(h("p", { class: "muted" }, T.unaddressedLine(items.join(", "))));
    }
  }
  parts.push(opportunitiesBlock(r));
  if ((r.proposals.length && !r.nothing_to_change) || r.opportunities.length) {
    if (state.saved) {
      parts.push(h("p", { class: "ok" }, T.saved(state.saved.name), " ", T.loadInGame));
    } else {
      parts.push(h("button", {
        id: "btn-save", type: "button", class: "btn btn-primary", disabled: state.accept.size === 0, onclick: saveSuggestion,
      }, h("span", { class: "label" }, T.saveVersion)));
      if (state.accept.size === 0) parts.push(h("p", { class: "muted" }, T.pickOne));
    }
    if (state.saveError) parts.push(h("p", { class: "error", role: "alert" }, state.saveError));
  }
  box.replaceChildren(...parts);
}

export async function saveSuggestion() {
  const r = state.suggestion;
  const accept = [...state.accept].sort((a, b) => a - b);
  const btn = $("#btn-save");
  const run = async () => {
    try {
      state.saved = await api("POST", `/api/suggestions/${encodeURIComponent(r.id)}/save`, { accept });
      state.saveError = null;
    } catch (e) {
      const stale = e.status === 404 || e.status === 409;
      state.saveError = stale ? `${T.saveFailed(e.message)} ${T.regenerate}` : T.saveFailed(e.message);
    }
    renderSuggestions();
  };
  if (!btn) { await run(); return; }
  btn.querySelector(".label").textContent = T.saving;
  await withBusy(btn, run);
}
