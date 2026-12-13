import { test } from "node:test";
import assert from "node:assert/strict";
import { SETTINGS_SECTIONS, settingsSectionOf, nextTabIndex } from "../../lmu_setup_coach/web/js/helpers.js";

// as chaves do formulário (SETTINGS_FIELDS em settings.js) e as 3 da IA; test_web_assets confere contra o código
const FORM_KEYS = [
  "floor_min_mm", "wheelspin_max", "neutral_k", "neutral_min_halfwidth_deg", "max_changes", "high_speed_kmh",
  "compare_min_laps", "compare_std_drop_frac", "compare_tol_fuel_l", "compare_tol_track_c", "compare_tol_press_kpa",
  "compare_kerb_tol_frac", "kerb_vert_max", "kerb_vel_max", "kerb_min_laps", "kerb_calm_factor",
  "opportunity_margin_mm", "setups_root", "ai_provider", "ai_model", "ai_timeout_s",
];

test("seções na ordem da spec", () => {
  assert.deepEqual(SETTINGS_SECTIONS.map((s) => s.id), ["analise", "zebras", "comparacao", "pastas", "ia"]);
  assert.deepEqual(SETTINGS_SECTIONS[0].keys, ["floor_min_mm", "wheelspin_max", "neutral_k", "neutral_min_halfwidth_deg", "max_changes", "high_speed_kmh"]);
  assert.deepEqual(SETTINGS_SECTIONS[1].keys, ["kerb_vert_max", "kerb_vel_max", "kerb_min_laps", "kerb_calm_factor", "opportunity_margin_mm"]);
  assert.deepEqual(SETTINGS_SECTIONS[2].keys, ["compare_min_laps", "compare_std_drop_frac", "compare_tol_fuel_l", "compare_tol_track_c", "compare_tol_press_kpa", "compare_kerb_tol_frac"]);
  assert.deepEqual(SETTINGS_SECTIONS[3].keys, ["setups_root"]);
  assert.deepEqual(SETTINGS_SECTIONS[4].keys, ["ai_provider", "ai_model", "ai_timeout_s"]);
});

test("todo campo do formulário está numa seção", () => {
  for (const k of FORM_KEYS) assert.ok(settingsSectionOf(k), k);
  const all = SETTINGS_SECTIONS.flatMap((s) => s.keys);
  assert.deepEqual([...all].sort(), [...FORM_KEYS].sort());
});

test("settingsSectionOf devolve a seção certa", () => {
  assert.equal(settingsSectionOf("compare_min_laps"), "comparacao");
  assert.equal(settingsSectionOf("ai_timeout_s"), "ia");
  assert.equal(settingsSectionOf("setups_root"), "pastas");
});

test("campo desconhecido não tem seção", () => assert.equal(settingsSectionOf("nada"), null));

test("nextTabIndex: horizontal usa esquerda/direita, vertical usa cima/baixo, os dois usam Home/End", () => {
  assert.equal(nextTabIndex("ArrowRight", 0, 4, false), 1);
  assert.equal(nextTabIndex("ArrowRight", 3, 4, false), 0);
  assert.equal(nextTabIndex("ArrowLeft", 0, 4, false), 3);
  assert.equal(nextTabIndex("ArrowDown", 0, 4, false), null);
  assert.equal(nextTabIndex("ArrowDown", 0, 5, true), 1);
  assert.equal(nextTabIndex("ArrowDown", 4, 5, true), 0);
  assert.equal(nextTabIndex("ArrowUp", 0, 5, true), 4);
  assert.equal(nextTabIndex("ArrowRight", 0, 5, true), null);
  assert.equal(nextTabIndex("Home", 3, 5, true), 0);
  assert.equal(nextTabIndex("End", 1, 5, false), 4);
  assert.equal(nextTabIndex("a", 1, 5, false), null);
});
