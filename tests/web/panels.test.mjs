import { test } from "node:test";
import assert from "node:assert/strict";
import { sideCounts, cornerTooltip, mapViewBox } from "../../lmu_setup_coach/web/js/helpers.js";

const t = { corner: (n) => `Curva ${n}`, phase: { entrada: "Entrada", meio: "Meio", saida: "Saída" },
  sideWord: { understeer: "understeer", oversteer: "oversteer", neutro: "neutro" }, noZone: "sem zona" };

test("sideCounts conta pelo pior lado", () => {
  const ws = (c) => c.w;
  assert.deepEqual(sideCounts([{ w: "understeer" }, { w: "neutro" }, { w: "understeer" }, { w: "none" }], ws),
    { understeer: 2, neutro: 1, oversteer: 0, none: 1 });
});

test("cornerTooltip descreve as tres fases", () => {
  const phases = { entrada: { side: "neutro" }, meio: { side: "neutro" }, saida: { side: "oversteer" } };
  assert.equal(cornerTooltip(5, phases, t), "Curva 5 · entrada neutro · meio neutro · saída oversteer");
  const none = { entrada: { side: null }, meio: { side: null }, saida: { side: null } };
  assert.equal(cornerTooltip(5, none, t), "Curva 5 · sem zona");
});

test("mapViewBox inclui os marcadores fora da caixa do traçado", () => {
  const vb = mapViewBox([[0, 0], [100, 100]], [{ x: 500, y: -200 }], { radius: 42, ring: 76, pad: 60 });
  assert.ok(vb.x <= -60 && vb.y <= -200 - 76 - 60 + 0.01);
  assert.ok(vb.x + vb.w >= 500 + 76 + 60 - 0.01);
  assert.ok(vb.y + vb.h >= 100 + 60);
});

test("mapViewBox sem marcadores usa so o traçado", () => {
  const vb = mapViewBox([[0, 0], [100, 50]], [], { radius: 42, ring: 76, pad: 60 });
  assert.deepEqual(vb, { x: -60, y: -60, w: 220, h: 170 });
});
