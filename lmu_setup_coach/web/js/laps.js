import { $, h } from "./dom.js";
import { fmtTime } from "./format.js";
import { state } from "./state.js";
import { api, guarded } from "./api.js";
import { toast } from "./ui/toast.js";
import { loadSession, loadLap } from "./sessions.js";

export function renderLaps() {
  const ov = state.overview;
  const list = $("#laps");
  const warnings = $("#warnings");
  if (!ov) { list.replaceChildren(); warnings.replaceChildren(); return; }
  const virtualItem = state.virtualShown ? [virtualEntry()] : [];
  // O nome do setup só aparece por volta quando a sessão teve mais de um (senão ele já está acima da lista).
  const severalSetups = new Set(ov.laps.filter((l) => l.valid).map((l) => l.setup_label ?? "")).size > 1;
  const timed = ov.laps.filter((l) => l.valid && l.lap_time != null);
  const bestLap = timed.length ? timed.reduce((a, b) => (b.lap_time < a.lap_time ? b : a)).lap : null;
  const shown = state.onlyValid ? ov.laps.filter((l) => l.valid) : ov.laps;
  list.replaceChildren(...virtualItem, ...shown.map((l) => {
    const reason = l.invalid_reason ?? (l.lap_time == null ? T.lapIncomplete : T.lapInvalid);
    const li = h("li", {
      class: l.valid ? (l.lap === bestLap ? "best" : "") : "invalid",
      title: l.lap === bestLap ? T.bestLap : null,
      "aria-selected": String(l.lap === state.lap && !state.virtual),
      tabindex: l.valid ? "0" : null,
    },
    ...(l.valid
      ? [h("span", { class: "time mono" }, `${T.lapLabel(l.lap)} · ${fmtTime(l.lap_time)}`),
        severalSetups ? h("span", { class: "sub" }, l.setup_label ?? T.setupUnknown) : null]
      : [h("span", { class: "lap-bad", title: reason }, `${T.lapLabel(l.lap)} · ${reason}`)]));
    if (l.valid) {
      li.append(h("button", {
        type: "button", class: "lap-x", title: T.excludeLap(l.lap), "aria-label": T.excludeLap(l.lap),
        onclick: (e) => { e.stopPropagation(); setLapExcluded(l.lap, true); },
        onkeydown: (e) => e.stopPropagation(),
      }, T.excludeGlyph));
    } else if (l.excluded) {
      li.append(h("button", {
        type: "button", class: "lap-restore", "aria-label": T.restoreLap(l.lap),
        onclick: () => setLapExcluded(l.lap, false),
      }, T.restoreLap(l.lap)));
    }
    if (l.valid) {
      const pick = () => guarded(async () => { state.lap = l.lap; state.virtual = false; await loadLap(++state.seq); });
      li.addEventListener("click", pick);
      li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    }
    return li;
  }));
  warnings.replaceChildren(...ov.warnings.map((w) => h("li", {}, w)));
}

export function virtualEntry() {
  const n = state.detail?.virtual ? state.detail.laps.length : null;
  const pick = () => guarded(async () => { state.virtual = true; await loadLap(++state.seq); });
  const li = h("li", { class: "virtual", "aria-selected": String(state.virtual), tabindex: "0" },
    h("span", { class: "time mono" }, T.virtualLap),
    h("span", { class: "sub" }, n == null ? "" : T.virtualSub(n, state.detail.setup_label)));
  li.addEventListener("click", pick);
  li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
  return li;
}

export async function normalize() {
  if (!state.sessionId) return;
  state.virtual = true;
  state.virtualShown = true;
  await guarded(async () => { await loadLap(++state.seq); });
  if (!state.virtual) renderLaps();  // não deu (menos de 2 voltas): a entrada some
}

export async function setLapExcluded(lap, excluded) {
  const sid = state.sessionId;
  try {
    await api("PUT", `/api/sessions/${encodeURIComponent(sid)}/laps/${lap}/excluded`, { excluded });
    toast(excluded ? T.lapExcluded(lap) : T.lapRestored(lap), { kind: "info" });
    if (sid === state.sessionId) await guarded(() => loadSession());
  } catch (e) {
    toast(e.message);
  }
}
