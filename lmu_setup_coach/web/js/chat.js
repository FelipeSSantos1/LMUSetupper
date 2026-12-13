import { $, h, icon } from "./dom.js";
import { parseMarkdown } from "./markdown.js";
import { fmtWhen } from "./format.js";
import { state } from "./state.js";
import { api, apiRetry } from "./api.js";
import { toast } from "./ui/toast.js";
import { confirmDialog } from "./ui/confirm.js";
import { loadLap } from "./sessions.js";
import { renderSuggestions } from "./suggestions.js";
import { setTab } from "./ui/tabs.js";
import { isWide } from "./viewport.js";
import { bindPopover } from "./ui/popover.js";

export function newChatState() {
  return { messages: [], archived: [], busy: false, startedAt: null, viewing: null, showArchived: false, draft: "", timer: null };
}

export function stopChatTimer(chat) {
  if (chat?.timer) { clearInterval(chat.timer); chat.timer = null; }
}

export function startChatTimer(chat) {
  stopChatTimer(chat);
  chat.timer = setInterval(() => {
    const el = $("#chat-secs");
    if (el && chat.startedAt) el.textContent = T.chatThinking(Math.floor((Date.now() - chat.startedAt) / 1000));
  }, 1000);
}

export function resetChat() {
  stopChatTimer(state.chat);
  state.chat = newChatState();
  renderChat();
}

export function applyChatPayload(chat, r) {
  chat.messages = r.messages;
  chat.archived = r.archived;
}

export async function loadChat() {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!sid || !chat || chat.busy) return;
  try {
    const r = await apiRetry("GET", `/api/sessions/${encodeURIComponent(sid)}/chat`);
    if (state.chat !== chat) return;  // o piloto trocou de sessão no meio
    applyChatPayload(chat, r);
    renderChat();
  } catch (e) {
    toast(e.message);
  }
}

export function chatActionCard(message, a) {
  const refused = a.status === "recusada";
  const done = a.status === "confirmada";
  const card = h("div", { class: `chat-action${refused ? " refused" : ""}${done ? " done" : ""}` });
  if (refused) {
    card.append(h("p", { class: "chat-action-state" }, icon("x"), h("span", {}, T.chatRefused(a.error ?? ""))));
    return card;
  }
  if (a.kind === "feeling") {
    const x = a.args;
    card.append(h("p", {}, h("strong", {}, T.chatActionFeeling(x.lap, x.corner, T.phase[x.phase]?.toLowerCase() ?? x.phase,
      T.chatFeelName[x.feeling] ?? x.feeling))));
  } else {
    const x = a.args;
    card.append(
      h("p", {}, h("strong", {}, T.proposalLine(x.label, x.old, x.new)), h("span", { class: "chip proposal-clicks mono" }, T.proposalClicks(x.delta))),
      x.reason ? h("p", { class: "muted" }, x.reason) : null);
  }
  card.append(done
    ? h("p", { class: "ok chat-action-state" }, icon("check"), h("span", {}, T.chatConfirmed))
    : h("button", {
      type: "button", class: "btn btn-primary", disabled: state.chat.busy || state.chat.viewing != null,
      onclick: (e) => { e.currentTarget.disabled = true; applyAction(message.id, a.id); },
    }, T.chatConfirm));
  return card;
}

// Blocos de parseMarkdown em elementos; só p, ul, ol, li, strong, em e code, sempre com texto (nunca HTML).
export function renderMarkdown(blocks) {
  const inline = (list) => list.map((x) => x.type === "b" ? h("strong", {}, x.text)
    : x.type === "i" ? h("em", {}, x.text) : x.type === "code" ? h("code", {}, x.text) : x.text);
  return blocks.map((b) => b.type === "p" ? h("p", {}, inline(b.inline))
    : h(b.type, {}, b.items.map((it) => h("li", {}, inline(it)))));
}

export function chatMessage(m, isLast) {
  const who = m.role === "user" ? T.chatYou : m.role === "assistant" ? T.chatAi : null;
  const body = m.role === "assistant" ? h("div", { class: "chat-text md" }, renderMarkdown(parseMarkdown(m.text))) : h("div", { class: "chat-text" }, m.text);
  const node = h("div", { class: `chat-msg ${m.role}` }, who ? h("span", { class: "chat-who" }, who) : null, body);
  for (const a of m.actions ?? []) node.append(chatActionCard(m, a));
  if (m.role === "error" && isLast && !state.chat.viewing) {
    node.append(h("div", {}, h("button", {
      type: "button", class: "btn", disabled: state.chat.busy, onclick: () => sendChat(true),
    }, T.chatRetry)));
  }
  return node;
}

// A caixa cresce com o texto; o teto de 5 linhas e a rolagem vêm do CSS (max-height).
export function growInput(input) {
  input.style.height = "auto";
  if (input.scrollHeight > 0) input.style.height = `${input.scrollHeight + (input.offsetHeight - input.clientHeight)}px`;
}

// Pergunta sugerida: entra na caixa e o foco vai para ela; quem envia é o piloto.
export function fillSuggestion(chat, text) {
  chat.draft = text;
  const input = $("#chat-input");
  if (!input) return;
  input.value = text;
  growInput(input);
  input.focus();
  input.setSelectionRange(text.length, text.length);
}

// Cabeçalho único (o menu liga seus ouvintes uma vez); cada render só atualiza o que está desabilitado.
let head = null;
function chatHead() {
  if (head) return head;
  const trigger = h("button", {
    id: "btn-chat-menu", type: "button", class: "btn btn-ghost", "aria-haspopup": "true", "aria-label": T.chatMenu, title: T.chatMenu,
  }, icon("ellipsis"));
  const close = () => { menu.hidden = true; trigger.setAttribute("aria-expanded", "false"); };
  const itemNew = h("button", { id: "btn-chat-new", type: "button", class: "menu-item", onclick: () => { close(); trigger.focus(); newChat(); } }, T.chatNew);
  const itemOld = h("button", {
    id: "btn-chat-archived", type: "button", class: "menu-item",
    onclick: () => { close(); const c = state.chat; if (c && !c.viewing) { c.showArchived = !c.showArchived; renderChat(); } trigger.focus(); },
  }, T.chatArchived);
  const menu = h("div", { class: "popover chat-menu", id: "chat-menu" }, itemNew, itemOld);
  bindPopover(trigger, menu);
  trigger.setAttribute("aria-controls", "chat-menu");
  head = { close, node: h("div", { class: "chat-head" }, h("h2", {}, T.chatTitle), h("div", { class: "chat-menu-wrap" }, trigger, menu)), itemNew, itemOld };
  return head;
}

export function closeChatMenu() { head?.close(); }

// Quando o painel ganha tamanho (troca de aba, mudança de coluna) a caixa recalcula a altura do rascunho.
let watched = false;
function watchChatSize(box) {
  if (watched || typeof ResizeObserver !== "function") return;
  watched = true;
  new ResizeObserver(() => { const f = $("#chat-input"); if (f) growInput(f); }).observe(box);
}

export function renderChat() {
  const box = $("#chat");
  const chat = state.chat;
  if (!chat || !state.sessionId) { closeChatMenu(); box.hidden = true; box.replaceChildren(); return; }
  watchChatSize(box);
  const hadFocus = document.activeElement?.id === "chat-input";
  box.hidden = false;
  const viewing = chat.viewing;
  const messages = viewing ? viewing.messages : chat.messages;
  const top = chatHead();
  top.itemNew.disabled = chat.busy || viewing != null || chat.messages.length === 0;
  top.itemOld.disabled = chat.busy || viewing != null;
  const parts = [top.node];
  if (viewing) {
    parts.push(h("div", { class: "chat-banner" }, h("span", {}, T.chatReadOnly),
      h("button", { type: "button", class: "btn btn-secondary", onclick: () => { chat.viewing = null; chat.showArchived = false; renderChat(); } }, T.chatBack)));
  }
  if (chat.showArchived && !viewing) {
    const rows = chat.archived.map((a) => h("div", { class: "chat-archive-row" },
      h("span", {}, T.chatArchivedLine(fmtWhen(a.started), a.count)),
      h("span", { class: "chat-archive-actions" },
        h("button", { type: "button", class: "btn btn-secondary", disabled: chat.busy, onclick: () => openArchived(a.id) }, T.chatOpen),
        h("button", { type: "button", class: "btn btn-danger", onclick: () => deleteArchived(a.id) }, T.chatDeleteForever))));
    parts.push(h("section", { class: "chat-archive" },
      h("div", { class: "chat-banner" }, h("strong", {}, T.chatArchived),
        h("button", { type: "button", class: "btn btn-secondary", onclick: () => { chat.showArchived = false; renderChat(); } }, T.chatBack)),
      rows.length ? rows : h("p", { class: "muted" }, T.chatArchivedNone)));
    box.replaceChildren(...parts);
    return;
  }
  const log = h("div", { class: "chat-log", id: "chat-log", "aria-live": "polite" });
  if (!messages.length && !chat.busy && !viewing) {
    log.append(h("p", { class: "muted" }, T.chatEmpty), h("div", { class: "chat-suggestions", role: "group", "aria-label": T.chatSuggestionsLabel },
      T.chatSuggestions.map((q) => h("button", { type: "button", class: "chip", onclick: () => fillSuggestion(chat, q) }, q))));
  }
  messages.forEach((m, i) => log.append(chatMessage(m, i === messages.length - 1)));
  if (chat.busy) {
    const secs = chat.startedAt ? Math.floor((Date.now() - chat.startedAt) / 1000) : 0;
    log.append(h("div", { class: "chat-msg assistant chat-thinking", role: "status" },
      h("span", { class: "chat-spinner", "aria-hidden": "true" }),
      h("span", { id: "chat-secs" }, T.chatThinking(secs))));
  }
  parts.push(log);
  if (!viewing) {
    const input = h("textarea", {
      id: "chat-input", rows: "2", maxlength: "4000", placeholder: T.chatPlaceholder, disabled: chat.busy,
      oninput: (e) => { chat.draft = e.target.value; growInput(e.target); },
      onkeydown: (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendChat(); }
      },
    });
    input.value = chat.draft;
    parts.push(h("div", { class: "chat-form" }, input,
      h("button", { id: "btn-chat-send", type: "button", class: "btn btn-primary", disabled: chat.busy, onclick: () => sendChat() },
        icon("send-horizontal"), T.chatSend)),
      h("p", { class: "origin" }, T.chatPrivacy));
  }
  box.replaceChildren(...parts);
  log.scrollTop = log.scrollHeight;
  const field = $("#chat-input");
  if (field) {
    growInput(field);
    if (hadFocus && !chat.busy) field.focus();
  }
}

export async function sendChat(retry = false) {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!sid || !chat || chat.busy) return;
  const text = retry ? null : chat.draft.trim();
  if (!retry && !text) return;
  chat.busy = true;
  chat.startedAt = Date.now();
  if (retry) chat.messages = chat.messages.filter((m) => m.role !== "error");
  else {
    chat.messages = [...chat.messages, { id: "pendente", role: "user", text, actions: [] }];
    chat.draft = "";
  }
  renderChat();
  startChatTimer(chat);
  const lap = state.virtual ? undefined : (state.detail?.lap ?? undefined);
  try {
    const body = retry ? { retry: true } : { text, lap };
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/chat`, body);
    if (state.chat !== chat) return;
    applyChatPayload(chat, r);
  } catch (e) {
    if (state.chat !== chat) return;
    toast(e.message);
    if (!retry && text && !chat.draft) chat.draft = text;  // a pergunta não foi enviada: volta para a caixa
    if (e.status === 409) await loadChatQuiet(chat, sid);
  } finally {
    stopChatTimer(chat);
    chat.busy = false;
    if (state.chat === chat) {
      renderChat();
      $("#chat-input")?.focus();
    }
  }
}

export async function loadChatQuiet(chat, sid) {
  try {
    applyChatPayload(chat, await api("GET", `/api/sessions/${encodeURIComponent(sid)}/chat`));
  } catch { /* o aviso já foi mostrado */ }
}

export async function applyAction(messageId, actionId) {
  const sid = state.sessionId;
  const chat = state.chat;
  try {
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/chat/actions/${encodeURIComponent(messageId)}/${encodeURIComponent(actionId)}/apply`, {});
    if (state.chat !== chat) return;
    for (const m of chat.messages) for (const a of m.actions ?? []) if (a.id === actionId) a.status = r.action.status;
    if (r.suggestion) {
      state.suggestion = r.suggestion;
      state.accept = new Set(r.suggestion.proposals.map((p) => p.index));
      state.saved = null;
      state.saveError = null;
      state.baseChoice = null;
      renderSuggestions();
      if (isWide()) setTab("sugestoes");
      else toast(T.suggestionUpdated, { kind: "info", action: { label: T.view, run: () => setTab("sugestoes") } });
    }
    if (r.feelings) await loadLap(++state.seq);  // a sensação confirmada aparece no painel e no mapa
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

export async function newChat() {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!(await confirmDialog(T.chatNewConfirm, T.chatNew))) return;
  if (state.chat !== chat) return;
  try {
    const r = await api("POST", `/api/sessions/${encodeURIComponent(sid)}/chat/new`, {});
    if (state.chat !== chat) return;
    applyChatPayload(chat, r);
    chat.viewing = null;
    chat.showArchived = false;
    chat.draft = "";
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) { renderChat(); $("#chat-input")?.focus(); }
}

export async function openArchived(id) {
  const sid = state.sessionId;
  const chat = state.chat;
  try {
    const r = await api("GET", `/api/sessions/${encodeURIComponent(sid)}/chat/archive/${encodeURIComponent(id)}`);
    if (state.chat !== chat) return;
    chat.viewing = { id: r.id, messages: r.messages };
    chat.showArchived = false;
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

export async function deleteArchived(id) {
  const sid = state.sessionId;
  const chat = state.chat;
  if (!(await confirmDialog(T.chatDeleteConfirm, T.chatDeleteForever, { danger: true }))) return;
  if (state.chat !== chat) return;
  try {
    const r = await api("DELETE", `/api/sessions/${encodeURIComponent(sid)}/chat/archive/${encodeURIComponent(id)}`, {});
    if (state.chat !== chat) return;
    chat.archived = r.archived;
    if (chat.viewing?.id === id) chat.viewing = null;
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}
