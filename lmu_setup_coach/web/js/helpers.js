// Funções puras da página: sem DOM e sem T (textos ficam em strings.js).

// A lista vem da sessão mais recente para a mais antiga.
export function pickDefaultSession(sessions) {
  if (!sessions.length) return null;
  return sessions.find((s) => s.laps_valid > 0) ?? sessions[0];
}

// Sessão mais recente, diferente da atual, com ao menos uma volta válida (lista: mais recente primeiro).
export function lastValidSession(sessions, currentId) {
  return sessions.find((s) => s.id !== currentId && s.laps_valid > 0)?.id ?? null;
}

// Qual estado vazio a área do mapa mostra: sem sessões, sessão sem volta válida, ou nenhum.
export function mapEmptyKind({ sessionsEmpty, overview }) {
  if (sessionsEmpty && !overview) return "noSessions";
  if (overview && !overview.laps.some((l) => l.valid)) return "noValid";
  return null;
}

// O que a carga em andamento mostra: a barra fina e, sem nada a mostrar ainda, os esqueletos (nunca por cima de conteúdo).
export function loadingView({ loading, overview }) {
  if (!loading) return { bar: null, skeletonLaps: false, skeletonMap: false };
  const empty = !overview;
  return { bar: loading.scope, skeletonLaps: empty, skeletonMap: empty };
}

function two(deg) {
  const r = Math.round(deg * 100) / 100;
  return Object.is(r, -0) || r === 0 ? "0.00" : r.toFixed(2);
}

export function balanceText(deg) {
  if (deg == null) return null;
  return `${two(deg)}°`;
}

// Texto da régua para leitor de tela: fase, valor, lado e relação com a zona ("Meio −0.03°, oversteer, 0.06° abaixo da zona").
export function rulerAriaLabel(phaseLabel, deg, side, gap, t) {
  const value = deg == null ? t.none : balanceText(deg).replace("-", "−");
  const parts = [`${phaseLabel} ${value}`];
  if (deg != null && side) parts.push(t.side[side]);
  if (gap) parts.push(t.zoneGap(gap.dir, gap.text));
  return parts.join(", ");
}

// Plano de desenho dos marcadores: os focáveis ficam sempre na ordem das curvas (ordem do Tab) e o selecionado ganha
// um item de sobreposição (halo, anel e cópia do corpo) numa camada de cima, sem foco e escondida do leitor de tela.
export function markerPlan(markers, selected) {
  return { focusable: markers, overlay: markers.find((m) => m.n === selected) ?? null };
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

// Sessão que o gravador está escrevendo agora (essa não pode ser excluída).
export function recordingSessionId(status) {
  return status?.state === "gravando" ? (status.session_id ?? null) : null;
}

// Itens do menu de sessões, na ordem recebida (mais recente primeiro); os textos entram na tela.
export function sessionMenuItems(sessions, currentId, recordingId = null) {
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
    deletable: s.id !== recordingId,
  }));
}

// Contagem de curvas por pior lado (`worst` devolve understeer, oversteer, neutro ou none).
export function sideCounts(corners, worst) {
  const n = { understeer: 0, neutro: 0, oversteer: 0, none: 0 };
  for (const c of corners) n[worst(c)] += 1;
  return n;
}

// Dica/rótulo do marcador: "Curva 5 · entrada neutro · meio neutro · saída oversteer"; sem zona: "Curva 5 · sem zona".
export function cornerTooltip(n, phases, t) {
  const names = ["entrada", "meio", "saida"];
  if (names.some((k) => phases[k]?.side == null)) return `${t.corner(n)} · ${t.noZone}`;
  const parts = names.map((k) => `${t.phase[k].toLowerCase()} ${t.sideWord[phases[k].side]}`);
  return `${t.corner(n)} · ${parts.join(" · ")}`;
}

// Escala da régua de balanço: cobre o zero, a zona e os valores, com folga de 25% e faixa mínima de 2°.
export function rulerScale(values, zone) {
  const nums = [0, ...values.filter((v) => v != null)];
  if (zone && zone.low != null && zone.high != null) nums.push(zone.low, zone.high);
  const lo = Math.min(...nums), hi = Math.max(...nums);
  const pad = (hi - lo) * 0.25;
  let min = lo - pad, max = hi + pad;
  if (max - min < 2) {
    const mid = (min + max) / 2;
    min = mid - 1; max = mid + 1;
  }
  return { min, max };
}

// Posição (0 a 100, presa) de um valor na escala.
export function rulerPct(v, scale) {
  const p = ((v - scale.min) / (scale.max - scale.min)) * 100;
  return Math.min(100, Math.max(0, p));
}

// Enquadramento do SVG: caixa do traçado + marcadores (com o anel de seleção) + folga.
export function mapViewBox(points, markers, { ring, pad }) {
  const xs = [...points.map((p) => p[0])], ys = [...points.map((p) => p[1])];
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  for (const m of markers) {
    x0 = Math.min(x0, m.x - ring); x1 = Math.max(x1, m.x + ring);
    y0 = Math.min(y0, m.y - ring); y1 = Math.max(y1, m.y + ring);
  }
  return { x: x0 - pad, y: y0 - pad, w: x1 - x0 + 2 * pad, h: y1 - y0 + 2 * pad };
}

// Rodapé fixo da aba Sugestões. `text` é o número de mudanças marcadas (a página monta o rótulo);
// `savedName` só existe quando a sugestão ATUAL foi salva (uma nova sugestão zera `saved`).
export function saveFooterState({ hasProposals, accepted, saved, saving }) {
  return {
    show: !!hasProposals,
    disabled: accepted === 0 || !!saving || saved != null,
    text: accepted,
    savedName: saved ? saved.name : null,
  };
}

// O rodapé mostra "Salvando…" só quando a sugestão em salvamento (`savingFor`) é a que está na tela.
export function savingShown(savingFor, shown) {
  return savingFor != null && savingFor === shown;
}

// Cartões da curva só têm botões de sensação numa volta real; a virtual (média das melhores) é só leitura.
export function cardHasFeelingButtons(detail) {
  return !!detail && !detail.virtual;
}

// Estado dos dois botões de sugestão da sessão aberta. `inFlight` é um Map sessão -> modo ("regras" | "ia")
// com os pedidos ainda rodando: só o pedido DESTA sessão deixa os botões ocupados; o de outra sessão não conta.
export function suggestButtonsView({ inFlight, sid, noLap }, tips) {
  const mode = sid != null ? inFlight.get(sid) ?? null : null;
  const base = suggestButtonsState({ noLap, busy: mode != null }, tips);
  return { regras: { ...base, working: mode === "regras" }, ia: { ...base, working: mode === "ia" } };
}

// Delta de um valor "menor é melhor" entre antes (a) e depois (b); null se faltar valor ou a diferença for desprezível.
export function deltaClass(a, b) {
  if (a == null || b == null || Math.abs(b - a) <= 0.05) return null;
  return b < a ? "better" : "worse";
}

// Versão que guarda a melhor volta (menor best_lap); null quando nenhuma tem tempo.
export function bestVersionId(versions) {
  let best = null;
  for (const v of versions ?? []) {
    if (v.best_lap != null && (best == null || v.best_lap < best.best_lap)) best = v;
  }
  return best ? best.setup_id : null;
}

// Seções do diálogo de Configurações (ordem da spec) e as chaves de cada uma.
export const SETTINGS_SECTIONS = [
  { id: "analise", keys: ["floor_min_mm", "wheelspin_max", "neutral_k", "neutral_min_halfwidth_deg", "max_changes", "high_speed_kmh"] },
  { id: "zebras", keys: ["kerb_vert_max", "kerb_vel_max", "kerb_min_laps", "kerb_calm_factor", "opportunity_margin_mm"] },
  { id: "comparacao", keys: ["compare_min_laps", "compare_std_drop_frac", "compare_tol_fuel_l", "compare_tol_track_c", "compare_tol_press_kpa", "compare_kerb_tol_frac"] },
  { id: "pastas", keys: ["setups_root"] },
  { id: "ia", keys: ["ai_provider", "ai_model", "ai_timeout_s"] },
];

export function settingsSectionOf(key) {
  return SETTINGS_SECTIONS.find((s) => s.keys.includes(key))?.id ?? null;
}

// Índice da aba que a tecla escolhe (null = a tecla não navega). Vertical troca esquerda/direita por cima/baixo.
export function nextTabIndex(key, i, n, vertical = false) {
  const [prev, next] = vertical ? ["ArrowUp", "ArrowDown"] : ["ArrowLeft", "ArrowRight"];
  if (key === next) return (i + 1) % n;
  if (key === prev) return (i - 1 + n) % n;
  if (key === "Home") return 0;
  if (key === "End") return n - 1;
  return null;
}
