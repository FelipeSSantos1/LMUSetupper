import { $, h } from "./dom.js";
import { fmtTime, fmtDelta } from "./format.js";
import { groupLaps } from "./helpers.js";
import { adjacentLap } from "./keys.js";
import { closeLapMenu } from "./layout.js";
import { state } from "./state.js";
import { api, guarded } from "./api.js";
import { toast } from "./ui/toast.js";
import { loadSession, loadLap } from "./sessions.js";

export function renderLaps() {
  const ov = state.overview;
  const list = $("#laps");
  const warnings = $("#warnings");
  if (!ov) { list.replaceChildren(); warnings.replaceChildren(); return; }
  const { groups, hidden } = groupLaps(ov.laps);
  const validCount = groups.reduce((n, g) => n + g.laps.length, 0);
  list.replaceChildren(
    virtualCard(validCount),
    ...groups.map(groupSection),
    ...(hidden.length ? [hiddenSection(hidden)] : []),
  );
  warnings.replaceChildren(...ov.warnings.map((w) => h("li", {}, w)));
}

// Sem nada a mostrar ainda: linhas cinza no lugar da lista.
export function renderLapsSkeleton() {
  $("#laps").replaceChildren(...[0, 1, 2, 3].map(() => h("div", { class: "skeleton skeleton-row", "aria-hidden": "true" })));
  $("#warnings").replaceChildren();
}

// Ordem de ↑/↓: a virtual (quando existe) e depois as voltas válidas na ordem em que a lista as mostra.
export function lapOrder() {
  if (!state.overview) return [];
  const { groups } = groupLaps(state.overview.laps);
  const valid = groups.flatMap((g) => g.laps.map((r) => r.lap));
  return [...(valid.length >= 2 ? ["virtual"] : []), ...valid];
}

// ↑/↓: seleciona a volta vizinha e leva o foco para a linha escolhida (a lista é refeita ao carregar).
let stepping = false;
export async function stepLap(dir) {
  if (stepping) return;  // tecla segurada: uma troca por vez, sem o foco piscar
  stepping = true;
  try { await stepLapNow(dir); } finally { stepping = false; }
}

async function stepLapNow(dir) {
  const cur = state.virtual ? "virtual" : state.lap;
  const next = adjacentLap(lapOrder(), cur, dir);
  if (next == null || next === cur) return;
  if (next === "virtual") await normalize(); else await pickLap(next);
  const el = next === "virtual" ? $("#laps .virtual-card") : $(`#laps [data-lap="${next}"]`);
  el?.focus();
}

function pickLap(lap) {
  closeLapMenu();
  return guarded(async () => { state.lap = lap; state.virtual = false; await loadLap(++state.seq); });
}

function virtualCard(validCount) {
  const ok = validCount >= 2;
  const card = h("button", {
    type: "button", class: "card virtual-card",
    role: "option", "aria-selected": String(state.virtual),
    disabled: !ok,
    title: ok ? T.normalizeHelp : null,
    "data-tip": ok ? null : T.normalizeNeed2,
    onclick: () => { closeLapMenu(); normalize(); },
  },
  h("span", { class: "virtual-title" }, T.virtualLap),
  h("span", { class: "virtual-sub" }, T.virtualCard(validCount)));
  return card;
}

let groupSeq = 0;

function groupSection(g) {
  const nameId = `lap-group-${++groupSeq}`;
  return h("section", { class: "lap-group", role: "group", "aria-labelledby": nameId },
    h("div", { class: "lap-group-head" },
      h("span", { id: nameId, class: "lap-group-name", title: g.label ?? T.setupUnknown }, g.label ?? T.setupUnknown),
      h("span", { class: "lap-group-count" }, T.lapsCount(g.laps.length))),
    h("ul", { class: "lap-rows", role: "presentation" }, ...g.laps.map(lapRow)));
}

function lapRow(r) {
  const li = h("li", {
    class: `lap-row${r.best ? " best" : ""}`,
    title: r.best ? T.bestLap : null,
    role: "option", "data-lap": String(r.lap),
    "aria-selected": String(r.lap === state.lap && !state.virtual),
    tabindex: "0",
  },
  h("span", { class: "lap-name" }, T.lapLabel(r.lap)),
  h("span", { class: "lap-time mono" }, fmtTime(r.lapTime)),
  h("span", { class: "lap-delta mono" }, r.best ? T.bestShort : fmtDelta(r.delta)),
  h("span", { class: "lap-bar", "aria-hidden": "true" },
    r.ratio == null || r.best ? null : h("span", { class: "lap-bar-fill", style: `width: ${Math.round(r.ratio * 100)}%` })),
  // Exceção de propósito: o botão × fica dentro do role=option (aceito; só some o foco duplo com stopPropagation).
  h("button", {
    type: "button", class: "lap-x", title: T.excludeLap(r.lap), "aria-label": T.excludeLap(r.lap),
    onclick: (e) => { e.stopPropagation(); setLapExcluded(r.lap, true); },
    onkeydown: (e) => e.stopPropagation(),
  }, T.excludeGlyph));
  li.addEventListener("click", () => pickLap(r.lap));
  li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickLap(r.lap); } });
  return li;
}

// A linha recolhida lembra se estava aberta enquanto a sessão for a mesma.
let hiddenOpen = false;
let hiddenSid = null;

function hiddenSection(hidden) {
  if (hiddenSid !== state.sessionId) { hiddenSid = state.sessionId; hiddenOpen = false; }
  const details = h("details", { class: "laps-hidden", open: hiddenOpen },
    h("summary", {}, T.lapsHidden(hidden.length)),
    h("ul", { class: "lap-rows" }, ...hidden.map((l) => {
      const reason = l.invalid_reason ?? (l.lap_time == null ? T.lapIncomplete : T.lapInvalid);
      return h("li", { class: "lap-off" },
        h("span", { class: "lap-bad", title: reason }, `${T.lapLabel(l.lap)} · ${reason}`),
        l.excluded ? h("button", {
          type: "button", class: "lap-restore", "aria-label": T.restoreLap(l.lap),
          onclick: () => setLapExcluded(l.lap, false),
        }, T.restoreLap(l.lap)) : null);
    })));
  details.addEventListener("toggle", () => { hiddenOpen = details.open; });
  return details;
}

export async function normalize() {
  if (!state.sessionId) return;
  state.virtual = true;
  await guarded(async () => { await loadLap(++state.seq); });
  if (!state.virtual) renderLaps();  // não deu (menos de 2 voltas): volta a seleção para a volta real
}

// `sid` é a sessão da exclusão: o Desfazer restaura nela, mesmo que a tela já esteja em outra.
export async function setLapExcluded(lap, excluded, sid = state.sessionId) {
  try {
    await api("PUT", `/api/sessions/${encodeURIComponent(sid)}/laps/${lap}/excluded`, { excluded });
    toast(excluded ? T.lapExcluded(lap) : T.lapRestored(lap), excluded
      ? { kind: "info", action: { label: T.undo, run: () => setLapExcluded(lap, false, sid) } }
      : { kind: "info" });
    if (sid === state.sessionId) {
      await guarded(() => loadSession());
      if (!excluded && sid === state.sessionId) ($(`#laps [data-lap="${lap}"]`) ?? $("#laps"))?.focus();  // o Desfazer removeu o botão que tinha o foco
    }
  } catch (e) {
    toast(e.message);
  }
}
