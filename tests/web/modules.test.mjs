// tests/web/modules.test.mjs — liga todos os módulos sem navegador: um nome importado que não existe falha aqui
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

globalThis.document = { querySelector: () => null, querySelectorAll: () => [], addEventListener() {} };
vm.runInThisContext(readFileSync(new URL("../../lmu_setup_coach/web/strings.js", import.meta.url), "utf8"));

test("todos os módulos se ligam", async () => {
  const main = await import("../../lmu_setup_coach/web/js/main.js");
  assert.equal(typeof main.init, "function");
});

// Um nome de outro módulo usado sem import só quebraria na hora do clique (ReferenceError): confere no texto.
import { readdirSync } from "node:fs";

const JS = new URL("../../lmu_setup_coach/web/js/", import.meta.url);

function modules(dir = JS, prefix = "") {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory()
    ? modules(new URL(`${e.name}/`, dir), `${prefix}${e.name}/`)
    : e.name.endsWith(".js") ? [[`${prefix}${e.name}`, readFileSync(new URL(e.name, dir), "utf8")]] : []));
}

// Tira comentários e o texto das strings (fica o código, inclusive o de dentro de ${...}).
function codeOnly(src) {
  let out = "";
  const stack = [];
  let i = 0;
  let inTpl = false;
  while (i < src.length) {
    const c = src[i];
    if (inTpl) {
      if (c === "\\") { i += 2; continue; }
      if (c === "`") { inTpl = false; i += 1; out += " "; continue; }
      if (src.startsWith("${", i)) { stack.push(0); inTpl = false; i += 2; out += " "; continue; }
      i += 1;
      continue;
    }
    if (src.startsWith("//", i)) { const n = src.indexOf("\n", i); i = n < 0 ? src.length : n; continue; }
    if (src.startsWith("/*", i)) { i = src.indexOf("*/", i) + 2; continue; }
    if (c === '"' || c === "'") {
      i += 1;
      while (src[i] !== c) i += src[i] === "\\" ? 2 : 1;
      i += 1;
      out += '""';
      continue;
    }
    if (c === "/" && /[(,=:!&|?{};]\s*$/.test(out)) {  // literal de regex
      i += 1;
      while (src[i] !== "/") i += src[i] === "\\" ? 2 : 1;
      i += 1;
      out += '""';
      continue;
    }
    if (c === "`") { inTpl = true; i += 1; out += " "; continue; }
    if (c === "{" && stack.length) stack[stack.length - 1] += 1;
    if (c === "}" && stack.length) {
      if (stack[stack.length - 1] === 0) { stack.pop(); inTpl = true; i += 1; out += " "; continue; }
      stack[stack.length - 1] -= 1;
    }
    out += c;
    i += 1;
  }
  return out;
}

test("todo nome de outro módulo usado num módulo é importado", () => {
  const mods = modules();
  const owner = new Map();
  for (const [name, src] of mods) {
    for (const m of src.matchAll(/^export (?:async function|function|const|let) ([\w$]+)/gm)) owner.set(m[1], name);
  }
  const missing = [];
  for (const [name, src] of mods) {
    const imported = new Set([...src.matchAll(/^import \{([^}]*)\}/gm)].flatMap((m) => m[1].split(",").map((x) => x.trim())));
    const code = codeOnly(src.replace(/^import .*$/gm, ""));
    const local = new Set([...code.matchAll(/\b(?:const|let|var|function)\s+([\w$]+)/g)].map((m) => m[1]));
    const params = [...code.matchAll(/\bfunction\s*[\w$]*\s*\(([^()]*)\)|\(([^()]*)\)\s*=>|([\w$]+)\s*=>/g)];
    for (const m of params) for (const p of (m[1] ?? m[2] ?? m[3]).matchAll(/(?:^|,)\s*(?:\.\.\.)?([\w$]+)/g)) local.add(p[1]);
    for (const [n, from] of owner) {
      if (from === name || imported.has(n) || local.has(n)) continue;
      const esc = n.replace(/\$/g, "\\$");
      // não conta propriedade (obj.n), mas conta o espalhamento (...n)
      const re = new RegExp(`(?<![\\w$])(?<!(?:^|[^.])\\.)${esc}(?![\\w$])(?!\\s*:(?!:))`);
      if (re.test(code)) missing.push(`${name}: ${n} (de ${from})`);
    }
  }
  assert.deepEqual(missing, []);
});
