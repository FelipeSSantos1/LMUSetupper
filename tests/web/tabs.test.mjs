import { test } from "node:test";
import assert from "node:assert/strict";
import { TAB_IDS, visibleTabs, resolveTab, tabLabels } from "../../lmu_setup_coach/web/js/helpers.js";

const t = {
  tabCorner: "Curva", tabCornerN: (n) => "Curva " + n,
  tabSuggestions: "Sugestões", tabSuggestionsN: (n) => "Sugestões (" + n + ")",
  tabChat: "Chat", tabVersions: "Versões", tabVersionsN: (n) => "Versões (" + n + ")",
};

test("abas visíveis", () => {
  assert.deepEqual(TAB_IDS, ["curva", "sugestoes", "chat", "versoes"]);
  assert.deepEqual(visibleTabs(false), ["curva", "sugestoes", "chat", "versoes"]);
  assert.deepEqual(visibleTabs(true), ["curva", "sugestoes", "versoes"]);
});

test("resolveTab cai em curva quando a aba não existe", () => {
  assert.equal(resolveTab("chat", true), "curva");
  assert.equal(resolveTab("chat", false), "chat");
  assert.equal(resolveTab("versoes", true), "versoes");
  assert.equal(resolveTab(null, false), "curva");
  assert.equal(resolveTab("xyz", false), "curva");
});

test("rótulos das abas", () => {
  assert.deepEqual(tabLabels({ corner: 5, proposals: 3, versions: 2 }, t),
    { curva: "Curva 5", sugestoes: "Sugestões (3)", chat: "Chat", versoes: "Versões (2)" });
  assert.deepEqual(tabLabels({ corner: null, proposals: null, versions: null }, t),
    { curva: "Curva", sugestoes: "Sugestões", chat: "Chat", versoes: "Versões" });
  assert.equal(tabLabels({ corner: null, proposals: 0, versions: null }, t).sugestoes, "Sugestões (0)");
});

import { suggestingShown } from "../../lmu_setup_coach/web/js/helpers.js";

test("linha de progresso só na sessão que pediu", () => {
  assert.equal(suggestingShown({ sid: "a" }, "a"), true);
  assert.equal(suggestingShown({ sid: "a" }, "b"), false);
  assert.equal(suggestingShown(null, "a"), false);
});
