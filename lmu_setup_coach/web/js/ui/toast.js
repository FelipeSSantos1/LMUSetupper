import { $, h, icon } from "../dom.js";

const MAX_TOASTS = 3;
const INFO_MS = 6000;

// Erro (padrão) fica até ser fechado; informação some sozinha. No máximo 3 na pilha: o mais antigo sai.
export function toast(message, opts = {}) {
  const info = opts.kind === "info";
  const stack = $("#toasts");
  const el = h("div", { class: `toast ${info ? "toast-info" : "toast-error"}`, role: info ? null : "alert" },
    icon(info ? "info" : "triangle-alert"),
    h("span", { class: "toast-text" }, message),
    ...(opts.action ? [h("button", { type: "button", class: "btn btn-secondary", onclick: async () => { try { await opts.action.run(); } catch (e) { toast(e.message); } finally { el.remove(); } } }, opts.action.label)] : []),
    h("button", { type: "button", class: "btn btn-ghost", "aria-label": T.close, onclick: () => el.remove() }, icon("x")));
  stack.append(el);
  while (stack.children.length > MAX_TOASTS) stack.firstElementChild.remove();
  if (info) setTimeout(() => el.remove(), INFO_MS);
}
