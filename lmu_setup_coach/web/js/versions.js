import { $, h } from "./dom.js";
import { fmtTime, fmtNum } from "./format.js";
import { PHASES, state } from "./state.js";
import { api, apiRetry } from "./api.js";
import { toast } from "./ui/toast.js";
import { setTab, renderTabs } from "./ui/tabs.js";
import { deltaClass, bestVersionId } from "./helpers.js";

export async function loadVersions() {
  const sid = state.sessionId;
  if (!sid) { state.versions = null; state.compare = null; renderVersions(); return; }
  try {
    const r = await apiRetry("GET", `/api/sessions/${encodeURIComponent(sid)}/versions`);
    if (sid !== state.sessionId) return;
    state.versions = r.versions;
  } catch (e) {
    if (sid !== state.sessionId) return;
    state.versions = [];
    toast(e.message);
  }
  renderVersions();
}

export function versionItem(v, bestId = null) {
  const label = v.named ? v.label : (v.ambiguous ? T.versionAmbiguous(v.label) : T.versionUnnamed);
  const isBest = bestId != null && v.setup_id === bestId;
  const time = h("span", { class: isBest ? "version-best" : null }, fmtTime(v.best_lap));
  const line = h("span", { class: "sub mono" }, ...T.versionLine(v.valid_laps, time, v.excluded_laps));
  const body = [h("span", { class: "vlabel" }, label), line];
  if (v.ambiguous) {
    body.push(h("span", { class: "sub" }, T.versionAmbiguousHelp));
  } else if (!v.named) {
    body.push(h("button", {
      type: "button", onclick: (e) => saveUnnamed(v.setup_id, e.currentTarget),
    }, T.saveUnnamed));
  }
  const parts = [];
  if (v.named && v.previous_id) {
    parts.push(h("div", { class: "tl-link" }, h("button", {
      type: "button", onclick: () => runCompare(v.previous_id, v.setup_id),
    }, T.compareWithPrev(v.previous_label))));
  }
  parts.push(h("div", { class: "tl-card" }, h("span", { class: isBest ? "tl-dot version-best" : "tl-dot", "aria-hidden": "true" }), h("div", { class: "tl-body" }, ...body)));
  return h("li", { class: isBest ? "tl-item best" : "tl-item" }, ...parts);
}

export function renderVersions() {
  const list = $("#version-list");
  renderTabs();
  if (state.versions == null) { list.replaceChildren(); renderCompare(); return; }
  const bestId = bestVersionId(state.versions);
  list.replaceChildren(...(state.versions.length
    ? state.versions.map((v) => versionItem(v, bestId))
    : [h("li", { class: "muted" }, T.versionsEmpty)]));
  renderCompare();
}

export async function runCompare(oldId, newId) {
  const sid = state.sessionId;
  const panel = $("#compare-panel");
  setTab("versoes");
  panel.hidden = false;
  panel.replaceChildren(h("p", { class: "muted" }, T.comparing));
  try {
    const r = await apiRetry(
      "GET",
      `/api/sessions/${encodeURIComponent(sid)}/compare?old=${encodeURIComponent(oldId)}&new=${encodeURIComponent(newId)}`,
    );
    if (sid !== state.sessionId) return;
    state.compare = r;
    state.compareIds = { old: oldId, new: newId };
    state.compareError = null;
  } catch (e) {
    if (sid !== state.sessionId) return;
    state.compare = null;
    state.compareError = e.message;
  }
  renderCompare();
}

export function excludedOf(setupId) {
  return (state.versions ?? []).find((v) => v.setup_id === setupId)?.excluded_laps ?? 0;
}

export function pairCell(a, b, digits) {
  return T.compareArrow(fmtNum(a, digits), fmtNum(b, digits));
}

export function renderCompare() {
  const panel = $("#compare-panel");
  if (state.compareError) {
    panel.hidden = false;
    panel.replaceChildren(h("p", { class: "error", role: "alert" }, state.compareError));
    return;
  }
  const r = state.compare;
  if (!r) { panel.hidden = true; panel.replaceChildren(); return; }
  panel.hidden = false;
  const parts = [
    h("h3", {}, T.compareTitle(r.new_label, r.old_label)),
    h("div", { class: `verdict verdict-${r.verdict}` }, T.verdict[r.verdict] ?? r.verdict),
    h("p", { class: "muted" }, T.compareLaps(r.old.laps, r.new.laps, excludedOf(state.compareIds?.old), excludedOf(state.compareIds?.new))),
    h("ul", {}, r.reasons.map((x) => h("li", {}, x))),
  ];
  if (r.warnings.length) parts.push(h("ul", { class: "warn" }, r.warnings.map((w) => h("li", { class: "warn-note" }, w))));
  const numbers = [...new Set([...Object.keys(r.old.corners), ...Object.keys(r.new.corners)].map(Number))].sort((a, b) => a - b);
  if (numbers.length) {
    const head = h("thead", {},
      h("tr", {},
        h("th", { rowspan: 2 }, T.compareCorner),
        h("th", { rowspan: 2 }, T.compareMinSpeedStd),
        h("th", { rowspan: 2 }, T.compareBrakeStd),
        h("th", { colspan: 3, class: "group" }, T.compareBalance)),
      h("tr", {}, ...PHASES.map((p) => h("th", {}, T.phase[p]))));
    const dcell = (a, b) => h("td", { class: deltaClass(a, b) ?? "" }, pairCell(a, b, 1));
    const rows = numbers.map((n) => {
      const o = r.old.corners[n] ?? {};
      const c = r.new.corners[n] ?? {};
      return h("tr", {},
        h("td", {}, `C${n}`),
        dcell(o.min_speed_std_kmh, c.min_speed_std_kmh),
        dcell(o.brake_point_std_m, c.brake_point_std_m),
        ...PHASES.map((p) => h("td", {}, pairCell(o.balance_by_phase?.[p], c.balance_by_phase?.[p], 2))));
    });
    parts.push(h("table", {}, head, h("tbody", {}, rows)));
  }
  if (r.kerb_checks?.length) {
    parts.push(h("h4", {}, T.kerbTitle));
    parts.push(h("table", {},
      h("thead", {}, h("tr", {}, ...T.kerbCheckHead.map((x) => h("th", {}, x)))),
      h("tbody", {}, r.kerb_checks.map((k) => h("tr", {},
        h("td", {}, `C${k.corner}`), h("td", {}, T.kerbAxle[k.axle]),
        h("td", {}, pairCell(k.old_vert, k.new_vert, 1)),
        h("td", { class: k.ok === false ? "kerb strong worse" : (k.ok === true ? "better" : "") }, T.kerbOk[String(k.ok)]))))));
  }
  panel.replaceChildren(...parts);
}

export async function saveUnnamed(setupId, btn) {
  const sid = state.sessionId;
  btn.disabled = true;
  btn.textContent = T.savingUnnamed;
  try {
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/versions/${encodeURIComponent(setupId)}/save`, {});
    toast(T.savedUnnamed(r.name), { kind: "info" });
    await loadVersions();
  } catch (e) {
    toast(e.message);
    btn.disabled = false;
    btn.textContent = T.saveUnnamed;
  }
}
