import { test } from "node:test";
import assert from "node:assert/strict";
import { pickDefaultSession, balanceText, zoneGap, cornerRefLabel } from "../../lmu_setup_coach/web/js/helpers.js";

test("abre a sessão mais recente com volta válida", () => {
  const s = [{ id: "c", laps_valid: 0 }, { id: "b", laps_valid: 7 }, { id: "a", laps_valid: 3 }];
  assert.equal(pickDefaultSession(s).id, "b");
  assert.equal(pickDefaultSession([{ id: "x", laps_valid: 0 }]).id, "x");
  assert.equal(pickDefaultSession([]), null);
});
test("zero arredondado não tem sinal", () => {
  assert.equal(balanceText(-0.00004), "0.00°");
  assert.equal(balanceText(-0.256), "-0.26°");
  assert.equal(balanceText(0.5), "0.50°");
  assert.equal(balanceText(null), null);
});
test("distância até a zona", () => {
  assert.deepEqual(zoneGap(-0.00004, 0.0236, 0.8364), { dir: "below", text: "0.02°" });
  assert.deepEqual(zoneGap(0.95, 0.02, 0.84), { dir: "above", text: "0.11°" });
  assert.deepEqual(zoneGap(0.019, 0.02, 0.84), { dir: "below", text: "<0.01°" });
  assert.equal(zoneGap(0.5, 0.02, 0.84), null);
  assert.equal(zoneGap(0.3, null, null), null);
  assert.equal(zoneGap(null, 0.02, 0.84), null);
});
test("chip com o nome da fase", () => {
  const names = { entrada: "Entrada", meio: "Meio", saida: "Saída" };
  assert.equal(cornerRefLabel("C5 saida", names), "C5 saída");
  assert.equal(cornerRefLabel("C3 zebra", names), "C3 zebra");
  assert.equal(cornerRefLabel("C12", names), "C12");
});
