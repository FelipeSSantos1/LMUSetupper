# Chat com a IA — design

Data: 2026-12-12. Autor do pedido: Felipe. Base: `main` em `8ec793f`.

## 1. Intenção e o porquê

Hoje o Felipe só consegue falar com o app pelos botões: marcar understeer, oversteer, ok ou "instável na zebra", em cada
curva e fase. Isso deixa de fora duas coisas:

- **Dúvidas sobre o setup** ("por que o app pediu mais asa?", "o que o fast bump faz?").
- **Coisas que ele sente e não têm botão** ("o carro pula ao frear na C1", "na saída da C9 ele fica nervoso").

O chat resolve isso: uma conversa livre com a IA, que já conhece as voltas, o setup e as marcações da sessão aberta e
que, além de responder, **propõe ações** (marcar uma sensação, mudar um ajuste) que o Felipe confirma com um clique.

## 2. Objetivos, não objetivos, anti-objetivos

**Objetivos**
- Painel **Chat** na janela, ligado à sessão aberta, com o contexto montado pelo app (o Felipe não cola nada).
- Respostas em português, curtas, como um engenheiro de pista.
- A IA pode propor dois tipos de ação: **marcar sensação** e **mudar um ajuste do setup**. Nada acontece sem o clique.
- Mudanças de setup passam pelo mesmo validador das sugestões de hoje e só viram arquivo pelo botão
  **Salvar como nova versão (_Vn)** que já existe.
- A conversa fica guardada por sessão. **Nova conversa** zera o que a IA sabe, mas guarda a anterior (decisão do Felipe,
  ver 4).
- Funciona com os três provedores (Claude CLI, DeepSeek, Gemini), o que estiver escolhido nas Configurações.

**Não objetivos (primeira versão)**
- Resposta em tempo real, letra por letra (os provedores do app só devolvem a resposta pronta).
- Chamada de ferramentas nativa do provedor.
- Outras ações além das duas acima (alterar configurações, excluir volta, calibrar zona).
- Conversa que atravessa várias sessões, imagens, busca na internet.

**Anti-objetivos (seria um fracasso mesmo que "funcione")**
- A IA mudar sensação ou setup sem o clique do Felipe.
- O chat virar um jeito de contornar o validador (ajuste que não existe, fora da faixa, contra uma sensação dele,
  altura do carro só num eixo).
- Vazar telemetria bruta, caminhos de arquivo, nome de usuário ou chave de API para o provedor ou para os arquivos.

## 3. Como funciona (o que o Felipe vê)

```
┌ Chat ─────────────────────────────── [Nova conversa] ┐
│ Você: por que o app sugeriu fast bump na C5?          │
│ IA:   Você marcou a C5 como instável na zebra e …     │
│       ┌ Ação proposta ─────────────────────────────┐  │
│       │ Damper fast bump traseiro: 10 → 9 (−1 clique)│ │
│       │ Motivo: C5 zebra instável          [Confirmar]│ │
│       └─────────────────────────────────────────────┘ │
│ ┌──────────────────────────────────────── [Enviar] ┐  │
│ │ Escreva sua pergunta…                            │  │
│ └──────────────────────────────────────────────────┘  │
│ O que você escreve vai ao provedor escolhido.          │
└────────────────────────────────────────────────────────┘
```

- **Enviar** manda a pergunta junto com o contexto da sessão. A resposta aparece pronta, não digitada, e o Claude CLI
  leva dezenas de segundos. Por isso, assim que o Felipe envia, o painel mostra um **indicador de carregando**
  (círculo girando + "pensando… 12 s", com os segundos contando) logo abaixo da pergunta, o **Enviar** fica desabilitado
  e o resto da janela continua usável. Quando a resposta chega, o indicador some e a resposta aparece no lugar dele; se
  falhar, ele dá lugar à linha de erro. (Pedido do Felipe, 2026-12-12.)
- **Cartão de ação, sensação** ("Marcar C7 meio como oversteer na volta 26"): **Confirmar** faz o mesmo que clicar o botão
  na curva. O cartão sempre mostra o número da volta.
- **Cartão de ação, mudança** ("Damper fast bump traseiro: 10 → 9, −1 clique"): **Confirmar** adiciona a mudança à lista
  de **Sugestões**, marcada como vinda do chat. O **Salvar como nova versão (_Vn)** de lá grava o arquivo, como hoje.
- **Ação recusada:** se a regra não aceita a ação, o cartão aparece cinza, sem botão, com o motivo em português.
- **Nova conversa:** pede confirmação ("A IA começa do zero; a conversa atual fica guardada") e abre um chat vazio.
  Abaixo do painel, **Conversas anteriores** lista as guardadas (data e número de mensagens), abre cada uma só para
  leitura e permite **Apagar de vez** (com confirmação).
- Se o provedor falhar (sem chave, sem rede, limite, tempo esgotado), aparece uma linha de erro no chat, com **Tentar de
  novo**. A pergunta fica guardada.

## 4. Decisões do Felipe

- **Caminho A:** a IA responde em texto livre e, quando quiser agir, anexa um bloco estruturado no fim da resposta; o app lê,
  confere e mostra cartões. (Rejeitados: chamada de ferramentas nativa do provedor, por exigir três implementações e
  reabrir o Claude CLI com mais permissões; e chat só de conversa.)
- **Responde e propõe ações**, nunca age sozinho.
- **Botão para limpar a conversa**, para a IA começar do zero quando ele não quiser mais o que foi dito.
  *A pergunta dele foi se a conversa antiga deve ser mantida:* o desenho guarda a antiga ao limpar. Motivo: a IA começa
  limpa de qualquer jeito, e o que importa para entender "isso teve impacto no novo setup?" já fica no `_Vn.json`
  (cada mudança grava o motivo e `origin: "chat"`); a conversa guardada só serve de consulta, e ele a apaga de vez
  quando quiser.

## 5. Decisões minhas (para o Felipe conferir)

1. **Painel Chat na coluna da direita**, abaixo das Sugestões. Se atrapalhar a rolagem, vira uma aba.
2. **Contexto refeito a cada pergunta** (o app não depende de memória do provedor): o mesmo resumo que as sugestões da IA já
   recebem (curvas e fases, zona neutra, sensações, OK marcados, zebras, folgas, catálogo de ajustes com os valores
   atuais e as faixas) mais a lista de voltas da sessão (número, tempo, válida ou não, setup) e a volta que está aberta
   na tela. Nunca telemetria bruta, caminhos ou nomes.
3. **Histórico enviado: as últimas 20 mensagens** (as mais antigas ficam só no arquivo). Cada pedido leva o contexto inteiro
   de novo, então o custo por pergunta é parecido com o de "Ajustes recomendados (IA)".
4. **Sensação sem volta indicada vale para a volta aberta na tela** quando o Felipe enviou a pergunta; o cartão mostra o
   número. Se não há volta aberta, usa a última volta válida.
5. **Mudanças vindas do chat formam um conjunto próprio** de no máximo `max_changes` (3) mudanças, validado contra as
   sensações dele, as faixas e a regra "um valor por chave do `.svm`"; não se misturam com as propostas das regras no
   mesmo salvamento.
6. **Sem setup identificado** (sessão cujas voltas não casam com nenhum `.svm`): o chat funciona com o resumo das curvas, sem
   catálogo; cartões de mudança ficam recusados com "setup não identificado". Cartões de sensação seguem normais.
7. **Uma pergunta por vez por sessão:** enquanto uma resposta está em andamento, outro envio recebe um aviso.
8. **O texto que o Felipe escreve vai ao provedor como está.** O painel avisa isso, porque DeepSeek e Gemini são serviços
   externos.

## 6. Abordagem técnica

Aproveita o que existe: `advisor.build_request`, `rules.validate`, `rules.build_proposal`, `feelings.set_feeling`,
`api.save_suggestion`, os provedores (`complete(system, user)`), o servidor local com token por execução.

- **`core/chat.py`** (novo): guarda e lê a conversa; monta o pedido; lê o bloco de ações da resposta; confere cada ação.
- **Arquivos:** `session_dir/chat.json` (conversa atual: mensagens com papel, texto, hora e as ações com estado
  `pendente | confirmada | recusada`); `session_dir/chat_archive/chat_<AAAAMMDD_HHMMSS>.json` (guardadas). Gravação
  atômica, como `feelings.json`.
- **Prompt do sistema:** engenheiro de pista de GT3, responde em português e curto, sem inventar dados que não estão no
  contexto, nunca contraria uma sensação marcada, e lista as ações num bloco ```` ```acoes ```` com JSON:
  `{"actions": [{"kind": "feeling", "corner": 7, "phase": "meio", "feeling": "oversteer", "lap": 26},
  {"kind": "change", "param": "front_fast_bump", "delta": -1, "reason": "…", "corners": ["C5 zebra"]}]}`.
  `lap` é opcional. O catálogo e as regras de prioridade são os do prompt atual das sugestões (assoalho, zebra instável,
  balanço, tração).
- **Leitura da resposta:** o texto antes do bloco é a resposta; o bloco é opcional. Bloco ilegível: a resposta aparece
  inteira como texto, com o aviso "não consegui ler as ações". Cada ação é conferida sozinha: uma recusada não derruba as
  outras.
- **Conferência das ações:** sensação = curva existe na sessão, fase em entrada/meio/saida/zebra, valor permitido para a
  fase (zebra só aceita instável ou ok), volta existe e é válida. Mudança = as mesmas conferências de
  `advisor.parse_response` (parâmetro do catálogo, passos de −2 a 2 sem zero, dentro da faixa, não contra sensação,
  `ride_pair` só em par e com folga). O plano deve reaproveitar essa função em vez de copiá-la.
- **Aplicar:** sensação → `set_feeling` (a rota que a página já usa). Mudança → cria uma sugestão no servidor com
  `origin: "chat"` e `ChangeRecord.origin = "chat"`, que aparece na lista de Sugestões e é salva por
  `save_suggestion`.
- **API nova** (todas com o token e JSON, como as atuais): `GET /api/sessions/<sid>/chat`;
  `POST /api/sessions/<sid>/chat` (`{text, lap}` → resposta e cartões); `POST /api/sessions/<sid>/chat/actions/<id>/apply`;
  `POST /api/sessions/<sid>/chat/new`; `GET /api/sessions/<sid>/chat/archive/<id>`;
  `DELETE /api/sessions/<sid>/chat/archive/<id>`.
- **Página:** novo painel em `app.js`/`index.html`/`style.css`/`strings.js`, no padrão dos painéis atuais (texto em
  `strings.js`, sem rede externa, `node --check` limpo, estados com cor e texto).

## 7. Restrições

- Chaves de API só no Credential Manager; nunca em log, arquivo, resposta da API ou erro.
- O provedor nunca grava arquivo e nunca recebe telemetria bruta, caminhos nem o nome do usuário.
- Testes e conferências nunca tocam a pasta real de setups do jogo nem o `%APPDATA%\LMUSetupCoach`; usam pastas
  temporárias e um provedor falso, sem rede.
- Termos em inglês: understeer e oversteer. Interface em português.
- O servidor continua só em `127.0.0.1`, com `X-Coach-Token` em PUT, POST e DELETE.

## 8. O que fica para quem constrói

Nomes de funções e arquivos além dos citados; o texto exato do prompt; o tamanho do campo de escrita e a rolagem do
chat; como mostrar "pensando…"; a apresentação das conversas anteriores.

## 9. Riscos conhecidos

- **A IA erra o formato do bloco:** coberto (resposta como texto + aviso).
- **A IA afirma algo que o contexto não mostra:** o prompt manda dizer "não sei" quando faltar dado; não há como garantir
  mais que isso.
- **Latência do Claude CLI:** aceita; o painel não trava a janela e mostra o indicador de carregando com os segundos.
- **A conversa guardada contém o que o Felipe escreveu:** fica em `chat_archive`, só no PC dele.
