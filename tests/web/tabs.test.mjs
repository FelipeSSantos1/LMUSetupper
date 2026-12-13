import { test } from "node:test";
import assert from "node:assert/strict";
import { TAB_IDS, visibleTabs, resolveTab, tabLabels, suggestingShown } from "../../lmu_setup_coach/web/js/helpers.js";

// ui/tabs.js lê o documento ao carregar (state.js procura o meta do token): um documento mínimo antes do import.
globalThis.document ??= { querySelector: () => null };
const { bindTabs } = await import("../../lmu_setup_coach/web/js/ui/tabs.js");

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

test("linha de progresso só na sessão que pediu", () => {
  assert.equal(suggestingShown({ sid: "a" }, "a"), true);
  assert.equal(suggestingShown({ sid: "a" }, "b"), false);
  assert.equal(suggestingShown(null, "a"), false);
});

// DOM mínimo: bindTabs só usa addEventListener, querySelectorAll, closest e document.activeElement.
function fakeTabs(ids, { hidden = [] } = {}) {
  const handlers = {};
  const tabs = ids.map((id) => ({ dataset: { tab: id }, hidden: hidden.includes(id), closest: () => tabs.find((x) => x.dataset.tab === id) }));
  const tablist = {
    addEventListener: (type, fn) => { handlers[type] = fn; },
    querySelectorAll: () => tabs,
  };
  const press = (key, from) => {
    globalThis.document = { activeElement: from };
    let prevented = false;
    handlers.keydown({ key, preventDefault: () => { prevented = true; } });
    return prevented;
  };
  return { tablist, tabs, press, click: (tab) => handlers.click({ target: tab }) };
}

test("bindTabs: setas, Home e End trocam de aba pelo teclado e ignoram abas escondidas", () => {
  const f = fakeTabs(["a", "b", "c", "d"], { hidden: ["c"] });
  const picked = [];
  bindTabs(f.tablist, (id, byKeyboard) => picked.push([id, byKeyboard]));
  assert.equal(f.press("ArrowRight", f.tabs[0]), true);
  assert.equal(f.press("ArrowRight", f.tabs[1]), true);   // pula a escondida (c)
  assert.equal(f.press("ArrowRight", f.tabs[3]), true);   // dá a volta
  assert.equal(f.press("End", f.tabs[0]), true);
  assert.equal(f.press("Home", f.tabs[3]), true);
  assert.deepEqual(picked, [["b", true], ["d", true], ["a", true], ["d", true], ["a", true]]);
  assert.equal(f.press("ArrowDown", f.tabs[0]), false);   // horizontal: cima/baixo não navegam
  assert.equal(f.press("ArrowRight", { dataset: {} }), false);  // foco fora das abas
  assert.equal(picked.length, 5);
});

test("bindTabs vertical usa cima/baixo e o clique escolhe sem teclado", () => {
  const f = fakeTabs(["a", "b", "c"]);
  const picked = [];
  bindTabs(f.tablist, (id, byKeyboard) => picked.push([id, byKeyboard]), { vertical: true });
  f.press("ArrowDown", f.tabs[0]);
  f.press("ArrowRight", f.tabs[0]);
  f.click(f.tabs[2]);
  assert.deepEqual(picked, [["b", true], ["c", false]]);
});
