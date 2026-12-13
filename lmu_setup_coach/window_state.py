"""Geometria da janela do app: abre maximizada, lembra tamanho, posição e monitor."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from .core.atomic import atomic_write_text

log = logging.getLogger(__name__)

MIN_SIZE = (900, 600)
RESTORE_FRAC = 0.85
FILE_NAME = "window.json"
# O Windows põe a janela minimizada em torno de (-32000, -32000); o pywebview divide pela
# escala da tela (150% -> ~-21333). Sem lista de monitores, qualquer coisa além disto é descartada.
MINIMIZED_POS = -10000


@dataclass(frozen=True)
class Screen:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class WindowState:
    maximized: bool
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Geometry:
    x: int | None
    y: int | None
    width: int
    height: int
    maximized: bool


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def load_window_state(app_dir: Path) -> WindowState | None:
    try:
        d = json.loads((Path(app_dir) / FILE_NAME).read_text("utf-8"))
        vals = [d["x"], d["y"], d["width"], d["height"]]
        if not isinstance(d["maximized"], bool) or not all(_is_int(v) for v in vals):
            return None
        return WindowState(d["maximized"], *vals)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def save_window_state(app_dir: Path, st: WindowState) -> None:
    data = {"maximized": st.maximized, "x": st.x, "y": st.y, "width": st.width, "height": st.height}
    try:
        atomic_write_text(Path(app_dir) / FILE_NAME, json.dumps(data))
    except OSError as e:
        log.warning("não foi possível salvar o estado da janela: %s", e)


def _centered(s: Screen, maximized: bool) -> Geometry:
    w, h = round(s.width * RESTORE_FRAC), round(s.height * RESTORE_FRAC)
    return Geometry(s.x + (s.width - w) // 2, s.y + (s.height - h) // 2, w, h, maximized)


def _screen_at(screens: list[Screen], x: int, y: int) -> Screen | None:
    px, py = x + 50, y + 50
    return next((s for s in screens if s.x <= px < s.x + s.width and s.y <= py < s.y + s.height), None)


def initial_geometry(saved: WindowState | None, screens: list[Screen]) -> Geometry:
    if not screens:
        return Geometry(None, None, 1280, 820, saved.maximized if saved else True)
    primary = next((s for s in screens if s.x == 0 and s.y == 0), screens[0])
    if saved is None:
        return _centered(primary, True)
    home = _screen_at(screens, saved.x, saved.y)
    if saved.maximized:
        return _centered(home or primary, True)
    if home is None:
        return _centered(primary, False)
    w = min(max(saved.width, MIN_SIZE[0]), home.width)
    h = min(max(saved.height, MIN_SIZE[1]), home.height)
    x = min(max(saved.x, home.x), home.x + home.width - w)
    y = min(max(saved.y, home.y), home.y + home.height - h)
    return Geometry(x, y, w, h, False)


class WindowTracker:
    """Guarda os últimos valores que a janela informou, para salvar ao fechar.

    Cada evento do pywebview chega na sua própria thread e o WinForms avisa Move/Resize
    antes de "minimizada"; por isso posição fora de todos os monitores e tamanho abaixo do
    mínimo são descartados mesmo sem o aviso de minimizada ter chegado.
    """

    def __init__(self, start: Geometry, screens: list[Screen] | None = None) -> None:
        self._screens = list(screens or [])
        self._maximized = start.maximized
        self._minimized = False
        self._x = start.x if start.x is not None else 0
        self._y = start.y if start.y is not None else 0
        self._w = start.width
        self._h = start.height

    def on_moved(self, x: int, y: int) -> None:
        if self._minimized or x <= MINIMIZED_POS or y <= MINIMIZED_POS:
            return
        if self._screens and _screen_at(self._screens, x, y) is None:
            return
        self._x, self._y = x, y

    def on_resized(self, width: int, height: int) -> None:
        if self._minimized or width < MIN_SIZE[0] or height < MIN_SIZE[1]:
            return
        self._w, self._h = width, height

    def on_minimized(self) -> None:
        self._minimized = True

    def on_maximized(self) -> None:
        self._minimized = False
        self._maximized = True

    def on_restored(self) -> None:
        self._minimized = False
        self._maximized = False

    def state(self) -> WindowState:
        return WindowState(self._maximized, self._x, self._y, self._w, self._h)
