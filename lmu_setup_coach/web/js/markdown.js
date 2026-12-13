// Markdown mínimo e seguro para as respostas da IA. Puro: sem DOM, sem textos da interface.
// Só parágrafos, listas, negrito, itálico e código; todo o resto (HTML, links, títulos) fica como texto literal.

const BULLET = /^\s*[-*]\s+(.*)$/;
const ORDERED = /^\s*\d+[.)]\s+(.*)$/;

const isWordChar = (c) => c != null && /[\p{L}\p{N}]/u.test(c);

export function parseInline(src) {
  const out = [];
  let buf = "";
  const flush = () => { if (buf) { out.push({ type: "text", text: buf }); buf = ""; } };
  let i = 0;
  while (i < src.length) {
    const c = src[i];
    if (c === "`") {
      const j = src.indexOf("`", i + 1);
      if (j > i + 1) { flush(); out.push({ type: "code", text: src.slice(i + 1, j) }); i = j + 1; continue; }
    } else if (c === "*" && src[i + 1] === "*" && src[i + 2] != null && !/\s/.test(src[i + 2])) {
      let j = src.indexOf("**", i + 2);
      while (j > 0 && /\s/.test(src[j - 1])) j = src.indexOf("**", j + 1);
      if (j > i + 2) { flush(); out.push({ type: "b", text: src.slice(i + 2, j) }); i = j + 2; continue; }
    } else if ((c === "_" || c === "*") && src[i + 1] !== c && src[i + 1] != null && !/\s/.test(src[i + 1])
      && !(c === "_" && isWordChar(src[i - 1]))) {
      let j = src.indexOf(c, i + 1);
      while (j > 0 && (/\s/.test(src[j - 1]) || (c === "_" && isWordChar(src[j + 1])))) j = src.indexOf(c, j + 1);
      if (j > i + 1) { flush(); out.push({ type: "i", text: src.slice(i + 1, j) }); i = j + 1; continue; }
    }
    buf += c;
    i++;
  }
  flush();
  return out;
}

export function parseMarkdown(text) {
  const blocks = [];
  let para = [];
  let list = null;
  const endPara = () => {
    if (para.length) blocks.push({ type: "p", inline: parseInline(para.join("\n")) });
    para = [];
  };
  const endList = () => { if (list) blocks.push(list); list = null; };
  for (const raw of String(text ?? "").replace(/\r\n?/g, "\n").split("\n")) {
    const ul = BULLET.exec(raw);
    const ol = ul ? null : ORDERED.exec(raw);
    const item = ul ?? ol;
    if (item) {
      endPara();
      const type = ul ? "ul" : "ol";
      if (list && list.type !== type) endList();
      list ??= { type, items: [] };
      list.items.push(parseInline(item[1]));
    } else if (!raw.trim()) {
      endPara();
      endList();
    } else {
      endList();
      para.push(raw.trim());
    }
  }
  endPara();
  endList();
  return blocks;
}
