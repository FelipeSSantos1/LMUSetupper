"""Leitura e escrita fiel de arquivos de setup .svm do Le Mans Ultimate.

O arquivo é preservado linha a linha (inclusive finais de linha mistos);
só as linhas de ajuste alteradas são reescritas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")
_SETTING_RE = re.compile(r"^(?P<key>\w+?)Setting=(?P<index>-?\d+)(?://(?P<display>.*))?$")
_VEHICLE_RE = re.compile(r'^VehicleClassSetting="(?P<v>.*)"\s*$')

NON_ADJUSTABLE = {"non-adjustable", "n/a", "fixed"}


@dataclass(frozen=True)
class SettingLine:
    section: str
    key: str
    index: int
    display: str | None
    line_no: int


class SvmDocument:
    def __init__(self, lines: list[str]):
        self.lines = lines
        self.vehicle_class: str | None = None
        self._settings: dict[tuple[str, str], SettingLine] = {}
        section: str | None = None
        for no, raw in enumerate(lines):
            line = raw.rstrip("\r\n")
            if section is None:
                m = _VEHICLE_RE.match(line)
                if m:
                    self.vehicle_class = m.group("v")
                    continue
            m = _SECTION_RE.match(line)
            if m:
                section = m.group(1)
                continue
            if section is None:
                continue
            m = _SETTING_RE.match(line)
            if m:
                s = SettingLine(section, m.group("key"), int(m.group("index")), m.group("display"), no)
                self._settings[(section, s.key)] = s

    def settings(self) -> list[SettingLine]:
        return list(self._settings.values())

    def get(self, section: str, key: str) -> SettingLine | None:
        return self._settings.get((section, key))


_LINE_RE = re.compile(r"[^\n]*\n|[^\n]+$")


def parse_svm(text: str) -> SvmDocument:
    # Divide só em "\n" (str.splitlines também quebraria em \x85,   etc.).
    return SvmDocument(_LINE_RE.findall(text))


def read_svm(path: Path) -> SvmDocument:
    with open(path, encoding="utf-8", newline="") as f:
        return parse_svm(f.read())


def _line_ending(raw: str) -> str:
    if raw.endswith("\r\n"):
        return "\r\n"
    if raw.endswith("\n") or raw.endswith("\r"):
        return raw[-1]
    return ""


def render_with_changes(
    doc: SvmDocument,
    changes: dict[tuple[str, str], int],
    displays: dict[tuple[str, str], str] | None = None,
) -> str:
    """Troca só o índice das chaves alteradas. Com texto legível conhecido para a
    chave, grava `//<texto>`; sem ele, a linha fica sem comentário (o jogo aceita)."""
    lines = list(doc.lines)
    displays = displays or {}
    for (section, key), new_index in changes.items():
        s = doc.get(section, key)
        if s is None:
            raise KeyError(f"{section}.{key}")
        text = displays.get((section, key))
        comment = f"//{text}" if text else ""
        lines[s.line_no] = f"{key}Setting={int(new_index)}{comment}{_line_ending(lines[s.line_no])}"
    return "".join(lines)


def is_adjustable(line: SettingLine) -> bool:
    if line.display is None:
        return True
    return line.display.strip().lower() not in NON_ADJUSTABLE
