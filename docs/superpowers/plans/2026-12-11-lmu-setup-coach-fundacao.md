# LMU Setup Coach — Plano 1: Fundação e ferramentas da Fase 0

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir as peças que não dependem de calibração no jogo — leitura/escrita fiel de `.svm`, versionamento `_Vn`, faixas de cliques a partir dos setups locais, gravador de telemetria e dump do REST — e as ferramentas de linha de comando para o Felipe executar os spikes da Fase 0 com o jogo aberto.

**Architecture:** Pacote Python `lmu_setup_coach/` com núcleo em `core/` sem dependência de UI. A leitura da shared memory usa o `pyLMUSharedMemory` (MIT) copiado do TinyPedal para `lmu_setup_coach/thirdparty/`. Um CLI (`python -m lmu_setup_coach.spike ...`) expõe gravação, dump do REST e inspeção de `.svm`. Interface web (pywebview), análise, regras e IA ficam para os Planos 2+ — escritos **depois** dos achados da Fase 0 (`docs/spikes.md`).

**Tech Stack:** Python 3.12 (`py -3.12`), stdlib (`mmap`, `ctypes`, `urllib`, `csv`, `json`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md` (e `PLANO_LMU_Setup_Coach.md` para campos de telemetria e questões Q1–Q7).

## Por que só a fundação

O design cobre vários subsistemas, e a análise (curvas, balanço, toque do assoalho), as regras e a UI dependem de respostas que só o jogo dá (Q1, Q2, Q4, Q5, Q8, Q9). Este plano entrega software testável agora e as ferramentas para obter essas respostas. Planos seguintes: 2 = análise + armazenamento de voltas; 3 = interface B2 (pywebview) + regras + "Sugestões"; 4 = IA; 5 = comparação de versões e empacotamento.

## Global Constraints

- Licença do projeto: **GPLv3** (arquivo `LICENSE` com o texto GPLv3 e crédito ao TinyPedal em `README.md`).
- Python **3.12** (venv criado com `py -3.12 -m venv .venv`).
- Pasta de setups padrão (sempre configurável, nunca fixa no código fora do default): `C:\Program Files (x86)\Steam\steamapps\common\Le Mans Ultimate\UserData\player\Settings`.
- `.svm`: **UTF-8**, finais de linha **mistos** (a maioria `\r\n`, mas ao menos a linha `Notes=` termina em `\n`). Ler com `open(path, encoding="utf-8", newline="")` e preservar o final de cada linha.
- Formato de linha de ajuste: `<Chave>Setting=<índice inteiro>//<texto legível>`.
- Parâmetros não ajustáveis: texto legível igual a `Non-adjustable`, `N/A` ou `Fixed` (sem distinguir maiúsculas). `Detached` **não** significa não ajustável.
- Versionamento: `X` → `X_V2`; `X_V3` → `X_V4`; próximo número = maior `_V<n>` existente do mesmo nome base + 1; **nunca sobrescrever** (abrir com modo `"x"`).
- REST do jogo: `http://localhost:6397/rest/garage/getPlayerGarageData`.
- Dados do app: `%APPDATA%\LMUSetupCoach\`.
- Textos para o usuário em português; termos de dinâmica em inglês (understeer, oversteer).
- Nenhuma chave de API neste plano.

## Review Focus

- `.svm` com finais de linha mistos e caracteres não-ASCII em `Notes` → reescrita sem mudanças deve ser byte a byte idêntica. (Task 1)
- Nome com espaços e pontos (`HYMO 1.4.3 Z06 BAH ER`) e nome que termina em `_v2` minúsculo → versionamento correto, sem `X_V2_V2`. (Task 2)
- `_V2` já existe na pasta mas `_V3` foi apagado e `_V5` existe → próximo é `_V6`. (Task 2)
- Jogo fechado / plugins desligados / REST fora do ar → CLI mostra mensagem clara e sai com código ≠ 0, sem traceback. (Tasks 4 e 5)
- Volta interrompida (ida ao box, reinício de sessão, `lap` voltando para número menor) → a volta parcial é gravada marcada como incompleta, nunca mesclada com a próxima. (Task 4)

---

### Task 1: Esqueleto do projeto + leitura/escrita fiel de `.svm`

**Files:**
- Create: `pyproject.toml`, `LICENSE`, `README.md`, `.gitignore` (`.venv/`, `__pycache__/`, `*.egg-info`, `dist/`, `build/`)
- Create: `lmu_setup_coach/__init__.py`, `lmu_setup_coach/core/__init__.py`, `lmu_setup_coach/core/svm.py`
- Create: `tests/fixtures/sample.svm` (cópia de `Bahrain/FSS 1.4.3 Z06 BAH ER.svm`, bytes intactos), `tests/core/test_svm.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) SettingLine(section: str, key: str, index: int, display: str | None, line_no: int)`
  - `class SvmDocument` com `lines: list[str]` (cada uma com seu final de linha), `vehicle_class: str | None`, `settings() -> list[SettingLine]`, `get(section: str, key: str) -> SettingLine | None`
  - `parse_svm(text: str) -> SvmDocument`
  - `read_svm(path: Path) -> SvmDocument`
  - `render_with_changes(doc: SvmDocument, changes: dict[tuple[str, str], int]) -> str`
  - `is_adjustable(line: SettingLine) -> bool`

- [ ] **Step 1: Criar venv e pyproject** — `py -3.12 -m venv .venv`; `pyproject.toml` com projeto `lmu-setup-coach`, `requires-python = ">=3.12"`, extra `dev = ["pytest"]`, `[tool.pytest.ini_options] testpaths=["tests"]`. Instalar: `.venv\Scripts\pip install -e .[dev]`.
- [ ] **Step 2: Escrever os testes que falham** em `tests/core/test_svm.py`:

```python
FIX = Path(__file__).parent.parent / "fixtures" / "sample.svm"

def test_vehicle_class():
    assert read_svm(FIX).vehicle_class == "Corvette_Z06_LMGT3R GT3 WEC2026"

def test_get_setting():
    s = read_svm(FIX).get("SUSPENSION", "FrontAntiSway")
    assert (s.index, s.display) == (13, "P13")
    assert read_svm(FIX).get("REARLEFT", "RideHeight").display == "8.0 cm"

def test_roundtrip_is_byte_identical():
    raw = FIX.read_bytes()
    assert render_with_changes(read_svm(FIX), {}).encode("utf-8") == raw

def test_change_only_touches_target_line():
    doc = read_svm(FIX)
    out = render_with_changes(doc, {("SUSPENSION", "FrontAntiSway"): 12})
    a, b = doc.lines, out.splitlines(keepends=True)
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    assert len(a) == len(b) and len(diff) == 1
    assert b[diff[0]] == "FrontAntiSwaySetting=12\r\n"   # texto legível removido

def test_mixed_line_endings_preserved():
    doc = read_svm(FIX)
    assert any(l.endswith("\r\n") for l in doc.lines)
    assert any(l.endswith("\n") and not l.endswith("\r\n") for l in doc.lines)

def test_adjustable():
    d = read_svm(FIX)
    assert not is_adjustable(d.get("SUSPENSION", "FrontWheelTrack"))   # Non-adjustable
    assert not is_adjustable(d.get("DRIVELINE", "Gear1"))              # Fixed
    assert not is_adjustable(d.get("SUSPENSION", "Front3rdPacker"))    # N/A
    assert is_adjustable(d.get("FRONTLEFT", "TenderSpring")) is True   # Detached é ajustável
    assert is_adjustable(d.get("SUSPENSION", "FrontAntiSway"))

def test_unknown_key_raises():
    with pytest.raises(KeyError):
        render_with_changes(read_svm(FIX), {("SUSPENSION", "Nope"): 1})
```

- [ ] **Step 3: Rodar e ver falhar** — `.venv\Scripts\pytest tests/core/test_svm.py -v` → FAIL (import).
- [ ] **Step 4: Implementar `core/svm.py`.** `key` é o nome sem o sufixo `Setting`. Linhas fora de seção (cabeçalho), comentários `//...`, linhas sem `Setting=<int>` (ex.: `Notes=`, `[BASIC]`) são preservadas e ignoradas por `settings()`. Na linha alterada, escrever `<Chave>Setting=<novo>` + o final de linha original (o texto legível só será recalculado em planos futuros, quando a tabela índice→valor for conhecida).
- [ ] **Step 5: Rodar e ver passar.**
- [ ] **Step 6: `LICENSE` (texto oficial GPLv3), `README.md` (o que é, como rodar os testes, crédito ao TinyPedal e ao pyLMUSharedMemory), `.gitignore`.**
- [ ] **Step 7: Commit** — `git add pyproject.toml LICENSE README.md .gitignore lmu_setup_coach tests && git commit -m "feat: svm parser e escrita fiel"`

---

### Task 2: Versionamento `_Vn` e gravação sem sobrescrever

**Files:**
- Create: `lmu_setup_coach/core/setup_store.py`, `tests/core/test_setup_store.py`

**Interfaces:**
- Consumes: `read_svm`, `render_with_changes` (Task 1)
- Produces:
  - `base_name(stem: str) -> str` — remove sufixo `_V<n>` (case-insensitive)
  - `next_version_stem(stem: str, existing_stems: Iterable[str]) -> str`
  - `@dataclass ChangeRecord(section: str, key: str, old_index: int, new_index: int, reason: str, corners: list[str], origin: Literal["regra", "ia", "manual"])`
  - `save_new_version(base_path: Path, changes: list[ChangeRecord]) -> Path` — grava `<novo>.svm` e `<novo>.json` (base, data ISO, mudanças) na mesma pasta; levanta `FileExistsError` em vez de sobrescrever.

- [ ] **Step 1: Testes que falham:**

```python
@pytest.mark.parametrize("stem,existing,expected", [
    ("Monza_Quali", [], "Monza_Quali_V2"),
    ("Monza_Quali", ["Monza_Quali_V2"], "Monza_Quali_V3"),
    ("Monza_Quali_V3", ["Monza_Quali", "Monza_Quali_V2", "Monza_Quali_V3"], "Monza_Quali_V4"),
    ("X", ["X_V2", "X_V5"], "X_V6"),
    ("HYMO 1.4.3 Z06 BAH ER", ["HYMO 1.4.3 Z06 BAH ER_V2"], "HYMO 1.4.3 Z06 BAH ER_V3"),
    ("X_v2", ["X_v2"], "X_V3"),
    ("X", ["XY_V9", "X_V2"], "X_V3"),          # outro nome base não conta
])
def test_next_version_stem(stem, existing, expected):
    assert next_version_stem(stem, existing) == expected

def test_save_new_version(tmp_path):
    base = tmp_path / "HYMO 1.4.3 Z06 BAH ER.svm"
    shutil.copyfile(FIX, base)
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "teste", ["C5"], "manual")]
    p = save_new_version(base, ch)
    assert p.name == "HYMO 1.4.3 Z06 BAH ER_V2.svm"
    assert read_svm(p).get("SUSPENSION", "FrontAntiSway").index == 12
    meta = json.loads(p.with_suffix(".json").read_text("utf-8"))
    assert meta["base"] == base.name and meta["changes"][0]["new_index"] == 12
    assert base.read_bytes() == FIX.read_bytes()            # original intacto
    assert save_new_version(base, ch).name.endswith("_V3.svm")

def test_never_overwrites(tmp_path, monkeypatch):
    base = tmp_path / "X.svm"; shutil.copyfile(FIX, base)
    (tmp_path / "X_V2.svm").write_text("original", "utf-8")
    monkeypatch.setattr(setup_store, "next_version_stem", lambda stem, existing: "X_V2")
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "teste", [], "manual")]
    with pytest.raises(FileExistsError):
        save_new_version(base, ch)
    assert (tmp_path / "X_V2.svm").read_text("utf-8") == "original"
```

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** Regex do sufixo: `r"_[Vv](\d+)$"`. `existing_stems` em `save_new_version` = stems dos `*.svm` da pasta do `base_path`. Abrir arquivos com `open(..., "x", encoding="utf-8", newline="")`.
- [ ] **Step 4: Rodar e ver passar.**
- [ ] **Step 5: Commit** — `feat: versionamento _Vn sem sobrescrever`

---

### Task 3: Faixas de cliques a partir dos `.svm` locais

**Files:**
- Create: `lmu_setup_coach/core/setup_ranges.py`, `tests/core/test_setup_ranges.py`

**Interfaces:**
- Consumes: `read_svm`, `is_adjustable` (Task 1)
- Produces:
  - `@dataclass(frozen=True) KnownRange(min_index: int, max_index: int, samples: int, displays: dict[int, str])`
  - `scan_ranges(setups_root: Path, vehicle_class: str) -> dict[tuple[str, str], KnownRange]` — percorre `*/*.svm`, considera só arquivos com o mesmo `vehicle_class` e só linhas ajustáveis; `displays` mapeia índice → texto legível visto (base para recalcular o comentário no futuro).

- [ ] **Step 1: Testes que falham** (montar 3 `.svm` sintéticos em `tmp_path/Bahrain` e `tmp_path/Monza`, dois do Corvette com `FrontAntiSway` 10 e 13, um de outro carro com 20; um arquivo corrompido/não-UTF-8):
  - `scan_ranges(root, "Corvette_Z06_LMGT3R GT3 WEC2026")[("SUSPENSION","FrontAntiSway")] == KnownRange(10, 13, 2, {10: "P10", 13: "P13"})`
  - o carro diferente não entra; `("SUSPENSION","FrontWheelTrack")` não aparece (não ajustável); arquivo corrompido é ignorado sem exceção.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** Erros de leitura/decodificação de um arquivo: ignorar o arquivo e seguir.
- [ ] **Step 4: Rodar e ver passar.**
- [ ] **Step 5: Commit** — `feat: faixas de cliques a partir dos setups locais`

---

### Task 4: Leitura da shared memory e gravador de voltas

**Files:**
- Create: `lmu_setup_coach/thirdparty/pyLMUSharedMemory/` (copiado do repositório `TinyPedal/TinyPedal`, pasta `pyLMUSharedMemory`, com o arquivo de licença MIT original)
- Create: `lmu_setup_coach/core/telemetry.py`, `lmu_setup_coach/core/lap_recorder.py`
- Test: `tests/core/test_lap_recorder.py`, `tests/core/test_telemetry.py`

**Interfaces:**
- Produces:
  - `@dataclass Sample(t: float, lap: int, lap_dist: float, lap_invalid: bool, in_pits: bool, pos_x: float, pos_z: float, speed: float, throttle: float, brake: float, steering: float, ride_height: tuple[float,float,float,float], front_ride_height: float, rear_ride_height: float, slip_angle: tuple[float,float,float,float], accel_lat: float, accel_long: float, yaw_rate: float, susp_force: tuple[float,float,float,float], front_3rd_deflection: float, rear_3rd_deflection: float)` — rodas na ordem FL, FR, RL, RR; unidades SI (m, m/s, rad, rad/s, N).
  - `@dataclass SessionInfo(vehicle_name: str, vehicle_model: str, vehicle_class: str, track_name: str)`
  - `class LmuTelemetry` com `open() -> bool` (False se `LMU_Data` não existe), `read() -> tuple[SessionInfo, Sample] | None` (None se o jogador não está no carro), `close()`.
  - `sample_from_raw(telem, scoring, t: float) -> Sample` — função pura usada por `read()`; `slip_angle = atan2(lateral_ground_vel, abs(longitudinal_ground_vel))` (0 quando ambos ≈ 0); `speed` = norma de `mLocalVel`.
  - `class LapRecorder(out_dir: Path)` com `feed(info: SessionInfo, s: Sample) -> None` e `close() -> None`. Grava `out_dir/<YYYYmmdd_HHMMSS>_<track>_<car>/lap_<NNN>.csv` (uma linha por `Sample`, tuplas expandidas em `_fl/_fr/_rl/_rr`) e `session.json` (SessionInfo + lista de voltas com `lap`, `complete`, `invalid`, `lap_time`).

- [ ] **Step 1: Copiar `pyLMUSharedMemory`** do TinyPedal (manter cabeçalhos e licença MIT). Ler o módulo para localizar o objeto raiz, o índice do jogador e os campos listados na seção 2 do `PLANO_LMU_Setup_Coach.md`.
- [ ] **Step 2: Testes que falham** — `test_telemetry.py`: `sample_from_raw` com objetos `SimpleNamespace` imitando os campos (`mWheels[i].mLateralGroundVel=1, mLongitudinalGroundVel=10` → `slip_angle[i] ≈ atan2(1,10)`; ambos 0 → 0.0). `test_lap_recorder.py` com amostras sintéticas:
  - voltas 1→2→3 gravam `lap_001.csv`, `lap_002.csv`; a volta 3 só é marcada `complete` após `close()` = False;
  - `in_pits` no meio da volta 2 → volta 2 `complete=False`;
  - `lap` volta de 5 para 1 (reinício) → volta 5 fechada `complete=False`, nova volta 1 em arquivo novo `lap_001_b.csv` (nunca sobrescreve);
  - `lap_time` = `t` da primeira amostra da volta seguinte − `t` da primeira desta.
- [ ] **Step 3: Rodar e ver falhar.**
- [ ] **Step 4: Implementar** `telemetry.py` (usando o módulo copiado; nada de cópia de memória custom além do que ele oferece) e `lap_recorder.py`.
- [ ] **Step 5: Rodar e ver passar.**
- [ ] **Step 6: Commit** — `feat: leitura da shared memory e gravador de voltas`

---

### Task 5: Cliente REST da garagem + CLI dos spikes + roteiro da Fase 0

**Files:**
- Create: `lmu_setup_coach/core/garage_client.py`, `lmu_setup_coach/spike.py`, `lmu_setup_coach/__main__.py` (opcional), `docs/spikes.md`
- Test: `tests/core/test_garage_client.py`, `tests/test_spike_cli.py`

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces:
  - `fetch_garage_data(base_url: str = "http://localhost:6397", timeout: float = 3.0) -> dict` — levanta `GarageUnavailable(Exception)` com mensagem em português se a conexão falhar ou a resposta não for JSON.
  - CLI `python -m lmu_setup_coach.spike <comando>`:
    - `record [--hz 100] [--out DIR]` — grava até Ctrl+C; a cada volta imprime `Volta 3 · 1:58.214 · válida`; ao sair imprime a taxa média real de amostras (Q6). Sem jogo: `LMU não encontrado. Abra o jogo e ative Settings > Gameplay > Enable Plugins.` e código 2.
    - `dump-garage [--out FILE]` — salva o JSON formatado (Q2/Q5/Q8). Sem REST: mensagem e código 2.
    - `svm-info PATH` — imprime `vehicle_class` e `seção.chave = índice // texto` só dos ajustáveis.
    - `ranges --car "<VehicleClassSetting>" [--setups DIR]` — tabela `seção.chave min..max (n arquivos)`.
    - `session-info` — imprime `SessionInfo` atual (vehicle/track names, para Q9).

- [ ] **Step 1: Testes que falham** — `fetch_garage_data` contra um `http.server` local em thread (JSON válido → dict; HTML → `GarageUnavailable`; porta fechada → `GarageUnavailable`). CLI via `subprocess`/`main(argv)`: `svm-info tests/fixtures/sample.svm` contém `SUSPENSION.FrontAntiSway = 13 // P13` e não contém `FrontWheelTrack`; `dump-garage` com URL inválida sai com código 2 e mensagem sem traceback.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar** (`argparse`, `urllib.request`).
- [ ] **Step 4: Rodar e ver passar** — suíte completa: `.venv\Scripts\pytest -v` → tudo PASS.
- [ ] **Step 5: Escrever `docs/spikes.md`** — roteiro para o Felipe com o jogo aberto, uma seção por questão, cada uma com o comando a rodar e um espaço "Achado:" em branco:
  - Q6: `record` por 5 min → taxa medida.
  - Q1: `record` numa pista com zebras/compressões; anotar voltas/curvas onde o carro tocou o chão.
  - Q2/Q5/Q8: `dump-garage` com o carro na garagem; o JSON traz faixas? traz o nome do setup?
  - Q9: `session-info` em 2–3 pistas; comparar `track_name` com o nome das subpastas.
  - Q3: copiar um `.svm` com `svm-info`/`save_new_version` (alterar 1 clique de ARB), ver se aparece na garagem sem reiniciar e se carrega com o comentário removido.
  - Q4: procurar rotas de escrita em `/rest/garage/...`.
  - Decisão final: gravar arquivo (padrão) ou exportar texto.
- [ ] **Step 6: Commit** — `feat: CLI dos spikes e roteiro da Fase 0`

---

## Depois deste plano

O Felipe executa `docs/spikes.md` no jogo e preenche os achados. Com eles, escrevemos o Plano 2 (análise: curvas, fases, balanço, assoalho, zona neutra, armazenamento por `setup_id`) e os seguintes.
