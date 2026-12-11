# Gera dist\LMUSetupCoach\LMUSetupCoach.exe e confere o resultado com --selftest.
# Uso (na pasta do projeto): powershell -File packaging\build_exe.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Crie o ambiente antes: py -3.12 -m venv .venv" }

# app = janela (pywebview); ai = SDKs do DeepSeek/Gemini (o .exe não tem pip); build = PyInstaller.
& $py -m pip install -e ".[app,ai,build]"
if ($LASTEXITCODE -ne 0) { throw "pip falhou" }
& $py -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\lmu_setup_coach.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

$exe = Join-Path $root "dist\LMUSetupCoach\LMUSetupCoach.exe"
if (-not (Test-Path $exe)) { throw "O .exe não foi gerado" }
$out = Join-Path $env:TEMP "lmu_setup_coach_selftest.txt"
Remove-Item $out -ErrorAction SilentlyContinue
$p = Start-Process -FilePath $exe -ArgumentList "--selftest", "--selftest-out", $out -Wait -PassThru
if (Test-Path $out) { Get-Content $out }
if ($p.ExitCode -ne 0) { throw "O selftest do .exe falhou (código $($p.ExitCode))" }
Write-Host "Pronto: $exe"
