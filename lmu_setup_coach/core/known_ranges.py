"""Faixa válida e texto legível de cada ajuste: REST da garagem (cache) + .svm locais."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .setup_keymap import GarageSetting
from .setup_ranges import KnownRange, scan_ranges


def _cache_path(app_dir: Path, vehicle_class: str) -> Path:
    safe = re.sub(r"[^\w.-]+", "_", vehicle_class).strip("_") or "carro"
    return Path(app_dir) / "cars" / f"{safe}.json"


def _load_cache(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text("utf-8"))


def save_rest_ranges(
    app_dir: Path, vehicle_class: str, mapped: dict[tuple[str, str], GarageSetting]
) -> None:
    path = _cache_path(app_dir, vehicle_class)
    data = _load_cache(path)
    for (section, key), g in mapped.items():
        entry = data.setdefault(f"{section}.{key}", {"min": g.min_index, "max": g.max_index, "displays": {}})
        entry["min"], entry["max"] = g.min_index, g.max_index
        if g.display:
            entry["displays"][str(g.index)] = g.display
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, path)


def known_ranges(app_dir: Path, setups_root: Path, vehicle_class: str) -> dict[tuple[str, str], KnownRange]:
    local = scan_ranges(Path(setups_root), vehicle_class) if Path(setups_root).exists() else {}
    rest = _load_cache(_cache_path(app_dir, vehicle_class))
    out: dict[tuple[str, str], KnownRange] = dict(local)
    for name, entry in rest.items():
        section, key = name.split(".", 1)
        k = (section, key)
        displays = dict(local[k].displays) if k in local else {}
        displays.update({int(i): v for i, v in entry["displays"].items()})
        samples = local[k].samples if k in local else 0
        out[k] = KnownRange(int(entry["min"]), int(entry["max"]), samples, dict(sorted(displays.items())))
    return out
