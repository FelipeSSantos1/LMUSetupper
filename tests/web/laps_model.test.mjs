import { test } from "node:test";
import assert from "node:assert/strict";
import { groupLaps, lapTitle } from "../../lmu_setup_coach/web/js/helpers.js";
import { fmtDelta } from "../../lmu_setup_coach/web/js/format.js";

const lap = (n, time, setup = "a", label = setup === "a" ? "GO" : setup === "b" ? "GO_V2" : null, extra = {}) => ({
  lap: n, lap_time: time, valid: time != null, excluded: false, invalid_reason: null, setup_id: setup, setup_label: label, ...extra,
});

test("grupos por setup, melhor volta, delta e razao", () => {
  const laps = [
    lap(1, 106.5), lap(2, 106.23), lap(3, 106.9),
    lap(4, 106.4, "b"), lap(5, 107.0, "b"),
    lap(6, null, "a", "GO", { valid: false }),
    lap(7, 106.0, "a", "GO", { valid: false, excluded: true }),
  ];
  const g = groupLaps(laps);
  assert.deepEqual(g.groups.map((x) => x.label), ["GO", "GO_V2"]);
  assert.equal(g.best, 2);
  const row2 = g.groups[0].laps.find((r) => r.lap === 2);
  assert.equal(row2.delta, 0);
  assert.equal(row2.best, true);
  const row5 = g.groups[1].laps.find((r) => r.lap === 5);
  assert.equal(row5.ratio, 1);
  assert.ok(Math.abs(row5.delta - 0.77) < 1e-9);
  assert.deepEqual(g.hidden.map((l) => l.lap), [6, 7]);
  assert.equal(g.hidden[1].excluded, true);
  assert.deepEqual(g.groups[0].laps.map((r) => r.lap), [1, 2, 3]);
});

test("empate: vence a de menor numero", () => {
  const g = groupLaps([lap(7, 106.23), lap(4, 106.23), lap(5, 107)]);
  assert.equal(g.best, 4);
});

test("volta valida sem tempo", () => {
  const g = groupLaps([lap(1, 106.2), lap(2, null, "a", "GO", { valid: true })]);
  const r = g.groups[0].laps.find((x) => x.lap === 2);
  assert.equal(r.delta, null);
  assert.equal(r.ratio, null);
  assert.equal(r.best, false);
  assert.equal(g.best, 1);
});

test("todas invalidas", () => {
  const g = groupLaps([lap(1, null, "a", "GO", { valid: false }), lap(2, 100, "a", "GO", { valid: false, excluded: true })]);
  assert.deepEqual(g.groups, []);
  assert.equal(g.best, null);
  assert.equal(g.hidden.length, 2);
});

test("setup desconhecido vira grupo proprio", () => {
  const g = groupLaps([lap(1, 106, null), lap(2, 107, "a"), lap(3, 108, null)]);
  assert.equal(g.groups.length, 2);
  assert.equal(g.groups[0].setupId, null);
  assert.equal(g.groups[0].label, null);
  assert.deepEqual(g.groups[0].laps.map((r) => r.lap), [1, 3]);
  assert.equal(g.groups[1].setupId, "a");
});

test("maior delta zero: razao 0", () => {
  const g = groupLaps([lap(1, 100), lap(2, 100)]);
  assert.equal(g.groups[0].laps[1].ratio, 0);
});

test("fmtDelta", () => {
  assert.equal(fmtDelta(null), "--");
  assert.equal(fmtDelta(0), "0.000");
  assert.equal(fmtDelta(0.2704), "+0.270");
});

test("lapTitle", () => {
  const t = {
    noLapTitle: "Nenhuma volta", summaryVirtual: (n) => "Virtual " + n, summaryLap: (n, time) => `Volta ${n} · ${time}`,
    fmtTime: (x) => "T" + x,
  };
  assert.deepEqual(lapTitle(null, null, t), { text: "Nenhuma volta", best: false });
  assert.deepEqual(lapTitle({ virtual: true, laps: [1, 2, 3] }, 4, t), { text: "Virtual 3", best: false });
  assert.deepEqual(lapTitle({ lap: 4, lap_time: 106.23 }, 4, t), { text: "Volta 4 · T106.23", best: true });
});
