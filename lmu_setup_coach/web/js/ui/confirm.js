import { $ } from "../dom.js";

// { danger: true } para confirmar algo que não tem volta (o botão OK vira .btn-danger).
export function confirmDialog(message, okLabel, { danger = false } = {}) {
  const dialog = $("#confirm-dialog");
  $("#confirm-text").textContent = message;
  $("#confirm-ok").textContent = okLabel;
  $("#confirm-ok").classList.toggle("btn-danger", danger);
  $("#confirm-ok").classList.toggle("btn-primary", !danger);
  return new Promise((resolve) => {
    let result = false;
    const ok = () => { result = true; dialog.close(); };
    const cancel = () => dialog.close();
    $("#confirm-ok").addEventListener("click", ok, { once: true });
    $("#confirm-cancel").addEventListener("click", cancel, { once: true });
    dialog.addEventListener("close", () => {
      $("#confirm-ok").removeEventListener("click", ok);
      $("#confirm-cancel").removeEventListener("click", cancel);
      resolve(result);
    }, { once: true });
    dialog.showModal();
    $("#confirm-cancel").focus();
  });
}
