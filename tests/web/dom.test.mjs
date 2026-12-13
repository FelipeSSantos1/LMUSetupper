// tests/web/dom.test.mjs — h() não escreve class="null" quando a classe é nula/falsa
import { test } from "node:test";
import assert from "node:assert/strict";

globalThis.document = {
  createElement: () => ({ className: "", attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, addEventListener() {}, append() {} }),
};
const { h } = await import("../../lmu_setup_coach/web/js/dom.js");

test("h ignora class nula, indefinida ou falsa", () => {
  for (const v of [null, undefined, false, ""]) assert.equal(h("span", { class: v }).className, "");
  assert.equal(h("span", { class: "a b" }).className, "a b");
});
