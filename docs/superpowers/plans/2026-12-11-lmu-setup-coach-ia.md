# LMU Setup Coach — Plano 5: IA (DeepSeek, Gemini e Claude CLI) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar ao app o botão "Ajustes recomendados (IA)": um provedor de IA (DeepSeek, Gemini ou o Claude CLI do PC) lê um resumo por curva e propõe até 3 mudanças, que passam pelo mesmo validador das regras; qualquer falha cai para as regras.

**Architecture:** `core/advisor.py` monta o pedido (só estatísticas por curva, setup, faixas, sensações), lê a resposta JSON e a transforma em `Proposal` do catálogo de `rules.PARAMS` — a IA nunca inventa chave de setup nem escreve arquivo. `core/llm/` tem um provedor por backend atrás de `LLMProvider.complete(system, user) -> str`. As chaves ficam só no Windows Credential Manager (`keyring`). O `CoachApi.suggest` ganha `mode="ia"`; a página ganha o segundo botão e uma seção de IA nas Configurações.

**Tech Stack:** Python 3.12, SDK `openai` (DeepSeek via `base_url`), `google-genai`, `keyring`, `subprocess` para o `claude`; pytest com provedores falsos (nenhum teste chama a rede nem o `claude` de verdade).

**Spec:** `docs/superpowers/specs/2026-12-11-lmu-setup-coach-design.md` (seção 5.6) e `PLANO_LMU_Setup_Coach.md` (seção 8). Código existente que este plano usa: `core/rules.py` (`PARAMS`, `Proposal`, `validate`), `core/suggest.py` (`SuggestResult`, `suggest_for_session`), `core/diagnosis.py` (`Problem`), `core/setup_store.py` (`ChangeRecord`, origin `"ia"` já existe), `api.py`, `server.py`, `web/`.

## Global Constraints

- **O LLM nunca recebe telemetria bruta, caminhos de arquivo nem nome de usuário, e nunca escreve arquivo.** Recebe só: carro, pista, número de voltas, medianas por curva e fase, sensações, problemas do diagnóstico, catálogo de parâmetros com valor atual/faixa, limites.
- **A chave de API só existe no Windows Credential Manager** (`keyring`, serviço `LMUSetupCoach`, usuário = id do provedor). Nunca em `settings.json`, log, CSV, resposta da API, mensagem de erro ou commit. Um erro vindo do SDK tem a chave removida do texto antes de aparecer.
- **Mesmo validador para todos:** `rules.validate` — no máximo `settings.max_changes` (≤ 3) mudanças, dentro da faixa, passo de 1 ou 2 cliques, sem contrariar sensação marcada. Resposta inválida → 1 nova tentativa com a lista de erros → regras.
- **A IA só escolhe `param` do catálogo `rules.PARAMS` e um `delta` em {-2, -1, 1, 2}.** O app monta os `ChangeRecord` (inclusive as duas rodas dos parâmetros por eixo) a partir do setup base; `origin="ia"`.
- **Claude CLI:** roda numa pasta temporária vazia, `--tools ""`, sem sessão salva, sem skills, sem MCP, sem configurações de usuário/projeto, com timeout; as variáveis `ANTHROPIC_API_KEY` e `ANTHROPIC_AUTH_TOKEN` são removidas do ambiente do processo para usar o login do Claude do usuário.
- Falha do provedor nunca derruba o app nem trava a tela: a resposta da API traz as propostas das regras e uma nota em português dizendo o que aconteceu.
- Testes e verificações manuais nunca gravam na pasta real do LMU nem em `%APPDATA%\LMUSetupCoach`, nunca chamam a rede e nunca usam a chave real do usuário. A única chamada real é ao `claude` (assinatura do usuário), na Tarefa 7, uma vez.
- Interface em português; understeer/oversteer em inglês. A página não faz requisições externas.
- Commits terminam com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Resposta da IA "suja":** JSON dentro de cerca ```` ```json ````, texto antes/depois, chave `changes` vazia, `delta` como texto ("+1"), parâmetro inexistente, mesma `param` duas vezes → o leitor tolera cercas e texto em volta; o resto vira erro de validação (retry → regras), nunca exceção.
2. **IA contra o piloto:** proposta que contraria uma sensação marcada, fora da faixa, de 3+ mudanças ou de passo 3 → rejeitada pelo validador; a tela mostra as propostas das regras e diz por quê.
3. **Provedor ruim:** CLI ausente ou sem login, timeout, 401/403 (chave errada), 429 (limite), rede fora, resposta vazia → mensagem curta em português e fallback; o app continua usável.
4. **Vazamento da chave:** exceção do SDK que ecoa a chave, `GET /api/ai`, `GET /api/settings`, logs → nunca contêm a chave; a chave nunca volta da API (só `has_key`).
5. **Privacidade do pedido:** nenhum caminho do Windows, nome de usuário, nome de arquivo de setup ou array de telemetria no texto enviado.

---

## File Structure

- `lmu_setup_coach/core/llm/__init__.py` — exporta `LLMProvider`, `ProviderError`, `make_provider`.
- `lmu_setup_coach/core/llm/base.py` — `LLMProvider` (Protocol), `ProviderError`, `PROVIDERS` (catálogo: id, rótulo, precisa de chave, aviso de privacidade).
- `lmu_setup_coach/core/llm/keys.py` — `KeyStore` (keyring), `scrub(text, key)`.
- `lmu_setup_coach/core/llm/claude_cli.py`, `deepseek.py`, `gemini.py` — um provedor cada.
- `lmu_setup_coach/core/llm/registry.py` — `make_provider(settings, keys)`.
- `lmu_setup_coach/core/advisor.py` — `build_request`, `parse_response`, `ask`.
- Modificados: `core/settings.py`, `core/suggest.py` (guarda as voltas no resultado), `api.py`, `server.py`, `web/*`, `spike.py`, `pyproject.toml`, `docs/spikes.md`.
- Testes: `tests/core/llm/test_*.py`, `tests/core/test_advisor.py`, `tests/test_api.py`, `tests/test_web_assets.py`.

---

### Task 1: Configurações de IA, cofre de chaves e a interface dos provedores

**Files:**
- Create: `lmu_setup_coach/core/llm/{__init__,base,keys,registry}.py`, `tests/core/llm/__init__.py`, `tests/core/llm/test_keys.py`
- Modify: `lmu_setup_coach/core/settings.py`, `pyproject.toml`, `tests/core/test_settings.py`

**Interfaces:**
- Produces:
  - `CoachSettings` ganha `ai_provider: str = "claude_cli"` (`"claude_cli" | "deepseek" | "gemini"`), `ai_model: str = ""` (vazio = padrão do provedor), `ai_timeout_s: int = 120`.
  - `base.py`: `class ProviderError(Exception)`; `class LLMProvider(Protocol): id: str; def complete(self, system: str, user: str) -> str`; `PROVIDERS: dict[str, ProviderInfo]` com `ProviderInfo(id, label, needs_key: bool, privacy: str)`.
  - `keys.py`: `class KeyStore(backend=None)` com `get(provider) -> str | None`, `set(provider, key) -> None`, `delete(provider) -> None`, `has(provider) -> bool`; `scrub(text: str, key: str | None) -> str` (troca a chave por `***`).
  - `registry.py`: `make_provider(settings: CoachSettings, keys: KeyStore, *, factories: dict | None = None) -> LLMProvider` (levanta `ProviderError` em português se faltar chave ou SDK).

- [ ] **Step 1: Write the failing tests**
  - `test_settings.py`: `test_ai_defaults` (`ai_provider == "claude_cli"`, `ai_model == ""`, `ai_timeout_s == 120`); `test_ai_provider_unknown_value_is_rejected_on_load` (`settings.json` com `{"ai_provider": "x"}` → `ValueError` com "ai_provider").
  - `test_keys.py` com um backend falso em memória (`FakeBackend` com `get_password/set_password/delete_password`): `test_roundtrip_and_has`, `test_set_empty_key_deletes`, `test_keys_are_per_provider`, `test_scrub_removes_key_everywhere` (`scrub("401 sk-abc123 bad", "sk-abc123") == "401 *** bad"`; chave `None` ou vazia devolve o texto), `test_store_never_writes_a_file` (nenhum arquivo novo em `tmp_path`).
  - `test_registry.py`: `test_missing_key_message_names_the_provider` (`make_provider` de `deepseek` sem chave → `ProviderError` contendo "DeepSeek" e "chave"), `test_claude_cli_needs_no_key`, `test_factories_are_used` (injeta `factories={"deepseek": lambda s, k: "falso"}`).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/test_settings.py tests/core/llm -q` — Expected: FAIL (módulos e campos não existem).
- [ ] **Step 3: Implement** os campos em `CoachSettings` (a validação de `ai_provider` entra em `load_settings`: valor fora do catálogo → `ValueError("settings.json: valor inválido para ai_provider: ...")`), os quatro módulos acima e `pyproject.toml` (`ai = ["openai", "google-genai", "keyring"]`; `keyring` também em `dependencies`, porque o cofre é usado sempre). `KeyStore(backend=None)` usa o módulo `keyring` quando `backend` é `None`; o serviço é `"LMUSetupCoach"`.
- [ ] **Step 4: Run** the same command and then `.venv/Scripts/pytest -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: configurações de IA, cofre de chaves e interface dos provedores`.

---

### Task 2: Advisor — pedido, leitura da resposta e validação

**Files:**
- Create: `lmu_setup_coach/core/advisor.py`, `tests/core/test_advisor.py`
- Modify: `lmu_setup_coach/core/suggest.py` (+ campo `laps` em `SuggestResult`), `tests/core/test_suggest.py` (1 teste)

**Interfaces:**
- Consumes: `SuggestResult`, `rules.PARAMS/Proposal/validate/_fits`, `diagnosis.Problem`, `setup_store.ChangeRecord`, `CoachSettings`.
- Produces:
  - `SuggestResult.laps: list[LapAnalysis]` (campo novo com `default_factory=list, repr=False`, preenchido em `suggest_for_session` com as voltas selecionadas).
  - `SYSTEM_PROMPT: str` (constante, em português; descreve o formato de resposta e as regras).
  - `build_request(result: SuggestResult, settings: CoachSettings) -> dict` — JSON-serializável com as chaves `car`, `track`, `laps_used`, `zone` (`low`, `high`), `corners` (por curva: `corner`, `phases` → `balance_deg`, `side`, `min_speed_kmh`, `wheelspin_max`, `floor_clearance_mm`, medianas entre as voltas), `feelings` (`corner`, `phase`, `felt`), `problems` (`corner`, `phase`, `kind`, `source`, `evidence`), `catalog` (por parâmetro viável: `param`, `label`, `current` (texto legível), `min_clicks_down`, `max_clicks_up`, `effect_of_plus_1` por fase, `high_speed_only`), `limits` (`max_changes`, `allowed_deltas`).
  - `parse_response(text: str, result: SuggestResult, settings: CoachSettings) -> tuple[list[Proposal], list[str]]` — devolve (propostas montadas, erros). Nunca levanta exceção para texto ruim; erros descrevem o problema em português.
  - `AdvisorOutcome` dataclass: `proposals: list[Proposal]`, `origin: Literal["ia", "regras"]`, `note: str | None`.

- [ ] **Step 1: Write the failing tests** (usar o `env` de `tests/core/test_suggest.py` para obter um `SuggestResult` real de Watkins Glen):
  - `test_request_has_no_paths_names_or_raw_samples`: `json.dumps(build_request(...))` não contém `"\\"`, `"/"` seguida de letra de pasta, o caminho de `tmp_path`, `"felip"`, o `.svm` base (`result.base_path.name`) nem listas com mais de 60 números.
  - `test_catalog_lists_only_viable_params_with_range`: todo item do `catalog` cabe em `rules._fits` com delta ±1 em pelo menos um sentido; `current` é o texto legível (ex.: "P10").
  - `test_parse_accepts_fenced_and_wrapped_json`: o mesmo JSON puro, dentro de ```` ```json ````, e com frase antes e depois → mesmas propostas.
  - `test_parse_builds_changes_for_every_key_of_the_param`: um `param` por eixo (ex.: `front_ride`) gera 2 `ChangeRecord` com `origin="ia"`, `old_index` do setup base e `new_index = old + delta`.
  - `test_parse_links_problems_so_unaddressed_works`: `corners: ["C3 meio"]` põe os `Problem` de C3/meio em `Proposal.sources` (e `categoria` = a mais prioritária entre eles; sem correspondência, `"balanco"`).
  - `test_parse_errors_never_raise` (parametrizado): texto vazio; `"não sei"`; JSON sem `changes`; `changes` não lista; `delta: "+1"`; `delta: 3`; `delta: 0`; `param` inexistente; mesmo `param` duas vezes; `reason` ausente → `(propostas válidas até ali ou [], erros não vazios)` e nenhuma exceção.
  - `test_validate_errors_are_reported`: proposta fora da faixa (`delta: 2` num parâmetro no limite), contra sensação marcada e 4 mudanças → `parse_response` devolve os erros de `rules.validate` junto.
  - `test_suggest_result_keeps_selected_laps`: `suggest_for_session(...).laps` tem `laps_used` itens.
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/test_advisor.py tests/core/test_suggest.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `advisor.py` e o campo em `SuggestResult`. Leitura tolerante: extrair o primeiro objeto JSON balanceado do texto (`{ ... }`) depois de remover cercas; formato esperado: `{"changes": [{"param": "<id do catálogo>", "delta": <inteiro>, "reason": "<texto>", "corners": ["C5 entrada"]}]}`. `reason` e `corners` entram em `ChangeRecord.reason/corners`; `Proposal.reasons = [reason]`, `Proposal.score = 0.0`. Depois de montar, chamar `rules.validate(proposals, base_doc, ranges, result.problems, settings)` e juntar os erros.
- [ ] **Step 4: Run** the same command, then the full suite — Expected: PASS.
- [ ] **Step 5: Commit** `feat: advisor monta o pedido à IA e valida a resposta`.

---

### Task 3: Os três provedores

**Files:**
- Create: `lmu_setup_coach/core/llm/{claude_cli,deepseek,gemini}.py`, `tests/core/llm/test_claude_cli.py`, `tests/core/llm/test_deepseek.py`, `tests/core/llm/test_gemini.py`
- Modify: `lmu_setup_coach/core/llm/registry.py`

**Interfaces:**
- Consumes: `LLMProvider`, `ProviderError`, `scrub`, `CoachSettings`.
- Produces:
  - `ClaudeCliProvider(model: str = "", timeout_s: int = 120, *, command: list[str] | None = None, runner=subprocess.run)` com `id = "claude_cli"`, `available() -> bool` e `complete(system, user) -> str`. Comando padrão: `[<claude>, "-p", "--output-format", "json", "--tools", "", "--no-session-persistence", "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "", "--system-prompt", system] (+ ["--model", model] se `model`)`, com o `user` por stdin, `cwd` = pasta temporária vazia, `env` sem `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN`, `creationflags=CREATE_NO_WINDOW`, `encoding="utf-8"`. O executável é `shutil.which("claude")` ou `~/.local/bin/claude.exe`. A saída é um JSON com `result` (texto) e `is_error`.
  - `DeepSeekProvider(api_key, model, timeout_s, *, client_factory=None)` com `BASE_URL = "https://api.deepseek.com"`, `DEFAULT_MODEL` (constante única, ver Step 3), `response_format={"type": "json_object"}`.
  - `GeminiProvider(api_key, model, timeout_s, *, client_factory=None)` com `DEFAULT_MODEL` e `response_mime_type="application/json"`.
  - `registry.make_provider` passa a construir os três (com `factories` para testes).

- [ ] **Step 1: Write the failing tests**
  - Claude CLI (com `runner` falso que registra os argumentos e devolve `CompletedProcess`): `test_command_is_locked_down` (contém `--tools ""`, `--no-session-persistence`, `--strict-mcp-config`, `--disable-slash-commands`, `--setting-sources ""`; **não** contém `--dangerously-skip-permissions` nem `--allowedTools`), `test_runs_in_an_empty_temp_dir_and_strips_api_keys` (o `cwd` existe, está vazio na chamada e fora do projeto; `ANTHROPIC_API_KEY` ausente do `env` mesmo definida no ambiente), `test_reads_result_field`, `test_is_error_becomes_provider_error` (mensagem em português), `test_timeout_kills_and_reports` (runner levanta `subprocess.TimeoutExpired` → `ProviderError` com "demorou"), `test_missing_executable_reports_clearly` (`FileNotFoundError` → mensagem manda instalar/entrar no Claude Code), `test_not_logged_in_is_explained` (saída de erro contendo "login"/"authenticate" → mensagem manda rodar `claude` e entrar), `test_model_flag_only_when_set`, `test_nonzero_exit_without_json_is_error`.
  - DeepSeek/Gemini (cliente falso injetado): `test_deepseek_uses_base_url_and_json_mode`, `test_gemini_uses_json_mime`, `test_empty_content_is_provider_error` (DeepSeek devolve só espaços quando o JSON é inválido: tratar como erro), `test_key_is_scrubbed_from_sdk_errors` (o cliente falso levanta `RuntimeError("401 sk-secret")` → a mensagem do `ProviderError` não contém `sk-secret`), `test_http_codes_have_friendly_messages` (401/403 → "chave recusada", 429 → "limite de uso", timeout → "demorou"), `test_missing_sdk_says_how_to_install` (ImportError → `pip install -e ".[ai]"`).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/llm -q` — Expected: FAIL.
- [ ] **Step 3: Implement** os provedores. Os nomes de modelo mudam: manter `DEFAULT_MODEL` de cada provedor numa única constante, com o comentário "confirmar na documentação (Q7)", e o campo `ai_model` das Configurações sobrescreve. Na documentação consultada em 2026-12-11, o DeepSeek lista `deepseek-flash` como nome atual (`deepseek-chat` e `deepseek-reasoner` estavam marcados para saída em 2026-07-24); para o Gemini, usar um modelo "flash" atual da documentação em `ai.google.dev` e deixar o `ai_model` livre. O app não deve depender do nome padrão estar certo: o botão "Testar" (Tarefa 5) mostra o erro do provedor.
- [ ] **Step 4: Run** `.venv/Scripts/pytest tests/core/llm -q` and the full suite — Expected: PASS.
- [ ] **Step 5: Commit** `feat: provedores Claude CLI, DeepSeek e Gemini`.

---

### Task 4: `ask` — uma nova tentativa e depois as regras

**Files:**
- Modify: `lmu_setup_coach/core/advisor.py`, `tests/core/test_advisor.py`

**Interfaces:**
- Consumes: `build_request`, `parse_response`, `LLMProvider`, `ProviderError`.
- Produces: `ask(provider: LLMProvider, result: SuggestResult, settings: CoachSettings) -> AdvisorOutcome`.
  - 1ª tentativa: `provider.complete(SYSTEM_PROMPT, json.dumps(build_request(...), ensure_ascii=False))`.
  - Resposta com erros → 2ª tentativa: o mesmo pedido mais `"errors"`: a lista de erros e a resposta anterior (cortada em 2000 caracteres).
  - Sucesso: `AdvisorOutcome(proposals, "ia", None)`. Duas respostas inválidas: `AdvisorOutcome(result.proposals, "regras", "A IA respondeu fora das regras (<primeiro erro>); mostrando as regras.")`. `ProviderError`: sem 2ª tentativa (o provedor está ruim), `origin="regras"`, nota = a mensagem do erro. Lista vazia válida (`{"changes": []}`) = sucesso com `proposals=[]` e nota "A IA não viu nada a mudar.".

- [ ] **Step 1: Write the failing tests** (provedor falso com roteiro de respostas):
  - `test_valid_first_answer_is_used`, `test_invalid_then_valid_retries_once_with_errors_in_prompt` (a 2ª chamada contém os erros), `test_two_invalid_answers_fall_back_to_rules_with_note`, `test_provider_error_falls_back_without_retry` (1 chamada só), `test_empty_changes_is_a_valid_answer`, `test_ai_never_contradicts_a_feeling_even_if_asked_to` (resposta que contraria a sensação → rejeitada nas duas vezes → regras), `test_prompt_sent_twice_has_no_private_data` (reaproveita a checagem de privacidade nos dois pedidos).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/core/test_advisor.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `ask`.
- [ ] **Step 4: Run** the same command and the full suite — Expected: PASS.
- [ ] **Step 5: Commit** `feat: ask com nova tentativa e queda para as regras`.

---

### Task 5: API e servidor — modo IA, chaves e teste de conexão

**Files:**
- Modify: `lmu_setup_coach/api.py`, `lmu_setup_coach/server.py`, `tests/test_api.py`, `tests/test_server.py`

**Interfaces:**
- Consumes: `ask`, `make_provider`, `KeyStore`, `PROVIDERS`, `CoachSettings`.
- Produces:
  - `CoachApi.__init__(..., keys: KeyStore | None = None, provider_factory=None)` (`provider_factory(settings, keys)` para testes; padrão `make_provider`).
  - `CoachApi.suggest(sid, base=None, mode="regras") -> dict`: com `mode="ia"` roda `suggest_for_session` como hoje e depois `ask`; o resultado guardado no cache usa as propostas escolhidas (`dataclasses.replace(result, proposals=outcome.proposals)`), então `save_suggestion` grava o que a tela mostrou. A resposta ganha `origin` (`"regras"|"ia"`), `ai_note` (str ou `null`) e `provider` (rótulo). `mode` desconhecido → 422.
  - `CoachApi.ai_status() -> dict`: `{"provider", "model", "timeout_s", "providers": [{"id","label","needs_key","has_key","available","privacy"}]}` — **nunca** a chave.
  - `CoachApi.put_ai_key(provider: str, key: str) -> dict` (chave vazia apaga; provedor desconhecido ou que não usa chave → 422; devolve `ai_status()`).
  - `CoachApi.test_ai() -> dict`: pede ao provedor ativo `{"ok": true}` num prompt mínimo e devolve `{"ok": True, "message": "..."}` ou `{"ok": False, "message": "<erro em português>"}` (200 nos dois casos; o erro é conteúdo, não falha de HTTP).
  - `put_settings`: aceita `ai_provider` (um dos três), `ai_model` (texto, pode ser vazio), `ai_timeout_s` (inteiro de 10 a 600).
  - Rotas: `GET /api/ai`, `PUT /api/ai/key` (corpo `{provider, key}`), `POST /api/ai/test`, e o `suggest` repassa `mode`.

- [ ] **Step 1: Write the failing tests** (`provider_factory` devolve um provedor falso; `KeyStore` com backend falso):
  - `test_suggest_ia_uses_ai_proposals_and_marks_origin`, `test_suggest_ia_falls_back_with_note_when_provider_fails`, `test_save_after_ia_writes_ai_changes_with_origin_ia` (o `.json` ao lado do `_Vn` tem `"origin": "ia"` e o `.svm` só tem as mudanças aceitas), `test_suggest_mode_unknown_is_422`.
  - `test_ai_status_never_contains_the_key` (grava `sk-segredo`, serializa a resposta e `get_settings()`, procura a chave), `test_put_ai_key_empty_deletes`, `test_put_ai_key_unknown_provider_is_422`, `test_key_not_in_settings_json` (o arquivo `settings.json` depois de salvar a chave e as configurações não contém a chave).
  - `test_test_ai_reports_error_as_message_not_http_error`, `test_put_settings_validates_ai_fields` (provedor fora da lista, timeout 5 e 601, modelo não texto → 422; modelo vazio aceito).
  - `test_server.py`: as três rotas novas existem; `PUT /api/ai/key` exige token e `Content-Type: application/json` como as outras escritas.
  - `test_web_assets.py::test_js_api_calls_match_server_routes` continua passando (a Tarefa 6 adiciona as chamadas).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/test_api.py tests/test_server.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.** `suggest` e `test_ai` demoram (dezenas de segundos no Claude CLI): rodam sem segurar `_write_lock`. O cache só é gravado ao final, dentro do lock, como hoje. O 500 nunca vaza detalhe interno.
- [ ] **Step 4: Run** the same command and the full suite — Expected: PASS.
- [ ] **Step 5: Commit** `feat: API de IA com modo ia, chaves no cofre e teste de conexão`.

---

### Task 6: Página — botão "Ajustes recomendados (IA)" e seção de IA nas Configurações

**Files:**
- Modify: `lmu_setup_coach/web/{index.html,strings.js,app.js,style.css}`, `tests/test_web_assets.py`

**Interfaces:**
- Consumes: as rotas da Tarefa 5.
- Produces: na barra superior, o botão `#btn-suggest-ai` ("Ajustes recomendados (IA)") ao lado de "Sugestões"; no painel de sugestões, uma etiqueta "Origem: regras" ou "Origem: IA (<provedor>)" e a nota `ai_note` quando existir; no diálogo de Configurações, a seção "IA" com: provedor (select), modelo (texto, vazio = padrão), tempo limite, chave (campo de senha **só de escrita**, com "chave salva ✓" quando `has_key`, e botão "Apagar chave"), botão "Testar conexão" e o aviso de privacidade do provedor escolhido (incluindo: no plano gratuito do Gemini os dados enviados podem ser usados pelo provedor; o app envia só estatísticas agregadas).

- [ ] **Step 1: Write the failing tests** (estruturais, como os da Tarefa 6 do Plano 4):
  - `test_ai_button_exists_and_uses_mode_ia` (`#btn-suggest-ai` no HTML; o JS chama `suggest` com `{ mode: "ia" }`; o clique **não** passa o evento como argumento — mesmo padrão do `() => runSuggest()`).
  - `test_ai_strings_exist_in_strings_js` (cada `data-t` novo existe em `T`).
  - `test_key_field_is_write_only` (o campo é `type="password"`, `autocomplete="off"`, e o JS nunca atribui `value` a ele a partir de uma resposta da API).
  - `test_ai_privacy_text_mentions_gemini_free_tier`.
  - `test_js_api_calls_match_server_routes` (já existente) passa com as chamadas novas a `/api/ai`, `/api/ai/key`, `/api/ai/test`.
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/test_web_assets.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** a página. O botão de IA mostra "Consultando a IA…" e fica desabilitado enquanto espera; erro de rede ou 4xx aparece no `toast` como hoje; `ai_note` aparece acima das propostas. Se a resposta vier com `origin: "regras"` e nota, a etiqueta e a nota deixam claro que são as regras.
- [ ] **Step 4: Run** `.venv/Scripts/pytest -q` — Expected: PASS.
- [ ] **Step 5: Verificação no navegador** (Browser pane, nunca a pasta real do LMU): subir `serve_ui.py` do scratchpad numa cópia da gravação de Watkins Glen com um **provedor falso** injetado (`provider_factory`), conferir: (a) botão de IA → propostas com "Origem: IA"; (b) provedor falso que erra → "Origem: regras" com a nota; (c) Salvar grava `_V2` só na pasta temporária com `origin: "ia"` no `.json`; (d) o campo da chave não mostra o valor depois de salvar; (e) console sem erros. Parar só o servidor que você iniciou.
- [ ] **Step 6: Commit** `feat: botão de IA e seção de IA nas configurações`.

---

### Task 7: Linha de comando, roteiro de verificação real e uma chamada de verdade

**Files:**
- Modify: `lmu_setup_coach/spike.py`, `tests/test_spike_cli.py`, `docs/spikes.md`

**Interfaces:**
- Produces: `suggest --ia` no CLI (usa o provedor das configurações, imprime `Origem: IA (<provedor>)` ou `Origem: regras — <nota>` e as propostas como hoje; `--save` grava com `origin="ia"` só se a origem for IA) e `ai-test` (equivale ao botão "Testar conexão"). `docs/spikes.md` ganha **Q9: chaves e modelos reais**, com o passo a passo para o piloto: instalar `pip install -e ".[ai]"`, salvar a chave pela janela, "Testar conexão" de cada provedor, anotar o modelo que funcionou e o limite do plano gratuito.

- [ ] **Step 1: Write the failing tests:** `test_cli_suggest_ia_prints_origin_and_falls_back` (provedor falso injetado por variável do módulo, como `_open_telemetry` no `record`), `test_cli_ai_test_reports_message`, `test_cli_suggest_ia_save_marks_origin` (o `.json` ao lado tem `"origin": "ia"`).
- [ ] **Step 2: Run** `.venv/Scripts/pytest tests/test_spike_cli.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** os comandos e o texto do roteiro.
- [ ] **Step 4: Run** `.venv/Scripts/pytest -q` — Expected: PASS (suíte inteira verde).
- [ ] **Step 5: Chamada real, uma vez** (usa a assinatura do Claude do piloto; custo de centavos): numa cópia da gravação de Watkins Glen em pasta temporária e com `setups_root` temporário, rodar `suggest --ia` com `ai_provider=claude_cli`; conferir que o `claude` respondeu, que a resposta passou pelo validador (ou caiu para as regras com a nota) e que nenhum arquivo foi criado fora da pasta temporária. Registrar a saída em `docs/spikes.md` (Q9, linha "Claude CLI"). DeepSeek e Gemini **não** são chamados: dependem da chave do piloto.
- [ ] **Step 6: Commit** `feat: suggest --ia, ai-test e roteiro de verificação real`.

---

## Self-Review

- **Spec coverage (seção 5.6):** `LLMProvider`, DeepSeek via `base_url`, Gemini, Claude CLI → T1/T3; resumo por curva + setup + faixas + intenções/sensações → T2; resposta JSON validada, 1 nova tentativa, regras como queda → T2/T4; chave no `keyring` → T1/T5; seleção do provedor nas Configurações e aviso do plano gratuito do Gemini → T5/T6; Claude CLI em pasta vazia, sem ferramentas, timeout configurável, mesmo validador → T3/T4; "confirmar modelos/preços/limites na hora" → T3 (constante única + `ai_model` livre) e T7 (Q9 com o piloto). Cada sugestão mostra curva/fase e o dado que a justifica → `corners`/`reason` da IA e `evidence` dos problemas (T2/T6).
- **Consistência de tipos:** `AdvisorOutcome`, `ProviderError`, `KeyStore`, `make_provider`, `ask`, `parse_response`, `build_request` têm a mesma assinatura em T1–T5; `origin` vale `"ia"` em `ChangeRecord` (já existente) e `"ia"|"regras"` na resposta da API.
- **Proporção:** 7 tarefas curtas; só o formato JSON de resposta está em código/texto, o resto são assinaturas e testes.
- **Limite honesto:** DeepSeek e Gemini só são exercitados com provedores falsos; o nome de modelo padrão e o limite gratuito dependem da conferência com a chave do piloto (Q9). O Claude CLI é o único chamado de verdade, uma vez, na T7.
