# Redesenho da interface, etapa 2: fundação — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar ao app o sistema visual do conceito (cores, tipos, espaços, cantos, fontes, ícones, botões e componentes), o código da página dividido por tela, a barra superior nova e a janela que abre maximizada e lembra o estado — com a disposição das colunas ainda a de hoje (ela muda na etapa 3).

**Architecture:** Abas, menu suspenso e esqueleto de carregamento entram nas etapas 3 e 5, onde são usados pela primeira vez; esta etapa traz os componentes que as telas de hoje já usam. Primeiro os testes da página passam a enxergar a pasta `web/` inteira; depois `app.js` vira módulos ES em `web/js/` sem mudar comportamento; depois `style.css` vira `web/css/` com tokens e as fontes empacotadas; depois ícones e componentes; por fim a barra superior e a janela (Python). Cada tarefa deixa o app funcionando.

**Tech Stack:** Python 3.12, pytest, pywebview 6.2.1; JS puro (módulos ES) e CSS; Node 26 só para testes. Fontes Inter e JetBrains Mono (`@fontsource`, OFL 1.1) e ícones Lucide (`lucide-static`, ISC), baixados uma vez do jsDelivr e guardados no repositório. Nenhuma dependência Python nova.

**Spec:** `docs/superpowers/specs/2026-12-12-redesenho-ui-design.md` (seções 5.2, 5.3, 5.5 "Barra superior", 5.8, 5.9 etapa 2). Conceito visual: `docs/superpowers/specs/2026-12-12-redesenho-ui-conceito/index.html`. Pressupõe a etapa 1 (`2026-12-12-redesenho-ui-1-bugs.md`) concluída: `web/js/helpers.js`, `tests/web/`, `lmu_setup_coach.preview` e `confirmDialog` já existem.

## Global Constraints

- Tudo da etapa 1 continua valendo: textos só em `strings.js` (understeer/oversteer em inglês); nada do que o app calcula muda; testes e conferências nunca escrevem em `%APPDATA%\LMUSetupCoach` nem na pasta de setups do LMU; a página não faz pedido externo e não usa `innerHTML`; guardas `state.seq`, `apiRetry`, `state.chat !== chat` e `state.detail` preservadas; commit por caminho com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tokens de cor (valores exatos; só `web/css/tokens.css` contém cor em hexadecimal):
  `--bg #0d1117` · `--surface-1 #10151d` · `--surface-2 #131922` · `--surface-3 #1a212c` · `--line #1e2530` · `--line-strong #2a3340` · `--text-strong #e6eaf0` · `--text #aab4c3` · `--text-muted #8f9aab` · `--accent #2ee6d6` · `--on-accent #04201d` · `--us #4ea1ff` · `--os #ff9a3c` · `--neutral #aab4c3` · `--neutral-fill #3a4452` · `--ok #45d483` · `--bad #ff5d5d` · `--warn #f5c84c` · `--best #b57bff` · `--scroll-hover #566172`.
- **Roxo (`--best`) só em seletores da melhor volta.** Zebra instável marcada usa `--warn` (amarelo).
- Tipos: `--fs-xs 12px` · `--fs-sm 13px` · `--fs-md 14px` · `--fs-lg 16px` · `--fs-xl 20px` · `--fs-2xl 28px`; todo `font-size` do CSS é um desses tokens. Corpo 14 px, Inter; tempos de volta em JetBrains Mono; `font-variant-numeric: tabular-nums` no `body`. Títulos sem caixa-alta, peso 600.
- Espaço `--sp-1 4px` · `--sp-2 8px` · `--sp-3 12px` · `--sp-4 16px` · `--sp-6 24px` · `--sp-8 32px`; cantos `--r-sm 6px` · `--r-md 10px` · `--r-pill 999px`; movimento `--dur 160ms` e nada animado com `prefers-reduced-motion: reduce`.
- Botões: `.btn` + uma variante (`.btn-primary`, `.btn-secondary`, `.btn-ghost`, `.btn-danger`); **um primário por área** (na barra: "Gerar sugestões").
- Módulos: só `web/js/main.js` executa algo ao carregar; os demais só declaram (`import`, `export`, `const`, `let`, `function`). `strings.js` continua script clássico com o `T` global.
- Janela: mínimo 900×600; ao sair do maximizado sem estado salvo, 85% do monitor, centralizada; estado em `<app_dir>/window.json`.

## Review Focus

1. **Fonte que não carrega** (arquivo ausente ou bloqueado): o texto cai em "Segoe UI" sem quebrar o layout. (Task 3)
2. **Monitor que sumiu, resolução menor, janela minimizada ao fechar ou `window.json` corrompido**: o app abre no monitor principal, inteiro na tela. (Task 6)
3. **Um nome exportado/importado errado na divisão em módulos**: hoje isso deixaria a página em branco; um teste tem de pegar. (Task 2)
4. **Evento de estado com valor desconhecido, ou antes das sessões carregarem**: a pílula mostra "Parado", sem erro. (Task 5)
5. **Clique duplo em botão com ação em andamento** (Sugestões, Salvar, Testar IA): a ação roda uma vez só. (Task 4)

---

## File Structure

- `lmu_setup_coach/web/js/` (novo): `main.js`, `state.js`, `api.js`, `dom.js`, `format.js`, `helpers.js` (etapa 1), `status.js`, `sessions.js`, `laps.js`, `map.js`, `corner.js`, `suggestions.js`, `chat.js`, `versions.js`, `settings.js`, `ui/toast.js`, `ui/confirm.js`, `ui/busy.js`, `ui/popover.js`.
- `lmu_setup_coach/web/css/` (novo): `tokens.css`, `base.css`, `components.css`, `screens.css`. Sai `web/style.css`; sai `web/app.js`.
- `lmu_setup_coach/web/fonts/` (novo): 7 arquivos `.woff2` e as duas licenças. `lmu_setup_coach/web/icons/` (novo): `icons.svg` e `LICENSE-Lucide.txt`.
- `lmu_setup_coach/window_state.py` (novo): estado e geometria da janela.
- `lmu_setup_coach/server.py` (`.woff2`), `lmu_setup_coach/app.py` (`_open_webview`, `run`), `web/index.html`, `web/strings.js`, `README.md` (créditos) (alterar).
- Testes: `tests/test_window_state.py`, `tests/web/modules.test.mjs`, `tests/web/topbar.test.mjs`, `tests/web/busy.test.mjs` (novos); `tests/test_web_assets.py`, `tests/test_app.py` (alterar).

---

### Task 1: Testes da página enxergam a pasta `web/` inteira; servidor entrega `.woff2`

**Files:**
- Modify: `tests/test_web_assets.py`, `lmu_setup_coach/server.py` (`CONTENT_TYPES`)

**Interfaces:**
- Produces (em `tests/test_web_assets.py`): `web_files(*suffixes: str) -> list[Path]` (todos sob `web/`, recursivo, ordenados); `all_js() -> str` (todo `.js` sob `web/` menos `strings.js`, concatenado); `all_css() -> str` (todo `.css`, na ordem em que `index.html` os carrega quando houver mais de um; por ora só `style.css`). `_js_function` e `_rule` passam a ser usados sobre `all_js()`/`all_css()`.

- [ ] **Step 1: Testes que falham** — `test_server_serves_fonts(tmp_path)`: pasta web temporária com `index.html` e `fonts/x.woff2` (bytes `b"wOF2"`), `CoachServer(Api(), tmp_web, token="t")`; `GET /fonts/x.woff2` → 200 e `Content-Type` `font/woff2`. `test_javascript_syntax` passa a ser parametrizado por `web_files(".js")` (cobre `js/helpers.js` sem lista fixa).
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q` → `test_server_serves_fonts` falha (`application/octet-stream`).
- [ ] **Step 3: Implementar** — `".woff2": "font/woff2"` em `CONTENT_TYPES`; trocar em todos os testes `read("app.js")`/`(WEB / "app.js").read_text(...)` por `all_js()` e `read("style.css")`/`(WEB / "style.css")...` por `all_css()`, inclusive nos testes de chaves de `T` (usadas em qualquer módulo) e de `SETTINGS_FIELDS`.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Commit** — `test: testes da página cobrem a pasta web inteira`.

---

### Task 2: `app.js` dividido em módulos (sem mudar comportamento)

**Files:**
- Create: os módulos de `web/js/` listados em File Structure (menos `helpers.js`, que já existe), `tests/web/modules.test.mjs`
- Delete: `web/app.js`
- Modify: `web/index.html`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `web/js/helpers.js` (etapa 1).
- Produces — quem exporta o quê (as funções mudam de arquivo, não de nome nem de assinatura):
  - `dom.js`: `$`, `h`, `s`, `SVG_NS`, e `icon` (Task 4). `format.js`: `fmtTime`, `fmtNum`, `fmtWhen`. `state.js`: `state`, `PHASES`, `TOKEN`. `api.js`: `api`, `apiRetry`, `guarded`.
  - `ui/toast.js`: `toast`. `ui/confirm.js`: `confirmDialog`.
  - `status.js`: `statusText`, `renderContext`, `renderStatus`, `onStatus`, `connectEvents`.
  - `sessions.js`: `setupSummary`, `renderSessionSetups`, `loadSessions`, `bestLap`, `loadSession`, `loadLap`, `renderAll`.
  - `laps.js`: `renderLaps`, `virtualEntry`, `normalize`, `setLapExcluded`.
  - `map.js`: `worstSide`, `hasFeeling`, `renderSummary`, `renderMinimap`, `renderZone`, `setupCalibration`.
  - `corner.js`: `renderPanel`, `zebraButtons`, `feelButtons`, `setFeeling`, `selectCornerByRef`.
  - `suggestions.js`: `runSuggest`, `offerBaseChoice`, `renderBaseChoice`, `proposalItem`, `shortProvider`, `opportunitiesBlock`, `renderSuggestions`, `saveSuggestion`.
  - `chat.js`: de `newChatState` a `deleteArchived` (como em `app.js` hoje).
  - `versions.js`: `loadVersions`, `versionItem`, `renderVersions`, `runCompare`, `excludedOf`, `pairCell`, `renderCompare`, `saveUnnamed`.
  - `settings.js`: `SETTINGS_FIELDS`, `aiProvider`, `aiSettingsBody`, `renderAiSection`, `loadAiSection`, `saveAiKey`, `testAi`, `setupAiSection`, `setupSettings`.
  - `main.js`: `init` e a única linha que roda ao carregar, `document.addEventListener("DOMContentLoaded", init)`.
- `index.html`: `<script src="strings.js"></script>` seguido de `<script type="module" src="js/main.js"></script>`.

- [ ] **Step 1: Testes que falham**

```js
// tests/web/modules.test.mjs — liga todos os módulos sem navegador: um nome importado que não existe falha aqui
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

globalThis.document = { querySelector: () => null, querySelectorAll: () => [], addEventListener() {} };
vm.runInThisContext(readFileSync(new URL("../../lmu_setup_coach/web/strings.js", import.meta.url), "utf8"));

test("todos os módulos se ligam", async () => {
  const main = await import("../../lmu_setup_coach/web/js/main.js");
  assert.equal(typeof main.init, "function");
});
```

Em `tests/test_web_assets.py`: `test_index_references_local_assets_only` exige `src="strings.js"` antes de `type="module" src="js/main.js"` e que `web/app.js` não exista; novo `test_only_main_runs_code_on_load`: `"DOMContentLoaded"` aparece só em `js/main.js`.
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q` → falham (`js/main.js` inexistente).
- [ ] **Step 3: Mover o código** — cada função para o seu módulo, com `import`/`export` explícitos; `state.js` lê o token no carregamento (`document.querySelector` existe no navegador e no stub do teste). Ciclos entre módulos são aceitos porque nada roda antes de `init()`.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Conferir na prévia** (`python -m lmu_setup_coach.preview`), console sem erros e o mesmo comportamento de antes: trocar sessão e volta, clicar curva, marcar e desmarcar sensação, volta virtual, gerar Sugestões (regras), escolher setup base se pedir, abrir Versões e comparar, abrir o chat e uma conversa antiga, abrir e cancelar Configurações.
- [ ] **Step 6: Commit** — `refactor: página dividida em módulos por tela`.

---

### Task 3: Tokens, tipografia e fontes empacotadas

**Files:**
- Create: `web/css/tokens.css`, `web/css/base.css`, `web/css/components.css`, `web/css/screens.css`, `web/fonts/*`
- Delete: `web/style.css`
- Modify: `web/index.html` (quatro `<link>`, nessa ordem), `web/js/map.js` (texto "sem mapa" com classe `map-empty` em vez de `fill: "#9aa4b2"`), `web/js/laps.js`, `web/js/sessions.js`, `web/js/versions.js` (tempos com classe `mono`), `tests/test_web_assets.py`, `README.md`

**Interfaces:**
- Produces: as variáveis da seção Global Constraints em `tokens.css`; classes utilitárias `.mono` (JetBrains Mono) e `.muted` (`--text-muted`) em `base.css`; `@font-face` em `base.css` com `font-display: swap`, família `"Inter", "Segoe UI", system-ui, sans-serif` no `body` e `"JetBrains Mono", Consolas, monospace` em `.mono`.
- Fontes (baixar uma vez; licenças são o `LICENSE` de cada pacote):
  - `https://cdn.jsdelivr.net/npm/@fontsource/inter@5.3.2/files/inter-latin-{400,500,600,700}-normal.woff2` → `web/fonts/` e `.../@fontsource/inter@5.3.2/LICENSE` → `web/fonts/LICENSE-Inter.txt`;
  - `https://cdn.jsdelivr.net/npm/@fontsource/jetbrains-mono@5.3.1/files/jetbrains-mono-latin-{400,500,600}-normal.woff2` → `web/fonts/` e `.../@fontsource/jetbrains-mono@5.3.1/LICENSE` → `web/fonts/LICENSE-JetBrainsMono.txt`.
- Troca de nomes ao reescrever o CSS: `--panel` → `--surface-1`; `--text` (antigo, quase branco) → `--text-strong`; `--muted` → `--text-muted`; `--ok` (antigo, cinza) → `--neutral`; `--good` → `--ok`. Erro e aviso de toast deixam os fundos `#3a1d1d`/`#16301f` e passam a `--surface-3` com borda/ícone em `--bad`/`--ok`. Barras de rolagem: alça `--line-strong`, ao passar `--scroll-hover`.

- [ ] **Step 1: Testes que falham** (em `tests/test_web_assets.py`; `_bodies(css)` devolve os pares seletor/corpo de cada bloco)
  - `test_tokens_have_the_spec_values`: cada par da lista de tokens de cor aparece em `css/tokens.css` como `--nome: #valor`.
  - `test_colors_only_come_from_tokens`: nenhum corpo de bloco fora de `tokens.css` tem `#[0-9a-fA-F]{3,8}\b`; nenhum `.js` tem string que seja só uma cor (`["']#[0-9a-fA-F]{3,8}["']`).
  - `test_font_sizes_follow_the_scale`: todo `font-size:` fora de `tokens.css` começa com `var(--fs-`.
  - `test_purple_is_only_for_the_best_lap`: todo bloco que usa `var(--best)` tem `best` no seletor.
  - `test_unstable_kerb_is_yellow`: o bloco de `button[aria-pressed="true"].unstable` usa `var(--warn)`.
  - `test_fonts_are_bundled_with_fallback`: os 7 `.woff2` existem com mais de 10 000 bytes; `base.css` tem `font-display: swap`, `"Segoe UI"` na família do `body` e um `url("../fonts/<arquivo>")` para cada um; o servidor entrega `/fonts/inter-latin-400-normal.woff2` como `font/woff2`.
  - Atualizar `test_lap_setup_name_is_a_small_subtitle_on_its_own_line` para `font-size: var(--fs-xs)` e `test_index_references_local_assets_only` para os quatro `<link>` de `css/` (nessa ordem) e a ausência de `style.css`.
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q`.
- [ ] **Step 3: Implementar** — baixar fontes e licenças (curl, URLs acima); reescrever o CSS atual nos quatro arquivos usando só tokens (tokens / base: reset, fontes, `body`, títulos, rolagem / components: vazio por ora, a Task 4 preenche / screens: o resto, mesma disposição de hoje); `li.best` e o tempo da melhor volta em `--best`; zebra instável em `--warn`; destaque (volta escolhida, foco) em `--accent`. README, em "Licença e créditos": Inter e JetBrains Mono (SIL OFL 1.1), com o caminho das licenças.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Conferir na prévia** em 1280×820 ao lado do conceito: cores e fontes iguais às do conceito; no console `document.fonts.check("14px Inter") && document.fonts.check("14px 'JetBrains Mono'")` → `true`; roxo só na melhor volta; zebra instável amarela; a volta escolhida não parece mais "understeer".
- [ ] **Step 6: Commit** — `feat: tokens visuais e fontes do app`.

---

### Task 4: Ícones e componentes compartilhados

**Files:**
- Create: `web/icons/icons.svg`, `web/icons/LICENSE-Lucide.txt`, `web/js/ui/busy.js`, `web/js/ui/popover.js`, `tests/web/busy.test.mjs`
- Modify: `web/css/components.css`, `web/js/dom.js` (`icon`), `web/js/ui/toast.js`, `web/js/ui/confirm.js`, `web/js/corner.js` (sensações como `.segmented`), `web/js/suggestions.js`, `web/js/settings.js`, `web/js/map.js` (botões com `withBusy`), `web/index.html` (`#toasts`), `web/strings.js`, `tests/test_web_assets.py`, `README.md`

**Interfaces:**
- Produces:
  - `icons.svg`: um `<symbol id="i-<nome>" viewBox="0 0 24 24">` por ícone de `lucide-static@1.91.0` (`https://cdn.jsdelivr.net/npm/lucide-static@1.91.0/icons/<nome>.svg`, só os elementos internos, sem atributos de traço): `sliders-horizontal`, `sparkles`, `zap`, `chevron-down`, `chevron-right`, `x`, `trash-2`, `rotate-ccw`, `flag`, `triangle-alert`, `message-square`, `history`, `check`, `info`, `send-horizontal`, `plus`. Licença: `.../lucide-static@1.91.0/LICENSE`.
  - `icon(name: string, label?: string) -> SVGSVGElement` em `dom.js`: `<svg class="icon">` com `<use href="icons/icons.svg#i-<name>">`; sem `label`, `aria-hidden="true"`; com `label`, `role="img"` e `aria-label`. `.icon` em `components.css`: 16×16, `stroke: currentColor`, `fill: none`, `stroke-width: 2`, pontas redondas.
  - `withBusy(button, fn: () => Promise<T>) -> Promise<T | undefined>` em `ui/busy.js`: se o botão já tem `aria-busy="true"`, devolve sem chamar `fn`; senão marca `disabled`, `aria-busy="true"` e a classe `is-busy` (spinner por CSS, o rótulo fica), chama `fn` e desfaz tudo no `finally`.
  - `toast(message: string, opts?: {kind?: "error" | "info"}) -> void` em `ui/toast.js`: pilha `<div id="toasts" class="toast-stack" aria-live="polite">` no canto inferior direito; cada aviso tem ícone (`triangle-alert` ou `info`), texto e botão fechar (`aria-label` `T.close`); erro (padrão) fica até ser fechado e tem `role="alert"`; informação some em 6000 ms; no máximo 3 (o mais antigo sai). As chamadas `toast(msg, true)` viram `toast(msg, { kind: "info" })`.
  - `bindPopover(trigger: HTMLElement, panel: HTMLElement) -> void` em `ui/popover.js`: clicar abre/fecha (`aria-expanded`), Esc e clique fora fecham e devolvem o foco ao gatilho.
  - Classes em `components.css`: `.btn`, `.btn-primary` (fundo `--accent`, texto `--on-accent`), `.btn-secondary` (borda `--line-strong`), `.btn-ghost` (só ícone, 32×32), `.btn-danger` (`--bad`), `.is-busy`; `.chip`, `.badge` (+ `.badge-best`, `.badge-warn`, `.badge-us`, `.badge-os`), `.card`, `.segmented` (grupo de botões com `aria-pressed`; mantém as classes `under`/`ok`/`over`/`unstable` para a cor do marcado), `.popover`, `[data-tip]` (dica por CSS no hover e no foco), `.toast-stack`, `dialog.modal` (Configurações e confirmação).
- Strings novas: `close: "Fechar"`.

- [ ] **Step 1: Testes que falham**

```js
// tests/web/busy.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { withBusy } from "../../lmu_setup_coach/web/js/ui/busy.js";

const fakeButton = () => {
  const attrs = {}, classes = new Set();
  return { disabled: false, attrs, classes,
    setAttribute: (k, v) => { attrs[k] = v; }, removeAttribute: (k) => { delete attrs[k]; },
    getAttribute: (k) => attrs[k] ?? null,
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) } };
};
test("segundo clique durante a ação não roda de novo", async () => {
  const b = fakeButton();
  let runs = 0, release;
  const first = withBusy(b, () => { runs++; return new Promise((r) => { release = r; }); });
  assert.equal(b.disabled, true);
  await withBusy(b, async () => { runs++; });
  release("ok");
  assert.equal(await first, "ok");
  assert.equal(runs, 1);
  assert.equal(b.disabled, false);
  assert.equal(b.getAttribute("aria-busy"), null);
});
test("erro na ação também libera o botão", async () => {
  const b = fakeButton();
  await assert.rejects(withBusy(b, async () => { throw new Error("x"); }));
  assert.equal(b.disabled, false);
});
```

Em `tests/test_web_assets.py`: `test_icon_sprite_has_every_icon_used` (todo `icon("<nome>"` de `all_js()` e todo `#i-<nome>` de `index.html` existe como `<symbol id="i-<nome>"` em `icons/icons.svg`); `test_every_page_button_has_a_variant` (todo `<button` de `index.html` tem `class="btn ` seguido de uma das quatro variantes); `test_toasts_stack_bottom_right` (`index.html` tem `id="toasts"`; o bloco `.toast-stack` tem `bottom:` e `right:`); `test_motion_respects_reduced_motion` (`all_css()` tem `prefers-reduced-motion: reduce`).
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q`.
- [ ] **Step 3: Implementar** — baixar os ícones e montar o sprite; componentes; usar `withBusy` em Sugestões e Ajustes por IA (dentro de `runSuggest`: o texto "Gerando…" vai no `<span>` do rótulo, não no botão inteiro, para não apagar o ícone), Salvar nova versão, Testar IA, Calibrar; sensações e zebra como `.segmented`; botões de `index.html` (Configurações, calibrar, diálogos) com `.btn` e variante; README com o crédito do Lucide (ISC).
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Conferir na prévia** — clique duplo rápido em "Sugestões" gera uma vez só, com spinner no botão; um erro (ex.: Testar IA sem chave) aparece embaixo à direita e só sai ao fechar; marcar sensação e zebra continua funcionando com o controle segmentado; ícones visíveis.
- [ ] **Step 6: Commit** — `feat: ícones e componentes compartilhados`.

---

### Task 5: Barra superior nova

**Files:**
- Create: `tests/web/topbar.test.mjs`
- Modify: `web/index.html` (`<header id="topbar">` no lugar de `#statusbar`), `web/js/status.js`, `web/js/sessions.js` (`renderAll`), `web/js/helpers.js`, `web/js/main.js`, `web/css/screens.css`, `web/strings.js`, `tests/test_web_assets.py`

**Interfaces:**
- Produces:
  - `connectionView(status: {state?: string, current_lap?: number, setup_label?: string | null} | null, t: {connNoGame: string, connWaiting: string, connRecording: (n, setup) => string, connStopped: string}) -> {tone: "off" | "wait" | "rec" | "idle", text: string, help: boolean}` em `helpers.js`: `sem_jogo` → `off`, `t.connNoGame`, `help: true`; `aguardando_carro` → `wait`, `t.connWaiting`; `gravando` → `rec`, `t.connRecording(current_lap, setup_label)`; qualquer outro valor ou `null` → `idle`, `t.connStopped`; `help` só em `off`.
  - `#topbar` (altura 48 px, uma linha, sem quebra): marca (`<span class="brand" data-t="brand">`); pílula `<button id="conn" class="pill" aria-controls="conn-pop" aria-expanded="false">` com `<span class="dot">` (cor por `data-tone`: `off`/`idle` cinza, `wait` cinza pulsando devagar, `rec` vermelho pulsando) e `<span id="conn-text">`; `<div id="conn-pop" class="popover" hidden><p data-t="connHelp"></p></div>` ligado com `bindPopover` (a pílula só abre o popover quando `help`); `#state-context` (como hoje, cortado com reticências e com `title`); à direita `#btn-suggest-ai` (`.btn-secondary`, ícone `sparkles`, rótulo `<span data-t="suggestAi">`), `#btn-suggest` (`.btn-primary`, ícone `zap`, `<span data-t="suggestGo">`), `#btn-settings` (`.btn-ghost`, ícone `sliders-horizontal`, `aria-label` e `data-tip` = `T.settings`).
  - Sem volta válida na sessão aberta, os dois botões de sugestão ficam desabilitados com `data-tip` = `T.needValidLap`.
- Strings: novas `brand: "Setup Coach"`, `suggestGo: "Gerar sugestões"`, `connNoGame: "LMU não encontrado"`, `connHelp: "Abra o LMU e ative Settings > Gameplay > Enable Plugins. O app conecta sozinho."`, `connWaiting: "Aguardando você entrar no carro"`, `connRecording: (n, setup) => (setup ? \`Gravando volta ${n} · ${setup}\` : \`Gravando volta ${n}\`)`, `connStopped: "Parado"`, `needValidLap: "Precisa de pelo menos uma volta válida"`. Saem as que ficarem sem uso (`connected`, `noGame`, `waitingCar`, `recordingLap`, `stopped` e o `suggest` antigo se não sobrar uso) — o teste de chaves sem uso cobra isso.

- [ ] **Step 1: Testes que falham**

```js
// tests/web/topbar.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { connectionView } from "../../lmu_setup_coach/web/js/helpers.js";

const t = { connNoGame: "sem", connWaiting: "esperando", connStopped: "parado",
  connRecording: (n, s) => `gravando ${n}${s ? " " + s : ""}` };
test("estados da pílula", () => {
  assert.deepEqual(connectionView({ state: "sem_jogo" }, t), { tone: "off", text: "sem", help: true });
  assert.deepEqual(connectionView({ state: "aguardando_carro" }, t), { tone: "wait", text: "esperando", help: false });
  assert.deepEqual(connectionView({ state: "gravando", current_lap: 7, setup_label: "V3" }, t),
    { tone: "rec", text: "gravando 7 V3", help: false });
  assert.deepEqual(connectionView({ state: "outro" }, t), { tone: "idle", text: "parado", help: false });
  assert.deepEqual(connectionView(null, t), { tone: "idle", text: "parado", help: false });
});
```

Em `tests/test_web_assets.py`: `test_topbar_has_one_primary_action` (dentro de `<header id="topbar">`: exatamente um `btn-primary`, e é `#btn-suggest`; existem `#conn`, `#conn-pop`, `#btn-suggest-ai`, `#btn-settings`); `test_ai_button_exists_and_uses_mode_ia` passa a aceitar o `data-t="suggestAi"` num `<span>` dentro de `#btn-suggest-ai`; `test_status_bar_shows_car_track_and_setup_when_not_recording` continua valendo com `#state-context` dentro de `#topbar`; `test_page_never_scrolls_and_the_bar_never_wraps` (etapa 1) passa a olhar `_rule(css, "#topbar")`.
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q`.
- [ ] **Step 3: Implementar** — `renderStatus` usa `connectionView(st, T)` (sai `statusText`); a pílula pulsa por CSS (`@keyframes`, desligado com movimento reduzido); `renderAll` liga/desliga os botões e a dica.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Conferir na prévia** em 960, 1280 e 1920 px: barra com 48 px e uma linha só; pílula cinza "LMU não encontrado" abre e fecha o popover (Esc fecha); "Gerar sugestões" é o único botão preenchido; numa sessão sem volta válida os dois botões ficam apagados com a dica.
- [ ] **Step 6: Commit** — `feat: barra superior nova`.

---

### Task 6: Janela que abre maximizada e lembra o estado

**Files:**
- Create: `lmu_setup_coach/window_state.py`, `tests/test_window_state.py`
- Modify: `lmu_setup_coach/app.py` (`_open_webview`, `run`), `tests/test_app.py`

**Interfaces:**
- Produces (em `window_state.py`):
  - `@dataclass(frozen=True) Screen(x: int, y: int, width: int, height: int)`; `@dataclass(frozen=True) WindowState(maximized: bool, x: int, y: int, width: int, height: int)`; `@dataclass(frozen=True) Geometry(x: int | None, y: int | None, width: int, height: int, maximized: bool)`.
  - `MIN_SIZE = (900, 600)`, `RESTORE_FRAC = 0.85`.
  - `load_window_state(app_dir: Path) -> WindowState | None` (`window.json`; ausente ou ilegível → `None`); `save_window_state(app_dir: Path, st: WindowState) -> None` (`atomic_write_text`; `OSError` vira log, não erro).
  - `initial_geometry(saved: WindowState | None, screens: list[Screen]) -> Geometry` — regras:
    - principal = a tela com `x == 0 and y == 0`, senão a primeira; sem telas → `Geometry(None, None, 1280, 820, saved.maximized if saved else True)`;
    - `casa` = a tela que contém o ponto `(saved.x + 50, saved.y + 50)` (pega também a posição −8,−8 de janela maximizada);
    - `centralizada(tela)`: largura e altura = `round(85%)` da tela, centralizada nela (divisão inteira);
    - sem estado → `centralizada(principal)`, maximizada; estado maximizado → `centralizada(casa ou principal)`, maximizada;
    - estado normal com `casa` → tamanho do estado limitado entre `MIN_SIZE` e o tamanho da `casa`, posição limitada para a janela caber inteira nela; sem `casa` → `centralizada(principal)`, não maximizada.
  - `class WindowTracker(start: Geometry)`: `on_moved(x, y)` (ignora `x` ou `y` ≤ −30000, janela minimizada), `on_resized(width, height)`, `on_maximized()`, `on_restored()`, `state() -> WindowState` (últimos valores recebidos).
- `app._open_webview(url: str, app_dir: Path) -> None`: geometria de `initial_geometry(load_window_state(app_dir), [Screen(s.x, s.y, s.width, s.height) for s in webview.screens])`; `webview.create_window(WINDOW_TITLE, url, x=g.x, y=g.y, width=g.width, height=g.height, maximized=g.maximized, min_size=MIN_SIZE, background_color="#0d1117")`; liga `events.moved`, `resized`, `maximized`, `restored` ao `WindowTracker` e `events.closing` a `save_window_state(app_dir, tracker.state())`. Em `run`, o padrão passa a ser `lambda url: _open_webview(url, config.app_dir)`. `--browser` não muda.

- [ ] **Step 1: Testes que falham**

```python
# tests/test_window_state.py
WIDE = Screen(0, 0, 2560, 1440)

def test_first_run_opens_maximized_with_85_percent_to_restore():
    assert initial_geometry(None, [WIDE]) == Geometry(192, 108, 2176, 1224, True)

def test_maximized_comes_back_on_the_same_monitor():
    second = Screen(2560, 0, 1920, 1080)
    g = initial_geometry(WindowState(True, 2552, -8, 1936, 1096), [WIDE, second])
    assert g == Geometry(2704, 81, 1632, 918, True)

def test_normal_window_keeps_its_place():
    assert initial_geometry(WindowState(False, 100, 100, 1400, 900), [WIDE]) == Geometry(100, 100, 1400, 900, False)

def test_window_from_a_missing_monitor_opens_on_the_primary():
    assert initial_geometry(WindowState(False, 5000, 100, 1400, 900), [WIDE]) == Geometry(192, 108, 2176, 1224, False)

def test_too_big_window_is_clamped_to_the_screen():
    assert initial_geometry(WindowState(False, -10, -10, 3000, 2000), [WIDE]) == Geometry(0, 0, 2560, 1440, False)

def test_primary_is_the_screen_at_origin():
    left = Screen(-1920, 0, 1920, 1080)
    assert initial_geometry(None, [left, WIDE]) == Geometry(192, 108, 2176, 1224, True)

def test_tracker_ignores_minimized_position():
    t = WindowTracker(Geometry(192, 108, 2176, 1224, True))
    t.on_restored(); t.on_moved(10, 20); t.on_resized(1000, 700)
    assert t.state() == WindowState(False, 10, 20, 1000, 700)
    t.on_moved(-32000, -32000)
    assert t.state().x == 10
    t.on_maximized()
    assert t.state().maximized is True

def test_state_file_roundtrip_and_corruption(tmp_path):
    save_window_state(tmp_path, WindowState(False, 1, 2, 1000, 700))
    assert load_window_state(tmp_path) == WindowState(False, 1, 2, 1000, 700)
    (tmp_path / "window.json").write_text("{x", "utf-8")
    assert load_window_state(tmp_path) is None

# tests/test_app.py
def test_window_opens_with_the_app_dir(config, monkeypatch):
    seen = []
    monkeypatch.setattr(app, "_open_webview", lambda url, app_dir: seen.append(app_dir))
    run(config, open_telemetry=lambda: FakeTel(two_laps()), fetch_garage=no_garage)
    assert seen == [config.app_dir]
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_window_state.py tests/test_app.py -q`.
- [ ] **Step 3: Implementar** `window_state.py` e a ligação em `app.py`.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS; `python -m lmu_setup_coach --selftest` continua OK.
- [ ] **Step 5: Conferência com o Felipe** — pedir que ele rode `.venv\Scripts\python -m lmu_setup_coach --app-dir %TEMP%\lmu-preview` (a cópia da prévia: nada é gravado nos dados reais): abre maximizado e sem clarão branco; tirar do maximizado → ~85% centralizado; mudar de tamanho, fechar e abrir → volta igual; maximizar, fechar e abrir → volta maximizado. Conferir `%TEMP%\lmu-preview\window.json`.
- [ ] **Step 6: Commit** — `feat: janela abre maximizada e lembra tamanho e posição`.
