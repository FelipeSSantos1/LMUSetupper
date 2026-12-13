import { test } from "node:test";
import assert from "node:assert/strict";
import { shouldHandleKey, adjacentLap, digitBuffer } from "../../lmu_setup_coach/web/js/keys.js";

test("não age em caixa de texto nem com modal", () => {
  assert.equal(shouldHandleKey({ tagName: "TEXTAREA" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "number" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "range" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "checkbox" }, false), true);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "radio" }, false), true);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "button" }, false), true);
  assert.equal(shouldHandleKey({ tagName: "SELECT" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "DIV", isContentEditable: true }, false), false);
  assert.equal(shouldHandleKey({ tagName: "BODY" }, true), false);
  assert.equal(shouldHandleKey({ tagName: "LI" }, false), true);
  assert.equal(shouldHandleKey(null, false), true);
});

test("volta anterior/próxima na ordem da lista", () => {
  const order = ["virtual", 8, 9, 12];
  assert.equal(adjacentLap(order, 9, 1), 12);
  assert.equal(adjacentLap(order, 9, -1), 8);
  assert.equal(adjacentLap(order, 8, -1), "virtual");
  assert.equal(adjacentLap(order, 12, 1), 12);
  assert.equal(adjacentLap(order, "virtual", -1), "virtual");
  assert.equal(adjacentLap(order, null, 1), "virtual");
  assert.equal(adjacentLap(order, null, -1), 12);
  assert.equal(adjacentLap(order, 99, 1), "virtual");
  assert.equal(adjacentLap([], 3, 1), null);
});

test("dois dígitos rápidos formam um número; devagar recomeça", () => {
  let b = digitBuffer(null, "1", 0);
  assert.equal(digitBuffer(b, "3", 400).digits, "13");
  assert.equal(digitBuffer(b, "3", 1000).digits, "3");
  b = digitBuffer(digitBuffer(null, "1", 0), "3", 100);
  assert.equal(digitBuffer(b, "4", 200).digits, "4");
});

test("digitPlan: espera, seleciona ou nada", async () => {
  const { digitPlan } = await import("../../lmu_setup_coach/web/js/keys.js");
  const wg = Array.from({ length: 13 }, (_, i) => i + 1);
  let p = digitPlan(null, "1", 0, wg);
  assert.deepEqual([p.select, p.wait], [null, true]);
  p = digitPlan(p.buffer, "3", 400, wg);
  assert.deepEqual([p.select, p.wait, p.buffer], [13, false, null]);
  p = digitPlan({ digits: "1", at: 0 }, "3", 1000, wg);  // devagar: recomeça em 3
  assert.deepEqual([p.select, p.wait], [3, false]);
  p = digitPlan(digitPlan(null, "1", 0, wg).buffer, "0", 100, wg);
  assert.equal(p.select, 10);
  assert.equal(digitPlan(null, "0", 0, wg).select, null);
  assert.deepEqual([digitPlan(null, "9", 0, wg).select, digitPlan(null, "9", 0, wg).wait], [9, false]);
  assert.equal(digitPlan(null, "1", 0, [1, 2, 3, 4, 5, 6, 7, 8, 9]).select, 1);
  assert.equal(digitPlan(null, "7", 0, [1, 2, 3]).select, null);
  assert.equal(digitPlan({ digits: "1", at: 0 }, "5", 100, wg).select, null);
});
