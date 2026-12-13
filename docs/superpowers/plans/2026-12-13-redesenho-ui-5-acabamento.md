# Redesenho da UI — Etapa 5 "Acabamento" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fechar o redesenho: Configurações em seções, chat com balões/Markdown/perguntas sugeridas, avisos com Desfazer, estados vazios, esqueletos e transições, atalhos de teclado, e as pendências de acessibilidade e de testes das etapas 1–4.

**Architecture:** Nenhuma mudança de dados no Python, exceto o que a Task 1 precisa ler (nada novo na API). As decisões puras (seções das Configurações, Markdown seguro, sessão com voltas válidas, navegação de voltas, buffer de dígitos) vão para funções puras em `web/js/helpers.js` ou módulos novos pequenos (`web/js/markdown.js`, `web/js/keys.js`), testadas com `node --test`. Os módulos de tela (`settings.js`, `chat.js`, `laps.js`, `sessions.js`, `map.js`, `corner.js`, `suggestions.js`, `versions.js`, `ui/*.js`) mudam por dentro mantendo os nomes exportados que os outros usam.

**Tech Stack:** Python 3.12 (servidor sem mudança), página em HTML/CSS/JS puros (módulos ES), `h()`/`s()` de `dom.js`, testes pytest + `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-12-redesenho-ui-design.md` (5.5 Chat e Configurações, 5.6, 5.7, 5.8, 5.9 etapa 5). Pendências: `docs/superpowers/plans/2026-12-12-redesenho-ui-pendencias.md` (seções "Para a etapa 5" e "Higiene").

## Global Constraints

- Trabalho no branch `redesenho-ui`; commit por caminho, mensagem terminando com uma linha em branco e `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; nada de push, nada na `main`.
- Testes e conferências nunca escrevem em `%APPDATA%\LMUSetupCoach` nem na pasta de setups do LMU. Conferência visual só pela prévia: `.venv/Scripts/python.exe -m lmu_setup_coach.preview --port <porta>` (cópia em `%TEMP%\lmu-preview`). Salvar Configurações na prévia só depois de confirmar que o `settings.json` da cópia é o que será gravado (a prévia grava na cópia). Nunca clicar em "Ajustes por IA", "Testar" da IA nem enviar mensagem no chat (chamam um provedor externo).
- Cores em hexadecimal só em `web/css/tokens.css`; `font-size` só com `--fs-*`; espaçamentos com `--sp-*`.
- Roxo (`--best`) só para a melhor volta; zebra instável em amarelo (`--warn`); lados: `--us`, `--os`, `--neutral`/`--neutral-fill`; destaque `--accent`.
- Nada de `innerHTML` (nem para o Markdown); tudo com `h()`/`s()`. Nenhum pedido a hosts externos.
- Textos novos só em `web/strings.js` (objeto `T`), em português; termos de dinâmica em inglês (understeer, oversteer). Chave sem uso quebra `test_strings_has_no_unused_keys`.
- Listeners globais ligados uma vez (`setup*` chamadas de `init`); elementos refeitos a cada render ganham listeners próprios.
- Guardas existentes continuam: `state.seq`, `sid !== state.sessionId` depois de cada `await`, `state.chat !== chat` no chat, trava de pedido único das sugestões.
- Movimento 150–200 ms (`--dur`) em hover, seleção, troca de aba, abertura de menu/popover/gaveta; tudo desligado com `prefers-reduced-motion`.
- A página nunca rola inteira; a 1280 e a 2560 px nada novo empurra a legenda/zona do mapa para fora da tela.
- Comandos: `.venv/Scripts/python.exe -m pytest -q` (completo), `export PATH="$PATH:/c/Program Files/nodejs"; node --test tests/web/*.test.mjs`, `.venv/Scripts/python.exe -m lmu_setup_coach.app --selftest` → `selftest ok`.

## Review Focus

1. Atalho com o foco numa caixa de texto (chat, campo das Configurações, select): ↑/↓, dígitos e Ctrl+K não disparam ali; Esc fecha só o que está aberto por cima. → testes de `shouldHandleKey` (Task 5).
2. Markdown com texto hostil (`<script>`, `<img onerror>`, `**` sem fechar, crase sem par, `[link](javascript:…)`): vira texto literal, sem elemento executável e sem quebrar o resto da mensagem. → testes de `parseMarkdown` (Task 2).
3. Desfazer depois de trocar de sessão (excluí a volta 7, troquei de sessão, cliquei Desfazer): restaura a volta 7 da sessão certa (a que estava aberta ao excluir) e não recarrega a sessão atual errada. → teste de estrutura (Task 3).
4. Erro de validação num campo de uma seção que não está à vista nas Configurações: a seção dele abre, o campo recebe o foco e a mensagem; erro sem campo aparece no rodapé. → teste `settingsSectionOf` + estrutura (Task 1).
5. Dois dígitos devagar (1, espera 1 s, 3): vira C1 e depois C3, não C13; dígito de curva que não existe na pista não faz nada. → testes de `digitBuffer` (Task 5).

---

## File Structure

- `web/js/helpers.js` — `SETTINGS_SECTIONS`, `settingsSectionOf`, `lastValidSession`.
- `web/js/markdown.js` (novo, puro) — `parseMarkdown(text)`.
- `web/js/keys.js` (novo, puro) — `shouldHandleKey`, `adjacentLap`, `digitBuffer`.
- `web/js/settings.js` — diálogo em seções.
- `web/js/chat.js` — balões, Markdown, perguntas sugeridas, caixa que cresce, menu do cabeçalho.
- `web/js/ui/toast.js`, `web/js/laps.js` — Desfazer, ação com try/finally.
- `web/js/sessions.js`, `web/js/map.js` — estados vazios, esqueleto, barra de carregamento, Ctrl+K e menu de sessão.
- `web/js/main.js` — ligar os atalhos.
- `web/index.html`, `web/strings.js`, `web/css/components.css`, `web/css/screens.css`.
- Testes: `tests/web/settings.test.mjs`, `tests/web/markdown.test.mjs`, `tests/web/keys.test.mjs` (novos), `tests/web/panels.test.mjs`, `tests/web/mapgeo.test.mjs`, `tests/test_web_assets.py`.

---

### Task 1: Configurações em seções

**Files:**
- Modify: `web/js/helpers.js`, `web/js/settings.js`, `web/index.html`, `web/strings.js`, `web/css/components.css`
- Test: `tests/web/settings.test.mjs` (novo), `tests/test_web_assets.py`

**Interfaces:**
- Produces: `SETTINGS_SECTIONS: Array<{id: string, keys: string[]}>` e `settingsSectionOf(key: string) -> string | null` em `helpers.js`.

- [ ] **Step 1: Testes que falham** (`tests/web/settings.test.mjs`)

```js
test("seções na ordem da spec", () => {
  assert.deepEqual(SETTINGS_SECTIONS.map((s) => s.id), ["analise", "zebras", "comparacao", "pastas", "ia"]);
  assert.deepEqual(SETTINGS_SECTIONS[0].keys, ["floor_min_mm", "wheelspin_max", "neutral_k", "neutral_min_halfwidth_deg", "max_changes", "high_speed_kmh"]);
  assert.deepEqual(SETTINGS_SECTIONS[1].keys, ["kerb_vert_max", "kerb_vel_max", "kerb_min_laps", "kerb_calm_factor", "opportunity_margin_mm"]);
  assert.deepEqual(SETTINGS_SECTIONS[2].keys, ["compare_min_laps", "compare_std_drop_frac", "compare_tol_fuel_l", "compare_tol_track_c", "compare_tol_press_kpa", "compare_kerb_tol_frac"]);
  assert.deepEqual(SETTINGS_SECTIONS[3].keys, ["setups_root"]);
  assert.deepEqual(SETTINGS_SECTIONS[4].keys, ["ai_provider", "ai_model", "ai_timeout_s"]);
});
test("todo campo do formulário está numa seção", () => {
  for (const f of SETTINGS_FIELDS_KEYS) assert.ok(settingsSectionOf(f), f);   // importe a lista de chaves de settings.js ou repita-a no teste
});
test("campo desconhecido não tem seção", () => assert.equal(settingsSectionOf("nada"), null));
```

- [ ] **Step 2:** `node --test tests/web/settings.test.mjs` → FAIL (não definido).
- [ ] **Step 3: Implementar.**
  - Diálogo maior (≈ 760×560, cabe em 1280×800) com navegação lateral (`role="tablist"` vertical, `aria-orientation="vertical"`, reusar `bindTabs` de `ui/tabs.js` se servir) e um painel por seção; o bloco IA atual (`#ai-section`) vira o painel "IA" sem mudar ids nem comportamento.
  - Cada campo: rótulo curto, unidade como sufixo dentro do campo (`mm`, `km/h`, `m/s²`, `m/s`, `L`, `°C`, `kPa`, `°`; sem unidade para frações/contagens), ajuda de uma linha abaixo (`T.settingHelp[key]`, textos curtos tirados dos comentários de `core/settings.py`).
  - Rodapé fixo com Cancelar e Salvar (o conteúdo das seções rola, o rodapé não).
  - Erro `campo: mensagem` do servidor: abre a seção de `settingsSectionOf(campo)`, foca o campo, mostra a mensagem no `small` dele; erro sem campo vai para `#settings-error` no rodapé.
  - Esc e Cancelar fecham sem salvar (o `<dialog>` já faz Esc); o foco volta ao botão de Configurações.
- [ ] **Step 4:** Teste em `test_web_assets.py`: `settings.js` usa `settingsSectionOf(` no tratamento de erro e o rodapé do diálogo fica fora da área que rola (ids/classe que você escolher, verificados no HTML/CSS).
- [ ] **Step 5:** Prévia (porta própria): abrir Configurações a 1280×800, trocar de seção pelo mouse e pelas setas, digitar um valor inválido num campo de "Comparação" estando em "Análise" e Salvar → a seção Comparação abre com o campo focado. Não salvar valores válidos se não tiver confirmado que grava na cópia.
- [ ] **Step 6:** Suíte completa + node + selftest; commit.

---

### Task 2: Chat com balões, Markdown seguro e perguntas sugeridas

**Files:**
- Create: `web/js/markdown.js`
- Modify: `web/js/chat.js`, `web/strings.js`, `web/css/screens.css`, `web/js/layout.js` (só o que for preciso para a pendência de foco)
- Test: `tests/web/markdown.test.mjs` (novo), `tests/test_web_assets.py`

**Interfaces:**
- Produces: `parseMarkdown(text: string) -> Block[]`, onde `Block = {type: "p", inline: Inline[]} | {type: "ul" | "ol", items: Inline[][]}` e `Inline = {type: "text" | "b" | "i" | "code", text: string}`. Só isso: sem links, sem títulos, sem HTML.

- [ ] **Step 1: Testes que falham** (`tests/web/markdown.test.mjs`)

```js
test("negrito, itálico e código", () => {
  assert.deepEqual(parseMarkdown("a **b** _c_ `d`"), [{ type: "p", inline: [
    { type: "text", text: "a " }, { type: "b", text: "b" }, { type: "text", text: " " },
    { type: "i", text: "c" }, { type: "text", text: " " }, { type: "code", text: "d" }] }]);
});
test("listas", () => {
  assert.deepEqual(parseMarkdown("- um\n- dois").map((b) => b.type), ["ul"]);
  assert.equal(parseMarkdown("1. um\n2. dois")[0].type, "ol");
});
test("parágrafos separados por linha em branco", () => assert.equal(parseMarkdown("a\n\nb").length, 2));
test("HTML vira texto literal", () => {
  const out = JSON.stringify(parseMarkdown('<img src=x onerror="alert(1)"> <script>x</script>'));
  assert.ok(out.includes("<img") && out.includes("<script>"));   // continua texto
  assert.ok(!/"type":"(?!text|b|i|code|p|ul|ol)/.test(out));
});
test("marcação sem par fica literal", () => {
  assert.deepEqual(parseMarkdown("**sem fim"), [{ type: "p", inline: [{ type: "text", text: "**sem fim" }] }]);
  assert.deepEqual(parseMarkdown("a `b"), [{ type: "p", inline: [{ type: "text", text: "a `b" }] }]);
});
test("link não vira link", () => {
  assert.ok(JSON.stringify(parseMarkdown("[x](javascript:alert(1))")).includes("javascript:"));
});
```

- [ ] **Step 2:** `node --test tests/web/markdown.test.mjs` → FAIL.
- [ ] **Step 3: Implementar `parseMarkdown`** (puro, sem DOM) e, em `chat.js`, um `renderMarkdown(blocks)` que monta `p/ul/ol/li/strong/em/code` com `h()`. Mensagem do usuário: texto puro (sem Markdown). Mensagem de erro: como hoje.
- [ ] **Step 4: Chat novo.**
  - Balões: você à direita (`--surface-3`), IA à esquerda (`--surface-2`), largura máx. ~85%; o "pensando… N s" no estilo de balão da IA.
  - Cartões de ação: Confirmar em destaque (`btn-primary`), Recusar secundário; confirmada/recusada com ícone (`check`/`x`) e texto.
  - Conversa vazia: 2–3 perguntas sugeridas em chips (`T.chatSuggestions`, textos fixos, ex. "Onde estou perdendo mais tempo?", "O carro está com understeer na entrada?", "O que mudar para a próxima volta?"); clicar preenche a caixa e foca nela (não envia sozinho).
  - Caixa de texto cresce com o conteúdo até 5 linhas e depois rola; Enter envia, Shift+Enter quebra (já existe).
  - Cabeçalho: um botão de menu (ícone `ellipsis` ou o que houver no sprite) com "Nova conversa" e "Conversas anteriores"; a lista de antigas abre dentro do painel do chat (como o `<details>` de hoje, agora atrás do menu). Abrir uma antiga mostra a faixa "Conversa guardada (só leitura) · Voltar".
  - Pendência: o chat que muda de coluna (aba ↔ coluna fixa ao redimensionar) mantém rolagem e, se a caixa estava focada, o foco; a aba Chat focada que some ao alargar move o foco para a aba resolvida.
- [ ] **Step 5:** `test_web_assets.py`: `chat.js` usa `parseMarkdown(` e não usa `innerHTML`; a mensagem do usuário não passa por `parseMarkdown`; as perguntas sugeridas só aparecem sem mensagens. Prévia: conversa vazia com chips, menu do cabeçalho, uma conversa antiga se a cópia tiver (só abrir; não enviar).
- [ ] **Step 6:** Suíte completa + node + selftest; commit.

---

### Task 3: Avisos com Desfazer e estados vazios

**Files:**
- Modify: `web/js/ui/toast.js`, `web/js/laps.js`, `web/js/sessions.js`, `web/js/map.js`, `web/js/helpers.js`, `web/strings.js`, `web/css/components.css`
- Test: `tests/web/panels.test.mjs`, `tests/test_web_assets.py`

**Interfaces:**
- Produces: `lastValidSession(sessions: Array<{id: string, laps_valid: number}>, currentId: string) -> string | null` em `helpers.js` (a mais recente, diferente da atual, com `laps_valid > 0`; mesma ordem e campo que `helpers.js:6` já usa).

- [ ] **Step 1: Testes que falham** (`panels.test.mjs`): `lastValidSession` devolve a primeira com válidas na ordem recebida (mais recente primeiro), pula a atual, devolve `null` sem nenhuma.
- [ ] **Step 2:** rodar → FAIL. **Step 3:** implementar.
- [ ] **Step 4: Avisos.**
  - `toast` com ação: `run()` dentro de `try/finally` (o aviso sai mesmo se a ação falhar; erro da ação vira outro aviso de erro).
  - Excluir volta → aviso de informação "Volta N excluída" com ação "Desfazer" que chama `setLapExcluded(N, false)` **na sessão em que a exclusão foi feita** (guarde o `sid` no fechamento; `setLapExcluded` passa a aceitar `sid` opcional e, se não for a sessão atual, só chama a API e não recarrega a tela).
  - Aviso de erro fica até fechar; informação some em ~6 s (já existe); entrada/saída com transição `--dur`.
- [ ] **Step 5: Estados vazios.**
  - Sem sessões: na área do mapa, os 3 passos (abrir o LMU; ativar Settings > Gameplay > Enable Plugins; dar algumas voltas) em lista numerada; a pílula de conexão continua mostrando o estado.
  - Sessão sem volta válida: mensagem na área do mapa e botão "Abrir a última sessão com voltas válidas" (usa `lastValidSession` e `selectSession`); sem nenhuma, só a mensagem.
- [ ] **Step 6:** `test_web_assets.py`: a ação do aviso está em `try`/`finally`; o Desfazer passa o `sid` guardado. Prévia: excluir uma volta da cópia e Desfazer (grava só na cópia: confirme que a prévia usa `%TEMP%\lmu-preview`); abrir uma sessão sem válidas se a cópia tiver.
- [ ] **Step 7:** Suíte completa + node + selftest; commit.

---

### Task 4: Carregamento visível e transições

**Files:**
- Modify: `web/js/sessions.js`, `web/js/map.js`, `web/js/corner.js`, `web/css/components.css`, `web/css/screens.css`, `web/index.html`
- Test: `tests/test_web_assets.py`

- [ ] **Step 1: Teste que falha** (`test_web_assets.py`): existe uma classe de esqueleto (`.skeleton`) usada em `sessions.js`/`map.js`; existe uma barra fina de carregamento (`.loading-bar` ou o nome escolhido) ligada por `loadSession`/`loadLap` e desligada no `finally`; o CSS tem `prefers-reduced-motion` desligando a animação do esqueleto e da barra.
- [ ] **Step 2:** rodar → FAIL. **Step 3: Implementar.**
  - Enquanto a volta/sessão carrega: o conteúdo antigo continua até o novo chegar; quando não há nada para mostrar (primeira carga, troca de sessão), esqueleto no mapa (retângulo com brilho suave) e na lista de voltas (3–5 linhas cinza).
  - Barra fina (2 px, `--accent`) no topo da coluna que está carregando; some no `finally` mesmo com erro; respeita `state.seq` (só a carga mais nova desliga a barra).
  - Spinner no botão que disparou: `withBusy` já põe `.is-busy`; garantir que `.is-busy` mostra um spinner pequeno em todo `.btn`.
  - Transições `--dur` (150–200 ms) em: troca de aba (opacidade do painel), abrir menu de sessão/popover da zona/menu do chat (opacidade + leve deslocamento), seleção de volta e de curva (cor de fundo/borda). Nada de transição de layout que empurre conteúdo.
- [ ] **Step 4:** Prévia a 1280: trocar de sessão e de volta e ver a barra/esqueleto; com "reduzir movimento" do Windows ligado (ou emulação), nenhuma animação.
- [ ] **Step 5:** Suíte completa + node + selftest; commit.

---

### Task 5: Atalhos de teclado

**Files:**
- Create: `web/js/keys.js`
- Modify: `web/js/main.js`, `web/js/laps.js`, `web/js/sessions.js`, `web/js/map.js`
- Test: `tests/web/keys.test.mjs` (novo), `tests/test_web_assets.py`

**Interfaces:**
- Produces em `keys.js`:
  - `shouldHandleKey(target: {tagName, isContentEditable, type?}, modalOpen: boolean) -> boolean` — falso em `INPUT` (exceto `checkbox`/`radio`/`button`), `TEXTAREA`, `SELECT`, `contenteditable`, ou com um diálogo modal aberto.
  - `adjacentLap(order: Array<number | "virtual">, current: number | "virtual" | null, dir: 1 | -1) -> number | "virtual" | null` — na ordem da lista (virtual primeiro, depois as válidas na ordem mostrada); para no fim/começo (não dá volta); `current` nulo → primeiro item com `dir` 1, último com −1.
  - `digitBuffer(prev: {digits: string, at: number} | null, digit: string, now: number, windowMs = 600) -> {digits: string, at: number}` — junta ao anterior se `now - prev.at <= windowMs` e o total tiver no máx. 2 dígitos; senão começa de novo.

- [ ] **Step 1: Testes que falham** (`tests/web/keys.test.mjs`)

```js
test("não age em caixa de texto nem com modal", () => {
  assert.equal(shouldHandleKey({ tagName: "TEXTAREA" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "number" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "INPUT", type: "checkbox" }, false), true);
  assert.equal(shouldHandleKey({ tagName: "SELECT" }, false), false);
  assert.equal(shouldHandleKey({ tagName: "DIV", isContentEditable: true }, false), false);
  assert.equal(shouldHandleKey({ tagName: "BODY" }, true), false);
  assert.equal(shouldHandleKey({ tagName: "LI" }, false), true);
});
test("volta anterior/próxima na ordem da lista", () => {
  const order = ["virtual", 8, 9, 12];
  assert.equal(adjacentLap(order, 9, 1), 12);
  assert.equal(adjacentLap(order, 9, -1), 8);
  assert.equal(adjacentLap(order, 8, -1), "virtual");
  assert.equal(adjacentLap(order, 12, 1), 12);
  assert.equal(adjacentLap(order, null, 1), "virtual");
});
test("dois dígitos rápidos formam um número; devagar recomeça", () => {
  let b = digitBuffer(null, "1", 0);
  assert.equal(digitBuffer(b, "3", 400).digits, "13");
  assert.equal(digitBuffer(b, "3", 1000).digits, "3");
  b = digitBuffer(digitBuffer(null, "1", 0), "3", 100);
  assert.equal(digitBuffer(b, "4", 200).digits, "4");
});
```

- [ ] **Step 2:** `node --test tests/web/keys.test.mjs` → FAIL. **Step 3:** implementar `keys.js`.
- [ ] **Step 4: Ligar em `main.js`** (um único listener global de `keydown`, ligado uma vez):
  - ↑/↓: volta anterior/próxima com `adjacentLap` sobre a ordem visível (virtual + válidas da lista); move o foco para a linha escolhida. A lista de voltas ganha `role="listbox"` e as linhas `role="option"` com `aria-selected` (pendência).
  - Dígitos: `digitBuffer`; ao fim da janela (ou com 2 dígitos) seleciona a curva com esse número se existir na pista (reusar a seleção do mapa, que abre a aba Curva); número inexistente não faz nada.
  - Esc: fecha o que estiver aberto por cima (menu de sessão, popover da zona, menu do chat, gaveta), devolvendo o foco a quem abriu; diálogos já fecham sozinhos.
  - Tudo passa por `shouldHandleKey` (Ctrl+K também: não abre por trás de um diálogo modal).
- [ ] **Step 5: Pendências do menu de sessão:** Tab saindo do menu o fecha (`focusout` para fora); fechar pelo Ctrl+K devolve o foco ao botão; status novo não reconstrói o menu aberto (adiar até fechar, ou reconstruir preservando o cartão focado); Enter numa sessão só foca o botão se a troca deu certo.
- [ ] **Step 6:** `test_web_assets.py`: `main.js` importa de `./keys.js` e liga um só `keydown` global; `#laps` usa `role="listbox"`. Prévia: ↑/↓ trocam a volta; digitar 1 e 3 rápido seleciona C13 (Watkins Glen tem 13); 9 seleciona C9; atalhos não agem dentro da caixa do chat.
- [ ] **Step 7:** Suíte completa + node + selftest; commit.

---

### Task 6: Mapa e painéis — acessibilidade e acabamento visual

**Files:**
- Modify: `web/js/map.js`, `web/js/mapgeo.js`, `web/js/corner.js`, `web/js/versions.js`, `web/js/laps.js`, `web/js/ui/popover.js`, `web/css/screens.css`, `web/strings.js`
- Test: `tests/web/mapgeo.test.mjs`, `tests/web/panels.test.mjs`, `tests/test_web_assets.py`

- [ ] **Step 1: Testes que falham.**
  - `placeMarkers`: num empate de folga entre os dois lados, escolhe o lado mais longe do centro do traçado (teste com um quadrado: o marcador de um canto vai para fora, `y < 0` ou `x` fora do quadrado); teste com curva fechada (arco) que exercita a rotação ±30°; tangente degenerada (dois vizinhos iguais) não põe o marcador em cima do ápice.
  - `bestVersionId([])` → `null`; empate de melhor volta fica com a primeira.
- [ ] **Step 2:** rodar → FAIL. **Step 3:** corrigir `placeMarkers` e acrescentar os testes de `bestVersionId`; mover os `import` do meio de `mapgeo.test.mjs` para o topo.
- [ ] **Step 4: Mapa.**
  - **Sinal não colorido do lado** (spec 5.8, "cor nunca sozinha"): curva com fase em understeer ou oversteer ganha uma letra pequena **U** ou **O** num selinho no canto do marcador (raio ~14 no viewBox, mesma cor do lado, letra escura); neutro e "sem zona" sem selinho. O número continua grande e legível como hoje.
  - Marcador selecionado desenhado por último (halo por cima dos vizinhos); depois de selecionar, o foco volta ao marcador recriado (mesmo número).
  - Fechar o vão na linha de chegada (o último ponto liga ao primeiro também nos trechos pintados quando a fase termina no fim da volta).
  - Chip da zona não quebra linha a 1280 (texto mais curto ou rodapé em uma linha com o chip à direita encolhendo os outros).
  - Popover da zona: ao abrir, foco no primeiro botão de dentro; Tab fica preso dentro enquanto aberto; o fechamento duplicado fora de `bindPopover` sai (`bindPopover` devolve `close()` e os botões Cancelar/Calibrar usam).
- [ ] **Step 5: Painéis.**
  - Régua: `aria-label` com fase, valor, lado e relação com a zona (ex.: "Meio −0.03°, oversteer, 0.06° abaixo da zona").
  - Versões: conector da linha do tempo centrado no ponto (±1 px) com e sem "Comparar com a anterior".
  - Lista de voltas: espaçamentos em px de `.lap-row`, `.virtual-card`, `.lap-off` passam para `--sp-*`; a coluna do tempo não vaza sobre o delta numa coluna estreita (tempo com largura mínima fixa em `ch`); a dica do cartão virtual desabilitado não é cortada pela coluna (posicionar para dentro).
- [ ] **Step 6:** Prévia a 1280 e 2560 (`--port` próprio): selinhos U/O no mapa, popover da zona pelo teclado, chip da zona numa linha, régua lida pelo leitor (conferir `aria-label` no DOM), linha do tempo.
- [ ] **Step 7:** Suíte completa + node + selftest; commit.

---

### Task 7: Sugestões, sessão e higiene de testes

**Files:**
- Modify: `web/js/suggestions.js`, `web/js/sessions.js`, `web/js/ui/tabs.js`, `web/js/layout.js`, `lmu_setup_coach/core/session_view.py` (só ordem de import), testes citados abaixo
- Test: `tests/test_web_assets.py`, `tests/web/tabs.test.mjs`, `tests/web/panels.test.mjs`

- [ ] **Step 1:** `saving` deixa de ser global: preso à sugestão que está sendo salva (uma sugestão nova mostra o rodapé normal mesmo com um salvamento antigo em andamento; o resultado do antigo continua ignorado). Teste: `saveFooterState` recebe `saving` só quando a sugestão salva é a mostrada (ajustar a chamada e um teste de estrutura).
- [ ] **Step 2:** Barra de botões de sugestão não fica presa em ocupado depois de trocar de sessão: ao trocar de sessão, os botões refletem a nova sessão (o pedido antigo continua, mas seu resultado já é ignorado pelas guardas); teste de estrutura em `loadSession`/`syncSuggestButtons`.
- [ ] **Step 3:** `bindTabs` ganha teste de teclado em `tabs.test.mjs` (setas, Home, End) com um DOM mínimo falso ou extraindo a decisão "próxima aba" para uma função pura; mover o import do meio de `tabs.test.mjs` para o topo; remover o assert duplicado do teste do ×; o teste de botões deixa de isentar `role=tab` se as abas já tiverem variante (senão manter com comentário).
- [ ] **Step 4:** Higiene: `renderTabs` chamado uma vez por mudança; sem `scrollTop = 0` em painel escondido; recuo extra em `sessions.js` `loadLap`; ordem de import em `session_view.py` (alfabética entre os `from .`).
- [ ] **Step 5:** Trocar os testes só-de-texto mais frágeis por comportamento onde há função pura: cartão virtual só leitura (`test_virtual_corner_cards_are_read_only`) passa a testar uma função pura que decide se o cartão tem botões (extrair de `corner.js`, ex. `cardHasFeelingButtons(detail)`); os demais ficam.
- [ ] **Step 6:** Atualizar `docs/superpowers/plans/2026-12-12-redesenho-ui-pendencias.md`: marcar como feitos os itens resolvidos nesta etapa e deixar só o que sobrar (se sobrar).
- [ ] **Step 7:** Suíte completa + node + selftest; commit.
