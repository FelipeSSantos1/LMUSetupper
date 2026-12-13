// Painel preso a um botão: clicar abre/fecha; Esc fecha e devolve o foco ao botão; clique fora só fecha (o foco fica onde o clique o pôs).
export function bindPopover(trigger, panel) {
  trigger.setAttribute("aria-expanded", "false");
  panel.hidden = true;
  const setOpen = (open) => {
    panel.hidden = !open;
    trigger.setAttribute("aria-expanded", String(open));
  };
  const closeAndFocus = () => { setOpen(false); trigger.focus(); };
  trigger.addEventListener("click", () => setOpen(panel.hidden));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden) closeAndFocus();
  });
  document.addEventListener("click", (e) => {
    if (!panel.hidden && !panel.contains(e.target) && !trigger.contains(e.target)) setOpen(false);
  });
}
