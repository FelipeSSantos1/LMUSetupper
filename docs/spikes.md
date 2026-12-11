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

**Achado:**

## Q6 — Taxa real da telemetria
Grave ~5 minutos dando voltas:

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike record
```

Ctrl+C para parar. Anote a linha final `... → NN Hz`. As voltas ficam em `%APPDATA%\LMUSetupCoach\recordings\`.

**Achado:**

## Q1 — Toque do assoalho
Grave voltas numa pista com compressões/zebras fortes (ex.: Sebring, Bahrain C1/C10). Anote **quais curvas** e **em quais voltas** você sentiu/ouviu o carro batendo no chão. Eu cruzo com `ride_height_*`, `front_ride_height`, `rear_ride_height` e `*_3rd_deflection` nos CSVs.

**Achado:**

## Q2 / Q5 / Q8 — JSON da garagem
Com o carro **na garagem** (tela de setup aberta), rode:

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike dump-garage --out garage.json
```

Observação: com o jogo aberto fora da garagem o endpoint respondeu **404** durante o desenvolvimento. Teste: (a) na tela de setup, (b) no carro na pista, (c) no menu. Anote em qual funciona.
Depois verifique no `garage.json`: traz mín/máx/passo de cada ajuste? traz o **nome do setup** carregado?

**Achado:**

## Q3 — O jogo aceita um `_V2` gerado?
1. Escolha um setup, ex. `HYMO 1.4.3 Z06 BAH ER`.
2. Veja os ajustes: `.venv\Scripts\python -m lmu_setup_coach.spike svm-info "<caminho do .svm>"`.
3. Gere uma cópia com a barra dianteira 1 clique mais mole:

```powershell
.venv\Scripts\python -c "from pathlib import Path; from lmu_setup_coach.core.setup_store import save_new_version, ChangeRecord; p=Path(r'<caminho do .svm>'); print(save_new_version(p, [ChangeRecord('SUSPENSION','FrontAntiSway',13,12,'spike Q3',[],'manual')]))"
```
(troque 13 pelo valor atual mostrado no passo 2)

4. Na garagem do LMU, sem reiniciar o jogo: o `_V2` aparece na lista? Carrega? A barra dianteira mostra o valor novo?

**Achado:**

## Faixas de cliques (apoio à Q5)

```powershell
.venv\Scripts\python -m lmu_setup_coach.spike ranges --car "Corvette_Z06_LMGT3R GT3 WEC2026"
```

Compare 2–3 linhas com o que a garagem permite (ex.: ARB dianteira vai de quanto a quanto?).

**Achado:**

## Q4 — Escrita de setup via REST (opcional)
Se souber abrir `http://localhost:6397/` no navegador com o jogo aberto, veja se há documentação (Swagger) das rotas `/rest/garage/...`.

**Achado:**

---

## Decisão (preencher no fim)
- [ ] Gravar `.svm` na pasta de setups (padrão)
- [ ] Exportar texto para digitar na garagem (fallback)
