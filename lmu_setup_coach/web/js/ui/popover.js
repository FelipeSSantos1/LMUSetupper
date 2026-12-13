// Painel preso a um botão: clicar abre/fecha; Esc fecha e devolve o foco ao botão; clique fora só fecha (o foco fica onde o clique o pôs).
// Com `trap` (painel tipo diálogo): ao abrir o foco vai ao primeiro controle de dentro e Tab fica preso no painel.
// Devolve a função que fecha: fecha e devolve o foco ao botão (para os botões de dentro do painel).
const FOCUSABLE = "button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex='-1'])";

export function bindPopover(trigger, panel, { trap = false } = {}) {
  trigger.setAttribute("aria-expanded", "false");
  panel.hidden = true;
  const inside = () => [...panel.querySelectorAll(FOCUSABLE)].filter((el) => !el.hidden);
  const setOpen = (open) => {
    panel.hidden = !open;
    trigger.setAttribute("aria-expanded", String(open));
    if (open && trap) inside()[0]?.focus();
  };
  const closeAndFocus = () => { setOpen(false); trigger.focus(); };
  trigger.addEventListener("click", () => setOpen(panel.hidden));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden) closeAndFocus();
  });
  if (trap) {
    panel.addEventListener("keydown", (e) => {
      if (e.key !== "Tab") return;
      const els = inside();
      if (!els.length) return;
      const first = els[0], last = els[els.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    });
  }
  document.addEventListener("click", (e) => {
    if (!panel.hidden && !panel.contains(e.target) && !trigger.contains(e.target)) setOpen(false);
  });
  return closeAndFocus;
}
