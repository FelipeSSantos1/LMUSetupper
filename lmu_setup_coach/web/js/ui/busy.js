// Botão com ação em andamento: um segundo clique não dispara a ação de novo.
export async function withBusy(button, fn) {
  if (button.getAttribute("aria-busy") === "true") return undefined;
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  button.classList.add("is-busy");
  try {
    return await fn();
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    button.classList.remove("is-busy");
  }
}
