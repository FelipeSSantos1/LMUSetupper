# LMU Setup Coach — Plano 3: sensações, zona neutra, regras e Sugestões

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A partir de uma sessão gravada, propor no máximo 3 ajustes pequenos de setup (regras offline). Eles combinam o que o piloto sentiu em cada curva/fase com o que os dados mostram, e podem ser gravados como `_Vn` com o valor legível correto.

**Architecture:** Núcleo puro em `core/`, sem interface:
- `feelings` guarda o que o piloto sentiu;
- `neutral_zone` calibra o "normal" do piloto por carro+pista;
- `diagnosis` transforma métricas e sensações em problemas;
- `rules` transforma problemas em mudanças viáveis dentro da faixa;
- `setup_store` grava o `_Vn`.

A CLI (`feel`, `calibrate`, `suggest`) expõe isso até a janela do Plano 4.

**Tech Stack:** Python 3.12, numpy, pytest. Sem dependências novas.

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md` (seções 2, 5.3, 5.4, 5.4.1, 5.4.3, 5.5.1). Achados do jogo: `docs/spikes.md`.

**Escopo deste plano:** regras e Sugestões ponta a ponta pela CLI. Os próximos planos são:
- **Plano 4:** a janela (pywebview, minimapa, painel da curva, diff, botões);
- **Plano 5:** IA (DeepSeek, Gemini, Claude CLI) reaproveitando o validador daqui;
- **Plano 6:** comparação Vn × Vn-1 e empacotamento.

## Global Constraints

- **Ajuste fino:** no máximo 3 mudanças por proposta, 1 ou 2 cliques cada (2 só quando 3 ou mais problemas pedem a mesma mudança).
- Nunca sobrescrever arquivo; só gravar com `save_new_version`, que já usa o modo `"x"`.
- Nunca propor parâmetro:
  - `Non-adjustable`/`N/A`/`Fixed` no `.svm` base (`is_adjustable`);
  - sem faixa conhecida;
  - cuja faixa conhecida tenha um único valor;
  - que sairia da faixa.
- Prioridade das categorias: **assoalho > balanço > tração**.
- A sensação do piloto prevalece sobre o diagnóstico dos dados na mesma curva+fase. Uma mudança que empurre a rotação contra uma sensação marcada é rejeitada.
- **Referência de balanço = o próprio piloto:** zona neutra por carro (`vehicle_model` da sessão) + pista, congelada. Recalibrar é ação manual (`calibrate`).
- Nunca misturar voltas de setups diferentes: a análise usa só as voltas com o `setup_id` da última volta válida da sessão.
- Textos para o usuário em português, com os termos técnicos understeer/oversteer em inglês. Arquivos-fonte em UTF-8.
- Direção do índice de cada ajuste, verificada nos `.svm` do Felipe:
  - `FrontAntiSway`/`RearAntiSway`: +1 = mais dura;
  - `RearBrake`: +1 = balanço de freio mais para trás (`52.0:48.0` → `46.5:53.5`);
  - `RW`: +1 = mais asa;
  - `DiffPreload`: +1 = mais preload;
  - `TractionControlMap`: +1 = mais TC;
  - `RideHeight`/`Packer`: +1 = mais alto/maior;
  - `Spring`: +1 = mais dura.

## Review Focus

- Ajuste já no limite da faixa (ex.: `RearAntiSway` em P15, máximo da faixa local): passa para o próximo candidato da lista e nunca grava um índice fora da faixa. (Task 5)
- Setup base que não dá para resolver ("setup sem arquivo", rótulo ambíguo, arquivo apagado, ou índice no arquivo diferente do usado na sessão): `suggest --save` recusa com mensagem clara, código 2, sem gravar nada. (Task 6)
- Sensação marcada numa volta de outro setup: não entra na proposta do setup atual. (Task 4)
- Nenhum problema fora da zona neutra e nenhuma sensação: a saída diz "nada a mudar" com os números, e `--save` não cria `_Vn`. (Task 6)
- Índice novo sem texto legível conhecido: a linha é gravada sem `//comentário`, formato que o jogo aceita (Q3). Índice conhecido: `//<texto>` correto. (Task 6)

---

### Task 1: Configurações e faixas conhecidas

**Files:**
- Create: `lmu_setup_coach/core/settings.py`, `lmu_setup_coach/core/known_ranges.py`
- Modify: `lmu_setup_coach/core/active_setup.py` (callback `on_garage`), `lmu_setup_coach/spike.py` (`record` grava o cache)
- Test: `tests/core/test_settings.py`, `tests/core/test_known_ranges.py`

**Interfaces:**
- Produces:
  - `@dataclass CoachSettings`, com defaults:
    - `floor_min_mm=15.0`
    - `wheelspin_max=0.08`
    - `neutral_k=1.0`
    - `neutral_min_halfwidth_deg=0.3`
    - `max_changes=3`
    - `high_speed_kmh=150.0`
    - `setups_root=<pasta padrão do LMU>`
  - `load_settings(app_dir: Path) -> CoachSettings`: lê `app_dir/settings.json` se existir; chaves ausentes ficam no default; chaves desconhecidas são ignoradas.
  - `save_rest_ranges(app_dir: Path, vehicle_class: str, mapped: dict[tuple[str,str], GarageSetting]) -> None`: grava/funde `app_dir/cars/<safe(vehicle_class)>.json` no formato `{"Section.Key": {"min": int, "max": int, "displays": {"<idx>": "<texto>"}}}`. O display atual entra em `displays`; displays antigos são mantidos.
  - `known_ranges(app_dir: Path, setups_root: Path, vehicle_class: str) -> dict[tuple[str,str], KnownRange]`:
    - une `scan_ranges` (`.svm` locais) com o cache do REST;
    - a faixa é a do REST quando existe, senão min/max dos `.svm`;
    - `displays` = união.
  - `SetupWatcher(..., on_garage: Callable[[dict, tuple[Path,...]], None] | None = None)`: chamado a cada leitura bem-sucedida do REST com `(garage_to_svm(garage), files)`. No `record`, o callback lê o `vehicle_class` do primeiro arquivo identificado (`read_svm(files[0]).vehicle_class`) e chama `save_rest_ranges`. Sem arquivo: não grava.

- [ ] **Step 1: Testes que falham.**
  - `test_defaults_and_partial_file`: `settings.json` com só `{"floor_min_mm": 12}` → `floor_min_mm == 12` e os demais no default.
  - `test_rest_cache_merges_displays`: duas chamadas de `save_rest_ranges` com displays diferentes → os dois índices ficam em `displays`.
  - `test_known_ranges_prefers_rest`: `.svm` local com `FrontAntiSway` 9..28 e REST com 0..28 → 0..28; `displays` contém os textos dos dois.
  - `test_watcher_calls_on_garage`: o callback recebe o mapeamento e os arquivos; com REST em 404 o callback não é chamado.
- [ ] **Step 2: Rodar e ver falhar.** `.venv\Scripts\pytest tests/core/test_settings.py tests/core/test_known_ranges.py tests/core/test_active_setup.py -q` → FAIL (import).
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Suíte verde.** `.venv\Scripts\pytest -q`
- [ ] **Step 5: Commit** — `feat: configurações e faixas conhecidas (REST + svm locais)`

---

### Task 2: Zona neutra do piloto

**Files:**
- Create: `lmu_setup_coach/core/neutral_zone.py`
- Modify: `lmu_setup_coach/core/session_analysis.py` (`LapAnalysis` ganha `setup_id: str | None`; a sessão devolvida carrega `vehicle_model`)
- Test: `tests/core/test_neutral_zone.py`

**Interfaces:**
- Consumes: `LapAnalysis`, `CornerStats`, `PhaseStats` (Plano 2); `CoachSettings` (Task 1).
- Produces:
  - `LapAnalysis.setup_id: str | None` (vem do `session.json`).
  - `@dataclass NeutralZone(car: str, track: str, center_deg: float, halfwidth_deg: float, source_setup: str | None, laps: int)`, com `side(balance_deg) -> Literal["understeer","oversteer","neutro"]`:
    - acima de `center + halfwidth` → `"understeer"`;
    - abaixo de `center - halfwidth` → `"oversteer"`.
  - `compute_zone(laps: list[LapAnalysis], car, track, settings) -> NeutralZone`:
    - `center` = mediana de todos os `balance_deg` não-None (todas as curvas, fases e voltas);
    - `halfwidth = max(settings.neutral_min_halfwidth_deg, settings.neutral_k * desvio padrão)` desses mesmos valores;
    - `ValueError` se não houver ao menos 2 voltas.
  - `zone_path(app_dir, car, track) -> Path` = `app_dir/neutral/<safe(car)>__<safe(track)>.json`; `NeutralZone.save(path)` e `NeutralZone.load(path)`.

- [ ] **Step 1: Testes que falham.**
  - `test_zone_from_synthetic`: duas voltas com balanços `[0.2, 0.4, 0.6, 0.8]` → `center == 0.5` e `halfwidth == max(0.3, std)`.
  - `test_side`: com `center=0.5` e `halfwidth=0.3`: 0.9 → `"understeer"`, 0.1 → `"oversteer"`, 0.7 → `"neutro"`.
  - `test_needs_two_laps`: uma volta só → `ValueError`.
  - `test_roundtrip`: `save` seguido de `load` devolve uma zona igual.
  - `test_real_lap_zone`: com 2 cópias do fixture `wg_lap.csv.gz` analisadas, o centro fica entre 0.2 e 1.0°.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** Atualizar os testes do Plano 2 que constroem `LapAnalysis`.
- [ ] **Step 4: Suíte verde.**
- [ ] **Step 5: Commit** — `feat: zona neutra de balanço por carro e pista`

---

### Task 3: Sensações do piloto

**Files:**
- Create: `lmu_setup_coach/core/feelings.py`
- Modify: `lmu_setup_coach/spike.py` (subcomando `feel`)
- Test: `tests/core/test_feelings.py`, `tests/test_spike_cli.py`

**Interfaces:**
- Produces:
  - `Feeling = Literal["understeer", "oversteer"]`; `Phase` vem de `track_map`.
  - `load_feelings(session_dir) -> dict[int, dict[int, dict[str, Feeling]]]` (volta → curva → fase → sensação). O arquivo é `session_dir/feelings.json`, com chaves em texto: `{"3": {"5": {"entrada": "understeer"}}}`. Ausente → `{}`.
  - `set_feeling(session_dir, lap: int, corner: int, phase: Phase, feeling: Feeling | None) -> None`: `None` apaga a entrada; grava de forma atômica (arquivo temporário + `os.replace`).
  - `intent_of(feeling) -> Literal["mais_rotacao","menos_rotacao"]`: understeer → `mais_rotacao`, oversteer → `menos_rotacao`.
  - CLI: `feel SESSION_DIR --lap N C<k> <entrada|meio|saida> <understeer|oversteer|ok>`. `ok` apaga. Imprime a lista atual da volta. Volta, curva ou fase inválida → código 2 e mensagem sem traceback.

- [ ] **Step 1: Testes que falham.**
  - `test_set_and_clear`: grava duas sensações, apaga uma, recarrega e confere.
  - `test_missing_file_is_empty`.
  - `test_intent_of`.
  - CLI `test_feel_cli`: `feel <dir> --lap 1 C5 entrada understeer` → o arquivo contém a sensação. Fase `"curva"` → código 2.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Suíte verde.**
- [ ] **Step 5: Commit** — `feat: sensações do piloto por curva e fase`

---

### Task 4: Diagnóstico (dados + sensações → problemas)

**Files:**
- Create: `lmu_setup_coach/core/diagnosis.py`
- Modify: `lmu_setup_coach/core/corner_stats.py` (`PhaseStats.floor_axle: Literal["front","rear"] | None`, o eixo com a menor folga no asfalto)
- Test: `tests/core/test_diagnosis.py`, `tests/core/test_corner_stats.py`

**Interfaces:**
- Consumes: `LapAnalysis` (com `setup_id`), `NeutralZone`, `load_feelings`, `CoachSettings`.
- Produces:
  - `PhaseStats.floor_axle`.
  - `@dataclass Problem(category: Literal["assoalho","balanco","tracao"], corner: int, phase: Phase, kind: str, source: Literal["sensacao","dados"], weight: float, evidence: str, min_speed_kmh: float | None)`. O `kind` é um destes:
    - `"mais_rotacao"` / `"menos_rotacao"` (balanço);
    - `"folga_dianteira"` / `"folga_traseira"` (assoalho);
    - `"patinacao"` (tração).
  - `select_laps(laps: list[LapAnalysis]) -> list[LapAnalysis]`: só as voltas com o `setup_id` da última volta da lista.
  - `diagnose(laps, zone, feelings, settings) -> list[Problem]`, calculado por curva+fase com as voltas selecionadas:
    - **Balanço por dados:** média do `balance_deg` nas voltas; `zone.side()` fora de `"neutro"` em ao menos 2 voltas e na média → problema de peso 1.0. `evidence` = `"balanço +1.4° (zona +0.2°..+0.8°)"`.
    - **Sensação:** qualquer sensação nas voltas selecionadas → problema de peso 2.0, `evidence` = `"você: understeer"`. Ela **substitui** o problema de balanço por dados na mesma curva+fase. Sensações de voltas de outro setup são ignoradas.
    - **Assoalho:** menor `floor_clearance_mm` nas voltas < `settings.floor_min_mm` → `folga_<eixo>`, peso 1.0.
    - **Tração:** só na fase `saida`; mediana de `wheelspin_max` > `settings.wheelspin_max` → `patinacao`, peso 1.0.
  - `min_speed_kmh` do problema = menor velocidade mínima da curva (para a regra de alta velocidade).

- [ ] **Step 1: Testes que falham.** Use `LapAnalysis`/`PhaseStats` montados à mão, com uma zona `center=0.5, halfwidth=0.3`.
  - `test_understeer_from_data`: meio a +1.2° em 2 voltas → `mais_rotacao`, fonte `dados`.
  - `test_single_lap_outlier_ignored`: +1.2° numa volta só e +0.5° na outra → nenhum problema.
  - `test_feeling_overrides_data`: os dados dizem understeer e a sensação diz oversteer na mesma curva+fase → só `menos_rotacao` de fonte `sensacao`, peso 2.0.
  - `test_feeling_other_setup_ignored`: a sensação está numa volta com outro `setup_id` → nenhum problema dela.
  - `test_floor_and_spin`: folga de 12 mm na frente → `folga_dianteira`; patinação de 0.12 na saída → `patinacao`; patinação na entrada → nada.
  - `test_floor_axle` (corner_stats): frente 12 mm e traseira 30 mm → `floor_axle == "front"`.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Suíte verde.**
- [ ] **Step 5: Commit** — `feat: diagnóstico por curva e fase`

---

### Task 5: Regras — problemas → mudanças viáveis

**Files:**
- Create: `lmu_setup_coach/core/rules.py`
- Test: `tests/core/test_rules.py`

**Interfaces:**
- Consumes: `Problem` (Task 4), `KnownRange`/`known_ranges` (Task 1), `SvmDocument`/`is_adjustable`.
- Produces:
  - `PARAMS: dict[str, ParamInfo]`, com `ParamInfo(keys: tuple[tuple[str,str],...], label: str, rotation: dict[Phase, int])`. `keys` são as linhas do `.svm` mudadas juntas (ex.: altura dianteira = FRONTLEFT e FRONTRIGHT). `rotation[fase]` é o efeito de **+1 índice** na rotação daquela fase: +1 gira mais, −1 gira menos, ausente = sem efeito. Tabela:

| id | keys | label | rotation (+1 índice) |
|---|---|---|---|
| `front_arb` | SUSPENSION.FrontAntiSway | Barra estabilizadora dianteira | entrada −1, meio −1, saida −1 |
| `rear_arb` | SUSPENSION.RearAntiSway | Barra estabilizadora traseira | entrada +1, meio +1, saida +1 |
| `brake_bias` | CONTROLS.RearBrake | Balanço de freio (para trás) | entrada +1 |
| `diff_preload` | DRIVELINE.DiffPreload | Preload do diferencial | entrada −1, saida −1 |
| `rear_wing` | REARWING.RW | Asa traseira | meio −1 (só curva com mín ≥ `high_speed_kmh`) |
| `tc_map` | CONTROLS.TractionControlMap | Controle de tração | saida −1 |
| `front_ride` | FRONTLEFT.RideHeight, FRONTRIGHT.RideHeight | Altura dianteira | — |
| `front_packer` | FRONTLEFT.Packer, FRONTRIGHT.Packer | Packer dianteiro | — |
| `front_spring` | FRONTLEFT.Spring, FRONTRIGHT.Spring | Mola dianteira | — |
| `rear_ride` | REARLEFT.RideHeight, REARRIGHT.RideHeight | Altura traseira | — |
| `rear_packer` | REARLEFT.Packer, REARRIGHT.Packer | Packer traseiro | — |
| `rear_spring` | REARLEFT.Spring, REARRIGHT.Spring | Mola traseira | — |

  - Candidatos por problema, em ordem de preferência; o sinal é o do delta:
    - `mais_rotacao`:
      - entrada: `brake_bias +`, `front_arb −`, `diff_preload −`
      - meio: `rear_wing −` (alta velocidade), `front_arb −`, `rear_arb +`
      - saida: `diff_preload −`, `front_arb −`
    - `menos_rotacao`:
      - entrada: `brake_bias −`, `diff_preload +`, `rear_arb −`
      - meio: `rear_wing +` (alta velocidade), `rear_arb −`, `front_arb +`
      - saida: `rear_arb −`, `tc_map +`, `diff_preload +`
    - `folga_dianteira`: `front_ride +`, `front_packer +`, `front_spring +`
    - `folga_traseira`: `rear_ride +`, `rear_packer +`, `rear_spring +`
    - `patinacao`: `tc_map +`, `rear_arb −`
  - `@dataclass Proposal(param: str, label: str, delta: int, changes: list[ChangeRecord], reasons: list[str], score: float)`. `reasons` traz uma linha por problema, ex.: `"C7 meio: balanço +1.6° (zona +0.2°..+0.8°)"`. `ChangeRecord.origin = "regra"`.
  - `propose(problems, base_doc: SvmDocument, ranges, settings) -> list[Proposal]`:
    1. **Pontuar:** cada problema vota no 1º candidato viável da sua lista com o seu `weight` (só o primeiro viável, para não espalhar o voto). Um candidato é viável quando:
       - todas as `keys` existem no `base_doc`, são `is_adjustable` e têm faixa conhecida com mais de 1 valor;
       - o novo índice fica dentro da faixa;
       - não viola uma sensação.
    2. **Sensação violada:** a mudança empurra a rotação, em alguma fase com sensação marcada, no sentido contrário ao pedido. Ou seja, `delta * rotation[fase]` tem sinal oposto ao da intenção (`mais_rotacao` = +, `menos_rotacao` = −).
    3. **Consolidar:** votos em `(param, +)` e `(param, −)` se cancelam (pontuação líquida); sobra o lado com mais pontos.
    4. **Escolher:** por categoria (assoalho, depois balanço, depois tração), da maior pontuação para a menor, até `settings.max_changes`, cada `param` no máximo uma vez.
    5. **Cliques:** `|delta| = 2` se a pontuação vier de 3 ou mais problemas e o índice com 2 cliques ainda couber na faixa; senão 1.
    6. **Índice atual:** sempre o do `base_doc`.
  - `validate(proposals, base_doc, ranges, feelings_problems, settings) -> list[str]`: devolve os erros encontrados (parâmetro desconhecido, fora da faixa, passo maior que 2, mais de `max_changes`, contraria sensação). As regras chamam e o resultado deve ser vazio; a IA do Plano 5 reaproveita.

- [ ] **Step 1: Testes que falham.** `base_doc` = fixture `wg_loaded.svm` (FrontAntiSway P10, RearAntiSway P15, RearBrake 30, RW 4); faixas montadas à mão.
  - `test_entry_understeer_moves_brake_bias_back`: `mais_rotacao` entrada → `brake_bias`, `new_index = 31`.
  - `test_at_limit_falls_to_next_candidate`: `mais_rotacao` meio numa curva de 120 km/h (sem asa).
    - `FrontAntiSway` com faixa 10..28 (atual 10, no mínimo) e `RearAntiSway` com faixa 0..20 (atual 15) → a proposta é `rear_arb` com `new_index = 16`.
    - Com `RearAntiSway` na faixa 0..15 → nenhuma proposta; nunca `RearAntiSway=16`.
  - `test_opposite_votes_cancel`: um `mais_rotacao` meio (dados) e um `menos_rotacao` meio (dados) em curvas diferentes → nenhuma proposta de `front_arb`.
  - `test_feeling_blocks_contrary_change`: sensação understeer na C5 entrada mais dados oversteer na C7 entrada → `brake_bias −` rejeitado (contraria a C5); a proposta para a C5 sai.
  - `test_floor_first_and_max_three`: 5 problemas de categorias variadas → no máximo 3 propostas, e a 1ª é de assoalho.
  - `test_two_clicks_when_three_votes`: 3 problemas `mais_rotacao` entrada → `brake_bias` com `delta == 2`.
  - `test_high_speed_wing_only`: `menos_rotacao` meio numa curva com mín 120 km/h → não propõe `rear_wing`; com 200 km/h, propõe `rear_wing +1`.
  - `test_validate_catches_out_of_range`: proposta forjada com índice fora da faixa → um erro.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Suíte verde.**
- [ ] **Step 5: Commit** — `feat: regras de ajuste com faixa, prioridade e sensações`

---

### Task 6: `_Vn` com valor legível e comando `suggest`

**Files:**
- Modify: `lmu_setup_coach/core/svm.py` (`render_with_changes`), `lmu_setup_coach/core/setup_store.py` (`save_new_version`), `lmu_setup_coach/spike.py` (`calibrate`, `suggest`)
- Create: `lmu_setup_coach/core/suggest.py` (orquestração, testável sem CLI)
- Test: `tests/core/test_svm.py`, `tests/core/test_setup_store.py`, `tests/core/test_suggest.py`, `tests/test_spike_cli.py`

**Interfaces:**
- Produces:
  - `render_with_changes(doc, changes, displays: dict[tuple[str,str], str] | None = None) -> str`: escreve `KeySetting=<n>//<texto>` quando há texto para a chave, senão `KeySetting=<n>`, sempre com o final de linha original.
  - `save_new_version(base_path, changes, displays=None) -> Path` (repassa os `displays`).
  - `resolve_base(setups_root: Path, track: str, label: str | None, values_check: SvmDocument | None) -> Path`. Lança `ValueError` com a mensagem em português quando:
    - o rótulo é None, `"setup sem arquivo"` ou ambíguo (contém `" (ou outros "`);
    - o arquivo não existe.
  - `suggest_for_session(session_dir, app_dir, settings, base_override: Path | None = None) -> SuggestResult`, que:
    - roda `analyze_session` e `select_laps`;
    - carrega a zona (`zone_path`); se ela não existir, cria com essas voltas, salva e anota um aviso;
    - roda `diagnose` e `propose`;
    - resolve o arquivo base;
    - devolve `SuggestResult(setup_label, laps_used, zone, problems, proposals, base_path | None, warnings)`.
  - `apply(result, displays_from: dict[tuple[str,str], KnownRange]) -> Path`:
    - confere que o índice atual de cada chave no `base_path` ainda é o `old_index` (senão `ValueError("o setup base mudou desde a análise")`);
    - grava via `save_new_version` com os textos legíveis de `displays_from`.
  - CLI:
    - `calibrate [SESSION_DIR]`: recalcula e sobrescreve a zona de carro+pista com a sessão e imprime centro/largura e o setup usado.
    - `suggest [SESSION_DIR] [--base PATH] [--save]` (padrão: a sessão mais recente). Saída:

```
Sugestões para FSS Corvette 1.5.0 · 4 voltas · zona neutra +0.2°..+0.9°
1. Balanço de freio (para trás): 49.5:50.5 → 49.2:50.8 (1 clique)
   C1 entrada: você: understeer
2. Barra estabilizadora dianteira: P10 → P9 (1 clique)
   C7 meio: balanço +1.6° (zona +0.2°..+0.9°) · C12 meio: balanço +1.5° (zona +0.2°..+0.9°)
Sem mudança: assoalho (folga mínima 17 mm ≥ 15 mm) · tração (patinação 5% ≤ 8%)
Para gravar: suggest --save
```

  O valor legível vem de `known_ranges`; sem texto, mostra o índice (`#31`). Sem nenhuma proposta, a saída diz `Nada a mudar` com os números das três categorias. Com `--save`, grava e imprime `Gravado: <caminho do _Vn>`. Erros (base não resolvida, base mudou, sessão inexistente) → código 2, sem traceback.

- [ ] **Step 1: Testes que falham.**
  - `test_render_with_display`: com texto → `FrontAntiSwaySetting=9//P9\r\n`; sem texto → `FrontAntiSwaySetting=9\r\n`.
  - `test_save_with_displays`: o `_V2` gravado contém `//P9`.
  - `test_resolve_base_refuses_ambiguous`: rótulo `"x (ou outros 1)"` → `ValueError`.
  - `test_apply_refuses_changed_base`: o arquivo base é editado depois da sugestão → `ValueError`, e nenhum `_V2` é criado.
  - `test_suggest_real_session`: sessão montada com 2 cópias do fixture real mais uma sensação `C1 entrada understeer` na volta 1 → entre as propostas há `brake_bias` com `delta == +1` e um `reason` contendo `"C1 entrada: você: understeer"`; nenhuma proposta passa de `max_changes`.
  - `test_nothing_to_change`: zona larga (`halfwidth=5`), sem sensações → `proposals == []`.
  - CLI `test_suggest_cli_save`: `suggest <dir> --base <cópia do fixture> --save` → código 0 e o `_V2` existe ao lado da cópia. `suggest` sem `--save` não cria arquivo.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Suíte verde.**
- [ ] **Step 5: Rodar de verdade**, sem `--save`, na gravação de Watkins Glen de 12:47:
  ```
  .venv\Scripts\python -m lmu_setup_coach.spike suggest
  ```
  Use um `APPDATA` temporário para a zona neutra não ficar congelada a partir dessas voltas com buracos. Colar a saída no ledger.
- [ ] **Step 6: Commit** — `feat: comando suggest e _Vn com valor legível`

---

## Depois deste plano

- **Plano 4:** a janela (pywebview + servidor local), com lista de voltas, minimapa clicável, painel da curva com as sensações, botão "Sugestões", diff com desmarcar e "Salvar como _Vn".
- **Plano 5:** IA (DeepSeek, Gemini, Claude CLI) usando `validate()`.
- **Plano 6:** comparação Vn × Vn-1 e `.exe`.
