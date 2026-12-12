# LMU Setup Coach — Design

Data: 2026-12-11 · Autor: Felipe S. Santos (com Claude)
Base: `PLANO_LMU_Setup_Coach.md` (plano original). Este documento registra as decisões tomadas no brainstorming e **prevalece** sobre o plano onde os dois divergem.

Convenção: textos em português, termos de dinâmica veicular em inglês (understeer, oversteer).

## 1. Intenção (o porquê)

Setups profissionais (HYMO e outras empresas) são ótimos, mas são feitos para um piloto rápido "genérico". Cada piloto guia de um jeito. O app **não cria setups do zero**: ele faz **ajuste fino** de um setup profissional para o estilo do piloto, gerando versões sucessivas (`..._V2`, `_V3`, ...) e mostrando com dados se cada versão ficou melhor **para aquele piloto**.

Usuário: só o próprio Felipe, no PC dele (por enquanto).

## 2. Objetivos, não-objetivos e anti-objetivos

**Objetivos**
- Gravar a telemetria em segundo plano enquanto o piloto treina (qualquer carro do LMU, detectado automaticamente).
- No box (alt-tab), mostrar a análise por volta e por curva: toque do assoalho, understeer/oversteer por fase (entrada/meio/saída), patinação na saída. Minimapa clicável com as curvas numeradas.
- O piloto marca, por curva/fase, se sentiu understeer ou oversteer (e/ou pede sugestões baseadas só nos dados da volta) e gera propostas de mudança por **regras** (offline) ou por **IA** (DeepSeek ou Gemini).
- Gravar um novo `.svm` versionado na pasta de setups do LMU, sem sobrescrever nada.
- **Comparar versões** (V2 x V1) — é parte central, não acabamento.

**Critério de sucesso (decidido):** a versão nova é "melhor" quando ficou **mais consistente** (desvio dos tempos de volta, das velocidades mínimas e dos pontos de frenagem por curva) **e** quando a **sensação do piloto é confirmada pelos dados** (ex.: pediu "mais rotação na entrada da C5" e o índice de balanço ali se deslocou para oversteer). Tempo de volta é informação secundária.

**Não-objetivos (v1)**
- Aplicar o setup dentro do jogo automaticamente (o piloto carrega o `_Vn` na garagem).
- Uso ao vivo/overlay enquanto dirige. A tela durante a pilotagem é só um indicador de gravação.
- Distribuição para outros pilotos (instalador, i18n, detecção de biblioteca Steam). Fica para um projeto futuro; o código não deve fechar essa porta (textos da UI centralizados, caminhos em configuração).
- Corrida/multiplayer.

**Anti-objetivos (seria fracasso mesmo funcionando)**
- Desfigurar o setup de base: mudanças grandes ou muitas de uma vez. Ajuste fino = no máximo 3 mudanças por iteração, 1–2 cliques cada.
- Sobrescrever ou corromper um `.svm` existente.
- Julgar o piloto por um "carro neutro ideal": a referência de balanço é o próprio piloto (zona neutra calibrada com as voltas dele).
- Vazar a chave de API (só no Windows Credential Manager via `keyring`).

## 3. Restrições e fatos verificados

- Windows, Python 3.11+, um único `.exe` (PyInstaller).
- **Licença: GPLv3.** O Felipe autorizou copiar qualquer código do TinyPedal (GPLv3); `pyLMUSharedMemory` é MIT. O repositório deve ter `LICENSE` GPLv3 e créditos ao TinyPedal.
- Shared memory `LMU_Data` exige *Enable Plugins = ON* no jogo. Campos disponíveis: ver seção 2 do plano original.
- **Pasta de setups (configurável, valor padrão):** `C:\Program Files (x86)\Steam\steamapps\common\Le Mans Ultimate\UserData\player\Settings`. Uma subpasta por pista (ex.: `Bahrain`, `Monza`, `Spa`). As pastas antigas duplicadas foram apagadas pelo usuário.
- **Formato `.svm` (verificado em `Bahrain/FSS 1.4.3 Z06 BAH ER.svm`):**
  - Texto INI-like. Cabeçalho com `VehicleClassSetting="Corvette_Z06_LMGT3R GT3 WEC2026"`, `UpgradeSetting=(...)` e comentários `//VEH=...`, `//Note: settings commented out if using the default`.
  - Seções `[GENERAL] [LEFTFENDER] [RIGHTFENDER] [FRONTWING] [REARWING] [BODYAERO] [SUSPENSION] [CONTROLS] [ENGINE] [DRIVELINE] [FRONTLEFT] [FRONTRIGHT] [REARLEFT] [REARRIGHT] [BASIC]`.
  - Cada linha: `ChaveSetting=<índice do clique>//<valor legível>`, ex.: `FrontAntiSwaySetting=13//P13`, `CamberSetting=27//-2.3 deg`, `RideHeightSetting=30//8.0 cm`. Valores por roda (FL/FR/RL/RR) separados; `Symmetric=0`.
  - O arquivo **não traz faixa válida** (mín/máx de cliques) nem o passo; isso tem de vir do JSON da garagem (REST) ou ser aprendido.
- Nomes dos setups da HYMO: `HYMO <versão> <carro> <pista> <tipo>` (ex.: `HYMO 1.4.3 Z06 BAH ER`). Versionar acrescenta `_V2`: `HYMO 1.4.3 Z06 BAH ER_V2.svm`.

## 4. Abordagens consideradas

| | Descrição | Prós | Contras |
|---|---|---|---|
| A | App Python + PySide6 (Qt) | uma peça só | minimapa/gráficos trabalhosos; ajuste visual lento |
| **B2 (escolhida)** | Python em segundo plano + interface HTML dentro de uma janela própria (`pywebview`), um `.exe` | minimapa e gráficos fáceis (SVG/Plotly), visual rápido de ajustar, parece app normal | duas camadas (Python + página) |
| B | igual a B2 mas abrindo no navegador | idem | aba solta, menos "app" |
| C | Fork/extensão do TinyPedal | infraestrutura pronta | TinyPedal é feito de overlays; dependência do projeto alheio |

**Escolha do Felipe: B2.** O que se reaproveita do TinyPedal (leitura da shared memory, `garage.py`/mapa de setup) não é de UI, então entra igual em qualquer abordagem.

## 5. O que foi decidido sobre o "como"

### 5.1 Arquitetura (B2)
- **Processo único**: `app.py` inicia (1) a thread de leitura da shared memory + gravação de voltas, (2) um servidor HTTP local só em `127.0.0.1` (porta configurável), (3) uma janela `pywebview` apontando para ele.
- **Comunicação**: a página chama a API do Python (HTTP/JSON) para ações (marcar intenção, gerar proposta, salvar `_Vn`); o Python empurra eventos para a página (volta fechada, setup mudou, conexão) via WebSocket ou SSE. *(Escolha de mecanismo/framework web: ver seção 7.)*
- O núcleo (`core/`) do plano original continua, sem depender da UI: `shm_reader`, `setup_client`, `setup_model`, `setup_store`, `lap_recorder`, `track_map`, `analysis`, `rules`, `advisor`, `llm/`. A pasta `ui/` do plano vira `web/` (HTML/JS/CSS) + `server.py`.

### 5.2 Fluxo de uso ("análise no box")
1. Piloto abre o app e o LMU. Indicador: `LMU conectado · Corvette Z06 · Bahrain · setup: HYMO 1.4.3 Z06 BAH ER · gravando volta 6`.
2. Roda 5–8 voltas. O app grava tudo associado ao `setup_id` ativo.
3. Entra no box, alt-tab. Vê lista de voltas com veredito, minimapa, painel da curva.
4. Marca intenções; clica `Gerar setup (regras)` ou `Ajustes recomendados (IA)`.
5. Revisa o diff (desmarca o que não quiser) e clica `Salvar como _Vn`.
6. Carrega o `_Vn` na garagem do LMU e volta para a pista.
7. Depois de voltas suficientes com a versão nova, a tela de **comparação Vn x Vn-1** mostra consistência e as curvas onde houve intenção.

### 5.3 Qualquer carro
- Carro e pista vêm da shared memory (`mVehicleName`, `mVehicleModel`, `mVehicleClass`, `mTrackName`). Nada específico do Corvette no código.
- Faixas/passos por parâmetro vêm do JSON da garagem (REST `getPlayerGarageData`), por carro. Se o JSON não trouxer, o app guarda em cache, por carro, os índices já vistos e **não propõe** mudança em parâmetro sem faixa conhecida.
- Parâmetros marcados `Non-adjustable`/`N/A`/`Fixed` no `.svm` nunca são propostos.

### 5.4 Versionamento
Regras do plano original (seção 6) mantidas: nome base sem `_Vn`; próximo número = maior `_V<n>` existente + 1; nunca sobrescrever; `.json` ao lado com diff, motivo e origem (regra/IA). Testes obrigatórios.
- Escrita do `.svm`: partir do arquivo-base **linha a linha**, trocando só o índice das chaves alteradas e atualizando o comentário legível quando o valor for conhecido (senão, remover o texto após `//` daquela linha). Preservar cabeçalho, ordem, seções e encoding.

### 5.5 Comparação de versões (central)
- Comparar só voltas válidas, fora do box, com condições parecidas (combustível, temperatura da pista, pressões); avisar quando não der.
- Métricas: desvio padrão do tempo de volta; por curva, desvio da velocidade mínima e do ponto de frenagem (distância na volta onde o freio passa de um limiar); índice de balanço por fase nas curvas com intenção; tempo de volta (secundário).
- Mínimo de voltas por versão para comparar: valor padrão 4, configurável.

### 5.4.1 Sensação do piloto e intenções (decidido)
Na volta selecionada, para cada curva e cada fase (entrada / meio / saída), o piloto informa **o que sentiu**: `understeer`, `oversteer` ou nada (ok). Internamente isso vira uma intenção:
- sentiu **understeer** → **`mais_rotacao`** — quer que o carro gire mais naquela fase.
- sentiu **oversteer** → **`menos_rotacao`** — quer que o carro gire menos (mais estável) naquela fase.

### 5.4.3 Botão "Sugestões" (decidido)
Além das sensações marcadas, há um botão que analisa a **volta completa, curva a curva e fase a fase, só pelos dados** (balanço, toque do assoalho, patinação, velocidades mínimas) e propõe os ajustes que valem testar para o carro ficar mais rápido para este piloto. Funciona com ou sem sensações marcadas; quando houver, a sensação do piloto tem prioridade sobre o diagnóstico dos dados na mesma curva/fase. A proposta pode vir das regras (offline) ou da IA — os dois botões do plano original (`Gerar setup (regras)` e `Ajustes recomendados (IA)`) seguem essa lógica. Cada sugestão mostra a curva/fase que a motivou e o dado que a justifica.

Isso **substitui** as quatro intenções do plano original (`mais_subesterco`, `menos_subesterco`, `mais_giro`, `mais_seguro`). Métrica de confirmação: deslocamento do índice de balanço da fase na direção pedida (para oversteer em `mais_rotacao`, para understeer em `menos_rotacao`), complementado pela taxa de guinada (yaw rate) normalizada pela velocidade. As regras e o validador da IA rejeitam mudanças que empurrem o balanço da fase no sentido contrário ao pedido.

### 5.4.2 Sem protótipo
Não existe `lmu_setup_coach.py`. A Fase 1 começa do zero; a Fase 0 passa a incluir um **gravador mínimo** (shared memory → arquivo) para coletar voltas reais e calibrar detecção de curvas, toque do assoalho (Q1) e índice de balanço com dados do Felipe.

### 5.5.1 Decisões de detalhe (chamadas do Claude, revisáveis)
- **Veredito da comparação**: três estados — `melhor`, `pior`, `inconclusivo`. `melhor` exige: (a) desvio do tempo de volta caiu ≥ 10% **ou** a maioria das curvas reduziu o desvio de velocidade mínima/ponto de frenagem, **e** (b) nenhuma curva com intenção piorou além da zona neutra. Se (a) e (b) discordam, ou há menos voltas que o mínimo, `inconclusivo`, sempre mostrando os números. Limiares configuráveis.
- **Zona neutra do balanço**: por carro + pista, calculada com as voltas válidas do **setup de base** (o primeiro da linhagem, ex.: o HYMO original) e **congelada** para toda a linhagem `_V2`, `_V3`... Recalibrar é ação manual.
- **Comparação entre sessões/dias**: sim. As voltas ficam indexadas por `setup_id` além da sessão, então V1 de ontem compara com V2 de hoje; diferenças de condição (temperatura da pista, combustível, pressões) acima de tolerância geram aviso, não bloqueio.
- **Setup alterado na garagem sem arquivo correspondente**: as voltas formam uma "versão sem nome" visível na lista; o piloto pode salvá-la como `_Vn` ou ignorá-la. Não entram em comparação até terem nome.
- **Faixa válida sem REST**: se o JSON da garagem não trouxer mín/máx, a faixa conhecida de cada parâmetro é a união dos índices vistos em **todos os `.svm` locais do mesmo `VehicleClassSetting`** (há centenas de setups HYMO na pasta) mais os vistos via REST; o app propõe mudanças dentro dessa faixa. Arquivo opcional `data/car_params/<carro>.json` sobrescreve quando existir.

### 5.6 IA
Como no plano original (seção 8): `LLMProvider`, DeepSeek (SDK `openai` com `base_url`) e Gemini (`google-genai`); o LLM recebe só resumo por curva + setup + faixas + intenções; resposta em JSON validada; 1 nova tentativa e depois cai para regras. Chave no `keyring`. Confirmar modelos/preços/limites na documentação na hora de implementar.

**Provedor "Claude CLI" (decidido em 2026-12-11):** terceira opção, ao lado de DeepSeek e Gemini, selecionável nas Configurações. Em vez de chamar uma API com chave, o app executa o Claude Code instalado no PC (`claude`) em modo não interativo, enviando o mesmo pedido (resumo por curva + setup + faixas + sensações) e lendo a resposta JSON — usa o login/assinatura do Claude do próprio usuário, **sem chave guardada no app**. Requisitos:
- Detectar se `claude` está no PATH e logado; se não, o provedor aparece desabilitado com a explicação.
- Rodar numa pasta temporária vazia e sem permissão de ferramentas (só responder texto), com timeout configurável (as respostas podem levar dezenas de segundos).
- A resposta passa pelo **mesmo validador** dos outros provedores (faixa, passo, máx. 3 mudanças, coerência com as sensações); falha → 1 nova tentativa → regras.
- As flags exatas do modo não interativo (prompt, formato JSON, restrição de ferramentas, modelo) são confirmadas na documentação do Claude Code na hora de implementar.

As chaves de DeepSeek/Gemini continuam configuráveis; o usuário escolhe o provedor ativo.

### 5.7 Zebras e oportunidades de endurecer (decidido em 2026-12-12)

O Felipe perguntou se a telemetria enxerga a reação do carro nas zebras (para ajustar os dampers) e se
mostra quando o setup está conservador demais. Medido nas sessões reais de Watkins Glen (V5 e V6, 12 voltas):

- `surface == 5` marca a roda na zebra (8% das amostras em movimento). `tire_load` vem **sempre zero** neste
  build do jogo: não serve. O que separa zebra de asfalto é a velocidade da suspensão (p95 0,16 contra 0,07 m/s)
  e a aceleração vertical filtrada (p95 2,7 contra 1,5 m/s²).
- A perturbação depende da zebra, não do setup: C5 chega a 0,25–0,30 m/s e 3,9–4,1 m/s²; C6 e C7 ficam em
  0,15–0,19 m/s; o resto, abaixo de 0,10 m/s e 2,6 m/s². V5 e V6 têm medianas iguais: a comparação V1 × V2 só
  vai mostrar efeito quando o damper mudar de verdade.
- A folga mínima no asfalto no setup atual é 15,4 mm na frente e 18,9 mm atrás, com limite de 15 mm: **não há
  margem para descer o carro**, e a lista de oportunidades fica vazia. Isso é o resultado correto.

Decisões:
- **Zebra por curva e eixo** (suspensão p95 e vertical p95, só com a roda do eixo na zebra). Vira problema só se
  a mediana das voltas passar de 0,20 m/s ou 3,5 m/s² em pelo menos 2 voltas. O remédio é amolecer o fast
  damper do eixo (bump, depois rebound), um clique. É teoria de setup, como os outros dampers: a comparação confere.
- **Oportunidades** ficam numa lista separada, nunca misturada aos problemas, sempre desmarcadas: descer o carro
  (**frente e traseira juntas**, o mesmo número de cliques: nos `.svm` do Felipe cada clique vale 1 mm nos dois eixos,
  então o rake não muda; as duas precisam de folga mínima acima de 15 mm + 6 mm e de espaço na faixa; nunca um eixo
  só, porque mexer só na traseira muda o rake e empurra o balanço para understeer) e endurecer a mola de um eixo (sem contato com o batente e zebras
  calmas, abaixo de 70% dos limites). Nenhuma contraria uma sensação marcada nem entra num eixo com problema de assoalho.
  No setup atual a frente já está em 5,0 cm (índice 0, o mínimo): descer em par é impossível.
  A telemetria mostra que há margem; se o carro fica mais rápido, só a comparação e a sensação dizem.
- Fora do escopo: botão "instável na zebra", tire_load, pressão dos pneus.

## 6. Questões a validar na Fase 0 (spikes, com o jogo aberto)

Mantêm-se Q1, Q2, Q4, Q5, Q6, Q7 do plano. Atualizações:
- **Q3 parcialmente respondida**: caminho e formato conhecidos (seção 3). Falta: o jogo lista um `_V2` novo na garagem sem reiniciar? O jogo aceita o arquivo com o comentário `//` alterado/removido?
- **Q8 (nova): como saber qual `.svm` está carregado?** O JSON da garagem traz o nome do setup? Se não, o app identifica o arquivo comparando os índices do REST com os `.svm` da pasta da pista; se houver ambiguidade/nenhum, o piloto escolhe o arquivo-base na UI.
- **Q9 (nova): pasta da pista.** Qual o mapeamento entre `mTrackName` e o nome da subpasta? Se não for direto, usar a pasta do `.svm` identificado na Q8, ou uma tabela editável.

## 7. Deixado para o construtor

- Framework web do lado Python (ex.: FastAPI/Starlette, aiohttp) e o mecanismo de push (WebSocket vs SSE).
- Biblioteca do front-end (JS puro, Alpine, Svelte, etc.) e de gráficos; o minimapa deve ser clicável por curva.
- Formato de armazenamento das voltas (parquet vs CSV) e layout de pastas em `%APPDATA%\LMUSetupCoach\`.
- Algoritmo de detecção de curvas e fases, desde que estável entre voltas da mesma pista (numeração consistente).
- Tabela de regras em `rules.py`, partindo do plano original.
- Ordem interna das fases do plano original pode ser ajustada; a Fase 0 continua sendo a primeira e precisa do Felipe com o jogo aberto.
