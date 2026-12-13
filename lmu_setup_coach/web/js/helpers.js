// Funções puras da página: sem DOM e sem T (textos ficam em strings.js).

// A lista vem da sessão mais recente para a mais antiga.
export function pickDefaultSession(sessions) {
  if (!sessions.length) return null;
  return sessions.find((s) => s.laps_valid > 0) ?? sessions[0];
}

function two(deg) {
  const r = Math.round(deg * 100) / 100;
  return Object.is(r, -0) || r === 0 ? "0.00" : r.toFixed(2);
}

export function balanceText(deg) {
  if (deg == null) return null;
  return `${two(deg)}°`;
}

export function zoneGap(deg, low, high) {
  if (deg == null || low == null || high == null) return null;
  if (deg >= low && deg <= high) return null;
  const dir = deg < low ? "below" : "above";
  const dist = dir === "below" ? low - deg : deg - high;
  const rounded = Math.round(dist * 100) / 100;
  return { dir, text: rounded === 0 ? "<0.01°" : `${rounded.toFixed(2)}°` };
}

export function cornerRefLabel(ref, phaseNames) {
  const m = /^(C\d+) (\S+)$/.exec(ref);
  if (!m || !Object.hasOwn(phaseNames, m[2])) return ref;
  return `${m[1]} ${phaseNames[m[2]].toLowerCase()}`;
}

// Pílula de conexão da barra superior: tom (cor do ponto), texto e se há ajuda a mostrar.
export function connectionView(status, t) {
  switch (status?.state) {
    case "sem_jogo": return { tone: "off", text: t.connNoGame, help: true };
    case "aguardando_carro": return { tone: "wait", text: t.connWaiting, help: false };
    case "gravando": return { tone: "rec", text: t.connRecording(status.current_lap, status.setup_label), help: false };
    default: return { tone: "idle", text: t.connStopped, help: false };
  }
}

// Botões de sugestão da barra: desligados sem volta válida ou com uma sugestão em andamento
// (um segundo pedido ao mesmo tempo sobrescreveria o primeiro). A dica explica o motivo ou dá o nome.
export function suggestButtonsState({ noLap, busy }, tips) {
  return { disabled: noLap || busy, tip: noLap ? tips.needLap : tips.name };
}

// Abas da coluna direita, na ordem em que aparecem. O Chat some da lista quando está na coluna fixa (tela larga).
export const TAB_IDS = ["curva", "sugestoes", "chat", "versoes"];

export function visibleTabs(wide) {
  return wide ? TAB_IDS.filter((id) => id !== "chat") : [...TAB_IDS];
}

export function resolveTab(tab, wide) {
  return visibleTabs(wide).includes(tab) ? tab : "curva";
}

// A linha "Analisando…" é da sessão que pediu a sugestão: em outra sessão ela não aparece.
// `suggesting` é a marca da corrida em andamento ({ sid }) ou null.
export function suggestingShown(suggesting, sessionId) {
  return suggesting != null && suggesting.sid === sessionId;
}

// Rótulos das abas: a de Curva leva o número da curva escolhida; Sugestões e Versões levam a contagem quando existe.
export function tabLabels({ corner, proposals, versions }, t) {
  return {
    curva: corner == null ? t.tabCorner : t.tabCornerN(corner),
    sugestoes: proposals == null ? t.tabSuggestions : t.tabSuggestionsN(proposals),
    chat: t.tabChat,
    versoes: versions == null ? t.tabVersions : t.tabVersionsN(versions),
  };
}
