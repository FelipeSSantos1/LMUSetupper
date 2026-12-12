# LMU Setup Coach — Redesenho da interface

Data: 2026-12-12 · Autor: Felipe S. Santos (com Claude)
Base: revisão de UI feita em 2026-12-12 e a conversa de brainstorming do mesmo dia. **O conceito visual está guardado em `2026-12-12-redesenho-ui-conceito/index.html`** (abrir no navegador; usa fontes do Google só para a própria página) e é a referência de aparência: barra superior, linhas de volta, traçado, cartões de fase, espaçamentos. `antes.jpg` na mesma pasta é a tela atual. Complementa `2026-12-11-lmu-setup-coach-design.md`; onde os dois tratam da janela, este prevalece.

Convenção: textos em português, termos de dinâmica veicular em inglês (understeer, oversteer).

## 1. Intenção (o porquê)

A análise do app já é boa, mas a tela esconde metade dela: o bloco de Sugestões aparece espremido, quatro áreas rolam ao mesmo tempo, todos os botões e títulos têm o mesmo peso e a cor de destaque é o mesmo azul do understeer. O objetivo é que a análise no box (alt-tab entre stints) fique **mais rápida de ler e mais agradável de usar**, com uma interface moderna e elegante, **sem mudar nada do que o app calcula**.

Uso real (dito pelo Felipe): o app fica **maximizado**, aberto ao lado de outros apps, num PC com internet. O PC tem **um monitor de 2560×1440 com escala de 100%** (verificado em 2026-12-12): maximizado, a página tem ~2560 px de largura útil; meia tela, ~1280 px.

## 2. Objetivos, não-objetivos e anti-objetivos

**Objetivos**
- Corrigir os bugs que hoje cortam ou contradizem conteúdo (seção 5.1), antes de qualquer redesenho.
- Um sistema visual único (cores, tipos, espaços, cantos, botões, ícones) aplicado em todas as telas.
- A tela principal do conceito: barra superior compacta, voltas agrupadas por setup, mapa como protagonista com o traçado pintado por fase, coluna direita em abas, painel da curva em cartões por fase.
- Janela que abre numa área confortável para todos os itens: maximizada na primeira vez e lembrando o estado depois.
- Layout que se adapta à largura (tela cheia de 1920 px até meia tela de ~960 px) sem rolagem de página.
- Configurações em seções, chat com balões, avisos novos, carregamento visível, transições e atalhos.

**Não-objetivos**
- Tema claro.
- Mudar regras, IA, análise, gravação ou formato dos arquivos (só o que a seção 5.1 corrige).
- Tradução para outros idiomas (os textos continuam centralizados em `strings.js`, como hoje).
- Uso ao vivo/overlay enquanto dirige (continua não-objetivo do design principal).

**Anti-objetivos (seria fracasso mesmo funcionando)**
- Voltar bugs já corrigidos na lógica da página (troca de sessão no meio de uma resposta, marcação aplicada à volta errada, chat de outra sessão).
- O app abrir sem estilo ou sem fonte porque a internet caiu.
- Usar roxo para qualquer coisa que não seja a melhor volta.
- Rolagem de página por cima das colunas, ou conteúdo cortado dentro de um quadro pequeno.

## 3. Restrições e fatos verificados

- **Front-end sem build**: `lmu_setup_coach/web/` tem `index.html`, `app.js` (~1.230 linhas), `style.css` e `strings.js`, servidos pelo `server.py` local. O PyInstaller copia a pasta `web/` inteira (subpastas inclusive) para o `.exe`.
- **CSP da página** (`server.py`): `default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:`. Fonte, ícone e script só carregam do próprio app. `CONTENT_TYPES` ainda não tem `.woff2`.
- **Testes da página** (`tests/test_web_assets.py`): proíbem pedidos externos em `index.html`, `app.js`, `style.css` e `strings.js`; exigem que toda chave `T.x` usada exista em `strings.js` e que nenhuma chave fique sem uso; checam a sintaxe dos JS com `node --check` (pulado sem Node; o PC tem Node 26). Nada confere a aparência.
- **Minimapa** (`core/session_view.py:build_minimap`): até 300 pontos **igualmente espaçados pela distância da volta** (`np.linspace(0, lap.length, max_points)`), mais a posição do apex de cada curva. As fases de cada curva seguem `corner_stats._phase_masks` (entrada: início até `apex − m`; meio: `apex ± m`; saída: até o fim; `m = PHASE_MID_FRAC × (fim − início)`).
- **Janela**: pywebview 6.2.1 (Edge WebView2). `create_window` aceita `maximized`, posição e tamanho; `webview.screens` lista os monitores; a janela tem eventos de mover, redimensionar, maximizar, restaurar e fechar. Hoje abre em 1280×820, mínimo 900×600 (`app.py:_open_webview`).
- **Lógica atual que deve sobreviver**: guardas de sequência (`state.seq`) contra respostas atrasadas, `apiRetry` para o 503 do gravador, marcação sempre na volta mostrada, chat preso à sessão (`state.chat !== chat`), escape de todo texto vindo da API (montagem por `textContent`).
- Licenças: o projeto é GPLv3. Inter e JetBrains Mono (SIL OFL 1.1) e Lucide (ISC) podem ser distribuídos junto, com os textos de licença.

## 4. Abordagens consideradas

| | Abordagem | Ganha | Perde |
|---|---|---|---|
| **A (escolhida)** | Evoluir o que existe: HTML/CSS/JS puros, sem build; arquivo de tokens + classes de componente; JS dividido por tela; fonte e ícones dentro do app. | Cada etapa sai pronta e testável sozinha, começando pelos bugs. A lógica já depurada fica intacta. `.exe` e testes continuam como estão. | Componentes escritos à mão dão mais trabalho que um framework. |
| B | Reescrever a tela com Svelte ou Preact + Vite. | Componentes com estado mais fáceis de manter se a UI crescer muito. | Reescrever ~1.200 linhas de lógica (risco de voltar bugs), Node e build no empacotamento, nada pronto até tudo estar reescrito. |
| C | Evoluir usando biblioteca de componentes por CDN (Shoelace, Tailwind CDN). | Abas, gavetas, dicas e diálogos prontos. | App sem estilo se a internet/CDN falhar, CSP afrouxada, visual genérico contra o conceito, Tailwind CDN não é para produção. |

**Escolha do Felipe: A.** Ele liberou o uso da internet, mas na A fonte e ícones dentro do app custam o mesmo trabalho e funcionam sem rede; a liberação fica guardada para algo que precise dela de verdade (chamada do Claude, aceita pelo Felipe junto com a A).

## 5. O que foi decidido

### 5.1 Bugs (primeira entrega, sobre a tela atual)

Cada um com teste que falha antes e passa depois, quando houver comportamento testável.

- **B1 — Sugestões espremidas.** `#suggestions` encolhe dentro da coluna flex e, com `max-height: 58vh` e rolagem própria, fica com ~103 px de um conteúdo de 840 px. Correção: o bloco não encolhe nem tem rolagem própria; a coluna tem uma rolagem só.
- **B2 — Altura fixa da barra de estado.** `main` usa `height: calc(100vh - 45px)`, mas a barra quebra linha e chega a 94 px; a página ganha rolagem por cima das colunas. Correção: `body` em grid (`auto 1fr`, `height: 100dvh`, sem rolagem de página) e a barra de estado não quebra linha (texto longo cortado com reticências e completo no `title`).
- **B3 — Voltas curtas contadas como válidas fora da sessão aberta.** Voltas marcadas completas que percorreram só 149–200 m (sessão de 11/12 17:06, voltas 11 e 17) entram em três lugares: a contagem da lista de sessões (`session_view.list_sessions`: "9/13 válidas", deveriam ser 7), o "Setup usado nesta sessão" (5 e 4 voltas, deveriam ser 4 e 3) e a lista de versões (`versions.list_versions` / `api.versions`: 5 e 4 válidas, "melhor 0:06.588" e "0:05.658"). Correção: os três aplicam a mesma regra de volta curta da sessão aberta (`session_analysis.short_laps`). Requisito: abrir o app e trocar de sessão continua rápido com as ~12 sessões atuais (a regra lê o comprimento de cada arquivo de volta; o construtor decide como guardar esse resultado entre execuções, se precisar).
- **B4 — O app abre numa sessão vazia.** Ao abrir, a sessão escolhida é a mais recente, mesmo com 0 voltas válidas. Correção: abrir a mais recente **com voltas válidas**; se nenhuma tiver, a mais recente, com o estado vazio da seção 5.6.
- **B5 — "−0.00° oversteer" ao lado de "zona +0.0°..+0.8°".** O valor é −0.00004° e a zona começa em +0.024°; a classificação está certa, mas a precisão diferente faz a tela parecer contraditória. Correção: a zona é descrita com duas casas (`NeutralZone.describe` → `+0.02°..+0.84°`, o que também vale para os textos que a usam); um valor que arredonda para zero aparece sem sinal (`0.00°`); quando a fase está fora da zona, o painel escreve a distância até ela ("0.02° abaixo da zona").
- **Menores.** Fases sem acento nos motivos e chips ("C5 saida"): o texto mostrado usa os nomes de exibição (Entrada, Meio, Saída), tanto nos motivos gerados pelo Python quanto nos chips montados na página. No chat, Enter envia e Shift+Enter quebra linha. "Nova conversa" e "Apagar de vez" deixam o `confirm()` do navegador e usam o diálogo do app (seção 5.3), que entra já nesta etapa numa versão simples se a fundação ainda não existir.

### 5.2 Janela

- **Primeira execução**: abre maximizada no monitor principal.
- **Depois**: o app grava, ao fechar, se estava maximizada, a posição (também quando maximizada, para voltar no mesmo monitor) e, quando não estava, o tamanho, num arquivo próprio na pasta de dados do app (não em `settings.json`). Na próxima abertura restaura isso; se a posição salva não cair em nenhum monitor atual, usa o principal (chamada do Claude: hoje há um monitor só, mas lembrar o monitor custa pouco).
- **Tamanho ao sair do maximizado** (sem estado salvo): ~85% da área do monitor principal, centralizada.
- **Mínimo**: 900×600, como hoje (cabe meia tela de 1920).
- `--browser` continua funcionando (sem nada disso).

### 5.3 Sistema visual

**Cores** (tokens em CSS; valores do conceito, podem ser afinados pelo construtor mantendo os papéis e contraste ≥ 4,5:1 para texto):

| Papel | Valor |
|---|---|
| Fundo do app | `#0d1117` |
| Superfícies: barra/colunas, cartão, cartão elevado/hover | `#10151d`, `#131922`, `#1a212c` |
| Bordas: normal, forte | `#1e2530`, `#2a3340` |
| Texto: forte, normal, suave | `#e6eaf0`, `#aab4c3`, `#8f9aab` |
| Destaque (seleção, foco, botão principal, aba ativa) | verde-água `#2ee6d6`, texto sobre ele `#04201d` |
| Understeer | azul `#4ea1ff` |
| Oversteer | laranja `#ff9a3c` |
| Neutro (traçado e marcadores) | `#aab4c3` / `#3a4452` |
| OK (sensação e conferências que passaram) | verde `#45d483` |
| Erro e gravando | vermelho `#ff5d5d` |
| Zebra instável e avisos | **amarelo** `#f5c84c` |
| **Melhor volta** | **roxo `#b57bff`, reservado só para ela** (lista de voltas, título da volta aberta, Versões) |

Nenhuma outra coisa usa roxo (nem o ícone da IA). As cores soltas de hoje (`#c792ea`, `#3a1d1d`, `#12301f` etc.) somem.

**Tipografia**: Inter (texto e títulos) e JetBrains Mono (tempos de volta, deltas e números de tabela), em `woff2` dentro de `web/`, com `font-display: swap` e fallback `"Segoe UI", system-ui`. Escala fixa: 12, 13, 14, 16, 20, 28 px; corpo 14 px. Números sempre com `tabular-nums`. Títulos em caixa normal, peso 600 (acaba o título de seção em 12 px caixa-alta cinza).

**Espaço e cantos**: grade de 4 px (4, 8, 12, 16, 24, 32). Três raios: 6 px controles, 10 px cartões, 999 px chips.

**Botões**: quatro variantes — primário (preenchido com o destaque; **uma ação principal por área**: "Gerar sugestões" na barra, "Salvar nova versão" em Sugestões), secundário (borda), fantasma (só ícone, com `aria-label` e dica) e perigo. Em ação, o botão mostra um spinner dentro dele e fica desabilitado.

**Ícones**: subconjunto do Lucide como sprite SVG em `web/` (engrenagem/ajustes, faísca da IA, raio, seta para baixo, fechar, lixeira, restaurar, bandeira, alerta, mensagem, histórico, check, info). Usados por `<svg><use href="...#id">`.

**Componentes compartilhados**: botão, chip/selo, abas (`role=tablist`), controle segmentado (`aria-pressed`), cartão, menu suspenso, popover, diálogo de confirmação próprio, aviso (toast), esqueleto de carregamento, dica (tooltip).

**Movimento**: 150–200 ms em hover, seleção, troca de aba, abertura de menu e gaveta; tudo desligado com `prefers-reduced-motion`.

**Organização do código** (chamada do Claude): `style.css` vira alguns arquivos (tokens, base, componentes, telas) e `app.js` vira módulos ES por tela (sessões e barra, voltas, mapa, curva, sugestões, chat, versões, configurações, componentes, estado/API), carregados como `type="module"`. `strings.js` continua um script clássico com o `T` global. Os testes de `test_web_assets.py` passam a cobrir todos os arquivos da pasta `web/` (pedido externo, chaves de `T`, sintaxe de cada módulo) e o servidor passa a servir `.woff2`.

### 5.4 Layout por largura

Sem rolagem de página em nenhuma largura; cada coluna rola sozinha quando precisa.

```
≥ 1700 px (ex.: 2560 maximizado no monitor do Felipe, ou 1920)
[Setup Coach] [Watkins Glen ▾] ● LMU desconectado ........ [Ajustes por IA] [Gerar sugestões] [⚙]
│ Voltas │   Mapa (traçado por fase)   │ Curva | Sugestões | Versões │ Chat (sempre visível) │

1100 a 1700 px
│ Voltas │   Mapa   │ Curva | Sugestões | Chat | Versões │

< 1100 px (janela estreita; meia tela do monitor do Felipe tem ~1280 px e cai na faixa do meio)
[Volta 16 · 1:46.400 ▾] na faixa de cima do mapa (abre a lista de voltas)
│   Mapa   │ Curva | Sugestões | Chat | Versões │
```

Larguras de referência: voltas ~250 px; coluna de abas 380–440 px; chat fixo ~380 px; o mapa fica com o resto. A 2560 px o mapa não deve virar um quadro enorme e vazio: o construtor limita a largura útil dele ou aumenta voltas, abas e chat proporcionalmente, e pode subir a fonte base um degrau. Os valores exatos ficam com o construtor.

### 5.5 Telas

**Barra superior** — marca à esquerda; seletor de sessão; pílula de conexão; ações à direita ("Ajustes por IA" secundário com faísca, "Gerar sugestões" primário com raio, Configurações fantasma).
- Pílula: *LMU não encontrado* (ponto cinza; ao clicar, popover com "abra o jogo e ative Settings > Gameplay > Enable Plugins"), *Aguardando você entrar no carro* (ponto cinza pulsando devagar), *Gravando volta N · setup* (ponto vermelho pulsando), *Parado*.
- Seletor de sessão: menu próprio em cartões (pista em destaque, carro, data e hora, setups, "7 de 13 válidas"); sessões sem volta válida esmaecidas; a escolhida marcada. Abre também com Ctrl+K.
- "Gerar sugestões" e "Ajustes por IA" ficam desabilitados sem volta válida, com dica explicando.

**Lista de voltas**
- "Volta virtual" no topo (o atual "Normalizar"), em cartão tracejado com "maioria de N voltas válidas"; desabilitada com dica quando há menos de 2 voltas válidas.
- Voltas válidas **agrupadas por setup** (cabeçalho com o nome e "N voltas"), cada linha com número, tempo em mono, **delta para a melhor volta da sessão** (+0.270) e uma barrinha proporcional ao delta.
- Melhor volta em roxo, com "melhor" no lugar do delta.
- Incompletas, inválidas e excluídas ficam **recolhidas** numa linha cinza no fim ("6 voltas incompletas ou excluídas"), que expande; as excluídas mostram "Restaurar". O checkbox "Só voltas válidas" sai.
- O × de excluir só aparece com o mouse em cima ou com foco na linha.

**Mapa**
- Cabeçalho: "Volta 16" + tempo em mono + selo roxo "melhor da sessão" quando for; nome do setup; à direita, barra de distribuição (understeer, neutro, oversteer) com a contagem. Na volta virtual: "Volta virtual · N voltas".
- **Traçado pintado por fase**: cada curva é dividida em entrada, meio e saída e cada trecho recebe a cor do lado da fase na volta mostrada (understeer azul, neutro cinza claro, oversteer laranja); fora das curvas e sem zona calibrada, o traçado fica na cor base. Para isso o minimapa passa a mandar, além dos pontos, o comprimento da volta e os limites de cada fase de cada curva (mesma regra de `_phase_masks`); a página converte distância em pontos (os pontos já são igualmente espaçados).
- Marcadores menores, numerados, na cor do pior lado da curva (como hoje); quando dois se sobrepõem (ex.: C5 e C6), um é deslocado para fora do traçado com uma linha guia. Selecionado: anel no destaque. Curva marcada pelo piloto: anel tracejado, como hoje.
- Dica ao passar o mouse: "Curva 5 · entrada neutro · meio neutro · saída oversteer".
- Marca de largada/chegada e seta do sentido.
- Rodapé: legenda em chips e chip "Zona neutra +0.02° a +0.84°"; clicar nele abre um popover com a explicação e "Calibrar com esta sessão" (o fluxo atual de calibrar). Sem zona: chip "Zona neutra não calibrada" com o mesmo popover.
- Sem mapa: estado vazio desenhado (seção 5.6).

**Abas da coluna direita** — Curva N · Sugestões (n) · Chat · Versões (n), com o Chat fora das abas a partir de 1700 px.
- Clicar numa curva no mapa abre a aba Curva.
- "Gerar sugestões" ou "Ajustes por IA" abre a aba Sugestões, que mostra o carregamento.
- Clicar num chip de curva (ex.: "C1 meio") em Sugestões ou no Chat seleciona a curva no mapa **sem trocar de aba**; o rótulo da aba Curva acompanha.
- Confirmar no Chat uma ação que gera sugestão: se o Chat é aba, aparece um aviso "Sugestão atualizada · Ver" em vez de trocar de aba; se é coluna fixa, a aba Sugestões é aberta.
- A aba escolhida não muda ao trocar de volta.

**Aba Curva**
- Cabeçalho: "Curva 5", "Frenagem 88 m antes do apex", selo amarelo "Zebra dianteira forte · 2.8 m/s²" quando passa do limite (por eixo).
- **Um cartão por fase** (Entrada, Meio, Saída): valor do balanço em mono e o lado em cor; quando fora da zona, a distância até ela; **régua de balanço** horizontal com a zona neutra sombreada, o zero marcado e o ponto da volta na cor do lado (a escala cobre a zona e o valor com folga); métricas em linha (vel. mín., folga — em laranja quando no mínimo configurado —, patinação na saída); controle segmentado Understeer · OK · Oversteer para a sensação.
- Linha da zebra: "Na zebra desta curva" com Instável (amarelo quando marcado) · OK.
- Volta virtual: cartões só de leitura, com os votos (u · o · n) e as sensações marcadas nas voltas reais.
- Sem curva escolhida: "Clique numa curva do mapa" com um desenho simples.

**Aba Sugestões**
- Cabeçalho: setup, voltas usadas, zona; selo de origem (Regras / IA · provedor / Chat).
- Avisos em lista amarela compacta.
- Cada proposta num cartão: check, nome do ajuste, **antes → depois** com seta, chip de cliques (+1 / −2), motivos recolhíveis (abertos por padrão quando são até 3), chips de curva clicáveis.
- "Sem problema" e "Sem ajuste nesta rodada" viram listas recolhíveis curtas.
- Oportunidades num bloco próprio, com a folga mínima por eixo como dois números grandes (dianteira, traseira) e o necessário para descer.
- **Rodapé fixo**: "Salvar nova versão · N mudanças" (primário), desabilitado sem nada marcado; depois de salvo, o rodapé mostra "Salvo como X. Carregue na garagem do LMU." O fluxo de escolher o setup base (erro 422) aparece nesta aba.
- Vazia: explicação curta e os dois botões de gerar.

**Chat** (aba ou coluna fixa)
- Balões: você à direita, IA à esquerda; Markdown simples (negrito, itálico, listas, código em linha), montado com escape seguro.
- Cartões de ação com Confirmar em destaque; confirmada/recusada como hoje, com ícone. Os chips de curva clicáveis do Chat ficam **só nos cartões de ação** (que já trazem curva e fase estruturadas); o texto livre da IA não é varrido atrás de "C5 saída" e o prompt do chat não muda (chamada do Claude, para não mexer na IA).
- Caixa de texto que cresce até ~5 linhas; Enter envia, Shift+Enter quebra linha.
- Perguntas sugeridas em chips quando a conversa está vazia (2–3 textos fixos em `strings.js`).
- "Nova conversa" e "Conversas anteriores" num menu do cabeçalho do chat; abrir uma antiga mostra a faixa "Conversa guardada (só leitura) · Voltar".
- O "pensando… N s" atual fica, com o novo visual.

**Aba Versões**
- **Linha do tempo** das versões da linhagem (V1 → V3): nome, voltas válidas, melhor volta (roxo na melhor de todas), excluídas; "Comparar com a anterior" entre elas; "Salvar como _Vn" para setup sem arquivo; ambíguo com o aviso atual.
- Comparação: veredito grande (Melhor / Pior / Inconclusivo), motivos, avisos; tabela por curva com **cabeçalho agrupado por fase** e **deltas coloridos** onde menor é melhor (desvio de vel. mín. e de frenagem: verde se caiu, vermelho se subiu); balanço por fase mostra antes → depois sem cor de julgamento; zebra antes → depois com o resultado colorido.

**Configurações** (diálogo maior)
- Navegação lateral por seções: **Análise** (folga mínima, patinação, zona neutra ×2, mudanças por rodada, curva rápida), **Zebras e altura** (os 4 de zebra e a folga extra para descer), **Comparação** (os 6 de comparar), **Pastas** (pasta de setups), **IA** (o bloco atual: provedor, modelo, tempo limite, chave, testar).
- Unidade como sufixo dentro do campo, rótulo curto e ajuda em uma linha abaixo; rodapé fixo com Cancelar e Salvar.
- Erro de um campo: a seção dele é aberta e o campo recebe foco e a mensagem.

### 5.6 Estados vazios, avisos e carregamento

- **Sem sessões**: na área do mapa, os passos: abrir o LMU, ativar *Enable Plugins*, dar algumas voltas; a pílula de conexão mostra o estado.
- **Sessão sem volta válida**: mensagem e botão "Abrir a última sessão com voltas válidas" quando existir.
- **Avisos (toasts)**: pilha no canto inferior direito, com ícone, botão de fechar e, quando cabe, uma ação (excluir volta → "Desfazer", que restaura a volta). Erro fica até ser fechado; informação some em ~6 s.
- **Carregamento**: esqueleto nos painéis enquanto a volta/sessão carrega (o conteúdo antigo continua até o novo chegar, como hoje, mas com o esqueleto quando não há nada para mostrar); barra fina no topo da área que está carregando; spinner no botão que disparou.
- **Diálogo de confirmação próprio** para ações destrutivas (nova conversa, apagar conversa).

### 5.7 Atalhos

- ↑ / ↓: volta anterior / próxima (válidas e a virtual, na ordem da lista).
- Dígitos: selecionam a curva (dois dígitos digitados em até ~0,6 s formam o número, ex.: 1 e 3 → C13).
- Ctrl+K: abre o seletor de sessão. Esc: fecha menu, popover, gaveta ou diálogo.
- Atalhos não disparam com o foco numa caixa de texto.

### 5.8 Acessibilidade (manter e estender)

Mantém o que existe (`aria-label`, `aria-pressed`, foco visível, `aria-live` nos painéis). Abas com `tablist/tab/tabpanel` e setas; menus e popovers com foco preso e devolvido; cor nunca sozinha (letras U/O nos marcadores e rótulos nos cartões continuam).

### 5.9 Etapas de entrega (um plano por etapa)

1. **Bugs** — seção 5.1, sobre a tela atual.
2. **Fundação** — tokens, fontes e ícones dentro do app, componentes compartilhados, divisão do CSS/JS em arquivos, testes cobrindo a pasta `web/`, janela (5.2), barra superior nova.
3. **Estrutura** — layout por largura (5.4), abas, chat como coluna fixa nas telas largas, lista de voltas nova, seletor de sessão.
4. **Dado no visual** — traçado por fase (inclui a mudança no minimapa), cartões da curva com régua, Sugestões com rodapé fixo, Versões com linha do tempo e deltas.
5. **Acabamento** — Configurações em seções, chat com balões/Markdown/perguntas sugeridas, avisos com Desfazer, esqueletos, transições, atalhos, estados vazios.

Cada etapa deixa o app usável e melhor que a anterior; dá para parar em qualquer uma.

Planos detalhados (chamada do Claude): as etapas 1 e 2 ganham plano agora; as etapas 3, 4 e 5 ganham plano quando a anterior terminar, porque dependem da divisão de arquivos e dos componentes criados na etapa 2. Este documento já fixa o que cada uma entrega.

### 5.10 Como conferir

- Testes automáticos: os atuais continuam passando; cada mudança de comportamento no Python ganha teste (B3, B4 se ficar no servidor, B5, minimapa com fases, estado da janela); funções puras da página (formatação de tempo/delta/balanço, escala da régua, agrupamento de voltas, conversão distância → ponto, Markdown com escape) ganham testes rodados com `node --test` a partir do pytest, pulados sem Node, como o `node --check` de hoje.
- Conferência visual a cada etapa: o app rodando sobre uma **cópia** de sessões gravadas (sem o jogo e sem tocar nos dados reais), com capturas em ~960, 1280, 1920 e 2560 px de largura, comparadas com o conceito guardado ao lado deste documento.

## 6. Deixado para o construtor

- Valores finos de cor, espaçamento e larguras de coluna dentro dos papéis e regras acima.
- Como guardar o comprimento das voltas para que B3 não deixe a abertura lenta.
- Algoritmo de deslocamento dos marcadores que se sobrepõem e a escala exata da régua de balanço.
- Nomes e divisão exata dos módulos JS e arquivos CSS.
- Os textos novos de `strings.js` (curtos, em português, termos de dinâmica em inglês).
- Subconjunto exato dos arquivos de fonte (pesos e caracteres latinos) e a forma de registrar as licenças (pasta das fontes e créditos no README).
