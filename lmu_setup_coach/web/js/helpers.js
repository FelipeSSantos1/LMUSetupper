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

// Lista de voltas: só as válidas entram nos grupos (um por setup, na ordem da primeira aparição); as outras vão para `hidden`.
// `best` é a volta válida de menor tempo (empate: a de menor número); `delta` e `ratio` são em relação a ela.
export function groupLaps(laps) {
  const valid = laps.filter((l) => l.valid);
  const hidden = laps.filter((l) => !l.valid);
  let best = null;
  for (const l of valid) {
    if (l.lap_time == null) continue;
    if (best === null || l.lap_time < best.lap_time || (l.lap_time === best.lap_time && l.lap < best.lap)) best = l;
  }
  const deltas = valid.filter((l) => l.lap_time != null && best).map((l) => l.lap_time - best.lap_time);
  const worst = deltas.length ? Math.max(...deltas) : 0;
  const groups = [];
  const byId = new Map();
  for (const l of valid) {
    const id = l.setup_id ?? null;
    if (!byId.has(id)) {
      const g = { setupId: id, label: id == null ? null : (l.setup_label ?? null), laps: [] };
      byId.set(id, g);
      groups.push(g);
    }
    const timed = l.lap_time != null;
    const delta = timed ? l.lap_time - best.lap_time : null;
    byId.get(id).laps.push({
      lap: l.lap, lapTime: l.lap_time, delta,
      ratio: timed ? (worst > 0 ? delta / worst : 0) : null,
      best: best !== null && l.lap === best.lap,
    });
  }
  for (const g of groups) g.laps.sort((a, b) => a.lap - b.lap);
  return { best: best ? best.lap : null, groups, hidden };
}

// Título da volta aberta (cabeçalho do mapa e botão do menu de voltas). `t.fmtTime` formata o tempo.
export function lapTitle(detail, best, t) {
  if (!detail) return { text: t.noLapTitle, best: false };
  if (detail.virtual) return { text: t.summaryVirtual(detail.laps.length), best: false };
  return { text: t.summaryLap(detail.lap, t.fmtTime(detail.lap_time)), best: detail.lap === best };
}

// Itens do menu de sessões, na ordem recebida (mais recente primeiro); os textos entram na tela.
export function sessionMenuItems(sessions, currentId) {
  return sessions.map((s) => ({
    id: s.id,
    track: s.track ?? null,
    car: s.car ?? null,
    started: s.started ?? null,
    setups: (s.setup_laps ?? []).map((x) => x.label ?? null),
    valid: s.laps_valid,
    total: s.laps_total,
    current: s.id === currentId,
    empty: s.laps_valid === 0,
  }));
}
