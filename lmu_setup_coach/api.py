"""Fachada da janela: une sessões, sensações, sugestões e configurações, sem depender de HTTP."""

from __future__ import annotations

import json
import math
import os
import secrets
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import asdict, fields, replace
from pathlib import Path
from typing import Callable

from .core.feelings import FEELINGS, PHASES, load_feelings, set_feeling
from .core.recording_service import RecorderStatus, RecordingService
from .core.rules import validate
from .core.session_view import SessionBusy, lap_detail, list_sessions, session_overview
from .core.settings import CoachSettings, load_settings
from .core.suggest import KIND_TEXT, SuggestResult, apply, calibrate, describe_change, quiet_categories
from .core.suggest import suggest_for_session, unaddressed

KEEP_SUGGESTIONS = 5
INT_FIELDS = {"max_changes"}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@contextmanager
def _mapped():
    """Erros do núcleo viram ApiError com o código HTTP certo."""
    try:
        yield
    except ApiError:
        raise
    except SessionBusy as e:
        raise ApiError(503, str(e)) from None
    except FileExistsError as e:
        raise ApiError(409, str(e)) from None
    except (LookupError, FileNotFoundError) as e:
        raise ApiError(404, str(e.args[0]) if e.args else "não encontrado") from None
    except ValueError as e:
        raise ApiError(422, str(e)) from None


def _num(v) -> float | None:
    if v is None:
        return None
    f = float(v)
    return f if math.isfinite(f) else None


class CoachApi:
    def __init__(self, *, app_dir: Path, recordings_dir: Path, service: RecordingService | None):
        self._app_dir = Path(app_dir)
        self._recordings = Path(recordings_dir)
        self._service = service
        self._suggestions: OrderedDict[str, tuple[SuggestResult, CoachSettings]] = OrderedDict()

    # --- estado e sessões ---------------------------------------------------

    def status(self) -> dict:
        st = self._service.status() if self._service is not None else RecorderStatus()
        return asdict(st)

    def subscribe(self, cb) -> "Callable[[], None]":
        """Recebe o estado (como dict) a cada mudança; devolve a função que cancela."""
        if self._service is None:
            return lambda: None
        return self._service.subscribe(lambda st: cb(asdict(st)))

    def sessions(self) -> list[dict]:
        return list_sessions(self._recordings)

    def session(self, sid: str) -> dict:
        with _mapped():
            return session_overview(self._session_dir(sid), self._app_dir)

    def lap(self, sid: str, lap: int) -> dict:
        with _mapped():
            return lap_detail(self._session_dir(sid), self._app_dir, int(lap))

    def _session_dir(self, sid: str) -> Path:
        ok = isinstance(sid, str) and sid not in ("", ".", "..") and sid == Path(sid).name and not any(
            c in sid for c in "/\\:"
        )
        d = self._recordings / sid if ok else None
        if d is None or not (d / "session.json").is_file():
            raise ApiError(404, "sessão não encontrada")
        return d

    # --- sensações e zona ---------------------------------------------------

    def set_feeling(self, sid: str, lap: int, corner: int, phase: str, feeling: str | None) -> dict:
        with _mapped():
            d = self._session_dir(sid)
            laps = {l["lap"] for l in json.loads((d / "session.json").read_text("utf-8"))["laps"]}
            if lap not in laps:
                raise ApiError(404, f"volta {lap} não existe nesta sessão")
            if phase not in PHASES:
                raise ApiError(422, f"fase inválida: {phase}")
            if feeling is not None and feeling not in FEELINGS:
                raise ApiError(422, f"sensação inválida: {feeling}")
            if not isinstance(corner, int) or isinstance(corner, bool) or corner < 1:
                raise ApiError(422, f"curva inválida: {corner}")
            set_feeling(d, lap, corner, phase, feeling)
            return {str(c): dict(ph) for c, ph in load_feelings(d).get(lap, {}).items()}

    def calibrate(self, sid: str) -> dict:
        with _mapped():
            zone = calibrate(self._session_dir(sid), self._app_dir, self._settings())
            return {"low": zone.low, "high": zone.high, "text": zone.describe(), "laps": zone.laps}

    # --- sugestões ----------------------------------------------------------

    def suggest(self, sid: str, base: str | None = None) -> dict:
        with _mapped():
            d = self._session_dir(sid)
            settings = self._settings()
            base_path = self._base_path(d, settings, base) if base else None
            r = suggest_for_session(d, self._app_dir, settings, base_path)
            sid_ = secrets.token_urlsafe(9)
            self._suggestions[sid_] = (r, settings)
            while len(self._suggestions) > KEEP_SUGGESTIONS:
                self._suggestions.popitem(last=False)
            proposals = []
            for i, p in enumerate(r.proposals):
                old, new = describe_change(r, p.changes[0])
                proposals.append({
                    "index": i, "label": p.label, "old": old, "new": new, "clicks": abs(p.delta),
                    "category": p.category, "reasons": list(p.reasons), "corners": list(p.changes[0].corners),
                    "changes": [{"section": c.section, "key": c.key, "old_index": c.old_index,
                                 "new_index": c.new_index} for c in p.changes],
                })
            return {
                "id": sid_,
                "setup_label": r.setup_label,
                "base_file": r.base_path.name,
                "laps_used": r.laps_used,
                "zone": {"low": r.zone.low, "high": r.zone.high, "text": r.zone.describe()},
                "warnings": list(r.warnings),
                "proposals": proposals,
                "nothing_to_change": not r.problems,
                "quiet": quiet_categories(r, settings),
                "unaddressed": [{"corner": p.corner, "phase": p.phase, "kind": p.kind,
                                 "text": KIND_TEXT.get(p.kind, p.kind)} for p in unaddressed(r)],
                "floor_min_mm": _num(r.floor_min_mm),
                "wheelspin_max": _num(r.wheelspin_max),
            }

    def _base_path(self, session_dir: Path, settings: CoachSettings, base: str) -> Path:
        name = base[:-4] if base.lower().endswith(".svm") else base
        if not name or name != Path(name).name or any(c in name for c in "/\\:"):
            raise ApiError(422, "nome do setup base inválido")
        track = json.loads((session_dir / "session.json").read_text("utf-8"))["track_name"]
        path = Path(settings.setups_root) / track / f"{name}.svm"
        if not path.is_file():
            raise ApiError(404, f"setup base não encontrado: {name}")
        return path

    def save_suggestion(self, suggestion_id: str, accept) -> dict:
        with _mapped():
            entry = self._suggestions.get(suggestion_id)
            if entry is None:
                raise ApiError(404, "sugestão expirada ou já usada; gere as sugestões de novo")
            result, settings = entry
            n = len(result.proposals)
            if (
                not isinstance(accept, list)
                or not accept
                or any(not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < n for i in accept)
                or len(set(accept)) != len(accept)
            ):
                raise ApiError(400, f"escolha ao menos uma proposta, sem repetir (0 a {n - 1})")
            subset = [result.proposals[i] for i in sorted(accept)]
            errors = validate(subset, result.base_doc, result.ranges, result.problems, settings)
            if errors:
                raise ApiError(400, "; ".join(errors))
            try:
                path = apply(replace(result, proposals=subset), self._app_dir, settings)
            except (ValueError, FileExistsError) as e:
                self._suggestions.pop(suggestion_id, None)
                raise ApiError(409, str(e)) from None
            self._suggestions.pop(suggestion_id, None)
            return {"saved": str(path), "name": path.stem}

    # --- configurações ------------------------------------------------------

    def _settings(self) -> CoachSettings:
        return load_settings(self._app_dir)

    def get_settings(self) -> dict:
        with _mapped():
            return asdict(self._settings())

    def put_settings(self, values: dict) -> dict:
        with _mapped():
            if not isinstance(values, dict):
                raise ApiError(422, "configurações devem ser um objeto")
            known = {f.name for f in fields(CoachSettings)}
            unknown = sorted(set(values) - known)
            if unknown:
                raise ApiError(422, f"campo desconhecido: {', '.join(unknown)}")
            clean = {k: self._coerce(k, v) for k, v in values.items()}
            path = self._app_dir / "settings.json"
            try:
                current = json.loads(path.read_text("utf-8")) if path.exists() else {}
            except json.JSONDecodeError:
                raise ApiError(422, "settings.json está inválido; corrija ou apague o arquivo") from None
            current.update(clean)
            self._app_dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), "utf-8")
            os.replace(tmp, path)
            return asdict(self._settings())

    @staticmethod
    def _coerce(key: str, v):
        default = getattr(CoachSettings, key)
        if isinstance(v, bool):
            raise ApiError(422, f"{key}: valor inválido")
        if isinstance(default, str):
            if not isinstance(v, str) or not v.strip():
                raise ApiError(422, f"{key}: informe um texto")
            if key == "setups_root" and not Path(v).is_dir():
                raise ApiError(422, f"{key}: a pasta não existe")
            return v
        if key in INT_FIELDS:
            if not isinstance(v, int):
                raise ApiError(422, f"{key}: informe um número inteiro")
            if not 1 <= v <= 3:
                raise ApiError(422, f"{key}: entre 1 e 3 mudanças por rodada")
            return v
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ApiError(422, f"{key}: informe um número")
        v = float(v)
        if key == "wheelspin_max" and not 0 < v <= 1:
            raise ApiError(422, f"{key}: entre 0 e 1 (ex.: 0.08 = 8%)")
        if key in ("neutral_k", "floor_min_mm", "high_speed_kmh", "neutral_min_halfwidth_deg") and v <= 0:
            if not (key == "floor_min_mm" and v == 0):
                raise ApiError(422, f"{key}: maior que zero")
        return v
