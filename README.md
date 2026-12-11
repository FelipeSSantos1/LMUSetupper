# LMU Setup Coach

Ajuste fino de setups do **Le Mans Ultimate** para o estilo de cada piloto: o app lê a telemetria
e o setup atual, analisa as voltas curva a curva e gera versões novas do setup (`_V2`, `_V3`, ...)
sem sobrescrever o original.

Status: fundação (Plano 1). Veja `docs/superpowers/specs/` (design) e `docs/superpowers/plans/`.

## Desenvolvimento

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\pytest
```

## Licença e créditos

GPLv3 (ver `LICENSE`). Partes deste projeto são derivadas do
[TinyPedal](https://github.com/TinyPedal/TinyPedal) (GPLv3) e incluem o
`pyLMUSharedMemory` (MIT), distribuído com o TinyPedal.
