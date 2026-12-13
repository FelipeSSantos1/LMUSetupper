import { $, h } from "./dom.js";
import { fmtWhen } from "./format.js";
import { state } from "./state.js";
import { api, apiRetry } from "./api.js";
import { toast } from "./ui/toast.js";
import { confirmDialog } from "./ui/confirm.js";
import { loadLap } from "./sessions.js";
import { renderSuggestions } from "./suggestions.js";
import { setTab } from "./ui/tabs.js";
import { isWide } from "./viewport.js";

export function newChatState() {
  return { messages: [], archived: [], busy: false, startedAt: null, viewing: null, draft: "", timer: null };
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
    card.append(h("p", {}, T.chatRefused(a.error ?? "")));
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
    ? h("p", { class: "ok" }, T.chatConfirmed)
    : h("button", {
      type: "button", disabled: state.chat.busy || state.chat.viewing != null,
      onclick: (e) => { e.currentTarget.disabled = true; applyAction(message.id, a.id); },
    }, T.chatConfirm));
  return card;
}

export function chatMessage(m, isLast) {
  const who = m.role === "user" ? T.chatYou : m.role === "assistant" ? T.chatAi : null;
  const node = h("div", { class: `chat-msg ${m.role}` }, who ? h("span", { class: "chat-who" }, who) : null, m.text);
  for (const a of m.actions ?? []) node.append(chatActionCard(m, a));
  if (m.role === "error" && isLast && !state.chat.viewing) {
    node.append(h("div", {}, h("button", {
      type: "button", disabled: state.chat.busy, onclick: () => sendChat(true),
    }, T.chatRetry)));
  }
  return node;
}

export function renderChat() {
  const box = $("#chat");
  const chat = state.chat;
  if (!chat || !state.sessionId) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  const viewing = chat.viewing;
  const messages = viewing ? viewing.messages : chat.messages;
  const parts = [h("div", { class: "chat-head" },
    h("h2", {}, T.chatTitle),
    h("button", {
      id: "btn-chat-new", type: "button", onclick: newChat,
      disabled: chat.busy || viewing != null || chat.messages.length === 0,
    }, T.chatNew))];
  if (viewing) {
    parts.push(h("p", { class: "muted" }, T.chatReadOnly),
      h("button", { type: "button", onclick: () => { chat.viewing = null; renderChat(); } }, T.chatBack));
  }
  const log = h("div", { class: "chat-log", id: "chat-log", "aria-live": "polite" });
  if (!messages.length && !chat.busy) log.append(h("p", { class: "muted" }, T.chatEmpty));
  messages.forEach((m, i) => log.append(chatMessage(m, i === messages.length - 1)));
  if (chat.busy) {
    const secs = chat.startedAt ? Math.floor((Date.now() - chat.startedAt) / 1000) : 0;
    log.append(h("div", { class: "chat-thinking", role: "status" },
      h("span", { class: "chat-spinner", "aria-hidden": "true" }),
      h("span", { id: "chat-secs" }, T.chatThinking(secs))));
  }
  parts.push(log);
  if (!viewing) {
    const input = h("textarea", {
      id: "chat-input", rows: "2", maxlength: "4000", placeholder: T.chatPlaceholder, disabled: chat.busy,
      oninput: (e) => { chat.draft = e.target.value; },
      onkeydown: (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendChat(); }
      },
    });
    input.value = chat.draft;
    parts.push(h("div", { class: "chat-form" }, input,
      h("button", { id: "btn-chat-send", type: "button", disabled: chat.busy, onclick: () => sendChat() }, T.chatSend)),
      h("p", { class: "origin" }, T.chatPrivacy));
  }
  const rows = chat.archived.map((a) => h("div", { class: "chat-archive-row" },
    h("span", {}, T.chatArchivedLine(fmtWhen(a.started), a.count)),
    h("span", {},
      h("button", { type: "button", disabled: chat.busy, onclick: () => openArchived(a.id) }, T.chatOpen), " ",
      h("button", { type: "button", onclick: () => deleteArchived(a.id) }, T.chatDeleteForever))));
  parts.push(h("details", {}, h("summary", {}, T.chatArchived),
    rows.length ? rows : h("p", { class: "muted" }, T.chatArchivedNone)));
  box.replaceChildren(...parts);
  log.scrollTop = log.scrollHeight;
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
    chat.draft = "";
  } catch (e) {
    toast(e.message);
  }
  if (state.chat === chat) renderChat();
}

export async function openArchived(id) {
  const sid = state.sessionId;
  const chat = state.chat;
  try {
    const r = await api("GET", `/api/sessions/${encodeURIComponent(sid)}/chat/archive/${encodeURIComponent(id)}`);
    if (state.chat !== chat) return;
    chat.viewing = { id: r.id, messages: r.messages };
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
