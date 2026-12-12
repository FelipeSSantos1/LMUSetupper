# Chat com a IA — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um painel Chat na janela em que o Felipe conversa com a IA sobre a sessão aberta e confirma, com um clique, as ações que ela propõe (marcar sensação, mudar um ajuste).

**Architecture:** A conversa é texto livre mais um bloco opcional ```` ```acoes ```` com JSON. O app lê o bloco, confere cada ação sozinha com as regras que já existem (`advisor`/`rules.validate`/`feelings`) e entrega cartões à página; só o clique aplica. O contexto é refeito a cada pergunta (provedores sem memória). Conversa e arquivo ficam em `session_dir`, gravação atômica.

**Tech Stack:** Python 3.12 (biblioteca padrão + o que o projeto já usa), pytest, JS puro + CSS na janela pywebview. Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-12-chat-ia-design.md` (lido junto com este plano).

## Global Constraints

- Interface em português; termos **understeer** e **oversteer** em inglês. Todo texto visível em `web/strings.js`.
- Chaves de API só no Credential Manager; nunca em log, arquivo, resposta da API ou erro.
- O provedor nunca grava arquivo e nunca recebe telemetria bruta, caminhos de arquivo, nome de usuário ou o nome de pastas do PC.
- Testes e conferências nunca tocam `C:\Program Files (x86)\Steam\...\Settings` nem `%APPDATA%\LMUSetupCoach`; usam `tmp_path` e um provedor falso, **sem rede e sem chamar IA de verdade**.
- Servidor só em `127.0.0.1`; PUT, POST e DELETE exigem `X-Coach-Token` e `Content-Type` JSON.
- Mudança de setup só vira arquivo por `save_suggestion` (botão "Salvar como nova versão (_Vn)"), nunca sobrescreve.
- Histórico enviado ao provedor: **últimas 20 mensagens**. Texto da pergunta: **até 4000 caracteres**. No máximo **6 ações** lidas por resposta. Mudanças vindas do chat: no máximo `max_changes` (3).
- Verificações: `pytest` completo verde por tarefa; `node --check lmu_setup_coach/web/app.js` (PATH: `export PATH="$PATH:/c/Program Files/nodejs"`); página conferida no navegador interno contra uma **cópia** da sessão do Felipe em pasta temporária.
- Commits terminam com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Resposta sem bloco, ou com bloco quebrado** (JSON inválido, cerca sem fechar, `actions` que não é lista): a resposta aparece como texto; no caso quebrado, com aviso "não consegui ler as ações"; nunca erro 500. (Task 2)
2. **Uma ação ruim entre ações boas** (volta inexistente, parâmetro fora do catálogo, delta 0, mais de 6 ações): só ela é recusada, com motivo; as outras seguem. (Task 2)
3. **Clique duplo em Confirmar** e **Confirmar numa ação já confirmada ou recusada**: aplicar uma vez só, sem erro 500 e sem sensação ou mudança duplicada. (Task 4)
4. **Enviar com outra resposta em andamento**, ou **Nova conversa durante a resposta**: aviso 409, nada se perde. (Task 4)
5. **Falha do provedor** (sem chave, tempo esgotado, resposta vazia): a pergunta fica guardada, a linha de erro não contém chave nem caminho, e "Tentar de novo" não duplica a pergunta. (Task 4)
6. **Id de conversa guardada com `..`, barras ou inexistente**: 404, nunca lê nem apaga fora de `chat_archive`. (Task 1)

---

## File Structure

- `lmu_setup_coach/core/chat.py` (novo): conversa atual e conversas guardadas em disco.
- `lmu_setup_coach/core/chat_actions.py` (novo): separar texto e bloco de ações; conferir cada ação.
- `lmu_setup_coach/core/chat_prompt.py` (novo): prompt do sistema, contexto e pedido ao provedor.
- `lmu_setup_coach/core/advisor.py` (alterar): extrair `build_proposals` de `parse_response`; `_corner_summary` passa a aceitar `(laps, zone)`.
- `lmu_setup_coach/core/setup_store.py` (alterar): `ChangeRecord.origin` aceita `"chat"`.
- `lmu_setup_coach/api.py`, `lmu_setup_coach/server.py` (alterar): métodos e rotas do chat, `do_DELETE`.
- `lmu_setup_coach/web/{index.html,app.js,strings.js,style.css}` (alterar): painel Chat.
- `docs/spikes.md`, `README.md` (alterar): roteiro Q13 e uma linha de uso.
- Testes: `tests/core/test_chat.py`, `tests/core/test_chat_actions.py`, `tests/core/test_chat_prompt.py` (novos); `tests/test_api.py`, `tests/test_server.py`, `tests/test_web_assets.py` (alterar).

---

### Task 1: Conversa em disco

**Files:**
- Create: `lmu_setup_coach/core/chat.py`
- Test: `tests/core/test_chat.py`

**Interfaces:**
- Produces:
  - `@dataclass ChatAction`: `id: str`, `kind: Literal["feeling","change"]`, `args: dict`, `status: Literal["pendente","confirmada","recusada"]`, `error: str | None = None`.
  - `@dataclass ChatMessage`: `id: str`, `role: Literal["user","assistant","error"]`, `text: str`, `ts: str` (ISO), `actions: list[ChatAction] = []`.
  - `load_chat(session_dir: Path) -> list[ChatMessage]` (arquivo ausente = `[]`).
  - `append_message(session_dir: Path, msg: ChatMessage) -> None`; `drop_last_error(session_dir: Path) -> bool` (remove a última mensagem se for `error`).
  - `update_action(session_dir: Path, message_id: str, action_id: str, status: str, error: str | None = None) -> ChatAction` (`LookupError` se não achar).
  - `new_message_id() -> str` (curto, único).
  - `archive_current(session_dir: Path) -> str | None` (move `chat.json` para `chat_archive/chat_<AAAAMMDD_HHMMSS>.json`, sufixo `_2`, `_3`… se o nome existir; devolve o id sem `.json`; `None` se a conversa estiver vazia).
  - `list_archive(session_dir) -> list[dict]` (`{"id","started","count"}`, mais recente primeiro), `read_archive(session_dir, archive_id) -> list[ChatMessage]`, `delete_archive(session_dir, archive_id) -> None`. `archive_id` fora do padrão `^chat_\d{8}_\d{6}(_\d+)?$` ou inexistente → `LookupError`.
  - `history_for_prompt(messages: list[ChatMessage], limit: int = 20) -> list[dict]` (`{"role","text"}` só de `user` e `assistant`, as últimas `limit`).
- Consumes: `core.atomic.atomic_write_text`.

- [ ] **Step 1: Write the failing tests** em `tests/core/test_chat.py`: `test_missing_chat_is_empty`; `test_append_and_reload_keeps_actions` (uma mensagem do assistente com 2 ações sobrevive ao recarregar, com os mesmos campos); `test_update_action_changes_only_that_action` e `test_update_unknown_action_raises_lookup`; `test_drop_last_error_only_removes_an_error_message`; `test_archive_moves_the_conversation_and_clears_the_current` (depois, `load_chat == []` e `list_archive` tem 1 item com `count == n`); `test_archive_of_empty_chat_returns_none`; `test_two_archives_in_the_same_second_get_distinct_ids`; `test_archive_ids_are_validated` (`"../x"`, `"chat_1"`, `"chat_20260101_000000/../../session"` e um id válido que não existe → `LookupError` em `read_archive` e `delete_archive`; um arquivo `session.json` ao lado continua existindo); `test_delete_archive_removes_only_that_file`; `test_history_keeps_last_20_and_skips_errors`.
- [ ] **Step 2: Run** `pytest tests/core/test_chat.py -v`. Expected: FAIL (módulo não existe).
- [ ] **Step 3: Implement** as funções acima em `core/chat.py`. Um único JSON `{"messages": [...]}`; ler com tentativas curtas em `PermissionError`, como `feelings._read_json`; gravar com `atomic_write_text`.
- [ ] **Step 4: Run** `pytest tests/core/test_chat.py -v` e depois `pytest -q`. Expected: tudo passa.
- [ ] **Step 5: Commit** `feat: conversa do chat em disco, com arquivo de conversas guardadas`.

---

### Task 2: Ler e conferir as ações

**Files:**
- Create: `lmu_setup_coach/core/chat_actions.py`
- Modify: `lmu_setup_coach/core/advisor.py`, `lmu_setup_coach/core/setup_store.py`
- Test: `tests/core/test_chat_actions.py`, `tests/core/test_advisor.py`

**Interfaces:**
- Produces (advisor): `build_proposals(items: list, result: SuggestResult, settings: CoachSettings, origin: Literal["ia","chat"] = "ia") -> tuple[list[Proposal], list[str]]` — exatamente o corpo de `parse_response` depois de achar a lista `changes`; `parse_response` passa a chamá-la com `origin="ia"` (comportamento e mensagens de erro inalterados). `ChangeRecord.origin` aceita `"chat"`.
- Produces (chat_actions):
  - `MAX_ACTIONS = 6`.
  - `split_reply(text: str) -> tuple[str, list | None, str | None]`: `(resposta sem o bloco, lista crua de ações ou None, nota)`. Sem bloco: `(texto, None, None)`. Bloco ilegível: `(texto sem o bloco, None, "não consegui ler as ações")`. Mais de `MAX_ACTIONS`: lê só as primeiras e a nota diz quantas foram ignoradas.
  - `check_feeling(raw: dict, *, corners: set[int], valid_laps: set[int], open_lap: int | None) -> dict`: devolve `{"lap","corner","phase","feeling"}` ou levanta `ValueError` com motivo em português. `lap` ausente → `open_lap` se estiver em `valid_laps`, senão a maior volta de `valid_laps`; sem nenhuma, `ValueError`. Usa `feelings.PHASES`, `ZEBRA`, `FEELINGS`, `ZEBRA_FEELINGS`.
  - `check_change(raw: dict, result: SuggestResult, settings: CoachSettings) -> Proposal`: `build_proposals([raw], ..., origin="chat")`; erro → `ValueError(errors[0])`.
- Consumes: `advisor.ALLOWED_DELTAS`, `rules.validate`, `feelings.*`.

- [ ] **Step 1: Write the failing tests.** `test_advisor.py`: o teste existente de `parse_response` continua passando sem mudança; `test_build_proposals_marks_origin_chat` (mesma entrada válida, `origin="chat"` → todo `ChangeRecord.origin == "chat"`). `test_chat_actions.py`: `test_no_block_is_plain_text`; `test_block_is_split_from_the_answer` (texto antes e depois; `acoes` com `{"actions":[...]}` → lista de 2); `test_broken_json_block_keeps_text_and_notes` (cerca sem fechar, JSON inválido, `actions` que é objeto, `actions` ausente → nota `"não consegui ler as ações"`, nunca exceção); `test_more_than_six_actions_are_capped`; `test_feeling_defaults_to_open_lap_then_last_valid` e `test_feeling_rejects_bad_input` (curva inexistente, fase `"meio"` com `"instavel"`, zebra com `"understeer"`, volta fora de `valid_laps`, `feeling` não-string); `test_change_valid_uses_the_same_rules` (usa a fixture `env` de `tests/core/test_suggest.py` para obter um `SuggestResult`: delta válido passa; `delta: 0`, `param` fora do catálogo, `front_ride` sozinho descendo e uma mudança contra uma sensação do Felipe levantam `ValueError`).
- [ ] **Step 2: Run** `pytest tests/core/test_chat_actions.py tests/core/test_advisor.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Extrair `build_proposals` sem mudar o texto das mensagens; `split_reply` procura a primeira cerca ```` ```acoes ```` ou ```` ```json ```` cujo conteúdo tenha a chave `actions` (reaproveite `advisor._extract_json`); as funções de conferência em `chat_actions.py` como acima.
- [ ] **Step 4: Run** `pytest -q`. Expected: tudo passa.
- [ ] **Step 5: Commit** `feat: leitura e conferência das ações do chat`.

---

### Task 3: Prompt e contexto do chat

**Files:**
- Create: `lmu_setup_coach/core/chat_prompt.py`
- Modify: `lmu_setup_coach/core/advisor.py`
- Test: `tests/core/test_chat_prompt.py`

**Interfaces:**
- Produces:
  - `CHAT_SYSTEM_PROMPT: str` — engenheiro de pista de GT3; responde em português, curto, e diz "não sei" quando o contexto não mostra; nunca contraria uma sensação marcada; descreve o bloco ```` ```acoes ```` (formato do design, seção 6, com `kind` `feeling` e `change`); só usa ids do `catalog`; manda a mesma prioridade do prompt das sugestões (assoalho, zebra instável, balanço, tração) e a regra da altura em par; diz que ações são sempre opcionais.
  - `chat_context(session_dir: Path, app_dir: Path, settings: CoachSettings, open_lap: int | None) -> tuple[dict, SuggestResult | None]`: tenta `suggest_for_session`; sucesso → `advisor.build_request(result, settings)` mais `session_laps` (`[{"lap","lap_time","valid","setup_label"}]` de `session_overview`), `open_lap` e `feelings_by_lap` (`{"<volta>": {"C7": {"meio": "oversteer"}}}`); `ValueError` (setup sem arquivo) → contexto reduzido com `car`, `track`, `zone`, `corners` (via `_corner_summary(laps, zone)`), `session_laps`, `open_lap`, `feelings_by_lap`, `catalog: []` e `"setup_note": "setup não identificado: não proponha mudanças de setup"`, e `None` no lugar do resultado.
  - `build_chat_prompt(context: dict, history: list[dict], question: str) -> str`: JSON `{"context","history","question"}` (`ensure_ascii=False`).
- Consumes: `advisor.build_request`, `suggest.suggest_for_session`, `session_view.session_overview`, `chat.history_for_prompt`.
- Alteração em `advisor._corner_summary`: assinatura `(laps: list[LapAnalysis], zone: NeutralZone)`; `build_request` passa `result.laps, result.zone`; saída idêntica à de hoje.

- [ ] **Step 1: Write the failing tests.** `test_chat_context_full_has_catalog_and_laps` (fixture `env`: `catalog` não vazio, `session_laps` com os números das voltas, `open_lap` repassado, `feelings_by_lap` reflete um `set_feeling` feito antes); `test_chat_context_without_setup_file_is_reduced` (apagar o `.svm` base da pasta de setups → resultado `None`, `catalog == []`, `corners` presente, `setup_note` presente); `test_context_never_leaks_paths_or_user_names` (serializa o contexto e o prompt inteiros e confirma que não há `str(tmp_path)`, `"Users"`, `".svm"`, `"AppData"`, `"\\\\"`); `test_corner_summary_output_is_unchanged` (o teste existente de `build_request` continua verde); `test_prompt_mentions_the_actions_block_and_forbids_inventing_ids` (`"```acoes"` e `"catalog"` em `CHAT_SYSTEM_PROMPT`); `test_build_chat_prompt_keeps_history_order_and_question`.
- [ ] **Step 2: Run** `pytest tests/core/test_chat_prompt.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** como acima; reaproveite o texto de prioridades do `SYSTEM_PROMPT` das sugestões em vez de reescrevê-lo (extraia a parte comum para uma constante em `advisor.py` se for preciso).
- [ ] **Step 4: Run** `pytest -q`. Expected: tudo passa.
- [ ] **Step 5: Commit** `feat: prompt e contexto do chat`.

---

### Task 4: API e rotas

**Files:**
- Modify: `lmu_setup_coach/api.py`, `lmu_setup_coach/server.py`
- Test: `tests/test_api.py`, `tests/test_server.py`

**Interfaces:**
- Produces (`CoachApi`):
  - `chat(sid) -> dict`: `{"messages": [...], "archived": [{"id","started","count"}], "busy": bool}`; cada mensagem em dict (`id`, `role`, `text`, `ts`, `actions` com `id`, `kind`, `args`, `status`, `error`).
  - `chat_send(sid, text: str, lap: int | None = None, retry: bool = False) -> dict`: valida (`text` string não vazia após `strip`, até 4000 caracteres, senão 422); `retry=True` remove a última mensagem `error` e reenvia a última pergunta sem duplicá-la (sem erro para repetir → 422); pergunta já em andamento na sessão → `ApiError(409)`; guarda a pergunta, monta o contexto, chama `provider.complete(CHAT_SYSTEM_PROMPT, prompt)` **fora do `_write_lock`**; em falha do provedor guarda uma mensagem `error` (texto do `ProviderError` ou `"A IA não respondeu."`, sem chave nem caminho) e devolve o mesmo formato com `"error": <texto>`; em sucesso separa texto e ações (`split_reply`), confere cada ação (`check_feeling`/`check_change`), guarda a resposta com ações `pendente` ou `recusada` (`error` com o motivo) e devolve `{"messages": [os dois novos], "note": str | None}`.
  - `chat_apply(sid, message_id, action_id) -> dict`: ação `feeling` → `set_feeling` (mesmas validações da rota de sensações); ação `change` → junta a mudança ao conjunto do chat da sessão (um `SuggestResult` guardado em `self._suggestions` com a identidade `self._chat_suggestions[sid]`; criado na primeira confirmação a partir do resultado do contexto, com `proposals` = as confirmadas) e devolve `{"action": {...}, "suggestion": <mesmo dict de api.suggest>}`; o limite `max_changes` e `validate` valem para o conjunto todo (excesso → `ApiError(422)`, ação fica `pendente`); ação já `confirmada` → 200 sem repetir efeito; `recusada` → 409; id desconhecido → 404. Para devolver o payload da sugestão, extrair de `suggest` o trecho que monta o dict para `_suggestion_payload(r, settings, suggestion_id, origin, ai_note, provider_label)` (comportamento de `suggest` inalterado).
  - `chat_new(sid) -> dict` (409 se houver resposta em andamento; chama `archive_current`; devolve o mesmo formato de `chat`); `chat_archive(sid, archive_id) -> dict` (`{"id","messages"}`); `chat_archive_delete(sid, archive_id) -> dict` (devolve `chat`). Id inválido → 404.
- Produces (servidor): rotas `GET /api/sessions/<sid>/chat`, `POST .../chat` (`text`, `lap` opcional, `retry` opcional), `POST .../chat/actions/<message_id>/<action_id>/apply`, `POST .../chat/new`, `GET .../chat/archive/<id>`, `DELETE .../chat/archive/<id>`; `do_DELETE` com as mesmas exigências de token e `Content-Type` de PUT e POST. Resposta do `POST .../chat` tem o prazo longo do provedor (`ai_timeout_s`); o corpo do pedido continua limitado a `MAX_BODY`.
- Consumes: Tasks 1–3, `provider_factory`, `KeyStore`.

- [ ] **Step 1: Write the failing tests** (`tests/test_api.py`, provedor falso via `provider_factory` como o fixture `ai` já faz; um `FakeChatProvider` cujo `complete` devolve o texto configurado e guarda `system`/`user` recebidos): `test_chat_send_answers_and_stores_both_messages`; `test_chat_send_parses_actions_into_pending_cards` (resposta com uma sensação e uma mudança válidas → 2 ações `pendente`); `test_one_bad_action_does_not_drop_the_others` (volta inexistente → `recusada` com motivo; a outra `pendente`); `test_broken_actions_block_returns_text_and_note`; `test_chat_send_rejects_empty_and_too_long_text` (422); `test_provider_failure_stores_error_and_retry_does_not_duplicate_the_question` (`retry=True` depois de trocar o provedor para um que responde → 1 mensagem `user` só); `test_error_text_never_contains_the_key_or_paths`; `test_send_while_busy_is_409_and_new_chat_while_busy_is_409` (provedor que bloqueia numa `threading.Event`, segunda chamada em outra thread); `test_apply_feeling_marks_the_lap_and_is_idempotent` (duas chamadas → uma sensação, mesma resposta; `load_feelings` confere); `test_apply_change_adds_to_the_chat_suggestion_and_saves_a_version` (confirma a mudança, usa `save_suggestion` do `id` devolvido, `_V…svm` novo aparece em `_versions(api)` com o `Notes`/JSON mostrando `origin` `"chat"`); `test_apply_beyond_max_changes_is_422_and_stays_pending`; `test_apply_refused_action_is_409_and_unknown_is_404`; `test_chat_new_archives_and_starts_clean_for_the_ai` (a próxima chamada ao provedor tem `history == []`); `test_archive_read_and_delete_and_bad_ids_are_404`; `test_chat_context_sent_to_the_provider_has_no_paths` (inspeciona o `user` recebido). `tests/test_server.py`: `test_chat_routes_require_token_and_json_for_post_and_delete` e `test_delete_route_removes_the_archive`.
- [ ] **Step 2: Run** `pytest tests/test_api.py tests/test_server.py -v -k chat`. Expected: FAIL.
- [ ] **Step 3: Implement** na ordem: `do_DELETE` e rotas; `_suggestion_payload`; trava por sessão (`dict[str, threading.Lock]` protegido por `_write_lock`, adquirida com `acquire(blocking=False)`); métodos acima. Uma pergunta por sessão de cada vez; o provedor é chamado sem segurar `_write_lock`.
- [ ] **Step 4: Run** `pytest -q`. Expected: tudo passa.
- [ ] **Step 5: Commit** `feat: API e rotas do chat`.

---

### Task 5: Painel Chat na página

**Files:**
- Modify: `lmu_setup_coach/web/index.html`, `app.js`, `strings.js`, `style.css`
- Test: `tests/test_web_assets.py`

**Interfaces:**
- Consumes: as rotas da Task 4; `api()`, `guarded()`, `toast()`, `h()`, `setFeeling()` (apenas o padrão), `state.sessionId`, `state.detail`, `renderSuggestions()`.
- Produces (página): `<section id="chat" hidden>` dentro de `#right`, depois de `#suggestions` e antes de `<details id="versions">`; em `app.js`: `loadChat()`, `renderChat()`, `sendChat(retry = false)`, `applyAction(messageId, actionId)`, `newChat()`, `openArchived(id)`, `deleteArchived(id)`, `setupChat()` (chamada em `init`); `state.chat = {messages, archived, busy, startedAt, viewing}`.
- Comportamento: o painel aparece quando há sessão aberta e recarrega ao trocar de sessão. **Enviar** manda `{text, lap}` com a volta aberta na tela (`state.detail?.lap`, ausente na volta virtual); ao enviar, a pergunta aparece de imediato e logo abaixo o **indicador de carregando**: círculo girando (CSS, sem imagem) + "pensando… N s" com o contador de segundos atualizado a cada segundo; `Enviar` e a caixa ficam desabilitados e o botão **Nova conversa** também; ao chegar a resposta o indicador some e a resposta aparece no lugar; em erro vira a linha de erro com **Tentar de novo** (`retry`). Cartão de sensação ("Marcar C7 meio como oversteer na volta 26") e de mudança (o mesmo texto de `proposalItem`: valor antigo → novo e cliques com sinal); **Confirmar** chama `chat_apply`; sensação confirmada atualiza `state.detail` e o mapa (como `setFeeling`); mudança confirmada atualiza `state.suggestion` com o `suggestion` devolvido e chama `renderSuggestions()`; cartão `recusada` aparece cinza, sem botão, com o motivo. **Nova conversa** pede `confirm()` com o texto do design. **Conversas anteriores** é um `<details>` com a lista (data e número de mensagens), leitura só dentro do painel (com **Voltar à conversa atual**) e **Apagar de vez** com `confirm()`. Aviso fixo sob a caixa: "O que você escreve vai ao provedor escolhido." `prefers-reduced-motion`: o círculo para de girar e fica só o texto com os segundos.

- [ ] **Step 1: Write the failing tests** em `tests/test_web_assets.py` (no estilo dos testes atuais, procurando texto nos arquivos): `test_chat_panel_exists_between_suggestions_and_versions` (ids na ordem em `index.html`); `test_chat_strings_exist` (`chatTitle`, `chatPlaceholder`, `chatSend`, `chatThinking(n)` com `"pensando…"`, `chatRetry`, `chatNew`, `chatNewConfirm`, `chatArchived`, `chatDeleteForever`, `chatDeleteConfirm`, `chatPrivacy`, `chatConfirm`, `chatRefused`); `test_chat_loading_indicator_is_wired` (em `app.js`: `state.chat.startedAt`, `setInterval` que atualiza o contador e `clearInterval` ao responder ou falhar; em `style.css`: classe do círculo com `@keyframes` e `prefers-reduced-motion`); `test_chat_send_disables_send_and_new_while_busy`; `test_chat_sends_open_lap_and_never_for_virtual`; `test_chat_cards_use_apply_endpoint_and_refresh_suggestions`; `test_chat_makes_no_external_requests` (nenhum `http://`/`https://` novo nos arquivos); `node --check` passando como os testes de JS atuais.
- [ ] **Step 2: Run** `pytest tests/test_web_assets.py -v -k chat`. Expected: FAIL.
- [ ] **Step 3: Implement** o painel seguindo os padrões de `renderSuggestions`/`proposalItem`/`feelButtons`; todo texto em `strings.js`.
- [ ] **Step 4: Run** `pytest -q` e `node --check lmu_setup_coach/web/app.js`; depois conferir no navegador interno com `serve_real.py` sobre a cópia da sessão e um provedor falso (resposta com uma sensação, uma mudança e uma ação recusada; atraso de 4 s para ver o indicador; erro e "Tentar de novo"; Nova conversa; conversa guardada e apagar). Expected: indicador gira e conta os segundos, some ao chegar a resposta; cartões e Confirmar funcionam; sensação aparece no mapa; mudança aparece em Sugestões. Reset do viewport e servidor temporário parado pelo pid.
- [ ] **Step 5: Commit** `feat: painel Chat na janela`.

---

### Task 6: Roteiro, README e revisão final

**Files:**
- Modify: `docs/spikes.md` (seção **Q13**), `README.md`
- Test: nenhum novo (a suíte completa e a revisão cobrem)

- [ ] **Step 1: Write** em `docs/spikes.md` a seção **Q13 — conversa real com a IA**: abrir o `.exe`, abrir uma sessão, perguntar "por que o app sugeriu o que sugeriu?", pedir "marca a C7 meio como oversteer", confirmar uma mudança e salvar o `_Vn`; conferir que o `_Vn.json` tem `origin: "chat"`, que **Nova conversa** guarda a anterior e que o indicador de carregando aparece. Duas linhas no `README.md` apontando para o chat e para a Q13.
- [ ] **Step 2: Run** `pytest -q` e `node --check`. Expected: tudo verde.
- [ ] **Step 3: Commit** `docs: roteiro Q13 e README do chat`.
- [ ] **Step 4: Revisão final da branch** (`feat/chat-ia`) por um revisor novo, com o Review Focus acima; corrigir os achados importantes uma vez, cada um com teste que falhava antes.
