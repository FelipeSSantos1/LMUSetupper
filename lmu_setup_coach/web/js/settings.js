import { $, h } from "./dom.js";
import { state } from "./state.js";
import { api, guarded } from "./api.js";
import { toast } from "./ui/toast.js";
import { withBusy } from "./ui/busy.js";

export const SETTINGS_FIELDS = [
  { key: "floor_min_mm", type: "number", step: "0.5" },
  { key: "wheelspin_max", type: "number", step: "0.01" },
  { key: "neutral_k", type: "number", step: "0.1" },
  { key: "neutral_min_halfwidth_deg", type: "number", step: "0.05" },
  { key: "max_changes", type: "number", step: "1" },
  { key: "high_speed_kmh", type: "number", step: "5" },
  { key: "compare_min_laps", type: "number", step: "1" },
  { key: "compare_std_drop_frac", type: "number", step: "0.01" },
  { key: "compare_tol_fuel_l", type: "number", step: "1" },
  { key: "compare_tol_track_c", type: "number", step: "1" },
  { key: "compare_tol_press_kpa", type: "number", step: "1" },
  { key: "compare_kerb_tol_frac", type: "number", step: "0.01" },
  { key: "kerb_vert_max", type: "number", step: "0.1" },
  { key: "kerb_vel_max", type: "number", step: "0.01" },
  { key: "kerb_min_laps", type: "number", step: "1" },
  { key: "kerb_calm_factor", type: "number", step: "0.05" },
  { key: "opportunity_margin_mm", type: "number", step: "0.5" },
  { key: "setups_root", type: "text" },
];

export function aiProvider(id = $("#ai-provider").value) {
  return state.ai?.providers.find((p) => p.id === id);
}

export function aiSettingsBody() {
  return {
    ai_provider: $("#ai-provider").value,
    ai_model: $("#ai-model").value,
    ai_timeout_s: Number($("#ai-timeout").value),
  };
}

export function renderAiSection() {
  const info = aiProvider();
  const needsKey = info?.needs_key ?? false;
  const stateEl = $("#ai-key-state");
  if (needsKey) stateEl.textContent = info.has_key ? T.aiKeySaved : T.aiKeyMissing;
  else stateEl.textContent = T.aiNoKeyNeeded;
  $("#ai-key").closest("label").hidden = !needsKey;
  $("#ai-key-save").hidden = !needsKey;
  $("#ai-key-delete").hidden = !needsKey || !info.has_key;
  const unavailable = info && !info.available ? ` — ${T.aiUnavailable}` : "";
  $("#ai-privacy").replaceChildren(
    h("span", {}, `${info?.privacy ?? ""}${unavailable}`), h("br"), h("span", {}, T.aiPrivacyCommon));
  $("#ai-test-result").textContent = "";
}

export async function loadAiSection() {
  state.ai = await api("GET", "/api/ai");
  $("#ai-provider").replaceChildren(...state.ai.providers.map((p) => h("option", {
    value: p.id, selected: p.id === state.ai.provider,
  }, p.label)));
  $("#ai-model").value = state.ai.model;
  $("#ai-timeout").value = String(state.ai.timeout_s);
  $("#ai-key").value = "";
  renderAiSection();
}

export async function saveAiKey(clear = false) {
  const provider = $("#ai-provider").value;
  const typed = $("#ai-key").value.trim();
  if (!clear && !typed) { toast(T.aiKeyEmpty); return; }
  state.ai = await api("PUT", "/api/ai/key", { provider, key: clear ? "" : typed });
  $("#ai-key").value = "";  // a chave nunca volta da API; o campo só serve para digitar
  renderAiSection();
  toast(clear ? T.aiKeyDeleted : T.aiKeyStored, { kind: "info" });
}

export async function testAi() {
  const out = $("#ai-test-result");
  const btn = $("#ai-test");
  await withBusy(btn, async () => {
    const label = $("#ai-test .label");
    label.textContent = T.aiTesting;
    out.textContent = "";
    try {
      // o teste usa o provedor salvo; grava só os campos de IA antes, para testar o que está na tela
      await api("PUT", "/api/settings", aiSettingsBody());
      const r = await api("POST", "/api/ai/test", {});
      out.className = r.ok ? "ok" : "error";
      out.textContent = r.message;
    } catch (e) {
      out.className = "error";
      out.textContent = e.message;
    } finally {
      label.textContent = T.aiTest;
    }
  });
}

export function setupAiSection() {
  $("#ai-provider").addEventListener("change", renderAiSection);
  $("#ai-key-save").addEventListener("click", () => guarded(() => saveAiKey(false)));
  $("#ai-key-delete").addEventListener("click", () => guarded(() => saveAiKey(true)));
  $("#ai-test").addEventListener("click", testAi);
}

export function setupSettings() {
  const dialog = $("#settings-dialog");
  $("#btn-settings").addEventListener("click", () => guarded(async () => {
    const values = await api("GET", "/api/settings");
    $("#settings-fields").replaceChildren(...SETTINGS_FIELDS.map((f) => h("label", { class: "field" },
      h("span", {}, T.settingLabel[f.key]),
      h("input", { name: f.key, type: f.type, step: f.step, value: String(values[f.key]), required: true }),
      h("small", { class: "error", "data-field": f.key }))));
    $("#settings-error").hidden = true;
    await loadAiSection();
    dialog.showModal();
  }));
  $("#settings-cancel").addEventListener("click", () => dialog.close());
  setupAiSection();
  $("#settings-save").addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const body = {};
    for (const f of SETTINGS_FIELDS) {
      const raw = $(`#settings-fields [name="${f.key}"]`).value;
      body[f.key] = f.type === "number" ? Number(raw) : raw;
    }
    Object.assign(body, aiSettingsBody());
    for (const el of dialog.querySelectorAll("small[data-field]")) el.textContent = "";
    $("#settings-error").hidden = true;
    try {
      const saved = await api("PUT", "/api/settings", body);
      dialog.close();
      toast(saved.restart_needed ? T.settingsSavedRestart : T.settingsSaved, { kind: "info" });
    } catch (e) {
      const m = /^(\w+):\s*(.*)$/.exec(e.message);
      const small = m && dialog.querySelector(`small[data-field="${m[1]}"]`);
      if (small) {
        small.textContent = m[2];
      } else {
        $("#settings-error").textContent = e.message;
        $("#settings-error").hidden = false;
      }
    }
  }));
}
