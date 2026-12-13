import { $, h, icon } from "../dom.js";

const MAX_TOASTS = 3;
const INFO_MS = 6000;

// Saída com fade (--dur); com prefers-reduced-motion some na hora.
function dismiss(el) {
  if (!el.isConnected || el.classList.contains("leaving")) return;
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { el.remove(); return; }
  el.classList.add("leaving");
  el.addEventListener("animationend", () => el.remove(), { once: true });
  setTimeout(() => el.remove(), 400);
}

// Erro (padrão) fica até ser fechado; informação some sozinha. No máximo 3 na pilha: o mais antigo sai.
export function toast(message, opts = {}) {
  const info = opts.kind === "info";
  const stack = $("#toasts");
  const el = h("div", { class: `toast ${info ? "toast-info" : "toast-error"}`, role: info ? null : "alert" },
    icon(info ? "info" : "triangle-alert"),
    h("span", { class: "toast-text" }, message),
    ...(opts.action ? [h("button", { type: "button", class: "btn btn-secondary", onclick: async (e) => { e.currentTarget.disabled = true; try { await opts.action.run(); } catch (err) { toast(err.message); } finally { dismiss(el); } } }, opts.action.label)] : []),
    h("button", { type: "button", class: "btn btn-ghost", "aria-label": T.close, onclick: () => dismiss(el) }, icon("x")));
  stack.append(el);
  while (stack.children.length > MAX_TOASTS) stack.firstElementChild.remove();
  if (info) setTimeout(() => dismiss(el), INFO_MS);
}
