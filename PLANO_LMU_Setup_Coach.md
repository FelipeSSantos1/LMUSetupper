# LMU Setup Coach — Plano de Implementação

> Para o Claude Code: implemente fase por fase, na ordem. Antes de cada fase, confirme as "Questões a validar" dela com um spike curto. Não pule a Fase 0.

## 1. Objetivo

App para Windows que, enquanto o usuário treina um GT3 no Le Mans Ultimate (LMU):

1. Lê a telemetria (shared memory nativa) e o **setup atual** (REST local do jogo) a cada volta.
2. Analisa cada volta: toque do assoalho, sub/sobre-esterço por curva e fase, patinação na saída.
3. Mostra o resultado **por volta e por curva**, com minimapa da pista.
4. Deixa o usuário pedir ajustes por curva ("mais subesterço", "mais giro", "mais seguro") via checkboxes, ou clicar em **"Ajustes recomendados"** (LLM).
5. Gera um **novo arquivo de setup versionado** (`NomeDoSetup_V2`, `_V3`, ...) sem sobrescrever o original.

Fora de escopo (v1): aplicar o setup automaticamente dentro do jogo, multiplayer/corrida, carros que não sejam GT3.

## 2. O que já sabemos (do código do TinyPedal)

Verificado no repositório `TinyPedal/TinyPedal`:

- Shared memory nativa: arquivo mapeado `LMU_Data`, struct `LMUObjectOut` (módulo `thirdparty/pyLMUSharedMemory`, licença MIT). Exige *Enable Plugins = ON* em Settings > Gameplay.
- Telemetria por roda (`mWheels[4]`, ordem FL, FR, RL, RR): `mRideHeight` (m), `mSuspensionDeflection` (m), `mSuspForce` (N), `mLateralGroundVel` / `mLongitudinalGroundVel` (slip angle = atan(lat/long), igual ao TinyPedal), `mRotation`, `mStaticUndeflectedRadius` (cm), `mTireLoad`, `mGripFract`, `mCamber`, `mToe`, temperaturas e pressões.
- Por veículo: `mLocalAccel`, `mLocalVel`, `mLocalRot`, `mPos` (posição no mundo, base do minimapa), `mUnfilteredThrottle/Brake/Steering`, `mFrontRideHeight`, `mRearRideHeight`, `mFront3rdDeflection`, `mRear3rdDeflection`, `mFrontDownforce`, `mRearDownforce`, `mLapNumber`, `mLapInvalidated`, `mTC`, `mABS`, `mFrontAntiSway`, `mRearAntiSway`, `mRearBrakeBias`, `mTCSlip`, `mTCCut`.
- Distância na volta (`mLapDist`), `mIsPlayer`, `mInPits` vêm do bloco `scoring`.
- **Setup atual**: REST local `http://localhost:6397/rest/garage/getPlayerGarageData`. O TinyPedal converte o JSON em texto de setup em `tinypedal/process/garage.py` (`export_lmu_car_setup`, mapa `LMU_CARSETUP_MAP` com seções GENERAL, FRONTWING, REARWING, SUSPENSION etc., e chaves como `VM_FRONT_ANTISWAY`, `VM_FRONT_TOEIN`, `VM_FRONT_3RD_PACKERS`). **Reaproveitar esse mapa**, respeitando a licença GPLv3 do TinyPedal (ver seção 9).
- Protótipo já existente: `lmu_setup_coach.py` (leitura, detecção de curvas, bottoming, índice de balanço, regras simples). Serve de ponto de partida para a Fase 1.

## 3. Questões a validar (spikes) — nada abaixo está verificado

| # | Questão | Como validar |
|---|---------|--------------|
| Q1 | A que valor de `mRideHeight` o LMU considera o assoalho tocando? (o protótipo assume ≤ 2 mm) | Gravar uma sessão no jogo, plotar altura mínima x velocidade x posição, conferir com toques audíveis/visuais |
| Q2 | Qual o formato real do JSON de `getPlayerGarageData` e quais campos são os ajustes de ARB, molas, packers, alturas, toe, camber, asa, dampers, diferencial? | Dump do JSON com o carro na garagem, comparar com `LMU_CARSETUP_MAP` |
| Q3 | **Gravar setup: confirmado pelo usuário que é possível** (o app Coach Dave Academy faz isso). Falta só: o caminho exato, o formato do arquivo e se o jogo recarrega um arquivo novo sem reiniciar. **O usuário vai informar o caminho no Windows**; deixá-lo como configuração (`setups_dir`) com campo de seleção de pasta, sem fixar no código. | Com o caminho em mãos, salvar um setup no jogo, abrir o arquivo e comparar com o JSON da Q2; copiar e renomear para testar se aparece na garagem |
| Q4 | Existe endpoint REST para **escrever/carregar** setup (evitaria mexer em arquivo)? | Inspecionar as rotas `/rest/garage/...` (Swagger do jogo, se exposto) |
| Q5 | Quantos "cliques" cada ajuste tem e qual a faixa válida por carro (ex.: ARB 1–N)? | Vem do JSON (Q2) ou de uma tabela por carro |
| Q6 | A taxa real de atualização da shared memory e se o modo "copy" do `MMapControl` é estável a 100 Hz | Medir por 5 minutos |
| Q7 | Gemini: o plano gratuito atual, limites e se aceita o volume de prompt; DeepSeek: modelo e preço atuais | Consultar a documentação oficial na hora de implementar (preços e limites mudam) |

Se Q3/Q4 falharem (não dá para gravar setup), o fallback é **exportar o setup sugerido como texto/JSON** e o usuário digita as mudanças na garagem. Decidir isso no fim da Fase 0.

## 4. Arquitetura

Python 3.11+, GUI em **PySide6** (mesma stack do TinyPedal; gráficos de minimapa com `QPainter` ou pyqtgraph). Empacotar com PyInstaller.

```
lmu_setup_coach/
  app.py                      # entrada, janela principal
  core/
    shm_reader.py             # LMU_Data -> Sample (thread própria, 100 Hz)
    setup_client.py           # REST: ler setup atual (e escrever, se Q4)
    setup_model.py            # setup tipado + faixas válidas por parâmetro
    setup_store.py            # leitura/escrita de .svm, versionamento _V2/_V3
    lap_recorder.py           # segmenta voltas, valida, salva CSV/parquet
    track_map.py              # polilinha da pista (mPos), curvas, setores
    analysis.py               # bottoming, balanço, patinação, consistência
    rules.py                  # regras determinísticas de ajuste (fallback e base)
    advisor.py                # monta o pedido ao LLM e valida a resposta
    llm/
      base.py                 # interface LLMProvider
      deepseek.py             # API compatível com OpenAI
      gemini.py
  ui/
    main_window.py
    lap_list.py               # lista de voltas com veredito
    track_view.py             # minimapa clicável
    corner_panel.py           # checkboxes por curva
    setup_diff.py             # setup atual x proposto
    settings_dialog.py        # chaves de API, limites, idioma
  data/
    car_params/               # faixas e passos por carro (JSON)
  tests/
```

Princípio central: **o LLM nunca recebe telemetria bruta nem escreve o arquivo.** Ele recebe um resumo estatístico por curva e o setup atual, e devolve uma lista estruturada de mudanças. O código valida (faixa, passo, número máximo de mudanças) antes de aplicar.

## 5. Modelo de dados

- `Sample`: um tick de telemetria (campos do protótipo + `pos_x`, `pos_z`, `sector`).
- `LapRecord`: número da volta, tempo, válida?, `setup_id` (hash do setup ativo na volta), amostras.
- `CornerStats` (por volta x curva x fase entrada/meio/saída): velocidade mínima, índice de balanço (+ sub, − sobre), patinação traseira, altura mínima F/R, nº de toques, g lateral máximo.
- `SetupSnapshot`: dict `seção -> parâmetro -> valor` + metadados (carro, pista, nome base, versão).
- `UserIntent`: por curva, um de {`mais_subesterco`, `menos_subesterco`, `mais_giro`, `mais_seguro`, `nenhum`} + fase opcional. Obs.: "mais giro" = menos subesterço/mais rotação na entrada ou meio; documentar o mapeamento no código para não ficar ambíguo.
- `ProposedChange`: parâmetro, valor atual, valor novo, motivo, curva(s) afetada(s), origem (`regra` ou `llm`).

Persistência: pasta `%APPDATA%\LMUSetupCoach\sessions\<data>_<pista>_<carro>\` com `laps/*.parquet` (ou CSV), `setups/*.json`, `session.json`.

## 6. Versionamento do setup (requisito do usuário)

- Nome base = nome do setup atual sem sufixo. Ex.: `Monza_Quali` -> `Monza_Quali_V2`.
- Se `_V2` já existe na pasta, usar `_V3`, depois `_V4`, etc. (procurar o maior sufixo `_V<n>` existente do mesmo nome base e somar 1).
- Se o setup atual já é `X_V3`, o novo é `X_V4` (não `X_V3_V2`).
- Nunca sobrescrever arquivo existente. Gravar também um `.json` ao lado com o diff e a justificativa.
- Testes unitários obrigatórios para essas regras de nome.

## 7. Fluxo na interface

1. **Conexão**: indicador "LMU conectado / carro na pista / setup lido".
2. **Lista de voltas** (esquerda): `Volta 3 · 1:48.2 · ⚠ toca assoalho na C5 · subesterço na C7`. Veredito automático por volta, com cor (ok / atenção / problema).
3. **Minimapa** (centro): traçado desenhado a partir de `mPos` da melhor volta válida, curvas numeradas e clicáveis, colorido por balanço ou por altura mínima. Resolve o problema de "nem todo mundo sabe qual é a curva 5".
4. **Painel da curva** (direita), ao clicar numa curva: métricas da volta selecionada e checkboxes de intenção por fase (entrada/meio/saída): mais subesterço, menos subesterço, mais giro, mais seguro.
5. **Botões**:
   - `Gerar setup (regras)`: usa só `rules.py` + as intenções marcadas. Funciona sem internet nem chave.
   - `Ajustes recomendados (IA)`: envia o resumo ao LLM (precisa de chave).
6. **Diff do setup**: tabela atual x proposto com motivo de cada mudança; o usuário desmarca o que não quer.
7. `Salvar como _Vn`: grava o novo setup (Q3/Q4) ou exporta texto (fallback).
8. **Configurações**: provedor (DeepSeek ou Gemini), campo de chave de API (armazenar no Windows Credential Manager via `keyring`, nunca em texto puro nem em log), limites ajustáveis (limite de toque, zona neutra, nº máximo de mudanças por iteração).

## 8. Integração com IA

- Interface `LLMProvider.suggest(summary, setup, intents) -> list[ProposedChange]`.
- **DeepSeek**: API compatível com o formato OpenAI (usar o SDK `openai` com `base_url` do DeepSeek). **Gemini**: SDK `google-genai`. Confirmar modelos, preços e limites do plano gratuito na documentação oficial na hora (Q7).
- Aviso na tela: no plano gratuito do Gemini os dados enviados podem ser usados pelo provedor; o app envia só estatísticas agregadas (sem nome de usuário, sem arquivos), mas o usuário deve saber.
- **Prompt**: papel (engenheiro de pista GT3 no LMU), setup atual com faixas/passos válidos, resumo por curva das últimas N voltas com o mesmo setup, intenções do usuário, regras duras (no máximo 3 mudanças, 1 ou 2 cliques cada, uma prioridade por vez: assoalho > balanço > ritmo), e **saída em JSON com schema fixo**.
- **Validação da resposta**: rejeitar parâmetro desconhecido, valor fora da faixa, passo inválido, mais de N mudanças, ou mudança que contradiga uma intenção explícita. Em caso de falha: uma nova tentativa com a mensagem de erro, depois cair para as regras determinísticas.
- Temperatura baixa. Guardar prompt e resposta em log local para depuração (sem a chave).
- Não enviar telemetria de voltas com setups diferentes misturadas: agrupar por `setup_id`.

## 9. Licenças

TinyPedal é GPLv3. Se o app copiar código dele (ex.: `garage.py`), o app inteiro passa a ser GPLv3 e precisa de aviso e código aberto. `pyLMUSharedMemory` é MIT (sem restrição). Decidir cedo: ou o projeto é GPLv3, ou reescreve-se o mapeamento do setup do zero a partir do JSON real (Q2).

## 10. Fases e tarefas

### Fase 0 — Spikes (1 sessão)
- [ ] Rodar o protótipo no jogo; validar Q1 e Q6.
- [ ] Dump do JSON de setup (Q2) e mapa parâmetro -> campo.
- [ ] Pedir ao usuário o caminho dos setups no Windows (Q3), abrir um arquivo de setup do Corvette e comparar com o JSON; testar se uma cópia renomeada/editada aparece na garagem sem reiniciar.
- [ ] Gravar os textos de `mVehicleName`/`mVehicleModel`/`mTrackName` com o Corvette em uso.
- [ ] Procurar endpoint de escrita (Q4), só como alternativa ao arquivo.
- [ ] Decisão provável: gravar arquivo no `setups_dir`; exportar texto fica como fallback.
- Entregável: `docs/spikes.md` com os achados e a decisão.

### Fase 1 — Núcleo sem interface
- [ ] `shm_reader`, `lap_recorder`, `track_map` (polilinha + curvas), `analysis`.
- [ ] `setup_client` + `setup_model` com faixas válidas.
- [ ] Associar cada volta ao `setup_id` ativo; detectar quando o setup mudou entre voltas.
- [ ] Testes com telemetria gravada (reprodução de CSV/parquet) e gerador sintético.

### Fase 2 — Regras e versionamento
- [ ] `rules.py`: tabela fase x sinal x classe de velocidade -> mudanças candidatas, com prioridade e limite de passos.
- [ ] `setup_store`: leitura/escrita, versionamento `_Vn`, diff.
- [ ] Testes das regras de nome e do round-trip leitura -> escrita -> leitura.

### Fase 3 — Interface
- [ ] Janela principal, lista de voltas com veredito, minimapa, painel da curva com checkboxes, diff do setup.
- [ ] Botão `Gerar setup (regras)` ponta a ponta.

### Fase 4 — IA
- [ ] `LLMProvider`, DeepSeek e Gemini, diálogo de chaves com `keyring`.
- [ ] Prompt, schema JSON, validação, fallback para regras.
- [ ] Botão `Ajustes recomendados (IA)`; mostrar o motivo de cada mudança.

### Fase 5 — Acabamento
- [ ] Empacotar com PyInstaller; instruções de instalação.
- [ ] Comparação entre versões: "V2 vs V1" com as métricas das voltas de cada uma, para o usuário ver se melhorou.
- [ ] Limite de custo/uso da API e mensagens de erro claras.

## 11. Riscos e decisões em aberto

- **Gravar o setup** em arquivo é viável (confirmado pelo usuário), mas o formato exato e o recarregamento no jogo ainda precisam de teste (Q3); o fallback é exportação manual.
- **Limite de altura**: se Q1 mostrar que o jogo não reporta toque pela altura, usar força de suspensão e 3º elemento (`mFront3rdDeflection`) como indicador.
- **Índice de balanço** compara deriva frente x traseira; carros reais têm uma folga natural, por isso a zona neutra deve ser calibrada por carro com voltas boas do próprio usuário.
- **Causalidade**: o usuário muda pneus, combustível e clima entre voltas; o app deve só comparar voltas com condições parecidas (pressão, temperatura de pista, combustível) e avisar quando não der.
- **Uma mudança por vez**: o LLM tende a propor várias; o validador limita a 3 e a UI mostra isso como regra do app.
- **Segurança**: a chave de API só no `keyring`; nada de chave em logs, CSV ou commit.
- **Carro principal do usuário: Corvette (GT3).** Priorizar as faixas e passos de parâmetros do Corvette em `data/car_params/`; outros carros ficam para depois.
- **Detecção do carro e da pista:** a shared memory expõe `mVehicleName`, `mVehicleModel`, `mVehicleClass` e `mTrackName`. O app deve usá-los para escolher o arquivo de faixas do carro e a subpasta de setups da pista, e avisar se o carro não for suportado. Validar os valores exatos desses textos para o Corvette na Fase 0.
