import { $ } from "../dom.js";

let toastTimer = null;

export function toast(message, info = false) {
  const el = $("#toast");
  el.textContent = message;
  el.className = info ? "info" : "";
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 6000);
}
