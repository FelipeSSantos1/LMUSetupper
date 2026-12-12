# Redesenho da interface, etapa 1: bugs — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Corrigir, sobre a tela atual, os bugs que cortam ou contradizem conteúdo (B1–B5 e os menores da seção 5.1 do design), antes de qualquer redesenho.

**Architecture:** Três correções no Python (voltas curtas fora de todas as contagens, com o comprimento das voltas guardado em disco; zona e balanço com duas casas; fases com acento nos motivos) e três na página. A página passa a carregar `app.js` como módulo ES e ganha `web/js/helpers.js`, um módulo de funções puras (sem DOM e sem `T`) testado com `node --test`; a etapa 2 continua essa divisão. Uma ferramenta de prévia sobe o servidor do app numa cópia dos dados para a conferência visual.

**Tech Stack:** Python 3.12, pytest, numpy (já usado); JS puro (módulos ES) + CSS na janela pywebview; Node 26 só para testes (`node --check`, `node --test`). Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-12-redesenho-ui-design.md` (seções 5.1 e 5.10). Conceito visual em `docs/superpowers/specs/2026-12-12-redesenho-ui-conceito/`.

## Global Constraints

- Textos em português; termos de dinâmica em inglês (**understeer**, **oversteer**). Todo texto visível em `lmu_setup_coach/web/strings.js`.
- Nada do que o app calcula muda, exceto o que a seção 5.1 corrige. Formato dos arquivos gravados (`session.json`, voltas, setups) não muda.
- Testes e conferências nunca escrevem em `%APPDATA%\LMUSetupCoach` nem na pasta de setups do LMU (Steam). A página é conferida só pela prévia (`python -m lmu_setup_coach.preview`), que trabalha numa cópia.
- A página não faz pedido externo (`test_no_external_requests`) e monta todo texto vindo da API com `textContent` (sem `innerHTML`).
- Preservar as guardas já depuradas: `++state.seq` ao escolher volta, `apiRetry` no 503, `state.chat !== chat` depois de cada `await` do chat, marcação sempre em `state.detail` (a volta mostrada).
- Comandos: testes com `.venv/Scripts/python.exe -m pytest -q`; no bash, Node com `export PATH="$PATH:/c/Program Files/nodejs"`.
- Commit por caminho ao fim de cada tarefa: `git add -- <arquivos> && git commit -m "<msg>" -- <arquivos>`; a mensagem termina com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Arquivo de volta ausente ou ilegível** (volta apagada à mão, gravação em andamento): a lista de sessões e as versões não quebram e contam a volta como válida, já que não há prova de que seja curta. (Task 2)
2. **Cache de comprimentos corrompido, de outra versão ou desatualizado** (arquivo de volta regravado): é ignorado ou recalculado, nunca derruba a abertura do app. (Task 2)
3. **Nenhuma sessão com volta válida, ou nenhuma sessão**: abre a mais recente, ou fica no estado "sem sessões" de hoje, sem erro no console. (Task 4)
4. **Zona neutra não calibrada, ou balanço ausente na fase**: o painel mostra só o valor (ou "—"), sem texto de distância nem "NaN". (Task 4)
5. **Referência de curva fora do formato** (`"C3 zebra"`, `"C12"`, texto qualquer): o chip mostra a referência como veio e o clique continua escolhendo a curva pelo número. (Task 4)

---

## File Structure

- `lmu_setup_coach/preview.py` (novo): prévia do app numa cópia dos dados (ferramenta de desenvolvimento).
- `lmu_setup_coach/core/session_analysis.py` (alterar): comprimento das voltas guardado em disco.
- `lmu_setup_coach/core/session_view.py`, `lmu_setup_coach/core/versions.py` (alterar): voltas curtas fora das contagens.
- `lmu_setup_coach/app.py` (alterar): liga o cache de comprimentos em `build()`.
- `lmu_setup_coach/core/neutral_zone.py`, `core/diagnosis.py`, `core/corner_stats.py`, `core/rules.py`, `core/compare.py` (alterar): duas casas e nomes de fase.
- `lmu_setup_coach/web/js/helpers.js` (novo): funções puras da página.
- `lmu_setup_coach/web/{index.html,app.js,strings.js,style.css}` (alterar).
- `README.md` (alterar): uma linha sobre a prévia em "Desenvolvimento".
- Testes: `tests/test_preview.py`, `tests/web/helpers.test.mjs` (novos); `tests/core/test_session_view.py`, `tests/core/test_versions.py`, `tests/core/test_session_analysis.py`, `tests/core/test_neutral_zone.py`, `tests/core/test_rules.py`, `tests/core/test_compare.py`, `tests/test_app.py`, `tests/test_web_assets.py` (alterar).

---

### Task 1: Prévia numa cópia dos dados

**Files:**
- Create: `lmu_setup_coach/preview.py`, `tests/test_preview.py`
- Modify: `README.md` (seção "Desenvolvimento")

**Interfaces:**
- Produces:
  - `prepare_copy(source: Path, dest: Path, sessions: int = 6) -> None`: se `dest` já existe, não faz nada. Senão copia de `source`: `settings.json`, as pastas `cars`, `neutral`, `tracks` (as que existirem) e as `sessions` pastas mais recentes (por nome, decrescente) de `recordings`. Se o `setups_root` do `settings.json` de origem for uma pasta, copia dela só os `*.svm` (mantendo subpastas) para `dest/setups`; grava no `settings.json` da cópia `setups_root = str(dest / "setups")`. Nunca escreve em `source`.
  - `main(argv: list[str] | None = None) -> int`: `--port` (8765), `--sessions` (6), `--data` (`%TEMP%\lmu-preview`), `--fresh` (apaga `--data` antes). Chama `prepare_copy(default_app_dir(), data, sessions)`, depois `build(AppConfig(app_dir=data, recordings_dir=data/"recordings", setups_root=data/"setups", setups_flag=data/"setups", port=port), open_telemetry=lambda: None, fetch_garage=<função que lança GarageUnavailable>)`, `server.start()`, `service.start()`, imprime `URL <server.url>` e espera para sempre. Uso: `.venv/Scripts/python.exe -m lmu_setup_coach.preview`.

- [ ] **Step 1: Teste que falha**

```python
def test_copy_takes_recent_sessions_and_never_points_at_the_real_folders(tmp_path):
    src = tmp_path / "real"
    for name in ("20261210_100000_a", "20261211_100000_b", "20261212_100000_c"):
        (src / "recordings" / name).mkdir(parents=True)
        (src / "recordings" / name / "session.json").write_text("{}", "utf-8")
    steam = tmp_path / "steam" / "Car"
    steam.mkdir(parents=True)
    (steam / "a.svm").write_text("x", "utf-8")
    (src / "settings.json").write_text(json.dumps({"setups_root": str(tmp_path / "steam")}), "utf-8")
    before = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file())

    dest = tmp_path / "copy"
    prepare_copy(src, dest, sessions=2)

    assert sorted(p.name for p in (dest / "recordings").iterdir()) == ["20261211_100000_b", "20261212_100000_c"]
    assert json.loads((dest / "settings.json").read_text("utf-8"))["setups_root"] == str(dest / "setups")
    assert (dest / "setups" / "Car" / "a.svm").exists()
    after = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file() and dest not in p.parents)
    assert after == before
```

Mais um: `test_existing_copy_is_reused` (segunda chamada com outra origem não muda a cópia).

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_preview.py -q` → FAIL (`ModuleNotFoundError: lmu_setup_coach.preview`).
- [ ] **Step 3: Implementar `prepare_copy` e `main` em `lmu_setup_coach/preview.py`** (`shutil.copytree`/`copy2`; `if __name__ == "__main__": raise SystemExit(main())`).
- [ ] **Step 4: Rodar e ver passar** — mesmo comando → PASS.
- [ ] **Step 5: README** — em "Desenvolvimento", depois do bloco do pytest: uma linha "Para ver a página sem o jogo, numa cópia das suas sessões: `.venv\Scripts\python -m lmu_setup_coach.preview` e abra o endereço impresso."
- [ ] **Step 6: Conferir de verdade** — rodar a prévia em segundo plano, abrir o endereço no navegador interno e ver a tela atual com as sessões copiadas. Parar o processo depois.
- [ ] **Step 7: Commit** — `feat: prévia da página numa cópia dos dados`.

---

### Task 2: Voltas curtas fora de todas as contagens (B3)

**Files:**
- Modify: `lmu_setup_coach/core/session_analysis.py`, `lmu_setup_coach/core/session_view.py` (`list_sessions`), `lmu_setup_coach/core/versions.py` (`list_versions`), `lmu_setup_coach/app.py` (`build`)
- Test: `tests/core/test_session_view.py`, `tests/core/test_versions.py`, `tests/core/test_session_analysis.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: `short_laps(session_dir, laps) -> dict[int, float]` (já existe; regra igual à da sessão aberta).
- Produces: `use_length_cache(cache_file: Path | None) -> None` em `session_analysis.py`. Com arquivo: junta ao cache em memória (`_LENGTHS`) o que estiver nele, ignorando arquivo ausente ou ilegível (qualquer `OSError`, `ValueError`, `KeyError`, `TypeError`); `None` desliga a gravação. Formato: `{"version": 1, "laps": [[caminho, mtime_ns, tamanho, metros], ...]}`. `short_laps` grava o arquivo uma vez no fim, só se calculou algum comprimento novo, com `atomic_write_text`, descartando entradas de arquivos que não existem mais e engolindo `OSError`. Um `threading.Lock` protege `_LENGTHS` (o servidor atende pedidos em paralelo). `build()` chama `use_length_cache(config.app_dir / "cache" / "lap_lengths.json")`.

- [ ] **Step 1: Testes que falham** (reusar `make_session` e `_add_short_old_lap` de `tests/core/test_session_analysis.py`: sessão `sess` com volta 1 válida, 2 incompleta, 3 inválida; a curta vira a volta 4, setup `abc` / `FSS Corvette 1.5.0`)

```python
# tests/core/test_session_view.py
def test_list_sessions_does_not_count_short_laps(tmp_path):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    (item,) = list_sessions(tmp_path)
    assert item["laps_total"] == 4 and item["laps_valid"] == 1
    assert item["setup_laps"] == [{"label": "FSS Corvette 1.5.0", "laps": 1}]

def test_list_sessions_counts_a_lap_whose_file_is_missing(tmp_path):
    s = make_session(tmp_path)
    (s / "lap_001.csv").unlink()
    (item,) = list_sessions(tmp_path)
    assert item["laps_valid"] == 1

# tests/core/test_versions.py
def test_short_lap_is_not_a_version_lap(tmp_path):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    (v,) = list_versions(tmp_path, "y", TRACK)
    assert [r.lap for r in v.laps] == [1]

# tests/core/test_session_analysis.py
def test_lap_lengths_survive_a_restart(tmp_path, monkeypatch):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    laps = json.loads((s / "session.json").read_text("utf-8"))["laps"]
    cache = tmp_path / "app" / "cache" / "lap_lengths.json"
    try:
        use_length_cache(cache)
        first = short_laps(s, laps)
        assert cache.exists() and first.keys() == {4}
        sa._LENGTHS.clear()
        use_length_cache(cache)
        monkeypatch.setattr(sa, "load_lap", lambda *a, **k: pytest.fail("leu a volta de novo"))
        assert short_laps(s, laps) == first
    finally:
        use_length_cache(None)

def test_broken_length_cache_is_ignored(tmp_path):
    cache = tmp_path / "lap_lengths.json"
    cache.write_text("{quebrado", "utf-8")
    try:
        use_length_cache(cache)  # não lança
    finally:
        use_length_cache(None)

# tests/test_app.py
def test_build_turns_on_the_lap_length_cache(config):
    from lmu_setup_coach.core import session_analysis as sa
    try:
        build(config, open_telemetry=lambda: None, fetch_garage=no_garage)
        assert sa._CACHE_FILE == config.app_dir / "cache" / "lap_lengths.json"
    finally:
        sa.use_length_cache(None)
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/core/test_session_view.py tests/core/test_versions.py tests/core/test_session_analysis.py tests/test_app.py -q` → os novos falham (contagem 2, versão com voltas [1, 4], `use_length_cache` inexistente).
- [ ] **Step 3: Implementar** `use_length_cache` e a gravação em `session_analysis.py`; em `list_sessions` e `list_versions`, calcular `short_laps(<pasta da sessão>, meta["laps"])` por sessão e pular essas voltas nas contagens (`laps_valid`, `setup_laps`, `VersionInfo.laps`); ligar o cache em `build()`. `api.versions` não muda: a melhor volta sai das voltas já filtradas.
- [ ] **Step 4: Rodar e ver passar** — mesmo comando, e depois a suíte inteira → PASS.
- [ ] **Step 5: Tempo de abertura na cópia** — com a cópia da Task 1 (`%TEMP%\lmu-preview`), medir duas execuções separadas:

```bash
.venv/Scripts/python.exe -c "import os,time; from pathlib import Path; from lmu_setup_coach.core.session_analysis import use_length_cache; from lmu_setup_coach.core.session_view import list_sessions; d=Path(os.environ['TEMP'])/'lmu-preview'; use_length_cache(d/'cache'/'lap_lengths.json'); t=time.perf_counter(); r=list_sessions(d/'recordings'); print(len(r), round(time.perf_counter()-t,2), 's')"
```

A primeira lê as voltas uma vez (≈0,1 s por volta); a segunda tem de ficar abaixo de 0,5 s. Na sessão de 11/12 às 17:06 (se estiver na cópia), `laps_valid` passa a 7.
- [ ] **Step 6: Commit** — `fix: voltas curtas fora da lista de sessões e das versões`.

---

### Task 3: Zona com duas casas e fases com acento nos motivos (B5 no Python, menores)

**Files:**
- Modify: `lmu_setup_coach/core/neutral_zone.py` (`describe`), `core/diagnosis.py` (evidência do balanço, linha ~101), `core/corner_stats.py`, `core/rules.py` (~248), `core/compare.py` (~222–226)
- Test: `tests/core/test_neutral_zone.py`, `tests/core/test_session_view.py` (linha 73), `tests/core/test_rules.py`, `tests/core/test_compare.py`

**Interfaces:**
- Produces: `PHASE_LABEL: dict[str, str] = {"entrada": "entrada", "meio": "meio", "saida": "saída"}` em `corner_stats.py`. Motivos usam `PHASE_LABEL.get(phase, phase)`; a lista `corners` das propostas continua com a chave sem acento (`"C5 saida"`), porque a página a interpreta.

- [ ] **Step 1: Testes que falham**

```python
# tests/core/test_neutral_zone.py
def test_describe_uses_two_decimals():
    assert NeutralZone("c", "t", 0.43, 0.41, None, 2).describe() == "+0.02°..+0.84°"

# tests/core/test_session_view.py, test_overview_reports_zone: trocar a expectativa
    assert z["text"] == "+0.10°..+0.90°" and z["laps"] == 5 and z["source_setup"] == "Base"

# tests/core/test_rules.py
def test_reasons_show_the_phase_with_accent_and_corners_keep_the_key():
    props = propose([P("mais_rotacao", phase="saida")], DOC, RANGES, S)
    assert props
    assert all(p.reasons == ["C1 saída: ev1"] and p.corners == ["C1 saida"] for p in props)

# tests/core/test_compare.py (igual a test_corner_present_only_in_one_version_is_skipped, fase "saida")
    assert any("C2 saída" in r and "sem dados" in r for r in c.reasons)
```

E em `diagnosis`: a evidência de balanço passa a `f"balanço {valor:+.2f}° (zona {zone.describe()})"` — o valor e a zona com a mesma precisão. Se algum teste de `tests/core/test_diagnosis.py` fixar o texto antigo, atualizar a expectativa.
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/core -q` → os quatro acima falham.
- [ ] **Step 3: Implementar** as mudanças listadas em Files.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Commit** — `fix: zona neutra com duas casas e fases com acento nos motivos`.

---

### Task 4: Página como módulo, funções puras testadas, sessão inicial, balanço e chips (B4, B5 na página)

**Files:**
- Create: `lmu_setup_coach/web/js/helpers.js`, `tests/web/helpers.test.mjs`
- Modify: `lmu_setup_coach/web/index.html` (`<script type="module" src="app.js">`), `lmu_setup_coach/web/app.js` (import no topo; `loadSessions`, `renderPanel`, `proposalItem`), `lmu_setup_coach/web/strings.js`, `tests/test_web_assets.py`

**Interfaces:**
- Produces (exportadas de `web/js/helpers.js`; o arquivo não usa DOM nem `T`):
  - `pickDefaultSession(sessions: {laps_valid: number}[]) -> object | null`: a primeira (a lista já vem da mais recente para a mais antiga) com `laps_valid > 0`; senão a primeira; lista vazia → `null`.
  - `balanceText(deg: number | null) -> string | null`: `null` → `null`; arredonda a 2 casas; zero arredondado → `"0.00°"` (sem sinal); senão `"<valor com 2 casas>°"` (negativos com `-`, como hoje).
  - `zoneGap(deg, low, high) -> {dir: "below" | "above", text: string} | null`: `null` se qualquer argumento for `null`/`undefined` ou se `low ≤ deg ≤ high`; `text` é a distância até a borda com 2 casas e `°`, ou `"<0.01°"` quando arredonda a zero.
  - `cornerRefLabel(ref: string, phaseNames: Record<string, string>) -> string`: `"C5 saida"` com `{saida: "Saída"}` → `"C5 saída"` (nome em minúsculas); fase desconhecida ou formato diferente de `C<n> <fase>` → `ref` como veio.
- Strings novas: `zoneGap: (dir, deg) => \`${deg} ${dir === "below" ? "abaixo" : "acima"} da zona\``.

- [ ] **Step 1: Testes que falham**

```js
// tests/web/helpers.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { pickDefaultSession, balanceText, zoneGap, cornerRefLabel } from "../../lmu_setup_coach/web/js/helpers.js";

test("abre a sessão mais recente com volta válida", () => {
  const s = [{ id: "c", laps_valid: 0 }, { id: "b", laps_valid: 7 }, { id: "a", laps_valid: 3 }];
  assert.equal(pickDefaultSession(s).id, "b");
  assert.equal(pickDefaultSession([{ id: "x", laps_valid: 0 }]).id, "x");
  assert.equal(pickDefaultSession([]), null);
});
test("zero arredondado não tem sinal", () => {
  assert.equal(balanceText(-0.00004), "0.00°");
  assert.equal(balanceText(-0.256), "-0.26°");
  assert.equal(balanceText(0.5), "0.50°");
  assert.equal(balanceText(null), null);
});
test("distância até a zona", () => {
  assert.deepEqual(zoneGap(-0.00004, 0.0236, 0.8364), { dir: "below", text: "0.02°" });
  assert.deepEqual(zoneGap(0.95, 0.02, 0.84), { dir: "above", text: "0.11°" });
  assert.deepEqual(zoneGap(0.019, 0.02, 0.84), { dir: "below", text: "<0.01°" });
  assert.equal(zoneGap(0.5, 0.02, 0.84), null);
  assert.equal(zoneGap(0.3, null, null), null);
  assert.equal(zoneGap(null, 0.02, 0.84), null);
});
test("chip com o nome da fase", () => {
  const names = { entrada: "Entrada", meio: "Meio", saida: "Saída" };
  assert.equal(cornerRefLabel("C5 saida", names), "C5 saída");
  assert.equal(cornerRefLabel("C3 zebra", names), "C3 zebra");
  assert.equal(cornerRefLabel("C12", names), "C12");
});
```

Em `tests/test_web_assets.py`: `test_javascript_unit_tests` roda `[_node(), "--test", "tests/web/*.test.mjs"]` com `cwd` na raiz do repositório (pulado sem Node) e exige `returncode == 0`; `test_javascript_syntax` ganha `"js/helpers.js"`; `test_no_external_requests` passa a varrer todo `.html`, `.js`, `.css` e `.svg` sob `web/` (`rglob`); `test_index_references_local_assets_only` exige `type="module" src="app.js"`; novo `test_page_uses_the_helpers`: `app.js` importa de `"./js/helpers.js"` e chama `pickDefaultSession(`, `balanceText(`, `zoneGap(`, `cornerRefLabel(`.
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q` → falham (helpers inexistente).
- [ ] **Step 3: Implementar** `helpers.js`; trocar o `<script>` para módulo e importar no topo de `app.js`; em `loadSessions`, quando não há sessão escolhida, usar `pickDefaultSession(state.sessions).id`; em `renderPanel`, a célula de balanço mostra `balanceText(p.balance_deg) ?? T.none`, o lado, e — se `zoneGap(p.balance_deg, zone.low, zone.high)` (zona de `state.overview?.zone`) — `" · " + T.zoneGap(gap.dir, gap.text)`; em `proposalItem`, o texto do chip é `cornerRefLabel(c, T.phase)` (o clique continua com `c`).
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Conferir na prévia** — sem erro no console (módulo ES roda em modo estrito); ao abrir, a sessão escolhida é a mais recente com voltas válidas (não a de 12/12 12:13 com 0 de 1); volta 16, curva 5, saída mostra `0.00° oversteer · 0.02° abaixo da zona` e a zona `+0.02°..+0.84°`; sugestões mostram chips `C5 saída`, e clicar neles escolhe a curva.
- [ ] **Step 6: Commit** — `fix: sessão inicial com voltas, balanço sem -0.00 e chips com acento`.

---

### Task 5: Página sem rolagem e Sugestões inteiras (B1, B2)

**Files:**
- Modify: `lmu_setup_coach/web/style.css`, `lmu_setup_coach/web/app.js` (`renderStatus`, `renderContext`), `tests/test_web_assets.py`

**Interfaces:**
- Consumes: nada novo.
- Produces: `_rule(css: str, selector: str) -> str` em `tests/test_web_assets.py` (corpo do primeiro bloco cuja linha começa exatamente com `selector {`).

- [ ] **Step 1: Testes que falham**

```python
def test_page_never_scrolls_and_the_bar_never_wraps():
    css = read("style.css")
    body = _rule(css, "body")
    assert "grid-template-rows" in body and "100dvh" in body and "overflow: hidden" in body
    assert "100vh - 45px" not in css
    assert "nowrap" in _rule(css, "#statusbar")

def test_suggestions_are_never_squeezed():
    rule = _rule(read("style.css"), "#suggestions")
    assert "flex: none" in rule and "max-height" not in rule and "overflow" not in rule

def test_status_texts_keep_the_full_text_in_the_title():
    js = read("app.js")
    assert "title" in _js_function(js, "function renderStatus") and "title" in _js_function(js, "function renderContext")
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q`.
- [ ] **Step 3: Implementar**: `body` em grid (`grid-template-rows: auto minmax(0, 1fr)`, `height: 100dvh`, `overflow: hidden`); `main` sem `height` calculada (`min-height: 0`); na faixa `max-width: 1100px`, `main` ganha `overflow: auto` (a rolagem passa para dentro dele); `#statusbar` sem quebra (`flex-wrap: nowrap; white-space: nowrap`), `#state-text` e `#state-context` com `min-width: 0; overflow: hidden; text-overflow: ellipsis`; `#suggestions` com `flex: none` e sem `max-height`/`overflow`. Em `renderStatus`/`renderContext`, o atributo `title` recebe o texto completo.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS (os testes atuais de `main` continuam: `var(--map-h)` e `minmax(440px, 1fr)` ficam).
- [ ] **Step 5: Conferir na prévia** em 1280×820, depois de clicar em "Sugestões": no console, `[document.documentElement.scrollHeight <= innerHeight, $("#suggestions").scrollHeight <= $("#suggestions").clientHeight + 1, $("#statusbar").offsetHeight <= 48]` → `[true, true, true]` (use `document.querySelector` no lugar de `$`). Repetir em 960×700: sem rolagem da página; a área principal rola sozinha.
- [ ] **Step 6: Commit** — `fix: página sem rolagem própria e Sugestões sem corte`.

---

### Task 6: Chat — Enter envia e confirmação própria; conferência final

**Files:**
- Modify: `lmu_setup_coach/web/index.html` (`<dialog id="confirm-dialog">`), `lmu_setup_coach/web/app.js` (`renderChat`, `newChat`, `deleteArchived`, nova `confirmDialog`), `lmu_setup_coach/web/strings.js` (`chatPlaceholder`), `lmu_setup_coach/web/style.css`, `tests/test_web_assets.py`

**Interfaces:**
- Produces: `confirmDialog(message: string, okLabel: string) -> Promise<boolean>` em `app.js` (a etapa 2 a move para `js/ui/confirm.js`). Usa `<dialog id="confirm-dialog">` com `<p id="confirm-text">`, `<button id="confirm-cancel" data-t="cancel">` e `<button id="confirm-ok">` (rótulo vem de `okLabel`); Esc, Cancelar ou fechar → `false`; foco inicial em Cancelar.
- `chatPlaceholder: "Escreva sua pergunta… (Enter envia, Shift+Enter quebra linha)"`.

- [ ] **Step 1: Testes que falham** — em `tests/test_web_assets.py`, `test_chat_archive_actions_confirm_before_destroying` passa a exigir `confirmDialog(T.chatNewConfirm, T.chatNew)` em `newChat` e `confirmDialog(T.chatDeleteConfirm, T.chatDeleteForever)` em `deleteArchived`, e `not re.search(r"(?<![\w.$])confirm\(", js)`; novo `test_chat_enter_sends_and_shift_enter_breaks_line`: no corpo de `renderChat`, `'e.key === "Enter"'`, `"!e.shiftKey"` e `"isComposing"` presentes e `"ctrlKey"` ausente; `index.html` tem `id="confirm-dialog"`.
- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_web_assets.py -q`.
- [ ] **Step 3: Implementar** — `onkeydown`: `Enter` sem Shift e fora de composição (`!e.isComposing`) chama `preventDefault()` e `sendChat()` (que já ignora texto vazio e conversa ocupada); `confirmDialog` com `showModal()` e uma `Promise` resolvida no `close`; estilo do diálogo igual ao de Configurações.
- [ ] **Step 4: Rodar e ver passar** — suíte inteira → PASS.
- [ ] **Step 5: Conferência final na prévia**, em 960×700, 1280×820 e 1920×1080:
  - B1/B2: as verificações da Task 5;
  - B3: seletor e "Setup usado nesta sessão" com as contagens sem voltas curtas; Versões sem "melhor 0:06.588";
  - B4/B5 e chips: as verificações da Task 4;
  - Chat: Enter envia, Shift+Enter quebra linha; "Nova conversa" abre o diálogo do app e Esc cancela sem mudar nada (não confirmar: na prévia isso arquivaria a conversa da cópia, o que é inofensivo, mas desnecessário).
  - Console sem erros em todas.
- [ ] **Step 6: Commit** — `fix: Enter envia no chat e confirmação no estilo do app`.
