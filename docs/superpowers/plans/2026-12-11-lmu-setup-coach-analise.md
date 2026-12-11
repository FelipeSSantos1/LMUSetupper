# LMU Setup Coach — Plano 2: Setup ativo, análise por curva e armazenamento por versão

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Saber qual setup estava carregado em cada volta e transformar cada volta em métricas por curva e fase (balanço understeer/oversteer, velocidade mínima, ponto de frenagem, patinação na saída, folga até o chão no asfalto, uso do batente), com um comando `analyze` que mostra isso para uma sessão gravada.

**Architecture:** Núcleo em `lmu_setup_coach/core/`, sem UI. O setup ativo vem do REST da garagem (só responde com a tela de setup aberta), traduzido para chaves do `.svm` por uma tabela de nomes e casado com os arquivos da pasta da pista. A análise reamostra cada volta por distância (o `lap_dist` do jogo só atualiza a ~5 Hz), detecta as curvas uma vez por pista numa volta de referência e mede cada volta nessas curvas. Regras, UI e IA ficam para os Planos 3+.

**Tech Stack:** Python 3.12, numpy (nova dependência), pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md`. Achados reais que este plano usa: `docs/spikes.md`.

## Global Constraints

- Python 3.12; nova dependência de runtime: `numpy`. Nada mais.
- Termos de dinâmica em inglês; textos para o usuário em português.
- Rodas sempre na ordem FL, FR, RL, RR.
- REST da garagem: `http://localhost:6397/rest/garage/getPlayerGarageData`; responde **só com a tela de setup aberta** (404 fora dela). 404 não é erro de app: o setup ativo continua sendo o da última leitura bem-sucedida.
- O `.svm` carregado é identificado **comparando valores** do REST com os `.svm` da pasta da pista (a pasta tem o mesmo nome de `track_name`, verificado em Watkins Glen). O nome do carro da shared memory **não** casa com `VehicleClassSetting`.
- Faixa válida de cada ajuste no REST: `0..maxValue-1` (a confirmar; isolar numa função).
- Ajustes que **não** definem uma versão de setup (combustível/estratégia): `GENERAL.Fuel`, `GENERAL.FuelCapacity`, `GENERAL.VirtualEnergy`, `GENERAL.NumPitstops`, `GENERAL.Pitstop1..3`.
- `lap_dist` só atualiza a ~5 Hz; telemetria ~94 Hz. Distância usada na análise = integral da velocidade, escalada para o comprimento da pista.
- Superfície: `0` asfalto seco, `1` molhado, `2` grama, `3` terra, `4` brita, `5` zebra, `6` especial. "Asfalto" = as quatro rodas em `{0, 1}`.
- Não gravar chaves nem dados pessoais nos fixtures.

## Review Focus

- REST 404 durante a pilotagem → setup ativo mantido; voltas antes da primeira leitura ficam com `setup_id = None` e aparecem como "setup desconhecido". (Task 2)
- Dois `.svm` com os mesmos valores (cópias de um setup) → identificação devolve os dois, marca como ambíguo, e o `setup_id` continua o mesmo para ambos. (Task 2)
- Mudar só o combustível não cria nova versão de setup. (Task 2)
- Volta com zebras: folga até o chão ignora amostras em zebra/grama; uma curva só com zebra tem folga `None`, nunca 0. (Task 5)
- Numeração das curvas estável: a mesma curva recebe o mesmo número em todas as voltas da pista, mesmo com traçado um pouco diferente. (Task 4)

---

### Task 1: Tabela de nomes REST ↔ `.svm`

**Files:**
- Create: `lmu_setup_coach/core/setup_keymap.py`
- Create: `tests/fixtures/garage_wg.json` (cópia de `garage.json` da raiz do repo; não tem dados pessoais), `tests/fixtures/wg_loaded.svm` (cópia byte a byte de `Watkins Glen International/FSS Corvette 1.5.0.svm`)
- Test: `tests/core/test_setup_keymap.py`

**Interfaces:**
- Produces:
  - `svm_key_for(garage_key: str) -> tuple[str, str] | None`
  - `garage_to_svm(garage: dict) -> dict[tuple[str, str], GarageSetting]`
  - `@dataclass(frozen=True) GarageSetting(index: int, display: str, min_index: int, max_index: int, available: bool)` — `max_index = maxValue - 1` (único lugar que interpreta `maxValue`).

Regras de tradução (nesta ordem):
1. Por roda `WM_<X>-W_<FL|FR|RL|RR>` → seção `FRONTLEFT/FRONTRIGHT/REARLEFT/REARRIGHT`, chave por tabela: `CAMBER→Camber, PRESSURE→Pressure, PACKERS→Packer, SPRING→Spring, TENDERSPRING→TenderSpring, TENDERSPRINGTRAVEL→TenderTravel, SRUBBER→SpringRubber, RIDEHEIGHT→RideHeight, SLOWBUMP→SlowBump, FASTBUMP→FastBump, SLOWREBOUND→SlowRebound, FASTREBOUND→FastRebound, BRAKEDISC→BrakeDisc, BRAKEPAD→BrakePad, COMPOUND→Compound`.
2. Exceções `VM_*` explícitas: `VM_REAR_WING→(REARWING,RW)`, `VM_FRONT_WING→(FRONTWING,FW)`, `VM_BRAKE_BALANCE→(CONTROLS,RearBrake)`, `VM_BRAKE_DUCTS→(BODYAERO,BrakeDuct)`, `VM_BRAKE_DUCTS_REAR→(BODYAERO,BrakeDuctRear)`, `VM_FRONT_3RD_PACKERS→(SUSPENSION,Front3rdPacker)`, `VM_REAR_3RD_PACKERS→(SUSPENSION,Rear3rdPacker)`, `VM_FRONT_3RD_TENDERSPRINGTRAVEL→(SUSPENSION,Front3rdTenderTravel)`, `VM_REAR_3RD_TENDERSPRINGTRAVEL→(SUSPENSION,Rear3rdTenderTravel)`, `VM_TRACTIONCONTROLPOWERCUTMAP→(CONTROLS,TCPowerCutMap)`, `VM_TRACTIONCONTROLSLIPANGLEMAP→(CONTROLS,TCSlipAngleMap)`, `VM_TRACTION_CONTROL→(CONTROLS,TC)`, `VM_ANTILOCK_BRAKES→(CONTROLS,ABS)`, `VM_FUEL_LEVEL→(GENERAL,Fuel)`, `VM_REV_LIMITER→(ENGINE,RevLimit)`, `VM_REGEN_LEVEL→(ENGINE,RegenerationMap)`, `VM_ENGINE_BRAKEMAP→(ENGINE,EngineBrakingMap)`, `VM_GEAR_FINAL→(DRIVELINE,FinalDrive)`, `VM_GEAR_REVERSE→(DRIVELINE,Reverse)`, `VM_TORQUE_SPLIT→(DRIVELINE,RearSplit)`, `VM_LEFT_FENDER_FLARE→(LEFTFENDER,FenderFlare)`, `VM_RIGHT_FENDER_FLARE→(RIGHTFENDER,FenderFlare)`, `VM_HANDBRAKE_PRESSURE→(CONTROLS,HandbrakePress)`, `VM_HANDFRONTBRAKE_PRESSURE→(CONTROLS,HandfrontbrakePress)`.
3. Demais `VM_<NOME>` → a seção é decidida por uma tabela `GENERAL_SECTION` (chave do `.svm` → seção, construída a partir das seções `[GENERAL] [BODYAERO] [SUSPENSION] [CONTROLS] [ENGINE] [DRIVELINE]` do fixture) e a chave é a do `.svm` cujo nome normalizado (minúsculas, só `[a-z0-9]`) é igual a `<NOME>` normalizado. Ex.: `VM_FRONT_ANTISWAY → (SUSPENSION, FrontAntiSway)`.
4. Sem correspondência → `None` (ex.: `VM_GEAR_7`, `VM_WEIGHT_*`, `gearGraph`).

- [ ] **Step 1: Copiar os dois fixtures.**
- [ ] **Step 2: Testes que falham:**

```python
def test_every_svm_setting_is_mapped_with_same_value():
    g = json.loads(GARAGE.read_text("utf-8")); doc = read_svm(SVM)
    mapped = garage_to_svm(g)
    for s in doc.settings():
        assert (s.section, s.key) in mapped, f"{s.section}.{s.key}"
        assert mapped[(s.section, s.key)].index == s.index, f"{s.section}.{s.key}"

def test_examples():
    assert svm_key_for("VM_FRONT_ANTISWAY") == ("SUSPENSION", "FrontAntiSway")
    assert svm_key_for("WM_CAMBER-W_RL") == ("REARLEFT", "Camber")
    assert svm_key_for("VM_REAR_WING") == ("REARWING", "RW")
    assert svm_key_for("VM_GEAR_7") is None

def test_range_from_rest():
    arb = garage_to_svm(json.loads(GARAGE.read_text("utf-8")))[("SUSPENSION", "FrontAntiSway")]
    assert (arb.index, arb.display, arb.min_index, arb.max_index) == (10, "P10", 0, 28)
```

- [ ] **Step 3: Rodar e ver falhar** — `.venv\Scripts\pytest tests/core/test_setup_keymap.py -v` → FAIL (import).
- [ ] **Step 4: Implementar** conforme as regras acima. Se o teste 1 apontar alguma chave do `.svm` sem par, acrescentar à tabela de exceções (registrar no ledger).
- [ ] **Step 5: Rodar e ver passar; suíte completa verde.**
- [ ] **Step 6: Commit** — `feat: tabela de nomes REST <-> svm`

---

### Task 2: Setup ativo — identidade, identificação do arquivo e vigia do REST

**Files:**
- Create: `lmu_setup_coach/core/active_setup.py`
- Test: `tests/core/test_active_setup.py`

**Interfaces:**
- Consumes: `garage_to_svm` (Task 1), `read_svm`, `fetch_garage_data`, `GarageUnavailable`.
- Produces:
  - `NON_SETUP_KEYS: frozenset[tuple[str, str]]` (lista dos Global Constraints)
  - `setup_values(mapped: dict[tuple[str,str], GarageSetting]) -> dict[tuple[str,str], int]` — sem `NON_SETUP_KEYS`
  - `setup_id(values: dict[tuple[str,str], int]) -> str` — `sha1` de `json.dumps(sorted(...))`, 12 primeiros hex
  - `identify_files(values, track_dir: Path) -> list[Path]` — `.svm` da pasta cujas linhas, para **todas** as chaves de `values` presentes no arquivo, têm o mesmo índice (ignorando `NON_SETUP_KEYS`); ordenado por nome
  - `@dataclass(frozen=True) ActiveSetup(setup_id: str, files: tuple[Path, ...], values: dict, read_at: float)` com propriedade `ambiguous: bool` (`len(files) != 1`) e `label: str` (`files[0].stem` se 1 arquivo; `"setup sem arquivo"` se 0; `"<stem1> (ou outros N)"` se ambíguo)
  - `class SetupWatcher(setups_root: Path, fetch=fetch_garage_data, clock=time.monotonic)` com `poll(track_name: str) -> ActiveSetup | None` — chama `fetch`; `GarageUnavailable` → devolve o último `ActiveSetup` (ou `None`); sucesso → recalcula e guarda. Só reprocessa `identify_files` quando o `setup_id` muda.

- [ ] **Step 1: Testes que falham** (com `garage_wg.json` + cópias de `wg_loaded.svm` em `tmp_path/"Watkins Glen International"`):
  - `identify_files` acha `wg_loaded.svm` e não acha um `.svm` idêntico com `FrontAntiSwaySetting=9`;
  - duas cópias idênticas → 2 arquivos, `ambiguous is True`, mesmo `setup_id`;
  - mudar só `VM_FUEL_LEVEL.value` no JSON → mesmo `setup_id`; mudar `VM_FRONT_ANTISWAY.value` → outro `setup_id`;
  - `SetupWatcher` com `fetch` falso: 1ª chamada levanta `GarageUnavailable` → `None`; 2ª devolve o JSON → `ActiveSetup` com `label == "wg_loaded"`; 3ª levanta de novo → devolve o mesmo `ActiveSetup`.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Rodar e ver passar; suíte verde.**
- [ ] **Step 5: Commit** — `feat: identifica o setup ativo pelo REST da garagem`

---

### Task 3: Sinais de roda para patinação + setup em cada volta gravada

**Files:**
- Modify: `lmu_setup_coach/core/telemetry.py` (campos novos no `Sample`, com default)
- Modify: `lmu_setup_coach/core/lap_recorder.py`
- Modify: `lmu_setup_coach/spike.py` (`record` consulta o `SetupWatcher` a cada 2 s)
- Test: `tests/core/test_telemetry.py`, `tests/core/test_lap_recorder.py`

**Interfaces:**
- Consumes: `SetupWatcher`, `ActiveSetup` (Task 2).
- Produces:
  - `Sample.wheel_speed: Wheels = (0,0,0,0)` — `abs(mRotation) * radius_m`, `radius_m = mStaticUndeflectedRadius / 100` (cm → m)
  - `Sample.long_ground_vel: Wheels = (0,0,0,0)` — `mLongitudinalGroundVel`
  - `LapRecorder.set_setup(active: ActiveSetup | None) -> None` — o setup vigente **no início** de cada volta vai para a entrada da volta em `session.json`: `"setup_id"` e `"setup_label"` (`None` se desconhecido).

- [ ] **Step 1: Testes que falham** — `sample_from_raw` com `mRotation=-100, mStaticUndeflectedRadius=34` → `wheel_speed[i] == 34.0`; recorder: `set_setup(A)` antes da volta 1, `set_setup(B)` no meio da volta 1 → volta 1 tem `setup_id` de A, volta 2 tem B; sem `set_setup` → `setup_id is None`.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** No `record`, criar `SetupWatcher(Path(args.setups))` (novo `--setups`, padrão = pasta do LMU) e chamar `poll(info.track_name)` no máximo a cada 2 s; ao mudar o `setup_id`, imprimir `Setup: <label>`.
- [ ] **Step 4: Rodar e ver passar; suíte verde.**
- [ ] **Step 5: Commit** — `feat: grava setup e sinais de roda em cada volta`

---

### Task 4: Volta por distância + mapa de curvas da pista

**Files:**
- Modify: `pyproject.toml` (dependência `numpy`)
- Create: `lmu_setup_coach/core/lap_data.py`, `lmu_setup_coach/core/track_map.py`
- Create: `tests/fixtures/wg_lap.csv.gz` (a `lap_002_b.csv` da sessão de Watkins Glen em `%APPDATA%\LMUSetupCoach\recordings\20261211_115110_...`, compactada com gzip; não tem dados pessoais)
- Create: `tests/synth.py` (gerador sintético de volta)
- Test: `tests/core/test_lap_data.py`, `tests/core/test_track_map.py`

**Interfaces:**
- Produces:
  - `@dataclass LapData(cols: dict[str, np.ndarray], dist: np.ndarray, length: float)` — `cols` com todas as colunas do CSV como float; `dist` em metros, crescente, de 0 a `length`
  - `load_lap(path: Path, track_length: float | None = None) -> LapData` — aceita `.csv` e `.csv.gz`; `dist` = integral trapezoidal de `speed` em `t`, escalada para `track_length` (se `None`, usa `max(lap_dist)` da própria volta)
  - `@dataclass(frozen=True) Corner(number: int, start: float, apex: float, end: float)` com `phase_of(d: float) -> Literal["entrada","meio","saida"] | None`
  - `detect_corners(lap: LapData) -> list[Corner]`
  - `@dataclass TrackMap(track_name: str, length: float, corners: list[Corner])` + `save(path)`/`load(path)` (JSON) + `corner_at(d) -> Corner | None`
  - `track_map_path(app_dir: Path, track_name: str) -> Path` → `app_dir/"tracks"/f"{safe(track_name)}.json"`

Algoritmo de `detect_corners` (fixa os valores):
1. `a = |accel_lat|` suavizado por média móvel de 0,5 s (pela coluna `t`).
2. Trecho de curva = `a ≥ 6.0 m/s²` contínuo; juntar trechos separados por < 40 m; descartar trechos < 25 m.
3. `start` = recuar do início do trecho até o primeiro ponto, no máximo 250 m antes, a partir do qual `brake > 0.05` continuamente; se não houver frenagem, o início do trecho.
4. `apex` = distância da menor `speed` dentro de `[start, end]`; `end` = fim do trecho.
5. Numerar de 1 em ordem de `start`.
6. Fases: `m = 0.10 * (end - start)`; entrada `[start, apex - m)`, meio `[apex - m, apex + m]`, saída `(apex + m, end]`.

O `TrackMap` de uma pista é criado **uma vez** (a partir da volta válida mais rápida disponível) e reaproveitado em todas as voltas seguintes; só é refeito por ação explícita.

- [ ] **Step 1: Testes que falham:**
  - `load_lap` do fixture real: `dist` estritamente não decrescente, `dist[-1] == pytest.approx(length)`, `length == pytest.approx(5446, abs=5)`;
  - `tests/synth.py` gera uma volta de 1000 m a 100 Hz com 3 curvas conhecidas (`accel_lat` 10 m/s² entre 200–300 m, 500–560 m e 800–900 m, frenagem 60 m antes de cada uma) → `detect_corners` devolve 3 curvas com `start/apex/end` dentro de ±10 m do esperado e números 1, 2, 3;
  - fixture real de Watkins Glen → entre 8 e 14 curvas (a pista tem 11 numeradas; registrar no ledger o número encontrado);
  - `TrackMap` salvo e carregado é igual; `corner_at` devolve a curva certa e `None` numa reta.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar** (numpy; nada de pandas).
- [ ] **Step 4: Rodar e ver passar; suíte verde.**
- [ ] **Step 5: Commit** — `feat: volta por distância e mapa de curvas`

---

### Task 5: Métricas por curva e fase

**Files:**
- Create: `lmu_setup_coach/core/corner_stats.py`
- Test: `tests/core/test_corner_stats.py`

**Interfaces:**
- Consumes: `LapData`, `TrackMap`, `Corner` (Task 4).
- Produces:
  - `@dataclass PhaseStats(balance_deg: float | None, min_speed_kmh: float, wheelspin_max: float | None, floor_clearance_mm: float | None, packer_frac: tuple[float,float,float,float])`
  - `@dataclass CornerStats(corner: int, brake_point_m: float | None, phases: dict[str, PhaseStats])`
  - `packer_limits(laps: list[LapData]) -> tuple[float,float,float,float]` — maior `susp_deflection_<roda>` visto nas voltas (o batente)
  - `corner_stats(lap: LapData, track: TrackMap, packer: tuple[float,float,float,float]) -> list[CornerStats]`

Definições (fixas):
- **balance_deg** = média, nas amostras da fase com `speed > 15 m/s`, de `mean(|slip_angle_fl|, |slip_angle_fr|) − mean(|slip_angle_rl|, |slip_angle_rr|)` em graus. **Positivo = understeer**, negativo = oversteer. `None` se não houver amostras.
- **min_speed_kmh** = menor `speed` da fase × 3,6.
- **brake_point_m** = primeira distância em `[corner.start − 300, corner.apex]` com `brake > 0.1`, relativa ao `apex` (negativo = antes do apex); `None` se não frear.
- **wheelspin_max** (só na saída; `None` nas outras fases) = maior valor de `mean(slip_rl, slip_rr)` com `slip = (wheel_speed − |long_ground_vel|) / max(|long_ground_vel|, 1.0)`; `None` se as colunas `wheel_speed_*` não existirem (gravações antigas).
- **floor_clearance_mm** = menor `min(front_ride_height, rear_ride_height)` × 1000 nas amostras da fase com as quatro `surface_*` em `{0, 1}`; `None` se não houver amostra em asfalto.
- **packer_frac** = por roda, fração das amostras da fase com `susp_deflection_<roda> ≥ packer[roda] − 0.002`.

- [ ] **Step 1: Testes que falham** com voltas sintéticas (`tests/synth.py`): slip dianteiro 4°/traseiro 2° numa curva → `balance_deg ≈ +2`; invertido → `≈ −2`; zebra (`surface_rl = 5`) nas amostras de menor altura → `floor_clearance_mm` ignora essas amostras; fase inteira em zebra → `None`; volta sem `wheel_speed_*` → `wheelspin_max is None`; `wheel_speed` 10% acima de `|long_ground_vel|` na saída → `wheelspin_max ≈ 0.10`. No fixture real: toda curva tem `min_speed_kmh` entre 60 e 260.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Rodar e ver passar; suíte verde.**
- [ ] **Step 5: Commit** — `feat: métricas por curva e fase`

---

### Task 6: Comando `analyze` — sessão inteira, por volta e por curva

**Files:**
- Create: `lmu_setup_coach/core/session_analysis.py`
- Modify: `lmu_setup_coach/spike.py` (subcomando `analyze`)
- Test: `tests/core/test_session_analysis.py`, `tests/test_spike_cli.py`

**Interfaces:**
- Consumes: Tasks 4 e 5.
- Produces:
  - `@dataclass LapAnalysis(lap: int, file: str, lap_time: float | None, setup_label: str | None, corners: list[CornerStats])`
  - `analyze_session(session_dir: Path, app_dir: Path) -> tuple[TrackMap, list[LapAnalysis]]` — só voltas `complete` e não `invalid`; usa o `TrackMap` existente da pista ou cria um com a volta mais rápida e o salva
  - CLI: `analyze [SESSION_DIR]` (padrão: a sessão mais recente em `%APPDATA%\LMUSetupCoach\recordings`). Saída:

```
Watkins Glen International · 11 curvas · 5 voltas válidas
Volta 2 · 1:48.420 · setup FSS Corvette 1.5.0
  C1  frenagem -85 m · mín 112 km/h · balanço entrada +1.2° meio +0.8° saída -0.3° · folga 21 mm · patinação 4%
  ...
```
  (`balanço` com sinal: + understeer, − oversteer; campos `None` aparecem como `--`.)

- [ ] **Step 1: Testes que falham** — `analyze_session` num diretório montado com `session.json` + 2 cópias do fixture real (uma marcada `complete=False`) → 1 `LapAnalysis`; `TrackMap` salvo em `app_dir/tracks/`; 2ª chamada reaproveita o mapa (mesmo arquivo, mesma numeração). CLI `analyze <dir>` imprime a linha de cabeçalho e uma linha `C1 ` por curva; diretório inexistente → código 2, mensagem sem traceback.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Rodar e ver passar; suíte verde.**
- [ ] **Step 5: Rodar de verdade** na sessão de Watkins Glen: `.venv\Scripts\python -m lmu_setup_coach.spike analyze` e colar a saída no ledger (é o que o Felipe vai ver).
- [ ] **Step 6: Commit** — `feat: comando analyze por volta e curva`

---

## Depois deste plano

Plano 3: zona neutra calibrada pelas voltas do setup base, sensação do piloto por curva/fase, regras de ajuste, "Sugestões", gravação do `_Vn` com comentário legível, e a interface B2 (pywebview).
