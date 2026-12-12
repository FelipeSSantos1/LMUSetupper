# LMU Setup Coach — Zebras e oportunidades (Plano 7)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Medir a reação do carro nas zebras por curva e eixo para propor dampers fast mais macios, e listar "oportunidades" (descer a altura, endurecer a mola) quando a telemetria mostra margem.

**Architecture:** `corner_stats` passa a medir zebra por eixo e a folga mínima de cada eixo. Um módulo `kerb.py` resume isso por curva. O diagnóstico ganha a categoria `zebra` (problema, com remédio nas regras). Um módulo `opportunities.py` gera a lista separada de oportunidades. API, página, IA e comparação de versões passam a mostrar e usar os dois.

**Tech Stack:** Python 3.12, numpy, pytest; página em JS puro (`web/`). Mesmo projeto dos planos 1 a 6.

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md`, seção 5.7 (as medições reais e as decisões desta etapa estão lá). Base: `main` em `beed67f`; branch `feat/zebras-margem`.

## Global Constraints

- Interface em português; os termos understeer e oversteer ficam em inglês.
- Testes nunca usam rede nem a chave real da IA. Testes e conferências nunca escrevem na pasta real do LMU (`C:\Program Files (x86)\Steam\steamapps\common\Le Mans Ultimate\UserData\player\Settings`) nem em `%APPDATA%\LMUSetupCoach`; só em `tmp_path`.
- Nunca sobrescrever um `.svm` existente. A página não faz pedidos externos. O servidor escuta só em 127.0.0.1.
- `surface == 5` é zebra. **Nunca usar `tire_load`**: vem sempre zero neste build do jogo.
- Valores novos de `CoachSettings`: `kerb_vert_max = 3.5` (m/s²), `kerb_vel_max = 0.20` (m/s), `kerb_min_laps = 2`, `kerb_calm_factor = 0.7`, `opportunity_margin_mm = 6.0`, `compare_kerb_tol_frac = 0.05`.
- A altura do carro só **desce em par**: frente e traseira juntas, o mesmo número de cliques (1 mm por clique nos dois eixos nos `.svm` do Felipe), para não mudar o rake. Nunca um eixo só.
- Passos de damper por zebra: sempre 1 clique. No máximo `max_changes` mudanças ao salvar (proposals + oportunidades somadas).
- Commits terminam com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- Zebra numa curva em uma volta só: não vira problema (`kerb_min_laps`).
- Sessão gravada antes dos sinais (sem `surface_*`, `susp_deflection_*` ou `accel_vert`): `kerb` vazio, sem exceção, sem dado inventado.
- Roda na zebra a menos de 20 m/s (saída do box, carro parado): ignorada.
- Valores não finitos (NaN) em `kerb` ou `margins` nunca chegam ao JSON da API (`json.dumps(..., allow_nan=False)`).
- A IA propõe descer a altura de um eixo sem margem, ou o piloto marca 3 propostas + 1 oportunidade: erro claro em português (400), nunca uma gravação.
- Frente no mínimo da faixa (o caso do setup atual: índice 0 = 5,0 cm): descer em par é impossível e a lista nunca oferece só a traseira.
- Oportunidade que contraria uma sensação marcada, ou num eixo com problema de assoalho: nunca aparece.

---

### Task 1: Zebra por eixo e folga mínima por eixo

**Files:**
- Modify: `lmu_setup_coach/core/corner_stats.py`
- Test: `tests/core/test_corner_stats.py` (testes novos no fim; helper `_analyze` e `tests/synth.py::make_lap` já existem)

**Interfaces:**
- Produces:
  - `AxleKerb(susp_vel_p95: float, vert_p95: float, samples: int)` e `KerbStats(front: AxleKerb | None = None, rear: AxleKerb | None = None)`, ambos `@dataclass(frozen=True)`.
  - `CornerStats.kerb: KerbStats` (default `KerbStats()`).
  - `PhaseStats.front_clearance_mm` e `rear_clearance_mm: float | None = None` (menor folga no asfalto de cada eixo; `floor_clearance_mm` e `floor_axle` continuam iguais).
  - `kerb_stats(lap: LapData, c: Corner) -> KerbStats`, chamada por `corner_stats` para cada curva.

- [ ] **Step 1: Escrever os testes que falham.** Janela de teste: o C1 do `make_lap()` (apex ~250 m). Alterar as linhas do `rows` por distância, como em `test_floor_clearance_ignores_kerbs`.
  - `test_kerb_front_only`: em 235–265 m, `surface_fl = 5`, `accel_vert` alternando +5 e −5 a cada amostra e `susp_deflection_fl` e `_fr` = `0.005 * sin(2π·5·t)`. Esperado: `stats[0].kerb.rear is None`; `0.10 <= front.susp_vel_p95 <= 0.20`; `4.0 <= front.vert_p95 <= 6.0`; `front.samples >= 5`.
  - `test_kerb_none_without_kerb_or_when_slow`: sem `surface == 5` → `KerbStats()`. Com zebra mas `speed = 10` na janela → `KerbStats()`.
  - `test_kerb_ignores_tire_load`: mesmo caso do primeiro teste com `tire_load_* = 0` em todas as linhas → `front` continua preenchido.
  - `test_kerb_missing_columns`: remover `surface_fl` das linhas (volta de sessão antiga) → sem exceção, `KerbStats()`.
  - `test_axle_clearance_per_axle`: `front_ride_height = 0.018` e `rear_ride_height = 0.025` no meio da C1, asfalto → `front_clearance_mm == approx(18, abs=0.5)`, `rear_clearance_mm == approx(25, abs=0.5)`, `floor_axle == "front"`.
- [ ] **Step 2: Rodar e ver falhar.** `.venv/Scripts/pytest tests/core/test_corner_stats.py -q` → FAIL (atributos novos não existem).
- [ ] **Step 3: Implementar `kerb_stats` em `corner_stats.py`.** Constantes `KERB_SURFACE = 5`, `KERB_WINDOW_M = 20.0`, `KERB_MIN_SAMPLES = 5`, `KERB_MIN_SPEED = 20.0`, `VERT_HP_SAMPLES = 19`. Faltando `surface_fl`, `accel_vert` ou `susp_deflection_fl` → `KerbStats()`. Máscara: `lap.dist` entre `c.start − 20` e `c.end + 20` e `speed > 20`. Eixo na zebra = `surface == 5` em qualquer roda do eixo (fl/fr dianteiro, rl/rr traseiro); menos de 5 amostras → `None`. Velocidade da suspensão = `|np.gradient(susp_deflection_w, t)|`, máximo entre as duas rodas do eixo. Vertical = `|accel_vert − média móvel de 19 amostras|` calculada na volta inteira antes de mascarar. Valor não finito → `None`. Em `_phase_stats`, preencher os dois `*_clearance_mm` a partir dos mínimos de `front_ride_height` e `rear_ride_height` que o código já calcula (× 1000).
- [ ] **Step 4: Rodar a suíte inteira.** `.venv/Scripts/pytest -q` → tudo verde (os construtores antigos de `PhaseStats` seguem válidos pelos defaults).
- [ ] **Step 5: Commit.** `git add -A && git commit -m "feat: zebra por eixo e folga mínima por eixo em cada curva"` (com a linha Co-Authored-By).

---

### Task 2: Resumo de zebra, problema `zebra` e remédio nas regras

**Files:**
- Create: `lmu_setup_coach/core/kerb.py`, `tests/core/test_kerb.py`
- Modify: `lmu_setup_coach/core/settings.py`, `lmu_setup_coach/core/diagnosis.py`, `lmu_setup_coach/core/rules.py`, `lmu_setup_coach/core/suggest.py` (`KIND_TEXT`, `SuggestResult.kerb`, `quiet_categories`), `lmu_setup_coach/api.py` (validação positiva de configurações, perto da linha 435), `lmu_setup_coach/web/strings.js` (rótulos das 6 configurações novas)
- Test: `tests/core/test_kerb.py`, `tests/core/test_diagnosis.py`, `tests/core/test_rules.py`, `tests/test_api.py`

**Interfaces:**
- Consumes: `CornerStats.kerb`, `AxleKerb` (Task 1); `LapAnalysis`, `select_laps`.
- Produces:
  - `kerb.KerbMedian(vel: float, vert: float, laps: int)`; `kerb.kerb_by_corner(laps: list[LapAnalysis]) -> dict[tuple[int, str], KerbMedian]` (chave `(curva, "front"|"rear")`, medianas entre as voltas que tocaram a zebra); `kerb.is_strong(k, settings) -> bool` (`vel >= kerb_vel_max` ou `vert >= kerb_vert_max`); `kerb.is_calm(k, settings) -> bool` (ambos abaixo de `kerb_calm_factor` × limite); `kerb.kerb_rows(laps, settings) -> list[dict]` com `{"corner", "axle", "vel", "vert", "laps", "strong"}` ordenado por curva.
  - `SuggestResult.kerb: list[dict]` (linhas de `kerb_rows`), preenchido em `suggest_for_session`.
  - `Problem.category` aceita `"zebra"`; `kind` `"zebra_dianteira"` / `"zebra_traseira"`; `phase == "zebra"`.
  - `rules.CATEGORY_ORDER == ("assoalho", "balanco", "tracao", "zebra")`.

- [ ] **Step 1: Escrever os testes que falham.**
  - `test_kerb.py`: com 3 `LapAnalysis` onde a C5 tem `front = AxleKerb(0.25, 4.0, 40)` → `kerb_by_corner[(5, "front")] == KerbMedian(0.25, 4.0, 3)`; `is_strong` verdadeiro; `is_calm` falso; uma curva sem zebra não aparece; `kerb_rows` ordenado e com `strong`.
  - `test_diagnosis.py::test_zebra_problem_needs_two_laps_and_a_limit`: 3 voltas com a C5 dianteira forte → um `Problem("zebra", 5, "zebra", "zebra_dianteira", "dados", 1.0, ev, vmin)`; `ev` contém "0.25 m/s" e "3.5 m/s²"; com 1 volta → nenhum; com valores abaixo dos limites → nenhum; eixo traseiro forte → `zebra_traseira`.
  - `test_rules.py`: problema `zebra_dianteira` → proposta `front_fast_bump` com `delta == -1`; com uma sensação de oversteer na entrada (o bump mole daria mais rotação ali) cai para `front_fast_rebound -1`; 3 curvas votando → continua `delta == -1`; com `max_changes=1`, um problema de balanço e um de zebra → só o de balanço.
  - `test_api.py`: `put_settings({"kerb_vert_max": 0})` → 422; os 6 campos novos aparecem em `get_settings`.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** `CoachSettings` ganha os 6 campos com os defaults das Global Constraints. `diagnose`: por curva e eixo com `laps >= kerb_min_laps` e `is_strong` → `Problem` (`weight=DATA_WEIGHT`, `min_speed_kmh=_corner_min_speed`). `rules.py`: `CANDIDATES[("zebra_dianteira", None)] = [("front_fast_bump", -1), ("front_fast_rebound", -1)]` e o equivalente traseiro; em `propose`, proposta de categoria `zebra` nunca passa de 1 clique; atualizar o comentário de `_DAMPER_EFFECT` e o docstring (os fast passam a ter regra). `suggest.KIND_TEXT` ganha os dois kinds; `quiet_categories` ganha a linha "zebra (pior curva C5: 0.25 m/s, 3.9 m/s²; limites 0.20 / 3.5)" quando não há problema de zebra. `advisor.CORNER_REF` e `selectCornerByRef` em `app.js` passam a aceitar `zebra` como fase (`"C5 zebra"`), e `T.phase.zebra = "Zebra"`.
- [ ] **Step 4: Rodar a suíte inteira** (`pytest -q`) e `node --check lmu_setup_coach/web/app.js` (PATH com `C:\Program Files\nodejs`).
- [ ] **Step 5: Commit.** `feat: problema de zebra por curva e eixo, com remédio nos dampers fast`.

---

### Task 3: Margens e oportunidades

**Files:**
- Create: `lmu_setup_coach/core/opportunities.py`, `tests/core/test_opportunities.py`
- Modify: `lmu_setup_coach/core/rules.py` (extrair `build_proposal`; novo parâmetro de `validate`), `tests/core/test_rules.py`

**Interfaces:**
- Consumes: `PhaseStats.front_clearance_mm` / `rear_clearance_mm`, `packer_frac` (ordem fl, fr, rl, rr), `kerb.kerb_by_corner`, `kerb.is_calm`, `rules.PARAMS`, `_fits`, `_contradicts`, `_reserved`, `INTENT_SIGN`.
- Produces:
  - `rules.build_proposal(param: str, delta: int, base_doc: SvmDocument, reasons: list[str], corners: list[str], voters: list[Problem], category: str, score: float, source: str = "regra") -> Proposal`. `propose` passa a usá-la (comportamento idêntico; testes existentes seguem verdes).
  - `opportunities.axle_margins(laps) -> dict[str, float | None]` (`"front"`, `"rear"`: menor folga no asfalto em mm sobre todas as fases e voltas).
  - `opportunities.stop_contact(laps) -> dict[str, bool]` (algum `packer_frac > 0` nas rodas do eixo).
  - `rules.PARAMS["ride_pair"]`: as 4 chaves `RideHeight` (FRONTLEFT, FRONTRIGHT, REARLEFT, REARRIGHT), rótulo "Altura do carro (frente e traseira)", sem efeito de rotação.
  - `opportunities.find_opportunities(laps, problems, base_doc, ranges, settings) -> list[Proposal]`, categoria `"oportunidade"`, no máximo 2: primeiro `ride_pair -1`, depois molas (dianteira antes de traseira).
  - `rules.validate(..., margins: dict[str, float | None] | None = None)`: `front_ride` ou `rear_ride` com `delta < 0` é erro ("altura só desce em par: use ride_pair, para não mudar o rake"); `ride_pair` com `delta < 0` é erro ("reduz a altura sem folga suficiente") se `margins` for `None` ou se, em qualquer eixo, a folga menos `floor_min_mm` ficar abaixo de `opportunity_margin_mm`.

- [ ] **Step 1: Escrever os testes que falham.**
  - Altura: folga mínima 27 mm na frente e 30 mm atrás (limite 15 + 6) → uma única proposta `ride_pair -1` com 4 `ChangeRecord` (esquerda e direita dos dois eixos) e `reasons[0]` contendo "27 mm"; 27 mm na frente e 20 mm atrás → nenhuma (nunca só um eixo); frente no índice mínimo da faixa (`_fits` falso) → nenhuma.
  - Mola: eixo sem contato com batente e sem zebra → `front_spring +1`; com `packer_frac > 0` numa roda do eixo → nenhuma; zebra forte no eixo → nenhuma; zebra "calma" (0.10 m/s, 1.5 m/s²) → permitida; faixa sem espaço (`_fits` falso) → nenhuma.
  - Bloqueios: problema `folga_dianteira` → nenhuma oportunidade de altura/mola dianteira; sensação de understeer no meio marcada (quer mais rotação; `front_spring +1` dá menos rotação no meio) → `front_spring` não aparece.
  - Nenhuma oportunidade quando todos os eixos estão no limite (o caso real de Watkins: frente 15,4 mm, traseira 18,9 mm) → lista vazia.
  - `validate`: `front_ride -1` e `rear_ride -1` sozinhos são recusados; `ride_pair -1` com `margins=None` ou `{"front": 27.0, "rear": 18.0}` é recusado; com `{"front": 27.0, "rear": 30.0}` é aceito; `front_ride +1` (remédio de assoalho) continua aceito.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** Oportunidade de altura (`ride_pair`, `delta = -1`) exige margem dos **dois** eixos `>= floor_min_mm + opportunity_margin_mm` e `_fits(-1)` nas quatro chaves. Oportunidade de mola exige: sem contato com batente, `is_calm` em todas as curvas medidas do eixo (ou nenhuma medida), `_fits(+1)`, sem contradição com sensações e sem o eixo em `_reserved(problems)`. As sensações vêm dos `problems` (`source == "sensacao"`), como em `propose`. Texto do motivo: "folga mínima 27 mm na frente e 30 mm atrás (limite 15 mm): dá para descer o carro 1 clique nos dois eixos" e "sem contato com o batente e zebras calmas neste eixo".
- [ ] **Step 4: Rodar a suíte inteira.**
- [ ] **Step 5: Commit.** `feat: margens por eixo e lista de oportunidades (altura e mola)`.

---

### Task 4: Resultado das sugestões, API e página

**Files:**
- Modify: `lmu_setup_coach/core/suggest.py`, `lmu_setup_coach/core/session_view.py` (`lap_detail`), `lmu_setup_coach/core/virtual_lap.py`, `lmu_setup_coach/api.py` (`suggest`, `save_suggestion`), `lmu_setup_coach/web/app.js`, `lmu_setup_coach/web/index.html`, `lmu_setup_coach/web/style.css`, `lmu_setup_coach/web/strings.js`
- Test: `tests/core/test_suggest.py`, `tests/core/test_session_view.py`, `tests/core/test_virtual_lap.py`, `tests/test_api.py`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `kerb.kerb_rows`, `kerb_by_corner`, `opportunities.find_opportunities`, `axle_margins`, `validate(..., margins=)`.
- Produces:
  - `SuggestResult.opportunities: list[Proposal]` e `.margins: dict[str, float | None]` (`.kerb` já vem da Task 2). `suggest_for_session` os preenche; as chamadas a `validate` passam `margins`.
  - Resposta de `CoachApi.suggest`: `"opportunities"` (mesmo formato de `proposals`, com `index` continuando depois das propostas e `category == "oportunidade"`), `"margins": {"front_mm", "rear_mm", "floor_min_mm", "needed_mm"}` e `"kerb"`.
  - `save_suggestion(suggestion_id, accept)`: os índices valem sobre `proposals + opportunities`; o `validate` roda sobre o subconjunto com `margins`; mais de `max_changes` escolhidos → 400 com a mensagem do `validate`.
  - `lap_detail` e `virtual_lap`: cada curva ganha `"kerb": {"front": {"vel", "vert"} | None, "rear": ... }` (a volta virtual usa `kerb_by_corner`).

- [ ] **Step 1: Escrever os testes que falham.**
  - `test_suggest.py`: sessão com margem larga na frente → `result.opportunities` tem `front_ride -1`; `result.margins["front"]` bate com a menor folga; `apply` grava só as propostas passadas (as oportunidades entram só se o chamador as incluir em `proposals`).
  - `test_api.py`: `suggest` devolve `opportunities` com índices depois dos de `proposals`; `save_suggestion` com `accept` apontando para uma oportunidade grava um `_Vn` com a mudança; `accept` com `max_changes + 1` itens → `ApiError` 400 com "mudanças (máximo"; `json.dumps(resposta, allow_nan=False)` passa mesmo com `NaN` injetado em um `kerb`.
  - `test_session_view.py` / `test_virtual_lap.py`: `corners[i]["kerb"]` presente; sem zebra → `{"front": None, "rear": None}`.
  - `test_web_assets.py`: `index.html` ou `app.js` têm a seção de oportunidades (`id="opportunities"`), o texto de margem e a linha "Zebra" do painel da curva; `node --check` do `app.js` passa.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** Página: abaixo das propostas, a seção "Oportunidades (sem problema medido)" com caixas **desmarcadas** (reaproveitar `proposalItem`). Linha de margem: "Folga mínima: dianteira 15 mm, traseira 19 mm (para descer: limite 15 mm + 6 mm)". Vazia, a seção diz por quê ("sem folga para descer o carro (frente e traseira juntas); sem eixo com zebras calmas e sem batente"). Painel da curva: linha "Zebra" por eixo ("dianteira 0,25 m/s · 3,9 m/s²") com destaque quando passa do limite. Estado da página (`state.accept`) segue valendo para as duas listas.
- [ ] **Step 4: Rodar a suíte inteira e `node --check`.** Conferir no navegador interno do Claude com uma cópia temporária da sessão real de Watkins Glen (pasta temporária; nunca `%APPDATA%`): a seção de oportunidades aparece vazia com a explicação, e a C5 mostra a zebra forte.
- [ ] **Step 5: Commit.** `feat: oportunidades e zebra nas sugestões, na API e na página`.

---

### Task 5: IA e comparação de versões

**Files:**
- Modify: `lmu_setup_coach/core/advisor.py`, `lmu_setup_coach/core/compare.py`, `lmu_setup_coach/core/suggest.py` (`apply`, intenções de zebra), `lmu_setup_coach/api.py` (resposta de `compare`), `lmu_setup_coach/web/app.js` e `strings.js` (tabela da comparação), `lmu_setup_coach/spike.py` (`compare` imprime o novo bloco), `docs/spikes.md` (roteiro Q12), `README.md`
- Test: `tests/core/test_advisor.py`, `tests/core/test_compare.py`, `tests/core/test_suggest.py`, `tests/test_api.py`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `SuggestResult.kerb`, `.margins`, `kerb_by_corner`, `rules.validate(margins=)`.
- Produces:
  - `advisor.build_request`: `"kerb"` (linhas de `kerb_rows`), `"margins": {"front_mm", "rear_mm", "floor_min_mm", "needed_mm"}`; `parse_response` passa `margins` ao `validate`.
  - `suggest.kerb_intents(proposals) -> list[dict]` (`{"corner", "phase": "zebra", "kind": "zebra_dianteira" | "zebra_traseira"}` dos `sources` das propostas de zebra); `apply` grava `balance_intents(...) + kerb_intents(...)` no `_Vn.json`.
  - `compare.KerbCheck(corner: int, axle: str, old_vert: float | None, new_vert: float | None, ok: bool | None)`; `Comparison.kerb_checks: list[KerbCheck]` e o campo correspondente na resposta de `compare`. O veredito **não** muda.

- [ ] **Step 1: Escrever os testes que falham.**
  - `test_advisor.py`: o pedido tem `kerb` e `margins`, sem caminhos nem nome de usuário; o texto do sistema manda amolecer o fast do eixo para problemas `zebra_*` e diz que a altura só desce em par (`ride_pair`) e com folga nos dois eixos em `margins`; uma resposta da IA com `rear_ride -1` sozinho, ou com `ride_pair -1` e folga insuficiente, volta com erro de `validate` e o app cai para as regras.
  - `test_suggest.py`: `kerb_intents` devolve as curvas dos problemas de zebra atendidos; o `_Vn.json` gravado contém `phase == "zebra"`.
  - `test_compare.py`: duas versões em que a C5 dianteira cai de 4,0 para 3,2 m/s² e o `_Vn.json` pediu zebra → `KerbCheck(5, "front", 4.0, 3.2, True)`; subindo mais de 5% (`compare_kerb_tol_frac`) → `ok False`; uma das versões sem zebra na curva → `ok None`; o veredito é o mesmo com e sem `kerb_checks`.
  - `test_api.py` e `test_web_assets.py`: a resposta de `compare` traz `kerb_checks` serializável; a tabela da comparação mostra uma coluna "Zebra" só quando há checagens.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** `compare`: para cada intenção `phase == "zebra"`, mediana do `vert` do eixo nas duas versões usando `kerb_by_corner`; `ok = new <= old × (1 + compare_kerb_tol_frac)`; menos de `kerb_min_laps` voltas com zebra num lado → `ok None`. `docs/spikes.md`: seção Q12, "zebra e dampers" (Felipe grava 5 voltas com a V atual, aplica o `_Vn` com fast damper mais macio e grava de novo; o app mostra a zebra da C5 caindo ou não). `README.md`: uma linha sobre zebras e oportunidades.
- [ ] **Step 4: Rodar a suíte inteira e `node --check`.** Conferir `python -m lmu_setup_coach.spike compare` numa cópia temporária da sessão real.
- [ ] **Step 5: Commit.** `feat: zebra e margens na IA e na comparação de versões; roteiro Q12`.
