"""Faixa de cliques conhecida por parâmetro, a partir dos .svm locais do mesmo carro."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .svm import is_adjustable, read_svm


@dataclass(frozen=True)
class KnownRange:
    min_index: int
    max_index: int
    samples: int
    displays: dict[int, str] = field(default_factory=dict)


def scan_ranges(setups_root: Path, vehicle_class: str) -> dict[tuple[str, str], KnownRange]:
    seen: dict[tuple[str, str], dict[int, str]] = {}
    counts: dict[tuple[str, str], int] = {}
    for path in sorted(setups_root.glob("*/*.svm")):
        try:
            doc = read_svm(path)
        except (OSError, UnicodeDecodeError):
            continue
        if doc.vehicle_class != vehicle_class:
            continue
        for s in doc.settings():
            if not is_adjustable(s):
                continue
            k = (s.section, s.key)
            displays = seen.setdefault(k, {})
            if s.display is not None:
                displays.setdefault(s.index, s.display)
            else:
                displays.setdefault(s.index, "")
            counts[k] = counts.get(k, 0) + 1
    return {
        k: KnownRange(min(d), max(d), counts[k], {i: v for i, v in sorted(d.items()) if v})
        for k, d in seen.items()
    }
