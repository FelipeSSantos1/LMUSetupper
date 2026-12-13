# LMU Setup Coach

Ajuste fino de setups do **Le Mans Ultimate** para o estilo de cada piloto: o app lê a telemetria
e o setup atual, analisa as voltas curva a curva e gera versões novas do setup (`_V2`, `_V3`, ...)
sem sobrescrever o original.

Status: os planos 1 a 6 estão prontos (gravação, análise por curva, sugestões, janela, IA e comparação
de versões), mais o chat com a IA. Veja `docs/superpowers/specs/` (design) e `docs/superpowers/plans/`.

## Usar o app

Com o ambiente criado (veja "Desenvolvimento" abaixo), abra a janela do app:

```powershell
.venv\Scripts\pip install -e ".[app]"
.venv\Scripts\python -m lmu_setup_coach.app
```

Para usar DeepSeek ou Gemini na IA, instale também `.[ai]`. O Claude CLI não precisa de chave.

O painel **Chat com a IA** (coluna da direita) responde perguntas sobre a sessão aberta e propõe ações, como marcar uma sensação ou mudar um ajuste, que só valem depois do seu **Confirmar**. **Nova conversa** guarda a anterior em *Conversas anteriores*. O roteiro para testar com a IA de verdade é a Q13 em `docs/spikes.md`.

O app também mede a reação do carro nas zebras de cada curva (por eixo) e propõe dampers fast mais macios quando ela é forte. Em "Oportunidades" ele mostra a folga do chão e sugere descer o carro **em par** (frente e traseira juntas) ou endurecer a mola, só quando a telemetria mostra margem.

## Gerar o .exe

Na pasta do projeto, com o `.venv` já criado:

```powershell
powershell -File packaging\build_exe.ps1
```

O script instala as dependências do empacotamento, gera `dist\LMUSetupCoach\LMUSetupCoach.exe` com o
PyInstaller e roda o `--selftest` do resultado. No fim devem aparecer `selftest ok` e `Pronto: ...`.

- Copie a pasta **inteira** `dist\LMUSetupCoach` para onde quiser; o `.exe` precisa dos arquivos ao lado dele.
- Sem terminal, o resultado do `--selftest` vai para um arquivo:
  `LMUSetupCoach.exe --selftest --selftest-out resultado.txt`.
- Requisitos, onde ficam os dados e como desinstalar: [docs/instalacao.md](docs/instalacao.md).

## Desenvolvimento

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\pytest
```

Para ver a página sem o jogo, numa cópia das suas sessões: `.venv\Scripts\python -m lmu_setup_coach.preview` e abra o endereço impresso.

## Licença e créditos

GPLv3 (ver `LICENSE`). Partes deste projeto são derivadas do
[TinyPedal](https://github.com/TinyPedal/TinyPedal) (GPLv3) e incluem o
`pyLMUSharedMemory` (MIT), distribuído com o TinyPedal.

Fontes empacotadas em `lmu_setup_coach/web/fonts/`: Inter e JetBrains Mono (SIL OFL 1.1; licenças em
`LICENSE-Inter.txt` e `LICENSE-JetBrainsMono.txt` na mesma pasta).
Ícones: Lucide (`lucide-static` 1.91.0, licença ISC; texto em `lmu_setup_coach/web/icons/LICENSE-Lucide.txt`), reunidos em `icons/icons.svg`.
