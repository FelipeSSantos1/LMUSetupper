# Redesenho da UI — Etapa 4 "Dado no visual" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O mapa igual ao conceito (traçado pintado por fase, marcadores fora do traçado, largada e sentido, barra de distribuição, rodapé com chips e a zona num popover), ocupando a coluna sem rolagem; a aba Curva em cartões com régua; Sugestões em cartões com rodapé fixo; Versões em linha do tempo com a comparação colorida.

**Architecture:** O Python passa a mandar no minimapa a distância de cada ponto e os limites de cada fase de cada curva (mesma regra de `_phase_masks`, agora numa função só), e a folga mínima configurada junto com o detalhe da volta. A geometria do mapa (cortar o traçado entre duas distâncias, posicionar marcadores fora do traçado, marca de largada) vai para um módulo puro novo, `web/js/mapgeo.js`, testado com `node --test`. `map.js`, `corner.js`, `suggestions.js` e `versions.js` são reescritos por dentro mantendo as funções exportadas que os outros módulos já usam.

**Tech Stack:** Python 3.12 (numpy), página em HTML/CSS/JS puros (módulos ES), SVG feito com `s()` de `dom.js`, testes pytest + `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-12-redesenho-ui-design.md` (seções 5.3, 5.5 — Mapa, Aba Curva, Aba Sugestões, Aba Versões — 5.8 e 5.9 etapa 4). Referência de aparência: `docs/superpowers/specs/2026-12-12-redesenho-ui-conceito/index.html` (traçado nas linhas ~320–357, cartões de fase nas ~300–312). Pendências pequenas: `docs/superpowers/plans/2026-12-12-redesenho-ui-pendencias.md`.

## Global Constraints

- Trabalho no branch `redesenho-ui`; commit por caminho, mensagem terminando com uma linha em branco e `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; nada de push, nada na `main`.
- Testes e conferências nunca escrevem em `%APPDATA%\LMUSetupCoach` nem na pasta de setups do LMU. Conferência visual só pela prévia: `.venv/Scripts/python.exe -m lmu_setup_coach.preview --port <porta>` (serve uma cópia em `%TEMP%\lmu-preview`).
- Cores em hexadecimal só em `web/css/tokens.css`; `font-size` só com `--fs-*`; espaçamentos novos com `--sp-*`.
- Roxo (`--best`) só para a melhor volta (lista de voltas, cabeçalho do mapa e melhor volta em Versões). Zebra instável em amarelo (`--warn`).
- Cores do lado: understeer `--us`, oversteer `--os`, neutro `--neutral` (traçado) / `--neutral-fill` (marcador); destaque/seleção `--accent`.
- Nada de `innerHTML`; tudo com `h()`/`s()` de `dom.js`. Nenhum pedido a hosts externos.
- Textos novos só em `web/strings.js` (objeto `T`), em português; termos de dinâmica em inglês (understeer, oversteer).
- Listeners globais ligados uma vez (funções `setup*` chamadas de `init`); elementos refeitos a cada render ganham listeners próprios.
- Guardas existentes continuam: `state.seq` em `loadSession`/`loadLap`, `sid !== state.sessionId` depois de cada `await`, `state.chat !== chat` no chat.
- A página nunca rola inteira; cada coluna/painel rola sozinho. A 1280 e a 2560 px a legenda e o chip da zona ficam visíveis sem rolar a coluna do mapa.
- Comandos: `.venv/Scripts/python.exe -m pytest -q` (completo), `export PATH="$PATH:/c/Program Files/nodejs"; node --test tests/web/*.test.mjs`, `.venv/Scripts/python.exe -m lmu_setup_coach.app --selftest` → `selftest ok`.

## Review Focus

1. Curva no começo/fim da volta (fase que atravessa a linha de chegada, `start` > `end` depois do wrap, ou limites fora de `[0, length]`): o trecho pintado não pode virar uma linha cruzando o mapa. → teste `pathSlice` com limites fora da faixa (Task 1).
2. Volta sem zona calibrada ou fase sem balanço (`side == null`): traçado na cor base, marcador cinza, régua sem zona e sem ponto, nenhum erro. → testes em Task 2 (`segmentSide`) e Task 3 (`rulerScale` com `zone` nulo e valor nulo).
3. Duas curvas muito próximas (C5/C6 de Watkins Glen, apex a ~60 m): os marcadores não se sobrepõem nem caem em cima do traçado. → teste `placeMarkers` (Task 1).
4. Volta virtual: cabeçalho "Volta virtual · N voltas", cartões só de leitura com votos; nenhum botão de sensação. → teste de estrutura (Task 3).
5. Sugestão salva, depois outra gerada: o rodapé volta a "Salvar nova versão · N mudanças" e não mostra o "Salvo como" antigo; rodapé desabilitado com 0 marcadas. → teste `saveFooterState` (Task 4).

---

## File Structure

- `lmu_setup_coach/core/corner_stats.py` — nova `phase_bounds(c)`; `_phase_masks` passa a usá-la.
- `lmu_setup_coach/core/session_view.py` — `build_minimap` manda `dist`, `length` e `phases` por curva.
- `lmu_setup_coach/api.py` — `lap` e `virtual` mandam `floor_min_mm`.
- `lmu_setup_coach/web/js/mapgeo.js` (novo, puro) — `pathSlice`, `placeMarkers`, `startMark`.
- `lmu_setup_coach/web/js/helpers.js` — `sideCounts`, `cornerTooltip`, `rulerScale`, `rulerPct`, `saveFooterState`, `deltaClass`, `bestVersionId`.
- `lmu_setup_coach/web/js/map.js` — desenho novo do mapa, cabeçalho com barra, rodapé com chips e popover da zona.
- `lmu_setup_coach/web/js/corner.js` — aba Curva em cartões.
- `lmu_setup_coach/web/js/suggestions.js` — cartões, rodapé fixo, estado vazio com os dois botões.
- `lmu_setup_coach/web/js/versions.js` — linha do tempo e comparação colorida.
- `lmu_setup_coach/web/index.html`, `web/strings.js`, `web/css/screens.css`, `web/css/components.css`.
- Testes: `tests/core/test_session_view.py`, `tests/core/test_corner_stats.py`, `tests/test_api.py`, `tests/web/mapgeo.test.mjs` (novo), `tests/web/panels.test.mjs` (novo), `tests/test_web_assets.py`.

---

### Task 1: Minimapa com fases e geometria do mapa

**Files:**
- Modify: `lmu_setup_coach/core/corner_stats.py`, `lmu_setup_coach/core/session_view.py`
- Create: `lmu_setup_coach/web/js/mapgeo.js`
- Test: `tests/core/test_corner_stats.py`, `tests/core/test_session_view.py`, `tests/web/mapgeo.test.mjs`

**Interfaces:**
- Produces (Python): `phase_bounds(c: Corner) -> dict[str, tuple[float, float]]` com chaves `"entrada"`, `"meio"`, `"saida"`; `build_minimap(...)` devolve `{"points": [[x, y]...], "dist": [m...], "length": float, "corners": [{"n", "x", "y", "phases": {"entrada": [a, b], "meio": [a, b], "saida": [a, b]}}]}`. `dist[i]` é a distância (m, 1 casa) do ponto `i`; `len(dist) == len(points)`.
- Produces (JS, `mapgeo.js`, sem DOM e sem `T`):
  - `pathSlice(points: number[][], dist: number[], a: number, b: number) -> number[][]` — pontos do traçado entre as distâncias `a` e `b` (m), com as pontas interpoladas; `a`/`b` presos em `[dist[0], dist.at(-1)]`; `[]` se `b <= a` depois de presos.
  - `placeMarkers(points: number[][], corners: {n, x, y}[], opts = { offset: 110, radius: 42 }) -> {n, x, y, ax, ay}[]` — `ax, ay` = apex; `x, y` = centro do marcador, fora do traçado com linha guia do apex até ele.
  - `startMark(points: number[][]) -> { x, y, angle }` — ponto de largada (`points[0]`) e ângulo em graus do sentido (de `points[0]` para o primeiro ponto a ≥ 30 unidades dele).

- [ ] **Step 1: Testes que falham (Python)**

```python
# tests/core/test_corner_stats.py
from lmu_setup_coach.core.corner_stats import phase_bounds
from lmu_setup_coach.core.track_map import Corner

def test_phase_bounds_follow_the_mask_rule():
    c = Corner(5, 400.0, 500.0, 700.0)  # m = 0.10 * 300 = 30
    assert phase_bounds(c) == {"entrada": (400.0, 470.0), "meio": (470.0, 530.0), "saida": (530.0, 700.0)}
```

```python
# tests/core/test_session_view.py
def test_minimap_sends_distance_and_phase_bounds(tmp_path):
    s = make_session(tmp_path)
    tm, laps, _ = analyze_session(s, tmp_path / "app")
    lap = load_lap(s / laps[0].file, track_length=tm.length)
    mm = build_minimap(lap, tm, max_points=200)
    assert len(mm["dist"]) == len(mm["points"])
    assert mm["dist"] == sorted(mm["dist"]) and mm["dist"][0] == pytest.approx(0, abs=1)
    assert mm["length"] == pytest.approx(lap.length, abs=1)
    for c, corner in zip(mm["corners"], tm.corners):
        assert c["phases"]["entrada"][0] == pytest.approx(corner.start)
        assert c["phases"]["saida"][1] == pytest.approx(corner.end)
        assert c["phases"]["entrada"][1] == pytest.approx(c["phases"]["meio"][0])
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/Scripts/python.exe -m pytest tests/core/test_corner_stats.py tests/core/test_session_view.py -q -k "phase_bounds or distance_and_phase"`
Expected: FAIL (`ImportError: phase_bounds`, `KeyError: 'dist'`).

- [ ] **Step 3: Implementar**

`phase_bounds` em `corner_stats.py` com `m = PHASE_MID_FRAC * (c.end - c.start)`: entrada `(start, apex - m)`, meio `(apex - m, apex + m)`, saída `(apex + m, end)`; `_phase_masks` monta as máscaras a partir dela (mesmas desigualdades de hoje). Em `build_minimap`, `dist = [round(float(lap.dist[i]), 1) for i in idx]`, `length = round(float(lap.length), 1)`, e cada curva ganha `"phases": {k: [round(a, 1), round(b, 1)]}`. A resposta continua JSON estrito (o teste `test_views_are_strict_json` cobre).

- [ ] **Step 4: Testes JS que falham** — `tests/web/mapgeo.test.mjs`

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { pathSlice, placeMarkers, startMark } from "../../lmu_setup_coach/web/js/mapgeo.js";

const line = [[0, 0], [100, 0], [200, 0], [300, 0]];
const dist = [0, 10, 20, 30];

test("pathSlice interpola as pontas", () => {
  assert.deepEqual(pathSlice(line, dist, 5, 25), [[50, 0], [100, 0], [200, 0], [250, 0]]);
});

test("pathSlice prende limites fora da volta e devolve vazio sem trecho", () => {
  assert.deepEqual(pathSlice(line, dist, -10, 5), [[0, 0], [50, 0]]);
  assert.deepEqual(pathSlice(line, dist, 25, 99), [[250, 0], [300, 0]]);
  assert.deepEqual(pathSlice(line, dist, 20, 20), []);
  assert.deepEqual(pathSlice(line, dist, 25, 5), []);
});

test("placeMarkers tira o marcador de cima do traçado", () => {
  // quadrado 0..1000; curva no meio do lado de cima: o marcador vai para fora (y < 0)
  const sq = [];
  for (let i = 0; i <= 40; i++) sq.push([i * 25, 0]);
  for (let i = 1; i <= 40; i++) sq.push([1000, i * 25]);
  for (let i = 1; i <= 40; i++) sq.push([1000 - i * 25, 1000]);
  for (let i = 1; i < 40; i++) sq.push([0, 1000 - i * 25]);
  const [m] = placeMarkers(sq, [{ n: 1, x: 500, y: 0 }]);
  assert.equal(m.ax, 500); assert.equal(m.ay, 0);
  const minD = Math.min(...sq.map(([x, y]) => Math.hypot(x - m.x, y - m.y)));
  assert.ok(minD >= 42 + 20, `marcador a ${minD} do traçado`);
});

test("placeMarkers separa curvas vizinhas", () => {
  const sq = [];
  for (let i = 0; i <= 100; i++) sq.push([i * 10, 0]);
  const ms = placeMarkers(sq, [{ n: 5, x: 500, y: 0 }, { n: 6, x: 540, y: 0 }]);
  assert.ok(Math.hypot(ms[0].x - ms[1].x, ms[0].y - ms[1].y) >= 2 * 42 + 8);
});

test("startMark aponta no sentido da volta", () => {
  assert.deepEqual(startMark(line), { x: 0, y: 0, angle: 0 });
  assert.equal(startMark([[0, 0], [0, 50]]).angle, 90);
});
```

- [ ] **Step 5: Implementar `mapgeo.js`**

`pathSlice`: busca o índice com `dist[i] >= a`, interpola o ponto em `a` e em `b` linearmente entre vizinhos, inclui os pontos do meio. `placeMarkers` (algoritmo é escolha do construtor dentro destas regras): para cada curva, a normal do traçado no ponto mais próximo do apex (pela tangente entre vizinhos); dos dois lados, escolhe o que tem a maior distância mínima ao traçado a `offset` do apex; se ainda ficar a menos de `radius + 20` do traçado ou a menos de `2 * radius + 8` de um marcador já posto, aumenta o afastamento em passos de 20 até 3× `offset` e, se ainda colidir, gira a direção em ±30°. Números arredondados a 1 casa.

- [ ] **Step 6: Rodar**

Run: `export PATH="$PATH:/c/Program Files/nodejs"; node --test tests/web/mapgeo.test.mjs` e `.venv/Scripts/python.exe -m pytest tests/core -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add lmu_setup_coach/core/corner_stats.py lmu_setup_coach/core/session_view.py lmu_setup_coach/web/js/mapgeo.js tests/core/test_corner_stats.py tests/core/test_session_view.py tests/web/mapgeo.test.mjs
git commit -m "feat: minimapa com limites das fases e geometria do mapa"
```

---

### Task 2: Mapa novo (traçado por fase, marcadores, cabeçalho e rodapé)

**Files:**
- Modify: `lmu_setup_coach/web/js/map.js`, `lmu_setup_coach/web/js/helpers.js`, `lmu_setup_coach/web/index.html`, `lmu_setup_coach/web/strings.js`, `lmu_setup_coach/web/css/screens.css`
- Test: `tests/web/panels.test.mjs` (novo), `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `pathSlice`, `placeMarkers`, `startMark` (Task 1); `state.overview.minimap` com `dist` e `phases`; `state.detail.corners[].phases[fase].side`; `bindPopover(trigger, panel)` de `ui/popover.js`.
- Produces: `map.js` continua exportando `renderMinimap()`, `renderSummary()`, `renderZone()`, `setupCalibration()`, `worstSide(corner)`, `hasFeeling(corner)` (os outros módulos já os importam). Em `helpers.js`: `sideCounts(corners, worstSide) -> {understeer, neutro, oversteer, none}` e `cornerTooltip(n, phases, t) -> string`, com `t = { corner: T.corner, phase: T.phase, sideWord: T.sideWord }`.

Desenho (ordem das camadas no SVG, valores do conceito):
1. Traçado base fechado (`points` + `points[0]`): faixa larga `stroke-width 40` em `--surface-3`, por cima linha `12` em `--line-strong`.
2. Para cada curva da volta mostrada e cada fase: `pathSlice` entre os limites da fase, `stroke-width 20`, `stroke-linecap round`, cor pelo lado da fase (`understeer` → `--us`, `oversteer` → `--os`, `neutro` → `--neutral`); `side == null` (sem zona) → não desenha (fica a cor base).
3. Largada: traço perpendicular ao sentido em `--text-strong`, e uma seta (triângulo) ao lado apontando o `angle` de `startMark`.
4. Marcadores de `placeMarkers`: linha guia do apex ao centro em `--neutral-fill` (`stroke-width 5`); círculo `r 42` com contorno na cor de fundo do mapa (`stroke-width 7`), preenchido pelo pior lado (`--us`, `--os`; neutro e sem zona → `--neutral-fill` com número claro); número no centro (`font-size` via classe com `--fs-*` escalado no SVG é exceção aceita: atributo `font-size` em unidades do viewBox, como hoje). Selecionado: anel `r 58` em `--accent` e halo `r 76` `--accent` com opacidade .14. Curva com sensação marcada: anel tracejado `r 52`. Cada marcador é `role="button"`, `tabindex 0`, `aria-label` e `<title>` com `cornerTooltip` ("Curva 5 · entrada neutro · meio neutro · saída oversteer"; sem zona: "Curva 5 · sem zona").
5. Sem as letras U/O/– embaixo dos marcadores (o conceito não tem; o lado está na cor, na dica e no `aria-label`).

Cabeçalho (`#lap-summary`): à esquerda título como hoje (volta + tempo mono + selo roxo; nome do setup embaixo); à direita a barra de distribuição: três segmentos proporcionais a `sideCounts` (understeer `--us`, neutro `--neutral`, oversteer `--os`, altura 6 px, cantos `--r-pill`) e embaixo `T.summaryCounts(u, o, n)` (mesma assinatura de hoje) com o texto reordenado para "8 understeer · 4 neutro · 1 oversteer". Sem zona: sem barra, só `T.summaryNoZone`.

Rodapé (`#map-footer`, substitui `#legend` e `#zone`): chips `● understeer`, `● neutro`, `● oversteer`, `cada curva: entrada · meio · saída`, e o chip da zona (`button`, `aria-haspopup="dialog"`) com `T.zoneChip(z.text)` = "Zona neutra +0.02° a +0.84°" ou `T.zoneChipNone` = "Zona neutra não calibrada". Clicar abre um popover (`bindPopover`) com `T.zoneExplain` (2–3 frases: o que é a zona, que vem do setup base, que fica fixa), o `#calibrate-uses` atual e os botões "Calibrar com esta sessão" (`#calibrate-go`) e Cancelar. O fluxo de calibrar (`setupCalibration`) é o de hoje, só mudado de lugar; o botão `#calibrate` solto sai.

Layout: `#center` vira grid `auto minmax(0,1fr) auto` (cabeçalho, mapa, rodapé), altura da coluna, sem rolagem; o SVG ocupa a célula do meio (`width:100%; height:100%`, `preserveAspectRatio="xMidYMid meet"`), com o viewBox enquadrando traçado + marcadores + 60 de folga. Saem `--map-h`, `--map-ratio` e os `max-width` calculados. Cabeçalho e rodapé com a mesma largura útil do mapa até `max-width: 1100px`, centralizados.

- [ ] **Step 1: Testes que falham**

`tests/web/panels.test.mjs`:

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { sideCounts, cornerTooltip } from "../../lmu_setup_coach/web/js/helpers.js";

const t = { corner: (n) => `Curva ${n}`, phase: { entrada: "Entrada", meio: "Meio", saida: "Saída" },
  sideWord: { understeer: "understeer", oversteer: "oversteer", neutro: "neutro" }, noZone: "sem zona" };

test("sideCounts conta pelo pior lado", () => {
  const ws = (c) => c.w;
  assert.deepEqual(sideCounts([{ w: "understeer" }, { w: "neutro" }, { w: "understeer" }, { w: "none" }], ws),
    { understeer: 2, neutro: 1, oversteer: 0, none: 1 });
});

test("cornerTooltip descreve as tres fases", () => {
  const phases = { entrada: { side: "neutro" }, meio: { side: "neutro" }, saida: { side: "oversteer" } };
  assert.equal(cornerTooltip(5, phases, t), "Curva 5 · entrada neutro · meio neutro · saída oversteer");
  const none = { entrada: { side: null }, meio: { side: null }, saida: { side: null } };
  assert.equal(cornerTooltip(5, none, t), "Curva 5 · sem zona");
});
```

`tests/test_web_assets.py`: `test_map_footer_has_legend_chips_and_zone_popover` (index.html tem `#map-footer`, um `button#zone-chip` com `aria-haspopup`, `#calibrate-go` dentro do popover; não tem mais `id="legend"` nem `id="calibrate"`), `test_map_has_no_fixed_height_hack` (`--map-h` e `--map-ratio` não aparecem em `all_css()` nem em `all_js()`), `test_map_draws_phase_segments` (`map.js` importa `pathSlice` e `placeMarkers` de `./mapgeo.js` e usa `startMark`). Atualizar os testes existentes que procuram `#legend`/`#zone-line`/`#calibrate` (listar no relatório) sem enfraquecer o que protegem (ex.: `test_calibrate_box_says_which_setup_it_uses` passa a olhar o popover).

- [ ] **Step 2: Rodar e ver falhar** — `node --test tests/web/panels.test.mjs`; `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q -k "map_footer or fixed_height or phase_segments"` → FAIL.

- [ ] **Step 3: Implementar** helpers, `map.js`, HTML, strings (`zoneChip`, `zoneChipNone`, `zoneExplain`, `calibrateWithThis` = "Calibrar com esta sessão", `legendUnder`, `legendNeutral`, `legendOver`, `legendPhases` = "cada curva: entrada · meio · saída", `sideWord`, `noZoneTip` = "sem zona"; remover `legend`, `calibrate` e `zoneLine`/`zoneNone` se ficarem sem uso) e CSS.

- [ ] **Step 4: Rodar** node + `pytest tests/test_web_assets.py -q` → PASS.

- [ ] **Step 5: Conferir na prévia** (sessão de Watkins Glen da cópia): a 2560×1400 e a 1280×800 o mapa ocupa a coluna, legenda e chip da zona visíveis sem rolar; C5 e C6 separados; clicar num marcador seleciona (anel verde-água) e abre a aba Curva; Tab/Enter num marcador também; o chip da zona abre o popover e Esc fecha devolvendo o foco; trocar de volta repinta as fases. Guardar capturas no relatório (caminho no scratchpad).

- [ ] **Step 6: Suite completa + selftest, commit**

```bash
git add lmu_setup_coach/web tests/web/panels.test.mjs tests/test_web_assets.py
git commit -m "feat: mapa com traçado por fase, marcadores fora do traçado e zona em popover"
```

---

### Task 3: Aba Curva em cartões com régua

**Files:**
- Modify: `lmu_setup_coach/api.py`, `lmu_setup_coach/web/js/corner.js`, `lmu_setup_coach/web/js/helpers.js`, `lmu_setup_coach/web/strings.js`, `lmu_setup_coach/web/css/screens.css`
- Test: `tests/test_api.py`, `tests/web/panels.test.mjs`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `feelButtons`, `zebraButtons`, `setFeeling`, `selectCornerByRef` (ficam exportados com a mesma assinatura).
- Produces: `api.lap`/`api.virtual` respondem também `"floor_min_mm": settings.floor_min_mm`. Em `helpers.js`: `rulerScale(values: (number|null)[], zone: {low, high} | null) -> {min, max}` e `rulerPct(v: number, scale) -> number` (0–100, preso).

Regras da régua: a escala cobre o zero, a zona e todos os valores não nulos, com folga de 25% da faixa de cada lado e faixa mínima de 2°; a mesma escala nos três cartões da curva (calculada com os três valores). Esquerda = oversteer (negativo), direita = understeer.

Cartão por fase (Entrada, Meio, Saída): cabeçalho com nome, valor em mono (`balanceText`), etiqueta do lado em cor e, fora da zona, `T.zoneGap(...)`; a régua (eixo, zona sombreada, marca do zero, ponto na cor do lado; sem valor → sem ponto; sem zona → sem sombra); legenda curta "oversteer · zona neutra · understeer"; métricas em linha (vel. mín. em km/h, folga em mm — em `--os` quando `<= floor_min_mm` —, patinação em %); o segmentado Understeer · OK · Oversteer. Cabeçalho da aba: "Curva 5", "Frenagem 88 m antes do apex" e, por eixo acima do limite, selo amarelo `T.kerbStrongBadge(eixo, valor)` = "Zebra dianteira forte · 2.8 m/s²". Linha da zebra: "Na zebra desta curva" + Instável · OK (como hoje). Volta virtual: cartões sem segmentado, com os votos `T.votes(...)` e a sensação marcada (`T.feelingShown`). Sem curva: `T.cornerHint` com um desenho simples (SVG pequeno de uma curva com um marcador).

- [ ] **Step 1: Testes que falham**

```python
# tests/test_api.py
def test_lap_detail_carries_floor_min(api):
    assert api.lap(SID, 1)["floor_min_mm"] == pytest.approx(15.0)
    assert api.virtual(SID)["floor_min_mm"] == pytest.approx(15.0)
```

```js
// tests/web/panels.test.mjs
import { rulerScale, rulerPct } from "../../lmu_setup_coach/web/js/helpers.js";
test("rulerScale cobre zero, zona e valores com folga", () => {
  const s = rulerScale([0.5, 1.6, -0.2], { low: 0.02, high: 0.84 });
  assert.ok(s.min < -0.2 && s.max > 1.6 && s.min < 0);
  assert.ok(rulerPct(0.02, s) < rulerPct(0.84, s));
});
test("rulerScale sem zona e sem valores ainda da uma faixa", () => {
  const s = rulerScale([null, null, null], null);
  assert.ok(s.max - s.min >= 2);
  assert.equal(rulerPct(99, s), 100); assert.equal(rulerPct(-99, s), 0);
});
```

`tests/test_web_assets.py`: `test_corner_panel_uses_phase_cards` (`corner.js` cria `.phase-card` e `.ruler`; não cria mais `table`), `test_virtual_corner_cards_are_read_only` (no ramo `detail.virtual` de `corner.js` não há `feelButtons(`), atualizar `test_corner_panel_has_unstable_on_kerb_buttons_that_stay_pressed` se precisar.

- [ ] **Step 2: Ver falhar** — os comandos acima → FAIL.
- [ ] **Step 3: Implementar** (`api.py`, helpers, `corner.js`, strings `kerbStrongBadge`, `rulerLegend`, `metricMinSpeed`, `metricFloor`, `metricWheelspin`; CSS dos cartões e da régua).
- [ ] **Step 4: Rodar** node, `pytest tests/test_api.py tests/test_web_assets.py -q` → PASS.
- [ ] **Step 5: Conferir na prévia**: C5 de uma volta real (três cartões, régua com a zona, folga em laranja quando no mínimo), marcar Oversteer na saída muda o botão e o anel tracejado no mapa; volta virtual sem botões.
- [ ] **Step 6: Suite completa + selftest, commit** `feat: aba Curva em cartões por fase com régua de balanço`.

---

### Task 4: Aba Sugestões em cartões com rodapé fixo

**Files:**
- Modify: `lmu_setup_coach/web/js/suggestions.js`, `lmu_setup_coach/web/js/helpers.js`, `lmu_setup_coach/web/index.html`, `lmu_setup_coach/web/strings.js`, `lmu_setup_coach/web/css/screens.css`
- Test: `tests/web/panels.test.mjs`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `runSuggest(base, mode)`, `saveSuggestion()`, `offerBaseChoice`, `renderBaseChoice`, `syncSuggestButtons` (mesmas assinaturas).
- Produces: `saveFooterState({ hasProposals, accepted, saved, saving }) -> { show, disabled, text, savedName }` em `helpers.js`; `#suggest-footer` fixo no fim de `#panel-sugestoes`.

Layout da aba: `#panel-sugestoes` vira coluna flex: conteúdo rolando (`#suggestions`) e `#suggest-footer` fixo embaixo (fora da área que rola). Conteúdo:
- Cabeçalho: setup, `T.lapsUsed(n)`, zona; selo de origem (Regras / IA · provedor / Chat) como `badge`.
- Avisos em lista amarela compacta (`--warn`).
- Proposta em cartão: checkbox, nome do ajuste, `antes → depois` (seta como ícone `i-arrow-right` do `icons.svg` ou "→"), chip de cliques (+1 / −2), motivos num `<details>` aberto por padrão quando são até 3, chips de curva clicáveis (`selectCornerByRef`, sem trocar de aba).
- "Sem problema" (`quiet`) e "Sem ajuste nesta rodada" (`unaddressed`) em `<details>` fechados com a contagem no resumo.
- Oportunidades: bloco próprio com a folga mínima por eixo em dois números grandes (`--fs-2xl`, mono): dianteira e traseira, e "precisa de X mm para descer"; propostas de oportunidade como cartões.
- Rodapé: botão primário `T.saveVersionN(n)` = "Salvar nova versão · N mudanças" (desabilitado com 0); depois de salvo, `T.saved(nome)` + `T.loadInGame` no lugar do botão; erro de salvar no rodapé. Sem sugestão o rodapé fica escondido.
- Vazia: `T.suggestionsEmpty` curto e dois botões (secundário "Ajustes por IA", primário "Gerar sugestões") que chamam `runSuggest(null, "ia")` e `runSuggest()`.
- Pendência da lista: o `finally` de `runSuggest` só reescreve os rótulos dos botões da barra quando `state.suggesting === mine` ou é `null` (um pedido mais novo mantém o seu rótulo).

- [ ] **Step 1: Testes que falham**

```js
import { saveFooterState } from "../../lmu_setup_coach/web/js/helpers.js";
test("rodapé de salvar", () => {
  assert.deepEqual(saveFooterState({ hasProposals: false, accepted: 0, saved: null, saving: false }).show, false);
  const off = saveFooterState({ hasProposals: true, accepted: 0, saved: null, saving: false });
  assert.equal(off.show, true); assert.equal(off.disabled, true);
  const on = saveFooterState({ hasProposals: true, accepted: 3, saved: null, saving: false });
  assert.equal(on.disabled, false); assert.equal(on.text, 3);
  const done = saveFooterState({ hasProposals: true, accepted: 3, saved: { name: "GO_V4" }, saving: false });
  assert.equal(done.savedName, "GO_V4");
});
```

`tests/test_web_assets.py`: `test_suggest_footer_is_outside_the_scrolling_list` (`index.html`: `#suggest-footer` é irmão de `#suggestions` dentro de `#panel-sugestoes`; CSS: `#suggestions` com `overflow: auto` e o painel em flex coluna), `test_suggestions_empty_state_has_both_buttons` (`suggestions.js` chama `runSuggest(null, "ia")`), `test_reasons_collapse_after_three` (`suggestions.js` usa `details` e `<= 3`). Atualizar `test_suggestions_are_never_squeezed` e os que procuram `#btn-save` se mudarem (listar).

- [ ] **Step 2–4:** ver falhar, implementar, passar (node + `pytest tests/test_web_assets.py -q`).
- [ ] **Step 5: Conferir na prévia**: gerar sugestões por regras na cópia; rolar a lista com o rodapé parado; desmarcar tudo desabilita; salvar escreve só na cópia (`%TEMP%\lmu-preview` e a pasta de setups da cópia — conferir em `settings.json` da cópia que `setups_root` não aponta para a pasta real; se apontar, **não salvar** e relatar); gerar de novo volta o botão. Chips de curva selecionam no mapa sem trocar de aba.
- [ ] **Step 6: Suite completa + selftest, commit** `feat: Sugestões em cartões com rodapé fixo de salvar`.

---

### Task 5: Versões em linha do tempo e comparação colorida

**Files:**
- Modify: `lmu_setup_coach/web/js/versions.js`, `lmu_setup_coach/web/js/helpers.js`, `lmu_setup_coach/web/strings.js`, `lmu_setup_coach/web/css/screens.css`
- Test: `tests/web/panels.test.mjs`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `loadVersions`, `runCompare(oldId, newId)`, `saveUnnamed(setupId, btn)`, `renderVersions`, `renderCompare` (mesmas assinaturas).
- Produces: `deltaClass(a: number|null, b: number|null) -> "better" | "worse" | null` (menor é melhor; `null` com valor ausente ou igual até 0.05) e `bestVersionId(versions) -> string|null` (menor `best_lap`; `null` sem tempos) em `helpers.js`.

Linha do tempo (`#version-list` como `ol.timeline`): um ponto por versão ligado por uma linha vertical; cada item: nome, `T.versionLine(...)` (voltas válidas, melhor volta mono — em roxo `--best` só na versão de `bestVersionId` —, excluídas). Entre um item nomeado e o anterior, o botão "Comparar com a anterior" fica na linha que os liga. Setup sem arquivo: "Salvar como _Vn" (como hoje). Ambíguo: aviso atual.

Comparação: veredito grande (`--fs-xl`, cor: Melhor `--ok`, Pior `--bad`, Inconclusivo `--text`), motivos, avisos amarelos; tabela com cabeçalho em duas linhas — `Curva | Desvio vel. mín. | Desvio frenagem | Balanço` (este com `colspan 3`) e embaixo `Entrada | Meio | Saída`; as duas colunas de desvio mostram `antes → depois` com a classe de `deltaClass` (`better` → `--ok`, `worse` → `--bad`); o balanço mostra `antes → depois` sem cor; tabela da zebra como hoje, resultado colorido.

- [ ] **Step 1: Testes que falham**

```js
import { deltaClass, bestVersionId } from "../../lmu_setup_coach/web/js/helpers.js";
test("deltaClass: menor é melhor", () => {
  assert.equal(deltaClass(2.0, 1.2), "better");
  assert.equal(deltaClass(1.2, 2.0), "worse");
  assert.equal(deltaClass(1.2, 1.22), null);
  assert.equal(deltaClass(null, 1), null);
});
test("bestVersionId", () => {
  assert.equal(bestVersionId([{ setup_id: "a", best_lap: 106.9 }, { setup_id: "b", best_lap: 106.2 }, { setup_id: "c", best_lap: null }]), "b");
  assert.equal(bestVersionId([{ setup_id: "c", best_lap: null }]), null);
});
```

`tests/test_web_assets.py`: `test_compare_table_groups_balance_by_phase` (`versions.js` usa `colspan` 3 e `deltaClass`), `test_best_version_uses_best_color_only_there` (`.version-best` usa `--best`; `--best` continua só em `.lap-row.best`, `.badge-best` e `.version-best` em `all_css()`). Manter `test_compare_values_are_rendered_as_text_not_html` e `test_compare_page_shows_the_kerb_table_only_with_checks` passando.

- [ ] **Step 2–4:** ver falhar, implementar, passar.
- [ ] **Step 5: Conferir na prévia**: aba Versões da sessão com V5/V6: linha do tempo, melhor em roxo, comparar V6 com V5 mostra veredito, cabeçalho agrupado e desvios coloridos.
- [ ] **Step 6: Suite completa + selftest, commit** `feat: Versões em linha do tempo e comparação com deltas coloridos`.
