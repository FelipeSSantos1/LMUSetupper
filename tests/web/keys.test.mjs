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
