# Redesenho da interface, etapa 3: estrutura — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar à tela a disposição do conceito: coluna direita em abas (Curva · Sugestões · Chat · Versões), Chat como coluna fixa a partir de 1700 px, três layouts por largura sem rolagem de página, lista de voltas agrupada por setup com delta e melhor volta em roxo, e o seletor de sessão em cartões na barra superior.

**Architecture:** Primeiro as abas, em todas as larguras (componente `ui/tabs.js` + estado `state.tab`); depois o layout por largura, que move o painel do Chat entre a coluna fixa e as abas (`layout.js`) e transforma a lista de voltas num menu abaixo de 1100 px; depois a lista de voltas nova e o cabeçalho do mapa; por fim o seletor de sessão. A lógica que decide (quais abas existem, rótulos, agrupamento e deltas das voltas, título da volta) fica em funções puras em `web/js/helpers.js`, testadas com `node --test`. Nada do que o app calcula muda; o Python não muda.

**Tech Stack:** JS puro (módulos ES) e CSS; Node 26 só para testes; pytest para os testes estruturais da página.

**Spec:** `docs/superpowers/specs/2026-12-12-redesenho-ui-design.md` (seções 5.4, 5.5 "Barra superior" → seletor de sessão, "Lista de voltas", "Mapa" → cabeçalho, "Abas da coluna direita", 5.8, 5.9 etapa 3). Conceito visual: `docs/superpowers/specs/2026-12-12-redesenho-ui-conceito/index.html`. Pressupõe as etapas 1 e 2 concluídas (módulos em `web/js/`, tokens em `web/css/`, `.btn`, `.chip`, `.badge`, `.card`, `.popover`, `bindPopover`, `withBusy`, `toast`, `icon`).

## Global Constraints

- Tudo das etapas 1 e 2 continua valendo: textos só em `strings.js` (understeer/oversteer em inglês); nada do que o app calcula muda; testes e conferências nunca escrevem em `%APPDATA%\LMUSetupCoach` nem na pasta de setups do LMU (conferir só com `python -m lmu_setup_coach.preview`); a página não faz pedido externo e não usa `innerHTML`; guardas `state.seq`, `apiRetry`, `state.chat !== chat` e `sid !== state.sessionId` preservadas; só `web/css/tokens.css` tem cor em hexadecimal; todo `font-size` é um token `--fs-*`; espaços pelos tokens `--sp-*`; só `web/js/main.js` executa algo ao carregar; funções em `helpers.js` não usam DOM nem `T` (textos entram por parâmetro `t`); commit por caminho com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Roxo (`--best`) só na melhor volta** (linha da lista, selo "melhor da sessão" no cabeçalho do mapa, Versões).
- Faixas de largura (spec 5.4): **≥ 1700 px** voltas │ mapa │ abas (Curva · Sugestões · Versões) │ Chat fixo; **1100 a 1699 px** voltas │ mapa │ abas (Curva · Sugestões · Chat · Versões); **< 1100 px** mapa │ abas, com a lista de voltas num menu aberto por `[Volta 16 · 1:46.400 ▾]` no topo do mapa. Media queries: `(min-width: 1700px)` e `(max-width: 1099.98px)`; o JS usa `matchMedia("(min-width: 1700px)")`.
- Larguras (chamada do Claude dentro da spec): voltas 250 px; abas `minmax(380px, 440px)`; Chat fixo 380 px; mapa `minmax(0, 1fr)`. A partir de 2200 px: voltas 280 px, abas 480 px, Chat 440 px (o mapa não vira um quadro enorme: o SVG continua limitado pela altura). Abaixo de 1100 px: `minmax(0, 1fr) minmax(360px, 420px)`.
- Sem rolagem de página em nenhuma largura de 900 a 2560 px: `body` não rola; cada coluna e cada painel de aba rola sozinho.
- Ids das abas: `curva`, `sugestoes`, `chat`, `versoes` (nessa ordem). A aba escolhida não muda ao trocar de volta nem de sessão; muda para `curva` só quando a aba `chat` some (tela ≥ 1700 px).
- Abas acessíveis: `role="tablist"`, `role="tab"` com `aria-selected` e `aria-controls`, `role="tabpanel"` com `aria-labelledby`; foco em rodízio (só a aba ativa com `tabindex="0"`); ← → trocam de aba, Home/End vão às pontas; a aba recebe foco ao ser escolhida pelo teclado.
- Atalhos e transições ficam para a etapa 5, exceto Ctrl+K e Esc do seletor de sessão (Task 4).

## Review Focus

1. **Janela redimensionada através de 1700 px com a aba Chat ativa ou com texto digitado no Chat**: a aba ativa passa para Curva, o painel do Chat muda de lugar sem perder o texto digitado nem a conversa. (Task 2: teste de `resolveTab` + conferência na prévia)
2. **Sessão sem nenhuma volta válida (todas incompletas ou excluídas)**: a lista mostra o cartão da volta virtual desabilitado e só a linha recolhida; nenhum erro; sem melhor volta. (Task 3: teste de `groupLaps`)
3. **Duas voltas com o mesmo melhor tempo, ou volta válida sem tempo**: uma só é a melhor (a de menor número); a sem tempo mostra `--` no delta e fica sem barra. (Task 3: teste de `groupLaps`)
4. **Voltas de setup sem nome (setup desconhecido) misturadas com voltas de setup nomeado**: viram grupos separados, o desconhecido com o rótulo "setup desconhecido". (Task 3: teste de `groupLaps`)
5. **Trocar de sessão com o menu de sessões aberto, ou enquanto uma sugestão é gerada**: o menu fecha, a aba escolhida fica, a sugestão da sessão anterior não aparece na nova. (Task 4: teste de `sessionMenuItems` + conferência na prévia; a guarda `sid !== state.sessionId` de `runSuggest` continua)

---

## File Structure

- Create: `web/js/ui/tabs.js` (componente de abas), `web/js/layout.js` (faixa de largura, lugar do Chat, menu de voltas abaixo de 1100 px), `tests/web/tabs.test.mjs`, `tests/web/laps_model.test.mjs`, `tests/web/session_menu.test.mjs`.
- Modify: `web/index.html`, `web/strings.js`, `web/css/screens.css`, `web/css/components.css`, `web/js/helpers.js`, `web/js/state.js`, `web/js/main.js`, `web/js/sessions.js`, `web/js/laps.js`, `web/js/map.js`, `web/js/corner.js`, `web/js/suggestions.js`, `web/js/chat.js`, `web/js/versions.js`, `web/js/status.js`, `web/js/ui/toast.js`, `tests/test_web_assets.py`.
- Removidos da página: `#session-select`, `#session-setups`, `#state-context` (o botão de sessão assume), `#btn-normalize` e `#only-valid` (o cartão da volta virtual e a linha recolhida assumem), `<details id="versions">` (vira painel de aba). Removidos do estado: `state.onlyValid`, `state.virtualShown`.

---

### Task 1: Coluna direita em abas

**Files:**
- Create: `web/js/ui/tabs.js`, `tests/web/tabs.test.mjs`
- Modify: `web/index.html`, `web/strings.js`, `web/css/components.css`, `web/css/screens.css`, `web/js/helpers.js`, `web/js/state.js`, `web/js/main.js`, `web/js/map.js`, `web/js/corner.js`, `web/js/suggestions.js`, `web/js/chat.js`, `web/js/versions.js`, `web/js/sessions.js`, `tests/test_web_assets.py`

**Interfaces:**
- Produces (em `helpers.js`):
  - `TAB_IDS = ["curva", "sugestoes", "chat", "versoes"]`
  - `visibleTabs(wide: boolean) -> string[]` — `wide` tira `"chat"`.
  - `resolveTab(tab: string | null, wide: boolean) -> string` — devolve `tab` se ele estiver em `visibleTabs(wide)`, senão `"curva"`.
  - `tabLabels({ corner, proposals, versions }, t) -> { curva, sugestoes, chat, versoes }` — `corner` número ou `null`; `proposals` e `versions` números ou `null` (null = ainda não há). Usa `t.tabCorner`, `t.tabCornerN(n)`, `t.tabSuggestions`, `t.tabSuggestionsN(n)`, `t.tabChat`, `t.tabVersions`, `t.tabVersionsN(n)`.
- Produces (em `ui/tabs.js`): `bindTabs(tablist: HTMLElement, onSelect: (id: string, byKeyboard: boolean) => void) -> void` — liga clique e teclado (← → Home/End pulando abas com `hidden`); não guarda estado.
- Produces (em `main.js` ou num módulo `tabs-view` dentro de `ui/tabs.js` — escolha do implementador, desde que sem ciclo de import): `setTab(id: string, { focus = false } = {}) -> void` (grava `state.tab = resolveTab(id, wide)` e chama `renderTabs()`) e `renderTabs() -> void` (rótulos, `aria-selected`, `tabindex`, `hidden` dos painéis e das abas fora de `visibleTabs`). Nesta tarefa `wide` é sempre `false`; a Task 2 passa a usar a faixa real.
- `state.tab` (em `state.js`), começa `"curva"`.

- [ ] **Step 1: Testes que falham** — `tests/web/tabs.test.mjs` (importa `../../lmu_setup_coach/web/js/helpers.js`):
  - `visibleTabs(false)` → `["curva","sugestoes","chat","versoes"]`; `visibleTabs(true)` → `["curva","sugestoes","versoes"]`.
  - `resolveTab("chat", true)` → `"curva"`; `resolveTab("chat", false)` → `"chat"`; `resolveTab("versoes", true)` → `"versoes"`; `resolveTab(null, false)` → `"curva"`; `resolveTab("xyz", false)` → `"curva"`.
  - Com um `t` falso (`tabCornerN: (n) => "Curva " + n`, `tabCorner: "Curva"`, `tabSuggestionsN: (n) => "Sugestões (" + n + ")"`, etc.): `tabLabels({ corner: 5, proposals: 3, versions: 2 }, t)` → `{ curva: "Curva 5", sugestoes: "Sugestões (3)", chat: "Chat", versoes: "Versões (2)" }`; com `{ corner: null, proposals: null, versions: null }` → `"Curva"`, `"Sugestões"`, `"Chat"`, `"Versões"`; `proposals: 0` → `"Sugestões (0)"`.
  - Em `tests/test_web_assets.py`, `test_right_column_is_tabs`: `index.html` tem `role="tablist"` com id `tabs`; quatro `role="tab"` com ids `tab-curva`, `tab-sugestoes`, `tab-chat`, `tab-versoes` e `aria-controls` `panel-curva`, `panel-sugestoes`, `panel-chat`, `panel-versoes`; quatro `role="tabpanel"` com esses ids; `#corner-panel` dentro de `panel-curva`, `#suggestions` dentro de `panel-sugestoes`, `#chat` dentro de `panel-chat`, `#version-list` e `#compare-panel` dentro de `panel-versoes`; não existe `<details id="versions">`.
- [ ] **Step 2: Rodar e ver falhar** — `export PATH="$PATH:/c/Program Files/nodejs"; node --test tests/web/tabs.test.mjs` → falha (`visibleTabs` não existe); `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q -k tabs` → falha.
- [ ] **Step 3: Implementar**
  - `helpers.js`: as três funções e `TAB_IDS`. `strings.js`: `tabCorner: "Curva"`, `tabCornerN: (n) => \`Curva ${n}\``, `tabSuggestions: "Sugestões"`, `tabSuggestionsN: (n) => \`Sugestões (${n})\``, `tabChat: "Chat"`, `tabVersions: "Versões"`, `tabVersionsN: (n) => \`Versões (${n})\``, `tabsLabel: "Painéis"` (`aria-label` da lista), `suggestionsEmpty: "Gere sugestões com os botões da barra: as regras usam suas marcações e a telemetria; a IA também lê o que você conversou no Chat."`, `versionsEmpty: "Nenhuma versão deste setup ainda."` (o texto de "nenhuma curva escolhida" de hoje continua).
  - `index.html`: `#right` vira `div#tabs[role=tablist]` + os quatro painéis; `.tabs`/`.tab` em `components.css` (aba ativa com sublinhado `--accent`, `--fs-sm`, peso 600; foco visível); painéis rolam sozinhos (`#right` em coluna flex, painel `flex: 1; min-height: 0; overflow: auto`).
  - `renderTabs()` chamado por `renderAll`, `renderSuggestions`, `renderVersions` e quando `state.corner` muda; a contagem de Versões é `state.versions?.versions?.length` (ou o campo que `renderVersions` já usa para a lista).
  - Comportamentos (spec 5.5 "Abas da coluna direita"):
    - clique ou Enter num marcador do mapa (`map.js`): `state.corner = n` e `setTab("curva")`;
    - `runSuggest` (`suggestions.js`): `setTab("sugestoes")` no começo; `state.suggesting = true` enquanto roda e `renderSuggestions()` mostra uma linha `T.suggesting`/`T.suggestingAi` no painel enquanto `state.suggesting` (o painel antigo continua abaixo dela, como hoje); `false` no `finally`;
    - `offerBaseChoice`: `setTab("sugestoes")`;
    - `runCompare` (`versions.js`): troca `$("#versions").open = true` por `setTab("versoes")`;
    - `selectCornerByRef` (chips de curva em Sugestões e Chat): **não** troca de aba; só `renderTabs()` para o rótulo "Curva N";
    - `applyAction` do Chat que devolve `r.suggestion`: nesta tarefa, `toast(T.suggestionUpdated, { kind: "info" })` (a Task 2 acrescenta o "Ver" e o caso da coluna fixa); `T.suggestionUpdated: "Sugestão atualizada"`;
    - trocar de volta ou de sessão não mexe em `state.tab`.
  - Painéis vazios: Sugestões sem `state.suggestion` mostra `T.suggestionsEmpty` (o `hidden` de `#suggestions` some); Versões sem versões mostra `T.versionsEmpty`; o Chat sem sessão continua como hoje dentro do painel.
- [ ] **Step 4: Rodar e ver passar** — os dois comandos do Step 2 → PASS; suíte inteira `.venv/Scripts/python.exe -m pytest -q` → PASS.
- [ ] **Step 5: Conferir na prévia** — `python -m lmu_setup_coach.preview` a 1280 px: clicar numa curva abre Curva; "Gerar sugestões" abre Sugestões com a linha de carregamento; um chip "C1 meio" seleciona a curva no mapa sem trocar de aba e a aba Curva passa a "Curva 1"; trocar de volta mantém a aba; ← → no teclado trocam de aba.
- [ ] **Step 6: Commit** — `feat: coluna direita em abas (Curva, Sugestões, Chat, Versões)`.

---

### Task 2: Layout por largura e Chat fixo nas telas largas

**Files:**
- Create: `web/js/layout.js`
- Modify: `web/index.html`, `web/css/screens.css`, `web/js/main.js`, `web/js/chat.js`, `web/js/ui/toast.js`, `web/strings.js`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `visibleTabs`, `resolveTab`, `setTab`, `renderTabs` (Task 1).
- Produces (em `layout.js`):
  - `isWide() -> boolean` — `matchMedia("(min-width: 1700px)").matches`.
  - `setupLayout() -> void` — chamado em `init`: põe `#panel-chat` no lugar certo e, a cada mudança da faixa, move-o, ajusta o papel (`role="tabpanel"` nas abas; `role="region"` com `aria-label` `T.tabChat` na coluna fixa) e chama `setTab(state.tab)` (que aplica `resolveTab`).
  - `setupLapPicker() -> void` — botão `#lap-picker` abre e fecha a lista de voltas (`#left` com a classe `open`) abaixo de 1100 px; Esc fecha e devolve o foco ao botão; clique fora fecha; escolher uma volta fecha.
- `setTab`/`renderTabs` passam a usar `isWide()` em vez de `false`.
- `toast(message, { kind, action })` — `action = { label: string, run: () => void }` opcional: um botão `.btn.btn-secondary` pequeno antes do fechar; clicar roda `run()` e fecha o aviso.

- [ ] **Step 1: Testes que falham** — em `tests/test_web_assets.py`:
  - `test_layout_breakpoints`: `all_css()` contém `@media (min-width: 1700px)`, `@media (min-width: 2200px)` e `@media (max-width: 1099.98px)`; `index.html` tem `<section id="chat-col"` (vazio no HTML) e `<button id="lap-picker"`.
  - `test_page_never_scrolls`: na regra `body` de `all_css()` há `overflow: hidden` e `height: 100vh` (ou `100dvh`).
  - `test_toast_action`: o corpo de `toast` em `all_js()` lê `opts.action` e chama `.run(`.
  - Em `tests/web/tabs.test.mjs` nada novo (as regras puras já estão cobertas).
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q -k "breakpoints or never_scrolls or toast_action"` → falha.
- [ ] **Step 3: Implementar**
  - `screens.css`: `main` em grid com as colunas da Global Constraints por faixa (`#chat-col` só aparece ≥ 1700 px; abaixo dele `display: none`); `body` sem rolagem; `<1100`: `#left` some do grid e, com `.open`, vira painel flutuante (`.popover`-like: `position: absolute`, abaixo de `#lap-picker`, largura 300 px, altura máx. 70vh, rola sozinho); `#lap-picker` só aparece abaixo de 1100 px; a regra antiga `@media (max-width: 1100px)` que empilhava `#right` embaixo sai (os rótulos dos botões da barra continuam somindo abaixo de 1100 px).
  - `#lap-picker` mostra o mesmo texto do título da volta (a Task 3 troca esse texto pelo `lapTitle`); por ora `T.lapsMenu: "Voltas"`.
  - `chat.js`, `applyAction` com `r.suggestion`: se `isWide()`, `setTab("sugestoes")`; senão `toast(T.suggestionUpdated, { kind: "info", action: { label: T.view, run: () => setTab("sugestoes") } })`; `T.view: "Ver"`.
  - Mover `#panel-chat` com `append` (o nó é o mesmo: o texto digitado em `#chat-input` e a conversa ficam).
- [ ] **Step 4: Rodar e ver passar** — Step 2 → PASS; suíte inteira → PASS; `node --test` da lista de `tests/web` → PASS.
- [ ] **Step 5: Conferir na prévia** — capturas a 960, 1280, 1920 e 2560 px: nenhuma barra de rolagem na página; 1920/2560 com o Chat como quarta coluna e sem aba Chat; 1280 com a aba Chat; 960 sem a coluna de voltas e com `[Voltas ▾]` abrindo a lista. Com a aba Chat ativa e um texto digitado, alargar a janela de 1280 para 1920: a aba ativa vira Curva, o Chat aparece na coluna com o texto. Confirmar no Chat uma ação que gera sugestão a 1280 mostra o aviso "Sugestão atualizada · Ver" e "Ver" abre Sugestões; a 1920 abre Sugestões direto.
- [ ] **Step 6: Commit** — `feat: layout por largura; Chat como coluna fixa a partir de 1700 px`.

---

### Task 3: Lista de voltas agrupada por setup e cabeçalho do mapa

**Files:**
- Create: `tests/web/laps_model.test.mjs`
- Modify: `web/js/helpers.js`, `web/js/laps.js`, `web/js/map.js`, `web/js/sessions.js`, `web/js/state.js`, `web/js/main.js`, `web/js/layout.js`, `web/index.html`, `web/strings.js`, `web/css/screens.css`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: as voltas de `state.overview.laps` (`{ lap, lap_time, valid, excluded, invalid_reason, setup_id, setup_label }`); `setupLapPicker` (Task 2).
- Produces (em `helpers.js`):
  - `groupLaps(laps) -> { best: number | null, groups: Group[], hidden: Lap[] }` onde `Group = { setupId, label, laps: Row[] }` e `Row = { lap, lapTime, delta, ratio, best }`.
    - Só voltas `valid` entram nos grupos; as outras vão para `hidden`, na ordem da sessão (as `excluded` também, com o objeto original para o "Restaurar").
    - Grupos na ordem em que o setup aparece pela primeira vez; voltas no grupo em ordem de número. Agrupa por `setup_id`; `setup_id == null` forma um grupo só, com `label: null`.
    - `best` = número da volta válida de menor `lap_time` (empate: a de menor número); sem tempo não concorre.
    - `delta = lapTime − tempo da melhor` (0 na melhor; `null` sem tempo); `ratio = delta / maior delta da sessão`, entre 0 e 1 (0 quando o maior delta é 0; `null` sem tempo).
  - `lapTitle(detail, best, t) -> { text: string, best: boolean }` — `detail` é `state.detail` (`null` → `{ text: t.noLapTitle, best: false }`); volta virtual → `t.summaryVirtual(detail.laps.length)`; volta real → `t.summaryLap(detail.lap, fmt)` com o tempo formatado por um `fmtTime` recebido em `t.fmtTime` (ou importado de `format.js`, que também é puro — escolha do implementador); `best: detail.lap === best`.
  - `fmtDelta(delta) -> string` (em `format.js`): `null` → `"--"`; `0` → `"0.000"`; senão `"+0.270"` (três casas, sinal `+`).

- [ ] **Step 1: Testes que falham** — `tests/web/laps_model.test.mjs`, com voltas de fábrica:
  - Três válidas do setup `a` ("GO"), tempos 106.5, 106.23, 106.9, e duas do `b` ("GO_V2"), 106.4 e 107.0; uma incompleta (`valid:false, lap_time:null`) e uma excluída (`valid:false, excluded:true`): `groups.map(g => g.label)` → `["GO","GO_V2"]`; `best` → número da volta de 106.23; a linha dela tem `delta 0`, `best: true`; a de 107.0 tem `ratio 1`; `hidden` tem as duas inválidas na ordem da sessão.
  - Empate 106.23 nas voltas 4 e 7 → `best === 4`.
  - Volta válida com `lap_time: null` → `delta null`, `ratio null`, não é a melhor.
  - Todas inválidas → `groups` vazio, `best null`, `hidden` com todas.
  - Voltas `setup_id: null` antes e depois de uma do setup `a` → dois grupos: `null` (label `null`) e `a`.
  - `fmtDelta(null)` → `"--"`, `fmtDelta(0)` → `"0.000"`, `fmtDelta(0.2704)` → `"+0.270"`.
  - `lapTitle(null, null, t)`, `lapTitle({ virtual: true, laps: [1,2,3] }, 4, t)` → texto da virtual com 3, `best false`; `lapTitle({ lap: 4, lap_time: 106.23 }, 4, t)` → `best true`.
  - Em `tests/test_web_assets.py`, `test_laps_list_structure`: `index.html` não tem `id="session-select"`, `id="only-valid"`, `id="btn-normalize"` nem `id="session-setups"`; `all_js()` não usa `onlyValid` nem `virtualShown`; a regra CSS de `.lap-x` o esconde (`opacity: 0` ou `visibility: hidden`) e há regra que o mostra com `:hover` e `:focus-within` da linha.
- [ ] **Step 2: Rodar e ver falhar** — `node --test tests/web/laps_model.test.mjs` e `pytest tests/test_web_assets.py -q -k laps_list` → falham.
- [ ] **Step 3: Implementar**
  - `renderLaps` (`laps.js`), de cima para baixo:
    - **cartão da volta virtual** (`.card` tracejado, `button`): `T.virtualLap` e `T.virtualCard(n)` = `\`maioria de ${n} voltas válidas\`` com `n` = voltas válidas; clicar chama `normalize()`; desabilitado com `data-tip` `T.normalizeNeed2: "Precisa de pelo menos 2 voltas válidas"` quando `n < 2`; `aria-selected`/destaque quando `state.virtual`. A dica `T.normalizeHelp` continua como `title` quando habilitado;
    - **um grupo por setup**: cabeçalho com o nome (`label ?? T.setupUnknown`) e `T.lapsCount(n)` = `"N voltas"`/`"1 volta"`; cada linha com `T.lapLabel(n)`, tempo `.mono`, delta `.mono` (`fmtDelta`; na melhor, o texto `T.bestShort: "melhor"` em roxo) e uma barrinha de largura `ratio` (sem barra quando `ratio` é `null` ou na melhor); a melhor volta inteira em `--best`; o × de excluir (como hoje) só visível com o mouse em cima ou com foco dentro da linha;
    - **linha recolhida** (`<details class="laps-hidden">`, fechada por padrão, só quando `hidden` não está vazio): resumo `T.lapsHidden(n)` = `"N voltas incompletas ou excluídas"` (`1 volta incompleta ou excluída`); dentro, cada volta com o motivo (como hoje) e "Restaurar" nas excluídas;
    - os avisos (`#warnings`) continuam embaixo.
  - Some `state.onlyValid`, `state.virtualShown`, `#only-valid`, `#btn-normalize` e `#session-setups` (`renderSessionSetups` sai; quem a chamava passa a chamar `renderContext()`, que a Task 4 remove). `normalize()` não depende mais de `virtualShown`.
  - Cabeçalho do mapa (`renderSummary` em `map.js`): título `lapTitle(...)` em `--fs-lg`/600 com o tempo em `.mono`, e o selo `.badge.badge-best` `T.bestOfSession: "melhor da sessão"` quando `best`; embaixo o nome do setup e a contagem de hoje (a barra de distribuição é da etapa 4). O `#lap-picker` (Task 2) mostra `lapTitle(...).text` seguido de `▾` (ícone `chevron-down` se já estiver no sprite; senão o caractere).
  - CSS das linhas em `screens.css` (cores só por token).
- [ ] **Step 4: Rodar e ver passar** — Step 2 → PASS; suíte inteira → PASS.
- [ ] **Step 5: Conferir na prévia** — a 1280 e a 960 px numa sessão com dois setups e voltas incompletas: grupos com cabeçalho, deltas alinhados, melhor volta roxa com "melhor", linha recolhida no fim que abre e mostra "Restaurar" nas excluídas; excluir uma volta e restaurar; cartão da volta virtual desabilitado numa sessão com uma volta válida só.
- [ ] **Step 6: Commit** — `feat: voltas agrupadas por setup com delta; melhor volta em roxo; cabeçalho do mapa`.

---

### Task 4: Seletor de sessão em cartões na barra superior

**Files:**
- Create: `tests/web/session_menu.test.mjs`
- Modify: `web/index.html`, `web/js/helpers.js`, `web/js/sessions.js`, `web/js/status.js`, `web/js/main.js`, `web/strings.js`, `web/css/screens.css`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `GET /api/sessions` (cada uma com `id`, `started`, `track`, `car`, `laps_valid`, `laps_total`, `setup_laps: [{ label, laps }]`), `bindPopover` (etapa 2), `pickDefaultSession`.
- Produces (em `helpers.js`): `sessionMenuItems(sessions, currentId) -> Item[]` com `Item = { id, track, car, started, setups: string[], valid, total, current: boolean, empty: boolean }` — na ordem recebida (mais recente primeiro); `setups` são os rótulos de `setup_laps` (`null` mantido, o texto entra na tela); `empty = valid === 0`; `current = id === currentId`.
- Produces (em `sessions.js`): `selectSession(id: string) -> Promise<void>` — o que hoje está no `change` do `<select>` em `main.js` (zera volta, curva, sugestão, base, versões, comparação, chat e recarrega), mais fechar o menu. Não mexe em `state.tab`.

- [ ] **Step 1: Testes que falham** — `tests/web/session_menu.test.mjs`: duas sessões (`s2` com `laps_valid 7, laps_total 13`, dois setups; `s1` com `laps_valid 0`): `sessionMenuItems(list, "s1")` → ordem `["s2","s1"]`; `s1.current === true`, `s1.empty === true`; `s2.setups` → os dois rótulos; `s2.valid === 7`, `s2.total === 13`; lista vazia → `[]`. Em `tests/test_web_assets.py`, `test_session_menu_structure`: `index.html` tem `<button id="session-button"` com `aria-haspopup="listbox"` e `aria-controls="session-menu"`, e `id="session-menu"` com `role="listbox"`; não tem `id="state-context"`; `all_js()` trata `ctrlKey` com `"k"` (atalho Ctrl+K).
- [ ] **Step 2: Rodar e ver falhar** — `node --test tests/web/session_menu.test.mjs`; `pytest tests/test_web_assets.py -q -k session_menu` → falham.
- [ ] **Step 3: Implementar**
  - Barra: `[Setup Coach] [botão de sessão ▾] ● pílula …… ações`. O botão mostra a pista em destaque e `fmtWhen(started)` em `--text-muted` (`T.sessionButton(track, when)`); sem sessões, `T.noSessionsShort: "Nenhuma sessão"` e desabilitado. `#state-context` e `renderContext` saem (quem chamava deixa de chamar); o botão tem largura máxima e reticências, como a pílula.
  - Menu (`.popover`, `role="listbox"`, largura 380 px, altura máx. 70vh, rola sozinho): um cartão por item (`role="option"`, `aria-selected` no atual, marcado com borda `--accent`): pista (`--fs-md`/600), carro, `fmtWhen`, setups (cada rótulo ou `T.setupUnknown`; mais de 2 → os 2 primeiros e `T.moreSetups(n)` = `"+N"`), `T.validOf(valid, total)` = `"7 de 13 válidas"`. Sessões `empty` com `opacity` reduzida (continuam clicáveis).
  - Abre por clique ou Ctrl+K (fora de caixa de texto; `preventDefault`); ↑ ↓ movem o foco entre cartões; Enter escolhe; Esc fecha e devolve o foco ao botão (o `bindPopover` já faz Esc e clique fora). Ao abrir, foco no cartão atual.
  - Dicas da barra: a partir de 1100 px, botões habilitados com rótulo visível não mostram a dica que repete o próprio nome (desabilitado continua mostrando o motivo) — pendência da etapa 2.
- [ ] **Step 4: Rodar e ver passar** — Step 2 → PASS; suíte inteira → PASS; `--selftest` → `selftest ok`.
- [ ] **Step 5: Conferir na prévia** — a 1280 e a 960 px: Ctrl+K abre o menu com foco na sessão atual; ↓ e Enter trocam de sessão e o menu fecha; a aba escolhida continua; sessão sem volta válida esmaecida; Esc fecha. Começar "Gerar sugestões" e trocar de sessão pelo menu antes de terminar: a sugestão não aparece na sessão nova.
- [ ] **Step 6: Commit** — `feat: seletor de sessão em cartões na barra superior (Ctrl+K)`.
