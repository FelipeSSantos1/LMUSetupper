# LMU Setup Coach — Plano 6: comparação de versões, versão sem nome e .exe

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar com dados se a versão `_Vn` ficou melhor que a `_Vn-1` para este piloto, deixar salvar como `_Vn` as voltas de um setup sem arquivo, e empacotar tudo num `.exe`.

**Architecture:** Um módulo novo `versions.py` junta as voltas de todas as sessões por (carro, pista, `setup_id`) e agrupa por linhagem de nome (`base_name` + `_Vn`). Um módulo `compare.py` calcula consistência e veredito entre duas versões. A API, o servidor e a página ganham uma seção "Versões". A gravação passa a guardar as condições de cada volta e o `.json` da `_Vn` passa a guardar as intenções. O empacotamento usa PyInstaller.

**Tech Stack:** Python 3.12, numpy, pytest, JS puro + SVG (sem CDN), pywebview, PyInstaller.

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md` (seções 5.5 e 5.5.1). Fase 0 e planos 1 a 5 já estão na `main`.

## Global Constraints

- Nunca sobrescrever um `.svm` existente; `_Vn` = maior `_V<n>` + 1.
- Testes e verificações manuais nunca escrevem na pasta real de setups do LMU nem em `%APPDATA%\LMUSetupCoach`: usar `tmp_path`. Ler e copiar a gravação real é permitido.
- Testes nunca chamam a rede.
- Servidor só em `127.0.0.1`; `PUT`/`POST` exigem o token (`X-Coach-Token`); a página não faz requisição externa (sem CDN).
- Termos `understeer` / `oversteer` em inglês; texto da interface em português, em `web/strings.js`.
- Mínimo de voltas por versão: 4 (configurável). Redução do desvio do tempo de volta para "melhor": ≥ 10% (configurável).
- Voltas só entram na comparação se `complete` e não `invalid`. Voltas de versão sem nome nunca entram.
- Comparar só o mesmo carro (`vehicle_model`) e a mesma pista (`track_name`).
- Commits terminam com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- Duas versões com o mesmo nome em carros ou pistas diferentes não podem se misturar; a chave é (carro, pista, nome).
- Linhagem com buraco: existe `_V3` mas o `.svm` da `_V2` foi apagado. A comparação usa a versão anterior que tem voltas gravadas, e explica qual.
- Gravações antigas sem `conditions`: aviso "sem dados de condição" e comparação liberada, nunca erro.
- Setup sem arquivo ou com mais de um arquivo idêntico: o botão de salvar não escolhe sozinho; diz por quê.
- Salvar versão sem nome com o `.svm` base já alterado, ou com o nome já existente: 409, nada gravado.
- O `.exe` precisa achar `web/` e a licença quando empacotado, e abrir sem pasta `%APPDATA%` prévia.

---

## File Structure

- Modify `lmu_setup_coach/core/telemetry.py`, `core/lap_recorder.py`: condições por volta.
- Modify `lmu_setup_coach/core/setup_store.py`, `core/suggest.py`: `intents` no `.json` da `_Vn`.
- Create `lmu_setup_coach/core/versions.py`: catálogo de versões e salvar versão sem nome.
- Create `lmu_setup_coach/core/compare.py`: métricas, avisos e veredito.
- Modify `lmu_setup_coach/core/settings.py`, `api.py`, `server.py`, `spike.py`, `web/*`.
- Modify `lmu_setup_coach/app.py` (`--selftest`), `pyproject.toml`; create `packaging/lmu_setup_coach.spec`, `packaging/build_exe.ps1`, `docs/instalacao.md`.
- Tests: `tests/core/test_conditions.py`, `test_versions.py`, `test_compare.py`, mais os existentes de api, server, web e app.

---

### Task 1: Condições de cada volta

**Files:**
- Modify: `lmu_setup_coach/core/telemetry.py`, `lmu_setup_coach/core/lap_recorder.py`
- Test: `tests/core/test_conditions.py`, `tests/core/test_telemetry.py`, `tests/core/test_lap_recorder.py`

**Interfaces:**
- Produces: `Sample` ganha `fuel: float = 0.0` (L), `track_temp: float = 0.0` (°C), `ambient_temp: float = 0.0` (°C), `tire_pressure: Wheels = (0,0,0,0)` (kPa). Cada volta em `session.json` ganha `"conditions": {"fuel_l","track_c","ambient_c","press_front_kpa","press_rear_kpa"}` (médias da volta, 1 casa decimal). `sample_from_raw(telem, scoring, t, session=None)`: `session` é `data.scoring.scoringInfo`.

- [ ] **Step 1: Write the failing tests**
  - `test_lap_conditions_are_means`: grava uma volta sintética (helper de `tests/core/helpers.py`) com `fuel` 40→38, `track_temp` 30, `ambient_temp` 22, pressões 170 e 180 kPa; assert `laps[0]["conditions"] == {"fuel_l": 39.0, "track_c": 30.0, "ambient_c": 22.0, "press_front_kpa": 170.0, "press_rear_kpa": 180.0}`.
  - `test_sample_from_raw_reads_conditions`: objetos falsos de telemetria; assert `fuel`, `track_temp` (vindo de `session.mTrackTemp`) e `tire_pressure` por roda.
  - `test_conditions_absent_when_samples_have_no_data`: volta com tudo 0 → `conditions` é `None`.
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/test_conditions.py -q`. Expected: FAIL (campos não existem).
- [ ] **Step 3: Implement** os campos em `Sample` e a leitura em `sample_from_raw`; em `LmuTelemetry.read` passar `data.scoring.scoringInfo`. Em `lap_recorder`, calcular o resumo ao fechar a volta (função pura `lap_conditions(samples) -> dict | None`, `None` se `fuel` e pressões forem todos 0).
- [ ] **Step 4: Run** a suíte inteira: `.venv/Scripts/pytest -q`. Expected: tudo verde.
- [ ] **Step 5: Commit** `feat: condições de cada volta (combustível, temperaturas, pressões)`.

### Task 2: Intenções no `.json` da versão

**Files:**
- Modify: `lmu_setup_coach/core/setup_store.py`, `lmu_setup_coach/core/suggest.py`
- Test: `tests/core/test_setup_store.py`, `tests/core/test_suggest.py`

**Interfaces:**
- Produces: `save_new_version(base_path, changes, displays=None, intents=None)`; `intents: list[dict] | None`, cada item `{"corner": int, "phase": str, "kind": "mais_rotacao" | "menos_rotacao"}`. O `.json` ganha a chave `"intents"` (lista vazia se `None`). `suggest.apply` passa os `Problem` de categoria `balanco` das propostas aceitas (`corner`, `phase`, `kind`), sem repetir.

- [ ] **Step 1: Write the failing tests**
  - `test_sidecar_has_intents`: `save_new_version(..., intents=[{"corner": 5, "phase": "entrada", "kind": "mais_rotacao"}])` → o `.json` lido tem exatamente essa lista.
  - `test_sidecar_intents_default_empty`: sem `intents` → `[]`.
  - `test_apply_records_balance_intents`: `apply` com um problema `balanco` de C3 `meio` `menos_rotacao` → `.json` tem esse item; problema `assoalho` não entra.
- [ ] **Step 2: Run** os três testes. Expected: FAIL.
- [ ] **Step 3: Implement** o parâmetro e a gravação; em `apply`, derivar as intenções dos problemas que motivaram as propostas aceitas.
- [ ] **Step 4: Run** `.venv/Scripts/pytest -q`. Expected: verde.
- [ ] **Step 5: Commit** `feat: .json da versão guarda as intenções`.

### Task 3: Catálogo de versões e versão sem nome

**Files:**
- Create: `lmu_setup_coach/core/versions.py`
- Test: `tests/core/test_versions.py`

**Interfaces:**
- Consumes: `read_meta`, `list_sessions` (formato de `session.json`: `laps[].setup_id`, `setup_label`, `complete`, `invalid`, `conditions`; `setups[setup_id]` = valores `"Section.Key" → índice`), `base_name`, `identify_files`, `INDEX_MISMATCH_KEYS`, `NON_SETUP_KEYS`.
- Produces:
  - `@dataclass VersionInfo: label: str | None, lineage: str | None, number: int, setup_id: str | None, named: bool, ambiguous: bool, laps: list[LapRef], valid_laps: int`, com `LapRef(session: str, lap: int, lap_time: float | None, conditions: dict | None)`.
  - `list_versions(recordings_dir: Path, car: str, track: str) -> list[VersionInfo]`: agrupa por `setup_id`; versão com nome = `setup_label` existe e não começa por "setup sem arquivo"; `number` = `_V<n>` do nome (1 se não tem sufixo); ordenada por linhagem e número; versões sem nome por último.
  - `save_unnamed_version(recordings_dir: Path, setups_root: Path, car: str, track: str, setup_id: str) -> Path`: escolhe como base o `.svm` da pasta da pista com menos chaves diferentes dos valores da sessão (ignora `INDEX_MISMATCH_KEYS` e `NON_SETUP_KEYS`), cria um `ChangeRecord` (`origin="manual"`, `reason="salvo do jogo"`) por chave diferente e chama `save_new_version`. Levanta `ValueError` com a causa se: `setup_id` desconhecido, nome já tem arquivo, pasta sem nenhum `.svm`, ou o setup tem mais de um arquivo idêntico (ambíguo).

- [ ] **Step 1: Write the failing tests** (sessões sintéticas em `tmp_path`, `.svm` de `tests/fixtures`)
  - `test_groups_laps_by_setup_across_sessions`: duas sessões, mesmo `setup_id` → uma versão com as voltas das duas.
  - `test_same_label_other_track_not_mixed`: mesmo nome em outra pista → fora da lista.
  - `test_number_and_lineage`: `FSS 1.5.0`, `FSS 1.5.0_V2`, `FSS 1.5.0_V3` → números 1, 2, 3, mesma linhagem.
  - `test_unnamed_when_no_file`: `setup_label` `None` ou "setup sem arquivo" → `named=False`.
  - `test_lineage_gap_keeps_existing_versions`: só `_V1` e `_V3` com voltas → duas versões, números 1 e 3.
  - `test_save_unnamed_creates_next_version`: grava `<base>_V2.svm` na pasta de teste, com os índices da sessão, e `.json` com `origin="manual"`.
  - `test_save_unnamed_refuses_ambiguous_and_existing`: `ValueError` com a causa em cada caso; nada gravado.
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/test_versions.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `versions.py` com as assinaturas acima.
- [ ] **Step 4: Run** `.venv/Scripts/pytest tests/core/test_versions.py -q`, depois a suíte. Expected: verde.
- [ ] **Step 5: Commit** `feat: catálogo de versões e salvar versão sem nome`.

### Task 4: Comparação e veredito

**Files:**
- Create: `lmu_setup_coach/core/compare.py`
- Modify: `lmu_setup_coach/core/settings.py`, `lmu_setup_coach/spike.py`
- Test: `tests/core/test_compare.py`, `tests/core/test_settings.py`, `tests/test_spike_cli.py`

**Interfaces:**
- Consumes: `VersionInfo`/`LapRef` (Task 3), `analyze_session`, `CornerStats`, `NeutralZone`, o `.json` da versão nova (`intents`, Task 2).
- Produces:
  - `CoachSettings` ganha `compare_min_laps: int = 4`, `compare_std_drop_frac: float = 0.10`, `compare_tol_fuel_l: float = 10.0`, `compare_tol_track_c: float = 5.0`, `compare_tol_press_kpa: float = 15.0` (validados como os outros).
  - `@dataclass VersionMetrics: laps: int, lap_std_s: float | None, best_lap_s: float | None, corners: dict[int, CornerMetrics]`; `CornerMetrics: min_speed_std_kmh, brake_point_std_m, balance_by_phase: dict[str, float | None]`.
  - `@dataclass Comparison: verdict: Literal["melhor","pior","inconclusivo"], reasons: list[str], warnings: list[str], old: VersionMetrics, new: VersionMetrics, intent_checks: list[IntentCheck]`; `IntentCheck(corner, phase, kind, shift_deg, ok)`.
  - `version_metrics(laps: list[LapAnalysis]) -> VersionMetrics`; `compare_versions(old, new, intents, zone, conditions_old, conditions_new, settings) -> Comparison` (função pura).
  - `compare` no CLI: `spike compare --car ... --track ... [--old NOME --new NOME]`; sem `--old`, usa a versão anterior com voltas.

Regras do veredito (spec 5.5.1):
- Menos voltas válidas que `compare_min_laps` em qualquer lado → `inconclusivo`, com o motivo e os números.
- (a) desvio do tempo de volta caiu ≥ `compare_std_drop_frac` **ou** a maioria das curvas reduziu o desvio de velocidade mínima/ponto de frenagem.
- (b) nenhuma curva com intenção piorou além da zona neutra: o deslocamento médio do balanço da fase, na direção oposta ao pedido, é menor que `zone.halfwidth_deg`. `mais_rotacao` espera o balanço descer (rumo a oversteer); `menos_rotacao`, subir.
- `melhor` = (a) e (b). (a) falso e (b) falso = `pior`. Discordância = `inconclusivo`.
- Avisos (não bloqueiam): diferença de combustível, temperatura da pista ou pressão acima da tolerância; `conditions` ausente → "sem dados de condição".

- [ ] **Step 1: Write the failing tests** (`LapAnalysis` sintéticos, sem jogo)
  - `test_verdict_melhor`: desvio do tempo cai 30%, intenção respeitada → `melhor`.
  - `test_verdict_inconclusivo_few_laps`: 3 voltas em um lado → `inconclusivo` e o motivo cita 3 e 4.
  - `test_verdict_pior_when_intent_goes_wrong`: balanço da C5 `entrada` sobe 1,0° com `mais_rotacao` e zona de 0,3° → `pior`.
  - `test_verdict_inconclusivo_when_a_and_b_disagree`.
  - `test_conditions_warnings`: combustível diferente de 25 L → aviso; `conditions=None` → aviso "sem dados de condição" e o veredito continua.
  - `test_corner_present_only_in_one_version_is_skipped`: sem exceção.
  - `test_settings_compare_defaults_and_validation`; `test_cli_compare_prints_verdict` (sessões em `tmp_path`).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/test_compare.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `compare.py`, os campos de `CoachSettings` e o comando `compare`. Desvio padrão com `ddof=1`; métricas ausentes viram `None`, nunca `nan` no resultado.
- [ ] **Step 4: Run** a suíte inteira. Expected: verde.
- [ ] **Step 5: Commit** `feat: comparação de versões com veredito`.

### Task 5: API, servidor e seção "Versões" na página

**Files:**
- Modify: `lmu_setup_coach/api.py`, `lmu_setup_coach/server.py`, `lmu_setup_coach/web/index.html`, `web/app.js`, `web/strings.js`, `web/style.css`
- Test: `tests/test_api.py`, `tests/test_server.py`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `list_versions`, `save_unnamed_version`, `compare_versions`, `version_metrics` (Tasks 3 e 4).
- Produces:
  - `CoachApi.versions(sid) -> dict`: carro e pista vêm da sessão `sid`; devolve `{"versions": [{"label","number","setup_id","named","valid_laps","best_lap"}]}`.
  - `CoachApi.compare(sid, old, new) -> dict` (`old`/`new` são `setup_id`); `Comparison` serializado; `new` sem nome ou mesma versão nos dois lados → `ApiError(400, ...)`.
  - `CoachApi.save_unnamed(sid, setup_id) -> dict` → `{"saved", "name"}`; `ValueError` vira `ApiError(409, mensagem)`.
  - Rotas: `GET /api/sessions/<sid>/versions`, `GET /api/sessions/<sid>/compare?old=&new=`, `POST /api/sessions/<sid>/versions/<setup_id>/save` (com token).
  - Página: seção "Versões" com a lista (nome, nº de voltas válidas, "sem nome" em destaque), botão "Comparar com a anterior" por versão, painel com o selo `melhor` / `pior` / `inconclusivo` **sempre acompanhado do texto**, tabela por curva (desvio de velocidade mínima, desvio do ponto de frenagem, balanço por fase) e os avisos. Versão sem nome tem o botão "Salvar como _Vn".

- [ ] **Step 1: Write the failing tests**
  - API (`tmp_path`, sessões sintéticas): `test_versions_lists_named_and_unnamed`, `test_compare_returns_verdict`, `test_compare_same_version_is_400`, `test_save_unnamed_writes_only_in_tmp_setups_root`, `test_save_unnamed_existing_is_409`.
  - Servidor: `test_compare_route_requires_known_session`, `test_save_unnamed_needs_token` (403 sem token, nada gravado).
  - Página: `test_versions_section_present_and_strings_in_strings_js`, `test_verdict_badge_has_text_not_only_color`, `test_no_external_requests` (já existe, deve continuar passando), `node --check lmu_setup_coach/web/app.js` sem erro (recarregar o PATH no PowerShell: `$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")`).
- [ ] **Step 2: Run** os testes novos. Expected: FAIL.
- [ ] **Step 3: Implement** API, rotas e página. O texto vai em `strings.js`; nenhum valor de erro do servidor entra no DOM por `innerHTML`.
- [ ] **Step 4: Verify** no navegador interno do Claude, com uma cópia da gravação real de Watkins Glen em pasta temporária (`--app-dir` e `--setups` temporários): a lista mostra `FSS Corvette 1.5.0` com 4 voltas válidas e o console não tem erro. Comparar duas versões é coberto pelos testes com dados sintéticos; só há uma versão na gravação real.
- [ ] **Step 5: Run** `.venv/Scripts/pytest -q`. Expected: verde. **Commit** `feat: seção Versões com comparação e salvar versão sem nome`.

### Task 6: Empacotamento em `.exe`

**Files:**
- Modify: `lmu_setup_coach/app.py` (`--selftest`), `pyproject.toml` (extra `build = ["pyinstaller"]`)
- Create: `packaging/lmu_setup_coach.spec`, `packaging/build_exe.ps1`, `docs/instalacao.md`
- Test: `tests/test_app.py`

**Interfaces:**
- Produces: `python -m lmu_setup_coach.app --selftest`: sobe o servidor numa porta livre com `--app-dir` temporário, chama `GET /api/status`, imprime `selftest ok` e sai com código 0 (código 1 e a causa em caso de erro). Não abre janela e não toca no jogo. `packaging/build_exe.ps1` gera `dist/LMUSetupCoach/LMUSetupCoach.exe` (modo pasta, não arquivo único: abre mais rápido e o antivírus reclama menos).

- [ ] **Step 1: Write the failing tests**
  - `test_selftest_exits_zero_and_prints_ok` (chama `main(["--selftest"])` e confere saída e código).
  - `test_selftest_uses_temp_app_dir_not_appdata` (monkeypatch `APPDATA` para `tmp_path`; nenhum arquivo criado lá).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/test_app.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `--selftest`. Escrever o `.spec` com os dados de `lmu_setup_coach/web` (destino `lmu_setup_coach/web`), a licença GPLv3, `hiddenimports` para `webview` e `keyring.backends.Windows`, `console=False`. `build_exe.ps1` instala `.[app,build]` no `.venv` e roda `pyinstaller` com o `.spec`. Em `docs/instalacao.md`: copiar a pasta `dist/LMUSetupCoach`, o requisito do WebView2, onde ficam os dados (`%APPDATA%\LMUSetupCoach`) e como instalar o extra `ai`.
- [ ] **Step 4: Build e verificar:** rodar `packaging/build_exe.ps1`; depois `dist\LMUSetupCoach\LMUSetupCoach.exe --selftest` deve imprimir `selftest ok` e devolver 0. Confirmar que `dist/` e `build/` estão no `.gitignore`. Abrir a janela do `.exe` de verdade é conferência do Felipe (roteiro Q11 em `docs/spikes.md`: abrir o `.exe` com o LMU aberto, ver "LMU conectado", gravar 2 voltas).
- [ ] **Step 5: Run** `.venv/Scripts/pytest -q`. Expected: verde. **Commit** `feat: empacotamento em .exe com PyInstaller`.
