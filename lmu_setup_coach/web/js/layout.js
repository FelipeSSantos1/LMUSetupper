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

// Mover o painel do Chat entre a aba e a coluna solta o foco e zera a rolagem: guarda os dois e devolve depois.
export function captureChatView() {
  const active = document.activeElement;
  const log = $("#chat-log");
  return {
    scroll: log ? log.scrollTop : null,
    atBottom: log ? log.scrollHeight - log.scrollTop - log.clientHeight < 2 : true,
    input: active?.id === "chat-input" ? { start: active.selectionStart, end: active.selectionEnd } : null,
    tab: active?.id === "tab-chat",
  };
}

export function restoreChatView(view) {
  const log = $("#chat-log");
  if (log && view.scroll != null) log.scrollTop = view.atBottom ? log.scrollHeight : view.scroll;
  const input = $("#chat-input");
  if (view.input && input && !$("#panel-chat").hidden && !input.disabled) {
    input.focus();
    if (view.input.start != null) input.setSelectionRange(view.input.start, view.input.end);
  } else if (view.tab && $("#tab-chat").hidden) {
    $(`#tab-${state.tab}`).focus();  // a aba Chat sumiu (coluna fixa): o foco vai para a aba que ficou
  }
}

export function setupLayout() {
  let wide = null;
  const apply = () => {
    if (wide === isWide()) return;
    wide = isWide();
    const view = captureChatView();
    placeChat();
    // quem estava digitando no Chat e vê a coluna virar aba continua no Chat
    setTab(view.input && !wide ? "chat" : state.tab);
    restoreChatView(view);
  };
  apply();
  matchMedia("(min-width: 1700px)").addEventListener("change", apply);
  window.addEventListener("resize", apply);  // redundância: nem todo ambiente dispara o "change" ao redimensionar
}

// Abaixo de 1100 px a lista de voltas vira um menu aberto pelo botão no topo do mapa.
export function setupLapPicker() {
  const btn = $("#lap-picker");
  const panel = $("#left");
  const narrow = matchMedia("(max-width: 1099.98px)");
  const setOpen = (open) => {
    const hadFocus = panel.contains(document.activeElement);
    panel.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
    if (open) {
      // foco para dentro da lista: a volta aberta, senão a primeira linha, senão o cartão da volta virtual
      (panel.querySelector('.lap-row[aria-selected="true"]') ?? panel.querySelector(".lap-row, .virtual-card:not(:disabled)"))?.focus();
    } else if (hadFocus && narrow.matches) {
      btn.focus();  // #left vira display:none: o foco não pode cair no body
    }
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
  const leave = () => { if (!narrow.matches) setOpen(false); };
  narrow.addEventListener("change", leave);
  window.addEventListener("resize", leave);
}
