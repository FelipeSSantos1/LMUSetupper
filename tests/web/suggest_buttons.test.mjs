import { test } from "node:test";
import assert from "node:assert/strict";
import { suggestButtonsState } from "../../lmu_setup_coach/web/js/helpers.js";

const tips = { name: "Gerar", needLap: "precisa de volta" };
test("botões de sugestão: sem volta válida ficam desligados com a dica", () => {
  assert.deepEqual(suggestButtonsState({ noLap: true, busy: false }, tips),
    { disabled: true, tip: "precisa de volta" });
  assert.deepEqual(suggestButtonsState({ noLap: true, busy: true }, tips),
    { disabled: true, tip: "precisa de volta" });
});
test("botões de sugestão: com uma sugestão em andamento os dois ficam desligados", () => {
  assert.deepEqual(suggestButtonsState({ noLap: false, busy: true }, tips),
    { disabled: true, tip: "Gerar" });
});
test("botões de sugestão: livres só com volta válida e nada em andamento", () => {
  assert.deepEqual(suggestButtonsState({ noLap: false, busy: false }, tips),
    { disabled: false, tip: "Gerar" });
});
