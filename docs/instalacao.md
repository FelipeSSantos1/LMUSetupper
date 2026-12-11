# Instalação do LMU Setup Coach

## O que você precisa

- Windows 11 com o **Microsoft Edge WebView2** (já vem no Windows 11 atualizado). Sem ele, a janela do app não abre e o app avisa numa caixa de diálogo. (O modo `--browser` só existe ao rodar com Python num terminal: `python -m lmu_setup_coach.app --browser`; o `.exe` não tem terminal para encerrá-lo.)
- Le Mans Ultimate com **Settings > Gameplay > Enable Plugins** ligado (é o que libera a telemetria).
- Para usar a IA com o **Claude CLI**: o `claude` instalado e logado neste PC. DeepSeek e Gemini só pedem a chave, salva nas Configurações.

## Instalar

1. Gere o pacote (na pasta do projeto, uma vez, com o `.venv` criado): `powershell -File packaging\build_exe.ps1`.
2. Copie a pasta inteira `dist\LMUSetupCoach` para onde quiser (por exemplo, `C:\Apps\LMUSetupCoach`). O `.exe` precisa das pastas ao lado dele.
3. Abra `LMUSetupCoach.exe`. Se o Windows avisar sobre um app desconhecido, é porque o `.exe` não é assinado.

## Onde ficam os seus dados

`%APPDATA%\LMUSetupCoach\` — gravações (`recordings`), mapas das pistas, zonas neutras, `settings.json`. As chaves de API ficam no Credential Manager do Windows, nunca nesta pasta. Os setups `_Vn` são gravados na pasta de setups do LMU (`...\UserData\player\Settings\<pista>`), nunca por cima de um arquivo existente.

## Conferir o pacote sem abrir o jogo

```powershell
Start-Process -FilePath .\LMUSetupCoach.exe -ArgumentList "--selftest","--selftest-out","$env:TEMP\selftest.txt" -Wait; Get-Content "$env:TEMP\selftest.txt"
```

Deve mostrar `selftest ok`.

## Desinstalar

Apague a pasta do app. Para tirar também os dados: apague `%APPDATA%\LMUSetupCoach`. Chaves de API: Credential Manager do Windows, entradas `LMUSetupCoach`.
