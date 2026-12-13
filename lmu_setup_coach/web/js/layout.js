import { $ } from "./dom.js";
import { state } from "./state.js";
import { setTab } from "./ui/tabs.js";
import { isWide } from "./viewport.js";

export { isWide };

// Põe o painel do Chat na coluna fixa (>= 1700 px) ou entre as abas; é o mesmo nó, então o texto digitado e a conversa ficam.
function placeChat() {
  const panel = $("#panel-chat");
  if (isWide()) {
    $("#chat-col").append(panel);
    panel.setAttribute("role", "region");
    panel.setAttribute("aria-label", T.tabChat);
    panel.removeAttribute("aria-labelledby");
  } else {
    $("#panel-versoes").before(panel);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", "tab-chat");
    panel.removeAttribute("aria-label");
  }
}

// Texto do botão do menu de voltas (abaixo de 1100 px): a volta aberta.
export function renderLapPicker(text) {
  $("#lap-picker-text").textContent = text;
}

let closeMenu = () => {};
export function closeLapMenu() { closeMenu(); }

export function setupLayout() {
  let wide = null;
  const apply = () => {
    if (wide === isWide()) return;
    wide = isWide();
    placeChat();
    setTab(state.tab);
  };
  apply();
  matchMedia("(min-width: 1700px)").addEventListener("change", apply);
  window.addEventListener("resize", apply);  // redundância: nem todo ambiente dispara o "change" ao redimensionar
}

// Abaixo de 1100 px a lista de voltas vira um menu aberto pelo botão no topo do mapa.
export function setupLapPicker() {
  const btn = $("#lap-picker");
  const panel = $("#left");
  const setOpen = (open) => {
    panel.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
  };
  btn.setAttribute("aria-controls", "left");
  btn.setAttribute("aria-expanded", "false");
  btn.addEventListener("click", () => setOpen(!panel.classList.contains("open")));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && panel.classList.contains("open")) { setOpen(false); btn.focus(); }
  });
  document.addEventListener("click", (e) => {
    if (panel.classList.contains("open") && !panel.contains(e.target) && !btn.contains(e.target)) setOpen(false);
  });
  closeMenu = () => setOpen(false);
  // ao sair da faixa < 1100 px a lista volta a ser coluna: o estado "aberto" não pode sobrar
  const narrow = matchMedia("(max-width: 1099.98px)");
  const leave = () => { if (!narrow.matches) setOpen(false); };
  narrow.addEventListener("change", leave);
  window.addEventListener("resize", leave);
}
