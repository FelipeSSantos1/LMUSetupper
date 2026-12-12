import { $ } from "../dom.js";

export function confirmDialog(message, okLabel) {
  const dialog = $("#confirm-dialog");
  $("#confirm-text").textContent = message;
  $("#confirm-ok").textContent = okLabel;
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
