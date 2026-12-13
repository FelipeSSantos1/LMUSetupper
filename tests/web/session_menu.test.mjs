import { test } from "node:test";
import assert from "node:assert/strict";
import { sessionMenuItems, recordingSessionId } from "../../lmu_setup_coach/web/js/helpers.js";

const list = [
  { id: "s2", started: "2026-12-12T10:00:00", track: "Monza", car: "Ferrari", laps_valid: 7, laps_total: 13,
    setup_laps: [{ label: "Base", laps: 4 }, { label: null, laps: 3 }] },
  { id: "s1", started: "2026-12-11T10:00:00", track: "Spa", car: null, laps_valid: 0, laps_total: 3, setup_laps: [] },
];

test("itens do menu de sessões", () => {
  const items = sessionMenuItems(list, "s1");
  assert.deepEqual(items.map((i) => i.id), ["s2", "s1"]);
  assert.equal(items[1].current, true);
  assert.equal(items[1].empty, true);
  assert.equal(items[0].current, false);
  assert.equal(items[0].empty, false);
  assert.deepEqual(items[0].setups, ["Base", null]);
  assert.equal(items[0].valid, 7);
  assert.equal(items[0].total, 13);
  assert.equal(items[0].track, "Monza");
  assert.deepEqual(items[1].setups, []);
});

test("sem sessões", () => {
  assert.deepEqual(sessionMenuItems([], null), []);
});

test("sessão sem setup_laps", () => {
  const items = sessionMenuItems([{ id: "x", started: null, track: null, car: null, laps_valid: 1, laps_total: 1 }], "x");
  assert.deepEqual(items[0].setups, []);
  assert.equal(items[0].current, true);
});

test("cartão da volta virtual concorda no singular e no plural", async () => {
  const { readFileSync } = await import("node:fs");
  const vm = await import("node:vm");
  vm.runInThisContext(readFileSync(new URL("../../lmu_setup_coach/web/strings.js", import.meta.url), "utf8"));
  assert.equal(T.virtualCard(1), "maioria de 1 volta válida");
  assert.equal(T.virtualCard(0), "maioria de 0 voltas válidas");
  assert.equal(T.virtualCard(12), "maioria de 12 voltas válidas");
});

test("a sessão em gravação não pode ser excluída; as outras sim", () => {
  const items = sessionMenuItems(list, "s1", "s2");
  assert.equal(items[0].deletable, false);
  assert.equal(items[1].deletable, true);
  assert.ok(sessionMenuItems(list, "s1").every((i) => i.deletable));
});

test("sessão em gravação vem do status só enquanto grava", () => {
  assert.equal(recordingSessionId({ state: "gravando", session_id: "s2" }), "s2");
  assert.equal(recordingSessionId({ state: "sem_jogo", session_id: "s2" }), null);
  assert.equal(recordingSessionId({ state: "gravando" }), null);
  assert.equal(recordingSessionId(null), null);
});
