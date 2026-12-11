# -*- mode: python ; coding: utf-8 -*-
# Gera dist/LMUSetupCoach/LMUSetupCoach.exe (pasta, não arquivo único: abre mais rápido
# e o antivírus reclama menos). Use packaging/build_exe.ps1.
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

root = Path(SPECPATH).parent

hidden = collect_submodules("lmu_setup_coach") + [
    "webview",
    "keyring.backends.Windows",
    "keyring.backends.fail",
    "keyring.backends.null",
]
datas = [
    (str(root / "lmu_setup_coach" / "web"), "lmu_setup_coach/web"),
    (str(root / "LICENSE"), "."),
]
# O keyring descobre os backends pelos metadados do pacote.
datas += copy_metadata("keyring")

a = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root)],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "PyQt5", "PyQt6", "PySide2", "PySide6", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LMUSetupCoach",
    console=False,  # app de janela: sem terminal; o resultado do --selftest vai para um arquivo
)
coll = COLLECT(exe, a.binaries, a.datas, name="LMUSetupCoach")
