# Fase 0 — Roteiro dos spikes (com o LMU aberto)

Rode os comandos no PowerShell, na pasta do projeto, com o venv:

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike --help
```

Preencha cada **Achado** e me mande este arquivo de volta (ou só cole os achados no chat).

Pré-requisito: no LMU, *Settings > Gameplay > Enable Plugins = ON*.

---

## Q9 — Nomes do carro e da pista
Entre na pista (no carro) em 2–3 pistas diferentes e rode:

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike session-info
```

Compare `track_name` com o nome da subpasta em `...\UserData\player\Settings`.

**Achado (2026-12-11, da sessão gravada):** `track_name = "Watkins Glen International"` — igual à subpasta. Carro: `vehicle_name = "Z06GT3R Custom Team 2026 #397:CS"`, `vehicle_model = "Chevrolet Corvette Z06 LMGT3."`, `vehicle_class = "GT3"`. **Nenhum bate com o `VehicleClassSetting` do .svm** (`"Corvette_Z06_LMGT3R GT3 WEC2026"`) → o vínculo carro ↔ .svm tem de vir do REST da garagem (Q8) ou do .svm carregado. Falta conferir outras pistas.

## Q6 + Q1 — Sessão de gravação (taxa da telemetria e toque do assoalho)
Uma sessão só responde as duas:

1. Pista com ondulações e zebras (Sebring ou Bahrain), Corvette com um setup HYMO.
2. No box, dentro do carro, alt-tab e rode:
   ```powershell
   .venv\Scripts\python -m lmu_setup_coach.spike record
   ```
3. Volte ao jogo: **1 volta de saída + 5 voltas rápidas e limpas + volta de entrada no box** (~15 min). Dirija no seu ritmo normal de treino; não precisa prestar atenção em nada.
4. A cada volta fechada a janela imprime `Volta N · tempo · válida`. Com 5 voltas "válidas", entre no box.
5. No box, alt-tab e **Ctrl+C**. A última linha mostra a taxa (`→ NN Hz`).

O toque do assoalho é detectado pelos dados, não pelo piloto: o gravador salva altura do carro por roda, aceleração vertical, curso da suspensão e do 3º elemento, carga dos pneus, tipo de superfície (para separar zebra de assoalho) e o registro de impacto do jogo. As voltas ficam em `%APPDATA%\LMUSetupCoach\recordings\`.

**Achado (2026-12-11, Watkins Glen, Corvette, 5 voltas válidas 1:47.6–1:49.0):**
- **Q6:** `81672 amostras em 870.4s → 93.8 Hz`. Modo "copy" estável durante ~15 min.
- **`lap_dist` (scoring) só atualiza a ~5 Hz**; número da volta e telemetria a ~94 Hz. Isso causava corte de volta na linha de chegada (corrigido, `fix: não corta a volta...`). Na análise (Plano 2), a posição ao longo da volta deve ser interpolada (por `mPos`/velocidade), não lida direto de `lap_dist`.
- **Q1 — o jogo não informa toque do assoalho diretamente.** `last_impact_mag` ficou 0 a sessão inteira (só registra batidas).
- Alturas por roda perto de 0 (até −5 mm) e picos de aceleração vertical (+13 m/s²) aconteceram **só em zebra** (`surface = 5`; ex.: volta 4 a ~2500 m lado esquerdo, volta 5 a ~2960 m lado direito). → filtrar zebra/grama (`surface` 5 e 2) é obrigatório.
- No asfalto, a menor altura dianteira (`front_ride_height`) foi **17–23 mm**, sempre nos mesmos pontos: frenagem da T1 (~240 m), trecho rápido ~1820 m e frenagem do Inner Loop/Bus Stop (~3175–3240 m). Nada perto de 0 → nesta sessão, com este setup HYMO, provavelmente o assoalho não tocou no asfalto.
- **Batente (packer) é visível:** a deflexão da suspensão dianteira esquerda encosta num teto (~42 mm) em centenas de amostras por volta.
- **Decisão proposta para o Plano 2:** em vez de "tocou / não tocou", mostrar por curva a **folga mínima até o chão no asfalto** (e o uso do batente), com alerta abaixo de um limite configurável, e comparar essa folga entre versões do setup.

## Q2 / Q5 / Q8 — JSON da garagem
Com o carro **na garagem** (tela de setup aberta), rode:

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike dump-garage --out garage.json
```

Observação: com o jogo aberto fora da garagem o endpoint respondeu **404** durante o desenvolvimento. Teste: (a) na tela de setup, (b) no carro na pista, (c) no menu. Anote em qual funciona.
Depois verifique no `garage.json`: traz mín/máx/passo de cada ajuste? traz o **nome do setup** carregado?

**Achado (2026-12-11, Watkins Glen, tela de setup aberta):**
- **Q2:** funciona com a tela de setup aberta (fora dela dava 404). 173 chaves: `VM_*` (gerais, ex. `VM_FRONT_ANTISWAY`) e `WM_*-W_FL/FR/RL/RR` (por roda, ex. `WM_CAMBER-W_FL`), além de `gearGraph`, `symmetric`. Cada ajuste traz `value` (índice do clique, o mesmo número do `.svm`), `stringValue` (texto legível), `minValue`, `maxValue`, `available`, `lastSavedStringValue`.
- **Q5 respondida:** faixa vem do jogo. `maxValue` parece ser a **quantidade de opções** (faixa válida `0..maxValue-1`): pressão do freio `value=80` = "120 kgf (100%)" com `maxValue=81`; ARB `maxValue=29` (P0–P28). Confirmar com 1–2 ajustes no limite.
- **Q8:** o JSON **não traz o nome do setup**. Mas dá para identificar o `.svm` carregado comparando os valores com os arquivos da pasta da pista: 9 de 9 ajustes testados bateram **só** com `FSS Corvette 1.5.0.svm`. → estratégia do app: casar REST × `.svm` da pasta da pista; se houver empate ou nenhum, o piloto escolhe.
- É preciso uma tabela de nomes REST ↔ `.svm` (ex.: `VM_FRONT_ANTISWAY` ↔ `[SUSPENSION] FrontAntiSwaySetting`, `WM_CAMBER-W_FL` ↔ `[FRONTLEFT] CamberSetting`) — o `LMU_CARSETUP_MAP` do TinyPedal serve de base.
- `stringValue` dá o texto legível de cada clique → o app pode reescrever o comentário `//...` do `.svm` corretamente para o valor atual; para outros cliques, só depois de vê-los (ou removendo o comentário, a confirmar na Q3).

## Q3 — O jogo aceita um `_V2` gerado?
1. Escolha um setup, ex. `HYMO 1.4.3 Z06 BAH ER`.
2. Veja os ajustes: `.venv\Scripts\python -m lmu_setup_coach.spike svm-info "<caminho do .svm>"`.
3. Gere uma cópia com a barra dianteira 1 clique mais mole:

```powershell
.venv\Scripts\python -c "from pathlib import Path; from lmu_setup_coach.core.setup_store import save_new_version, ChangeRecord; p=Path(r'<caminho do .svm>'); print(save_new_version(p, [ChangeRecord('SUSPENSION','FrontAntiSway',13,12,'spike Q3',[],'manual')]))"
```
(troque 13 pelo valor atual mostrado no passo 2)

4. Na garagem do LMU, sem reiniciar o jogo: o `_V2` aparece na lista? Carrega? A barra dianteira mostra o valor novo?

**Achado (2026-12-11):** `FSS Corvette 1.5.0_V2.svm` gerado pelo app com `FrontAntiSwaySetting=9` (comentário `//` removido). **Sem reiniciar o jogo:** aparece na lista da garagem, carrega e mostra P9. → Gravar `.svm` na pasta da pista funciona; o comentário legível é opcional para o jogo.

## Faixas de cliques (apoio à Q5)

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike ranges --car "Corvette_Z06_LMGT3R GT3 WEC2026"
```

Compare 2–3 linhas com o que a garagem permite (ex.: ARB dianteira vai de quanto a quanto?).

**Achado:**

## Q4 — Escrita de setup via REST (opcional)
Se souber abrir `http://localhost:6397/` no navegador com o jogo aberto, veja se há documentação (Swagger) das rotas `/rest/garage/...`.

**Achado:**

## Q10 — IA: chaves e modelos reais (DeepSeek, Gemini e Claude CLI)
Os testes automáticos nunca chamam a rede nem usam a sua chave: DeepSeek e Gemini só foram exercitados com provedores falsos. Este passo confere os de verdade.

1. Instale os pacotes opcionais (só o Claude CLI dispensa isso):
   ```powershell
   .venv\Scripts\pip install -e ".[ai]"
   ```
2. Abra o app (`.venv\Scripts\python -m lmu_setup_coach.app`) → **Configurações** → seção **IA**.
3. **Claude CLI** (padrão, sem chave): clique em **Testar conexão**. Pelo terminal dá o mesmo: `.venv\Scripts\python -m lmu_setup_coach.spike ai-test`.
4. **DeepSeek**: escolha o provedor, cole a chave, **Salvar chave** (ela vai para o Credential Manager do Windows e nunca mais aparece na tela), **Testar conexão**. O modelo padrão é `deepseek-flash`; se a conta não tiver esse nome, escreva o nome certo no campo **Modelo**.
5. **Gemini**: o mesmo. O modelo padrão é `gemini-2.5-flash`. **Atenção:** no plano gratuito, o Google pode usar os dados enviados para melhorar os produtos dele. O app envia só estatísticas agregadas por curva e fase.
6. Numa sessão real, com algumas sensações marcadas, clique em **Ajustes recomendados (IA)** e compare com **Sugestões** (as regras). Pelo terminal: `suggest --ia`.

**Achado — Claude CLI (2026-12-11, chamada real, cópia temporária da gravação de Watkins Glen, setup FSS Corvette 1.5.0, sensação marcada: C3 meio = understeer, `claude` 2.1.345):** respondeu em cerca de 9 s e a resposta passou pelo validador (`Origem: IA (Claude CLI)`), com 3 mudanças de 1 clique cada: barra dianteira −1, asa traseira −1 e controle de tração +1, cada uma com o motivo. O comando rodou sem `--save` e nada foi criado fora da pasta temporária.

**Achado — DeepSeek (modelo que funcionou, limite de uso, tempo de resposta):**

**Achado — Gemini (modelo que funcionou, limites do plano gratuito, tempo de resposta):**

---

## Q11 — O .exe e a comparação de versões (com o jogo aberto)
Este passo só você consegue fazer: abrir o `.exe` de verdade e dirigir.

1. Gere o `.exe` (uma vez, na pasta do projeto): `powershell -File packaging\build_exe.ps1`. No fim deve aparecer `selftest ok` e `Pronto: ...\dist\LMUSetupCoach\LMUSetupCoach.exe`.
2. Com o LMU aberto e o carro na pista, abra `dist\LMUSetupCoach\LMUSetupCoach.exe`. A janela abre sozinha? A barra de cima mostra **LMU conectado** e o setup?
3. Dê 5 voltas limpas com um setup (por exemplo, o HYMO original) e entre no box. Marque o que sentiu, clique em **Sugestões** e **Salvar como _Vn**.
4. Carregue o `_V2` na garagem e dê mais 5 voltas. Volte ao app: em **Versões do setup**, clique em **Comparar com ...**. O veredito (**Melhor**, **Pior** ou **Inconclusivo**) bate com a sua sensação? Os avisos de condição (combustível, temperatura da pista, pressão) fazem sentido?
5. Troque o setup na garagem para algo que não tenha arquivo e dê 5 voltas. A lista mostra **Versão sem nome**? **Salvar como _Vn** grava o arquivo e a versão passa a ter nome?

**Achado:**

---

## Q12 — Zebras, margens e dampers (com o jogo aberto)
Só você consegue confirmar se o fast damper mais macio acalma a zebra de verdade. O app mede e compara; o carro diz o resto.

1. Com um setup nomeado (por exemplo `FSS Corvette 1.5.0_V6`), dê 5 voltas limpas em Watkins Glen, **passando pelas zebras como você faz normalmente**. Volte ao box.
2. No app, abra uma volta: o painel de cada curva mostra **Zebra dianteira/traseira: x m/s · y m/s²**, com a palavra **forte** quando passa do limite (Configurações → "Zebra forte a partir de ...").
3. Clique em **Sugestões**. Zebra forte em 2 voltas ou mais vira um problema da categoria *zebra*, com 1 clique no fast bump ou fast rebound **mais macio** do eixo afetado. A lista **Oportunidades (sem problema medido)** mostra a folga mínima de cada eixo e, se houver margem nos dois eixos, descer a altura **em par** (frente e traseira juntas).
4. Salve como `_Vn`, carregue na garagem e dê mais 5 voltas passando pelas mesmas zebras.
5. Em **Versões do setup**, compare as duas. Abaixo do veredito aparece, por curva e eixo, a zebra antes e depois (m/s²). O veredito não muda por causa dela.
6. A zebra caiu? O carro ficou menos instável nela? E a folga do chão ficou igual?

**Achado:**

---

## Q13 — Conversa real com a IA (com o jogo aberto ou com uma sessão já gravada)
Só você confirma se a conversa com o Claude CLI (ou DeepSeek/Gemini) faz sentido na prática. Use o provedor que você escolheu em Configurações; o Claude CLI usa a sua assinatura.

1. Abra o `.exe` (ou `python -m lmu_setup_coach.app`) e escolha uma sessão com 2 ou mais voltas válidas.
2. No painel **Chat com a IA**, pergunte: "por que o app sugeriu o que sugeriu?" e clique em **Enviar**. Confira que aparece o círculo girando com "pensando… N s", com os segundos contando, que **Enviar** e **Nova conversa** ficam desabilitados e que, quando a resposta chega, o indicador some e a resposta aparece.
3. Peça: "marca a C7 meio como oversteer". A resposta deve trazer um cartão **Marcar C7 meio como oversteer na volta N** com o botão **Confirmar**. Confirme e veja o anel de "você marcou algo" na C7 e o botão **oversteer** pintado no painel da curva.
4. Peça uma mudança, por exemplo "quero mais rotação no meio das curvas". Confirme um cartão de mudança: ela entra nas Sugestões com **Origem: chat**. Clique em **Salvar como nova versão (_Vn)**.
5. Abra o `_Vn.json` ao lado do `.svm` novo: cada mudança do chat deve ter `"origin": "chat"` e o motivo.
6. Peça algo que o app deve recusar (por exemplo, uma mudança contra uma sensação que você marcou): o cartão aparece cinza, com "Recusada: ...", sem botão.
7. Clique em **Nova conversa** e confirme. A conversa some do painel e aparece em **Conversas anteriores**; abra-a (só leitura, sem caixa de texto) e depois use **Apagar de vez**.
8. Feche e reabra o app: a conversa atual da sessão continua lá.

Perguntas: a IA respondeu em português e usou as suas marcações? Ela propôs algo contra o que você marcou? O tempo de resposta do Claude CLI foi aceitável?

**Achado:**

---

## Decisão (preencher no fim)
- [x] Gravar `.svm` na pasta de setups (padrão) — confirmado na Q3
- [ ] Exportar texto para digitar na garagem (fallback)
