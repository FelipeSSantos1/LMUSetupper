import { test } from "node:test";
import assert from "node:assert/strict";
import { parseMarkdown } from "../../lmu_setup_coach/web/js/markdown.js";

test("negrito, itálico e código", () => {
  assert.deepEqual(parseMarkdown("a **b** _c_ `d`"), [{ type: "p", inline: [
    { type: "text", text: "a " }, { type: "b", text: "b" }, { type: "text", text: " " },
    { type: "i", text: "c" }, { type: "text", text: " " }, { type: "code", text: "d" }] }]);
});
test("listas", () => {
  assert.deepEqual(parseMarkdown("- um\n- dois").map((b) => b.type), ["ul"]);
  assert.equal(parseMarkdown("1. um\n2. dois")[0].type, "ol");
  assert.equal(parseMarkdown("- um\n- dois")[0].items.length, 2);
});
test("parágrafos separados por linha em branco", () => assert.equal(parseMarkdown("a\n\nb").length, 2));
test("HTML vira texto literal", () => {
  const out = JSON.stringify(parseMarkdown('<img src=x onerror="alert(1)"> <script>x</script>'));
  assert.ok(out.includes("<img") && out.includes("<script>"));
  assert.ok(!/"type":"(?!text|b|i|code|p|ul|ol)/.test(out));
});
test("marcação sem par fica literal", () => {
  assert.deepEqual(parseMarkdown("**sem fim"), [{ type: "p", inline: [{ type: "text", text: "**sem fim" }] }]);
  assert.deepEqual(parseMarkdown("a `b"), [{ type: "p", inline: [{ type: "text", text: "a `b" }] }]);
});
test("link não vira link", () => {
  assert.ok(JSON.stringify(parseMarkdown("[x](javascript:alert(1))")).includes("javascript:"));
});
test("texto vazio e só espaços não geram blocos", () => {
  assert.deepEqual(parseMarkdown(""), []);
  assert.deepEqual(parseMarkdown("  \n\n "), []);
});
test("marcação sem par não quebra o resto", () => {
  const b = parseMarkdown("**sem fim e **ok** depois");
  assert.equal(b.length, 1);
  assert.ok(b[0].inline.length >= 1);
});
test("quebra simples de linha dentro do parágrafo vira espaço de linha", () => {
  const b = parseMarkdown("a\nb");
  assert.equal(b.length, 1);
  assert.equal(b[0].inline.map((x) => x.text).join(""), "a\nb");
});
test("underscore dentro de palavra não vira itálico", () => {
  assert.deepEqual(parseMarkdown("snake_case_name"), [{ type: "p", inline: [{ type: "text", text: "snake_case_name" }] }]);
});
test("marcador seguido de espaço fica literal", () => {
  assert.deepEqual(parseMarkdown("** x**"), [{ type: "p", inline: [{ type: "text", text: "** x**" }] }]);
});
test("aninhado não aninha: o interior fica como texto", () => {
  assert.deepEqual(parseMarkdown("**a _b_ c**"), [{ type: "p", inline: [{ type: "b", text: "a _b_ c" }] }]);
  assert.deepEqual(parseMarkdown("_a **b** c_"), [{ type: "p", inline: [{ type: "i", text: "a **b** c" }] }]);
});
test("marcação sem par e o resto da frase ficam literais, na ordem", () => {
  assert.deepEqual(parseMarkdown("**sem fim e `ok` depois"), [{ type: "p", inline: [
    { type: "text", text: "**sem fim e " }, { type: "code", text: "ok" }, { type: "text", text: " depois" }] }]);
});
