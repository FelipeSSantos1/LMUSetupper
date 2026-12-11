"""Ponto de entrada do .exe (o PyInstaller precisa de um script; o pacote usa imports relativos)."""

from lmu_setup_coach.app import main

raise SystemExit(main())
