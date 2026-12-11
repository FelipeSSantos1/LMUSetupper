# LMU Setup Coach — Plano 4: a janela do app (B2) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um único programa (`python -m lmu_setup_coach.app`) que grava as voltas em segundo plano e mostra, numa janela própria, a lista de voltas, o minimapa clicável, o painel da curva com as sensações, o botão "Sugestões" e o "Salvar como _Vn".

**Architecture:** O motor (`core/`) dos Planos 1–3 não muda de papel. Entram: um serviço de gravação em thread (extraído do comando `record`), uma fachada Python sem HTTP (`api.py`) que une análise, sensações e sugestões, um servidor HTTP local só em `127.0.0.1` feito com a biblioteca padrão (`server.py`, JSON + SSE + arquivos estáticos) e uma página HTML/JS/SVG sem dependências externas (`web/`). O `app.py` junta tudo e abre a página numa janela `pywebview`.

**Tech Stack:** Python 3.12 (`http.server`, `threading`, `secrets`), numpy; `pywebview` (dependência opcional `app`); HTML + JS puro + SVG, sem CDN e sem etapa de build; pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md` (seções 5.1, 5.2, 5.4.1, 5.4.3 e 7). O Plano 3 (`...-sugestoes.md`) criou o motor de sugestões que esta janela usa.

**Fora deste plano:** botão "Ajustes recomendados (IA)" e provedores DeepSeek/Gemini/Claude CLI (Plano 5); comparação V2 × V1, "versão sem nome" salvável como `_Vn` e `.exe` (Plano 6).

## Global Constraints

- O servidor escuta só em `127.0.0.1`; a porta é configurável (`--port`, padrão automático).
- Nunca sobrescrever um `.svm` existente; no máximo 3 mudanças por iteração, 1–2 cliques cada (regras do Plano 3, inalteradas).
- Textos da interface centralizados num único arquivo (`web/strings.js`); caminhos em configuração, nunca fixos no código.
- Interface em português; os termos `understeer` e `oversteer` ficam em inglês.
- A página não pede nada à internet: sem CDN, sem fontes externas, sem scripts de terceiros.
- Nenhum teste e nenhuma verificação escreve na pasta real de setups do LMU nem em `%APPDATA%\LMUSetupCoach`: use `tmp_path` e uma cópia dos dados.
- Chaves de API não existem neste plano; nada de segredo em log ou arquivo.
- Cada commit termina com a linha `Co-Authored-By` indicada pelo ambiente.

## Review Focus

Entradas e condições que a spec não descreve e nenhuma tarefa cobriria sozinha; cada uma tem o teste na tarefa dona (entre parênteses):

1. **Outra página do navegador do Felipe tentando gravar um `_Vn`** (CSRF / DNS rebinding contra `localhost`): `Host` estranho, `POST` sem o token da execução ou com `Content-Type` diferente de JSON → 403 e nada gravado. (Tarefa 4)
2. **Salvar sugestão com lista inválida ou velha:** índice repetido, fora da faixa, lista vazia, id de sugestão desconhecido, ou `.svm` base alterado depois da análise → erro claro (400/404/409) e nenhum arquivo criado. (Tarefa 3)
3. **Id de sessão vindo da URL com `..` ou separador de pasta:** 404, nunca lê fora da pasta de gravações. (Tarefas 3 e 4)
4. **Jogo fechado ou carro fora da pista:** a janela mostra o estado ("LMU não encontrado", "aguardando o carro") e volta a gravar sozinha quando o jogo reaparece; fechar o jogo no meio de uma volta fecha a sessão sem perder o `session.json`. (Tarefa 2)
5. **Ler `session.json` enquanto o gravador o reescreve:** o leitor nunca vê JSON pela metade; se ainda assim acontecer, a API responde 503 "sessão em gravação, tente de novo" em vez de erro 500. (Tarefas 1 e 2)

---

## File Structure

| Arquivo | Responsabilidade |
|---|---|
| `lmu_setup_coach/core/session_view.py` (novo) | Converte uma sessão gravada em dicionários prontos para JSON: lista de sessões, resumo, detalhe da volta, minimapa |
| `lmu_setup_coach/core/recording_service.py` (novo) | Thread de gravação (telemetria + setup ativo + `LapRecorder`), estado observável, reconexão |
| `lmu_setup_coach/core/lap_recorder.py` (editar) | `_write_session` atômico |
| `lmu_setup_coach/core/suggest.py` (editar) | Funções de texto da sugestão (`describe_change`, `quiet_categories`) saem do `spike.py` |
| `lmu_setup_coach/spike.py` (editar) | `record` passa a usar o serviço; `suggest` usa as funções movidas |
| `lmu_setup_coach/api.py` (novo) | `CoachApi`: fachada sem HTTP, erros tipados (`ApiError`) |
| `lmu_setup_coach/server.py` (novo) | `CoachServer`: HTTP local, token, SSE, arquivos estáticos |
| `lmu_setup_coach/web/` (novo) | `index.html`, `app.js`, `style.css`, `strings.js` |
| `lmu_setup_coach/app.py` (novo) | Ponto de entrada: monta tudo, abre a janela, encerra limpo |
| `pyproject.toml` (editar) | Extra `app = ["pywebview"]` e `package-data` de `web/*` |

Testes: `tests/core/test_session_view.py`, `tests/core/test_recording_service.py`, `tests/test_api.py`, `tests/test_server.py`, `tests/test_web_assets.py`, `tests/test_app.py`. Fixtures prontas: `tests/core/test_session_analysis.make_session` (uma volta real de Watkins Glen) e o construtor de amostras `_s`/`_session` de `tests/core/test_lap_recorder.py`.

---

### Task 1: Visões da sessão (`session_view.py`)

**Files:**
- Create: `lmu_setup_coach/core/session_view.py`
- Test: `tests/core/test_session_view.py`

**Interfaces:**
- Consumes: `analyze_session(session_dir, app_dir) -> (TrackMap, list[LapAnalysis], list[str])`, `load_feelings`, `NeutralZone.load/side/describe`, `zone_path`, `load_lap`, `TrackMap.corners` (`Corner.number/start/apex/end`).
- Produces (tarefas 3 e 5 dependem destes formatos):
  - `class SessionBusy(Exception)`
  - `list_sessions(recordings_dir: Path) -> list[dict]` — mais nova primeiro; cada item `{id, started, track, car, laps_total, laps_valid, setups: [str]}`; `id` é o nome da pasta; pastas sem `session.json` legível são ignoradas.
  - `session_overview(session_dir: Path, app_dir: Path) -> dict` — `{id, track, car, warnings, laps: [{lap, lap_time, valid, setup_id, setup_label}], corners: [{n, start, apex, end}], minimap, zone}`; `laps` traz todas as voltas gravadas (`valid` = completa e sem invalidação); `zone` é `{low, high, text, laps, source_setup}` ou `None`.
  - `lap_detail(session_dir: Path, app_dir: Path, lap: int) -> dict` — `{lap, lap_time, setup_label, corners: [{n, brake_point_m, phases: {entrada|meio|saida: {balance_deg, side, min_speed_kmh, wheelspin_max, floor_clearance_mm, feeling}}}]}`; `side` é `"understeer" | "oversteer" | "neutro"` ou `None` sem zona; `feeling` é `"understeer" | "oversteer" | None`. Levanta `LookupError` se a volta não existe ou não é válida.
  - `build_minimap(lap: LapData, track_map: TrackMap, max_points: int = 300) -> dict` — `{points: [[x, y], ...], corners: [{n, x, y}]}`, coordenadas normalizadas para a caixa 0–1000 mantendo a proporção; `corners` na posição do apex.

- [ ] **Step 1: Escrever os testes que falham**, em `tests/core/test_session_view.py`:
  - `test_list_sessions_newest_first_and_skips_broken`: três pastas (duas válidas com carimbos diferentes, uma sem `session.json`, uma com JSON truncado) → só as duas válidas, a mais nova primeiro.
  - `test_overview_lists_all_laps_with_valid_flag`: com `make_session`, `[l["valid"] for l in laps] == [True, False, False]`, `len(corners) >= 8`, `len(minimap["points"]) <= 300`, `zone is None`.
  - `test_lap_detail_side_follows_zone`: salvar uma `NeutralZone` com `zone_path` e conferir que cada `side` é igual a `zone.side(balance_deg)`; sem zona, `side is None`.
  - `test_lap_detail_includes_feeling`: `set_feeling(...)` aparece em `phases[...]["feeling"]`.
  - `test_lap_detail_rejects_invalid_lap`: volta 3 (inválida) e volta 99 → `LookupError`.
  - `test_minimap_is_normalized_and_closed`: todos os pontos em 0–1000; distância entre primeiro e último ponto < 50.
  - `test_views_are_strict_json`: `json.dumps(overview/detail, allow_nan=False)` não levanta (NaN vira `None`).
  - `test_truncated_session_json_raises_session_busy`: JSON cortado ao meio em `session.json` → `SessionBusy` (depois de uma segunda tentativa 50 ms depois).
- [ ] **Step 2: Rodar `.venv/Scripts/pytest tests/core/test_session_view.py -q`.** Expected: falha por import.
- [ ] **Step 3: Implementar as quatro funções e `SessionBusy` em `session_view.py`.** O minimapa vem da volta mais rápida entre as válidas (mesma regra do mapa de pista), usando as colunas `pos_x`/`pos_z` reduzidas a `max_points` por distância percorrida; o apex de cada curva é interpolado em `lap.dist`. Valores `NaN`/`inf` viram `None` antes de devolver.
- [ ] **Step 4: Rodar o arquivo de teste.** Expected: `8 passed`.
- [ ] **Step 5: Commit** `feat: visões da sessão para a janela (lista, resumo, detalhe e minimapa)`.

---

### Task 2: Serviço de gravação

**Files:**
- Create: `lmu_setup_coach/core/recording_service.py`
- Modify: `lmu_setup_coach/core/lap_recorder.py` (`_write_session`), `lmu_setup_coach/spike.py` (`cmd_record`)
- Test: `tests/core/test_recording_service.py`, `tests/core/test_lap_recorder.py`

**Interfaces:**
- Consumes: `LapRecorder(out_dir)` (`set_setup`, `feed`, `laps`, `close`), `SetupWatcher`/`BackgroundSetupPoller` (`set_track`, `latest`, `start`, `stop`), `save_rest_ranges`, `fetch_garage_data`.
- Produces:
  - `@dataclass(frozen=True) class RecorderStatus: state: Literal["parado","sem_jogo","aguardando_carro","gravando"]; car: str | None; track: str | None; setup_label: str | None; current_lap: int | None; laps_recorded: int; session_id: str | None; samples: int; hz: float | None; version: int; error: str | None`. `version` aumenta a cada mudança de estado, volta fechada ou troca de setup.
  - `class RecordingService(*, recordings_dir: Path, setups_root: Path, app_dir: Path, open_telemetry: Callable[[], object | None], fetch_garage: Callable[[], dict | None], hz: float = 100.0, reconnect_s: float = 2.0, on_lap: Callable[[dict], None] | None = None, on_setup: Callable[[str], None] | None = None)` com `start()`, `stop()`, `status() -> RecorderStatus`, `subscribe(cb) -> unsubscribe`.
  - `open_telemetry()` devolve um objeto com `read() -> (SessionInfo, Sample) | None` e `close()`, ou `None` se o jogo não está aberto.

- [ ] **Step 1: Escrever os testes que falham:**
  - `test_session_json_is_never_partial` (em `test_lap_recorder.py`): uma thread lê `session.json` em laço enquanto outra chama `_write_session` 300 vezes com 200 voltas na lista; nenhuma leitura levanta `JSONDecodeError`.
  - `test_service_records_laps_and_reports_status`: telemetria falsa entrega duas voltas com o construtor `_s`; ao fim, `status().laps_recorded == 2`, `state == "gravando"`, `version` aumentou e `on_lap` foi chamado duas vezes.
  - `test_service_reports_no_game_and_reconnects`: `open_telemetry` devolve `None` duas vezes e depois a telemetria falsa; os estados observados são `sem_jogo` → `gravando`.
  - `test_service_waits_for_car`: `read()` devolve `None` → `aguardando_carro`, sem erro.
  - `test_service_survives_game_closing`: `read()` levanta `OSError` no meio de uma volta; o serviço volta a `sem_jogo`, o `session.json` da sessão fica legível e a gravação segue numa sessão nova quando o jogo volta.
  - `test_stop_joins_thread_and_closes_session`: depois de `stop()` a thread não está viva e `session.json` tem as voltas gravadas.
  - `test_subscribe_notifies_and_unsubscribes`: callback recebe o novo estado; depois de cancelar, não recebe mais.
  - `test_cli_record_still_prints_laps_and_hz` (em `tests/test_spike_cli.py`): com `_open_telemetry` trocado pela telemetria falsa e `time.sleep` levantando `KeyboardInterrupt` na terceira chamada, a saída tem `Volta 1 ·` e `→ ` + `Hz`.
- [ ] **Step 2: Rodar os testes novos.** Expected: falham (import ou comportamento).
- [ ] **Step 3: Tornar `_write_session` atômico** (arquivo temporário na mesma pasta + `os.replace`, repetindo até 10 vezes com 20 ms de espera se o Windows recusar porque um leitor está com o arquivo aberto).
- [ ] **Step 4: Implementar `RecordingService`** movendo o laço de `cmd_record` (poller do setup em thread própria, `rec.set_setup`, `rec.feed` só em amostra nova, `save_rest_ranges` no `on_garage`); ao perder o jogo, fechar o `LapRecorder` e criar outro na reconexão. Reaproveitar o `SETUP_POLL_S` do `spike.py` movendo-o para o módulo novo.
- [ ] **Step 5: Reescrever `cmd_record`** como uma chamada ao serviço com `on_lap`/`on_setup` imprimindo as mesmas linhas de hoje e o resumo `Amostras novas: N em Xs → Y Hz` calculado com `status().samples`.
- [ ] **Step 6: Rodar `.venv/Scripts/pytest -q`.** Expected: tudo passa (149 + os novos).
- [ ] **Step 7: Commit** `feat: serviço de gravação com estado observável e session.json atômico`.

---

### Task 3: Fachada da API (`api.py`)

**Files:**
- Create: `lmu_setup_coach/api.py`
- Modify: `lmu_setup_coach/core/suggest.py`, `lmu_setup_coach/spike.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: Tarefa 1 (`list_sessions`, `session_overview`, `lap_detail`, `SessionBusy`), Tarefa 2 (`RecordingService.status`), `suggest_for_session`, `apply`, `calibrate`, `validate`, `set_feeling`, `load_settings`, `CoachSettings`.
- Produces:
  - `class ApiError(Exception)` com `status: int` e `message: str`.
  - `suggest.describe_change(result, change) -> tuple[str, str]` (texto legível antes/depois, o que `_setting_text` do `spike.py` faz hoje) e `suggest.quiet_categories(result, settings) -> list[str]` (as frases "assoalho…/balanço…/tração…" do `cmd_suggest`). `spike.py` passa a importá-las.
  - `class CoachApi(*, app_dir: Path, recordings_dir: Path, service: RecordingService | None)` com: `status() -> dict`, `sessions() -> list[dict]`, `session(sid) -> dict`, `lap(sid, lap) -> dict`, `set_feeling(sid, lap, corner, phase, feeling | None) -> dict` (devolve as sensações daquela volta), `calibrate(sid) -> dict` (`{low, high, text, laps}`), `suggest(sid, base: str | None = None) -> dict`, `save_suggestion(suggestion_id, accept: list[int]) -> dict` (`{saved, name}`), `get_settings() -> dict`, `put_settings(values: dict) -> dict`.
  - `suggest(...)` devolve `{id, setup_label, laps_used, zone, warnings, proposals: [{index, label, old, new, clicks, category, reasons, corners}], quiet: [str], unaddressed: [{corner, phase, kind}], floor_min_mm, wheelspin_max, base_file}`; o resultado completo fica guardado em memória (últimas 5 sugestões) sob `id`.
  - Mapeamento de erros: `ValueError` do núcleo → `ApiError(422)`; `FileNotFoundError`/`LookupError`/id de sessão inválido → 404; `SessionBusy` → 503 ("sessão em gravação, tente de novo"); `FileExistsError` ou base alterada → 409.

- [ ] **Step 1: Escrever os testes que falham**, em `tests/test_api.py` (com `make_session` e `tmp_path`, sem tocar em `%APPDATA%`):
  - `test_session_id_traversal_is_404`: ids `..`, `a/b`, `a\\b`, `C:\\x` → `ApiError` com `status == 404`.
  - `test_set_feeling_roundtrip`: depois de `set_feeling(sid, 1, 5, "entrada", "understeer")`, `lap(sid, 1)` mostra a sensação em C5 entrada; com `None` ela some.
  - `test_set_feeling_validates`: fase ou sensação inválida → 422; volta inexistente → 404.
  - `test_suggest_returns_serializable_proposals`: `json.dumps(resultado, allow_nan=False)` funciona e cada proposta tem `old`, `new`, `clicks` e `reasons`.
  - `test_save_suggestion_writes_only_accepted`: com 2+ propostas, aceitar só `[1]` cria `<base>_V2.svm` cujo diff contra a base tem apenas a mudança 1.
  - `test_save_suggestion_rejects_bad_lists`: `[]`, `[0, 0]`, `[99]`, `[-1]` → 400 e nenhum arquivo novo na pasta; id desconhecido → 404.
  - `test_save_suggestion_conflict_when_base_changed`: alterar uma linha do `.svm` base depois de `suggest` → 409 e nada gravado.
  - `test_save_suggestion_twice_is_rejected`: segundo `save_suggestion` com o mesmo id → 404 (sugestão já usada), não cria `_V3`.
  - `test_settings_put_validates_and_preserves_unknown_keys`: valor inválido → 422 e arquivo intacto; chave desconhecida já no `settings.json` continua lá depois de um `put_settings` válido.
  - `test_status_without_service`: `status()` devolve `state == "parado"`.
  - Os testes existentes de `test_spike_cli.py` para `suggest` continuam passando com as funções movidas.
- [ ] **Step 2: Rodar `.venv/Scripts/pytest tests/test_api.py -q`.** Expected: falha por import.
- [ ] **Step 3: Mover `_setting_text` e a montagem das frases "Sem problema" do `spike.py` para `suggest.py`** (`describe_change`, `quiet_categories`) e ajustar o `cmd_suggest`.
- [ ] **Step 4: Implementar `CoachApi`.** `save_suggestion` monta o subconjunto com `dataclasses.replace(result, proposals=[...])`, roda `validate` nele (erro → 400) e chama `apply`; a sugestão é removida do cache depois de gravar. `put_settings` mescla com o JSON existente e grava por arquivo temporário + `os.replace`.
- [ ] **Step 5: Rodar `.venv/Scripts/pytest -q`.** Expected: tudo passa.
- [ ] **Step 6: Commit** `feat: fachada da API com sessões, sensações, sugestões e configurações`.

---

### Task 4: Servidor HTTP local (`server.py`)

**Files:**
- Create: `lmu_setup_coach/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `CoachApi` (Tarefa 3), `ApiError`, `RecordingService.subscribe/status`.
- Produces: `class CoachServer(api: CoachApi, web_dir: Path, *, port: int = 0, token: str | None = None)` com `start()`, `stop()`, `url: str` (`http://127.0.0.1:<porta>/`) e `token: str` (aleatório por execução se não for dado). Rotas:
  `GET /api/status`, `GET /api/sessions`, `GET /api/sessions/<id>`, `GET /api/sessions/<id>/laps/<n>`, `PUT /api/sessions/<id>/feelings` (corpo `{lap, corner, phase, feeling}`), `POST /api/sessions/<id>/calibrate`, `POST /api/sessions/<id>/suggest` (corpo opcional `{base}`), `POST /api/suggestions/<id>/save` (corpo `{accept: [int]}`), `GET /api/settings`, `PUT /api/settings`, `GET /api/events` (SSE, evento `status`), e arquivos estáticos de `web_dir` (`/` serve `index.html` com `<meta name="coach-token" content="...">`, `Cache-Control: no-store`).

- [ ] **Step 1: Escrever os testes que falham**, em `tests/test_server.py`, com um servidor real na porta 0 e `http.client`, e uma `CoachApi` falsa (e um serviço falso com `subscribe`):
  - `test_wrong_host_header_is_403` (`Host: evil.example`) em GET e em POST.
  - `test_post_without_token_is_403` e `test_post_with_wrong_token_is_403`; a API falsa registra que nada foi chamado.
  - `test_post_with_text_plain_is_403` (mesmo com token).
  - `test_put_and_post_with_token_reach_api`: o corpo JSON chega à fachada com os argumentos certos.
  - `test_static_traversal_is_404`: `/../server.py`, `/..%2fserver.py`, `/%2e%2e/server.py` → 404.
  - `test_index_contains_token_and_no_store`.
  - `test_api_error_maps_status_and_json_message`: `ApiError(409, "x")` → 409 com `{"error": "x"}`.
  - `test_invalid_json_body_is_400` e `test_body_over_64kb_is_413`.
  - `test_unknown_route_is_404`.
  - `test_sse_sends_status_then_changes`: o primeiro evento chega ao conectar; ao notificar o serviço falso, um segundo evento chega; ao fechar o cliente, o servidor cancela a assinatura.
  - `test_server_binds_loopback_only`: `server.url` começa com `http://127.0.0.1:`.
  - `test_stop_releases_port`.
- [ ] **Step 2: Rodar `.venv/Scripts/pytest tests/test_server.py -q`.** Expected: falha por import.
- [ ] **Step 3: Implementar `CoachServer` com `http.server.ThreadingHTTPServer`** (`daemon_threads = True`), um roteador por tabela de (método, padrão) e uma função `_check(request)` aplicada antes de qualquer rota: `Host` ∈ {`127.0.0.1:<porta>`, `localhost:<porta>`}; em `POST`/`PUT`: `X-Coach-Token` igual (comparação com `secrets.compare_digest`) e `Content-Type: application/json`. Não enviar nenhum cabeçalho CORS. O SSE manda `: keepalive` a cada 15 s.
- [ ] **Step 4: Rodar `.venv/Scripts/pytest -q`.** Expected: tudo passa.
- [ ] **Step 5: Commit** `feat: servidor HTTP local com token, Host fixo, SSE e arquivos estáticos`.

---

### Task 5: Página — estado, voltas, minimapa e sensações

**Files:**
- Create: `lmu_setup_coach/web/index.html`, `app.js`, `style.css`, `strings.js`
- Test: `tests/test_web_assets.py`

**Interfaces:**
- Consumes: as rotas e os formatos das Tarefas 1, 3 e 4 (`/api/status`, `/api/sessions`, `/api/sessions/<id>`, `/api/sessions/<id>/laps/<n>`, `PUT .../feelings`, `POST .../calibrate`, `/api/events`).
- Produces: a página com barra de estado (`LMU conectado · carro · pista · setup: … · gravando volta N`, ou o estado de espera), seletor de sessão (mais nova primeiro), lista de voltas (tempo, setup, voltas inválidas esmaecidas), minimapa em SVG com curvas numeradas e clicáveis, painel da curva com as três fases (`entrada`, `meio`, `saída`) mostrando balanço, lado, velocidade mínima, patinação e folga, botões `understeer` / `ok` / `oversteer` por fase que gravam a sensação, linha da zona neutra e botão "Calibrar zona (setup base)" com a explicação de quando usar. A cor da curva no minimapa nunca é o único sinal: cada curva mostra também `U` / `O` / `–`. `strings.js` expõe um objeto `T` com todo texto visível; `app.js` envia o token (lido do `<meta>`) em toda chamada que não é `GET`.

- [ ] **Step 1: Escrever os testes que falham**, em `tests/test_web_assets.py`:
  - `test_index_references_local_assets_only`: `index.html` cita `app.js`, `style.css` e `strings.js` por caminho relativo.
  - `test_no_external_requests`: nenhum dos quatro arquivos contém `http://` ou `https://` fora de um comentário.
  - `test_every_T_key_used_exists`: toda chave `T.xxx` usada em `app.js` existe em `strings.js`, e `index.html` não tem texto visível fora de `data-t="chave"`.
  - `test_server_serves_all_assets`: com `CoachServer` e uma API falsa, `GET /app.js`, `/style.css`, `/strings.js` devolvem 200 com `Content-Type` de JavaScript/CSS.
- [ ] **Step 2: Rodar o arquivo de teste.** Expected: falha (arquivos inexistentes).
- [ ] **Step 3: Escrever os quatro arquivos** (JS puro; um módulo por área dentro do `app.js`: `api`, `status`, `sessions`, `minimap`, `cornerPanel`). Nenhuma biblioteca. `EventSource('/api/events')` atualiza a barra e recarrega a lista de voltas quando `version` muda.
- [ ] **Step 4: Rodar `.venv/Scripts/pytest tests/test_web_assets.py -q`.** Expected: `4 passed`.
- [ ] **Step 5: Verificar no navegador do Claude** (não há `node` no PC, então é isto que acusa erro de JS): copiar a gravação real de Watkins Glen para uma pasta temporária, subir `CoachServer` com `app_dir` e `recordings_dir` temporários, abrir `server.url` no navegador interno, e conferir com `read_console_messages` que não há erros; clicar numa curva, marcar `understeer` na entrada, e confirmar que o `feelings.json` da cópia mudou e que a tela mostra a marca. Fechar o servidor no fim. Expected: nenhum erro no console; sensação gravada só na cópia.
- [ ] **Step 6: Commit** `feat: página com estado, voltas, minimapa clicável e sensações por fase`.

---

### Task 6: Página — Sugestões, Salvar como _Vn e Configurações

**Files:**
- Modify: `lmu_setup_coach/web/index.html`, `app.js`, `style.css`, `strings.js`
- Test: `tests/test_web_assets.py`

**Interfaces:**
- Consumes: `POST /api/sessions/<id>/suggest`, `POST /api/suggestions/<id>/save`, `GET/PUT /api/settings` (Tarefas 3 e 4) e o painel da curva da Tarefa 5.
- Produces: botão "Sugestões" que mostra: voltas usadas e zona neutra; avisos em destaque; cada proposta com caixa de seleção (todas marcadas), `antes → depois (N cliques)`, os motivos e a curva/fase de origem como atalhos que selecionam a curva no minimapa; as linhas "Sem problema: …" e "Sem ajuste nesta rodada: …"; "Nada a mudar" só quando não há problema; botão "Salvar como _Vn" que envia só as propostas marcadas e mostra o nome do arquivo criado com a instrução "carregue na garagem do LMU"; erro 409/404 mostrado ao lado do botão com "gere as sugestões de novo". Diálogo de Configurações com `floor_min_mm`, `wheelspin_max`, `neutral_k`, `max_changes` e `setups_root`; erro de validação aparece no campo.

- [ ] **Step 1: Estender os testes de `tests/test_web_assets.py`:** `test_every_T_key_used_exists` continua valendo para as chaves novas; `test_settings_fields_match_core`: os campos do diálogo no `app.js` são exatamente os de `CoachSettings`, nem a mais nem a menos.
- [ ] **Step 2: Rodar o arquivo de teste.** Expected: falha nas chaves e nos campos novos.
- [ ] **Step 3: Implementar os módulos `suggestions` e `settings` no `app.js`** e os textos em `strings.js`.
- [ ] **Step 4: Rodar `.venv/Scripts/pytest -q`.** Expected: tudo passa.
- [ ] **Step 5: Verificar no navegador do Claude**, com a cópia temporária e um `setups_root` temporário contendo uma cópia do `FSS Corvette 1.5.0.svm`: gerar as sugestões, desmarcar uma proposta, salvar, e conferir que `..._V2.svm` existe na pasta temporária só com as mudanças marcadas e que a pasta real do LMU não foi tocada (`git status` e listagem da pasta real antes/depois). Abrir e salvar o diálogo de Configurações com um valor inválido e conferir a mensagem. Expected: arquivo `_V2` só na pasta temporária; nenhum erro no console.
- [ ] **Step 6: Commit** `feat: página com sugestões, salvar _Vn e configurações`.

---

### Task 7: Aplicativo (`app.py`) e janela pywebview

**Files:**
- Create: `lmu_setup_coach/app.py`
- Modify: `pyproject.toml`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `RecordingService`, `CoachApi`, `CoachServer`, `load_settings`, `fetch_garage_data`, `LmuTelemetry`.
- Produces: `@dataclass(frozen=True) class AppConfig: app_dir: Path; recordings_dir: Path; setups_root: Path; port: int = 0; browser: bool = False`; `build(config, *, open_telemetry=..., fetch_garage=...) -> tuple[RecordingService, CoachApi, CoachServer]`; `run(config, *, open_window: Callable[[str], None] | None = None) -> int`; `main(argv: list[str] | None = None) -> int` com `--port`, `--browser`, `--setups`, `--app-dir`. Executável com `python -m lmu_setup_coach.app`. Extra `app = ["pywebview"]` e `package-data` de `web/*` no `pyproject.toml`.

- [ ] **Step 1: Escrever os testes que falham**, em `tests/test_app.py` (telemetria falsa, `open_window` falso, nada de janela real):
  - `test_build_wires_service_api_server`: o servidor responde `GET /api/status` com 200.
  - `test_run_stops_server_and_service_when_window_closes`: com `open_window` que volta na hora, depois de `run` a porta está livre e a thread do serviço morreu.
  - `test_port_in_use_is_friendly`: ocupar uma porta e chamar `main(["--port", N])` → código 2, mensagem cita `--port`, sem `Traceback`.
  - `test_missing_pywebview_suggests_browser`: sem o módulo `webview`, `main([])` → código 2 e a mensagem cita `pip install -e ".[app]"` e `--browser`.
  - `test_browser_flag_uses_default_browser`: com `--browser`, o abridor de navegador (trocado por um falso) recebe a URL com o token.
  - `test_web_dir_is_packaged`: `lmu_setup_coach/web/index.html` existe e `pyproject.toml` lista `web/*` em `package-data`.
- [ ] **Step 2: Rodar `.venv/Scripts/pytest tests/test_app.py -q`.** Expected: falha por import.
- [ ] **Step 3: Implementar `app.py`:** `build` usa `LmuTelemetry` e `fetch_garage_data(timeout=1.0)` por padrão; `run` inicia serviço e servidor, abre a janela (`webview.create_window("LMU Setup Coach", url, width=1280, height=820)` + `webview.start()`) ou o navegador, e no `finally` para servidor e serviço nessa ordem; erro de porta (`OSError`) vira mensagem e código 2.
- [ ] **Step 4: Instalar a dependência no venv** (`.venv/Scripts/pip install -e ".[app]"`) e rodar `.venv/Scripts/pytest -q`. Expected: tudo passa.
- [ ] **Step 5: Fumaça sem jogo:** `.venv/Scripts/python -m lmu_setup_coach.app --browser --app-dir <temp>` por 5 segundos; no navegador interno, a barra mostra "LMU não encontrado" e a lista de sessões vem vazia, sem erro no console. Parar o processo que foi iniciado por aqui. Expected: encerra sem `Traceback` e sem arquivo fora do diretório temporário.
- [ ] **Step 6: Commit** `feat: aplicativo com janela pywebview e encerramento limpo`.

---

## Self-review

- **Spec coverage:** 5.1 (processo único, `127.0.0.1`, porta configurável, push de eventos) → Tarefas 2, 4, 7; 5.2 passos 1–5 → Tarefas 5 e 6 (o botão de IA do passo 4 e o passo 7 ficam nos Planos 5 e 6, como declarado); 5.4.1 (sensações por curva/fase) → Tarefas 3 e 5; 5.4.3 (botão Sugestões com motivo e dado) → Tarefas 3 e 6; 7 (framework, front-end, minimapa clicável) → decisões abaixo.
- **Consistência de tipos:** `RecorderStatus.version` (Tarefa 2) é o que a página usa para recarregar a lista (Tarefa 5); `suggest()` devolve `proposals[].index` e `save_suggestion` recebe `accept: list[int]` com esses mesmos índices; `lap_detail(...).phases[...].feeling` usa os mesmos valores de `feelings.py`.
- **Decisões que o plano toma pelo Felipe** (chamadas minhas, revisáveis): servidor com `http.server` da biblioteca padrão em vez de FastAPI/aiohttp (menos dependências e um `.exe` menor); eventos por SSE; front-end em JS puro + SVG; token por execução e checagem de `Host` porque o app pode gravar arquivos na pasta do jogo; `pywebview` como extra opcional (com `--browser` como saída se ele não instalar); porta automática por padrão.
