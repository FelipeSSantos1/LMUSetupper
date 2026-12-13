"""Fachada da janela: une sessões, sensações, sugestões e configurações, sem depender de HTTP."""

from __future__ import annotations

import json
import math
import threading
import secrets
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import asdict, fields, replace
from datetime import datetime
from pathlib import Path
from typing import Callable

from .core import chat as chatmod
from .core.advisor import ask
from .core.chat_actions import check_change, check_feeling, split_reply
from .core.chat_prompt import CHAT_SYSTEM_PROMPT, build_chat_prompt, chat_context
from .core.opportunities import find_opportunities
from .core.atomic import atomic_write_text
from .core.compare import compare_by_id, previous_version
from .core.feelings import FEELINGS, PHASES, ZEBRA, ZEBRA_FEELINGS, load_feelings, set_feeling
from .core.llm import PROVIDERS, KeyStore, ProviderError, make_provider
from .core.llm.check import check_connection
from .core.recording_service import RecorderStatus, RecordingService
from .core.rules import validate
from .core.session_meta import delete_session, read_meta, set_excluded
from .core.session_view import SessionBusy, lap_detail, list_sessions, session_overview, virtual_detail
from .core.settings import MODEL_NAME_RE, CoachSettings, load_settings
from .core.suggest import KIND_TEXT, SuggestResult, apply, calibrate, describe_change, quiet_categories
from .core.suggest import suggest_for_session, unaddressed
from .core.versions import list_versions, save_unnamed_version

KEEP_SUGGESTIONS = 5
MAX_CHAT_TEXT = 4000
INT_FIELDS = {"max_changes"}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ui_text(msg: str) -> str:
    """As mensagens do núcleo citam a opção --base da linha de comando; na janela é uma escolha na tela."""
    return (msg.replace("use --base com o certo", "escolha o setup base certo")
               .replace("; use --base", "; escolha o setup base")
               .replace("; escolha com --base", "; escolha o setup base"))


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
    def __init__(
        self, *, app_dir: Path, recordings_dir: Path, service: RecordingService | None,
        setups_root: Path | None = None, keys: KeyStore | None = None, provider_factory=None,
    ):
        self._keys_store = keys
        self._provider_factory = provider_factory or make_provider
        self._setups_override = Path(setups_root) if setups_root is not None else None
        self._app_dir = Path(app_dir)
        self._recordings = Path(recordings_dir)
        self._service = service
        self._write_lock = threading.RLock()  # sensações, configurações e gravação de _Vn não se atropelam
        self._suggestions: OrderedDict[str, tuple[SuggestResult, CoachSettings]] = OrderedDict()
        self._chat_busy: set[str] = set()  # sessões com uma resposta da IA em andamento
        self._chat_suggestions: dict[str, str] = {}  # sessão -> sugestão onde o chat junta as mudanças confirmadas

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

    def delete_session(self, sid: str) -> dict:
        d = self._session_dir(sid)
        st = self.status()
        if st.get("session_id") == sid and st.get("state") == "gravando":
            raise ApiError(409, "Esta sessão está sendo gravada agora: não dá para excluir.")
        with self._write_lock:
            if sid in self._chat_busy:
                raise ApiError(409, "A IA ainda está respondendo nesta sessão: espere terminar para excluir.")
            try:
                delete_session(d)
            except OSError:
                raise ApiError(409, "Não foi possível excluir a sessão agora (algum arquivo dela está aberto). "
                                    "Tente de novo.") from None
            self._chat_suggestions.pop(sid, None)
        return {"sessions": list_sessions(self._recordings)}

    def _kerb_limits(self) -> dict:
        s = self._settings()
        return {"vel": s.kerb_vel_max, "vert": s.kerb_vert_max}

    def lap(self, sid: str, lap: int) -> dict:
        with _mapped():
            return {**lap_detail(self._session_dir(sid), self._app_dir, int(lap)), "kerb_limits": self._kerb_limits(),
                    "floor_min_mm": self._settings().floor_min_mm}

    def virtual(self, sid: str) -> dict:
        with _mapped():
            return {**virtual_detail(self._session_dir(sid), self._app_dir), "kerb_limits": self._kerb_limits(),
                    "floor_min_mm": self._settings().floor_min_mm}

    def _session_dir(self, sid: str) -> Path:
        ok = isinstance(sid, str) and sid not in ("", ".", "..") and sid == Path(sid).name and not any(
            c in sid for c in "/\\:"
        )
        d = self._recordings / sid if ok else None
        if d is None or not (d / "session.json").is_file():
            raise ApiError(404, "sessão não encontrada")
        return d

    # --- versões e comparação ----------------------------------------------

    def _car_track(self, sid: str) -> tuple[str | None, str]:
        meta = read_meta(self._session_dir(sid))
        return meta.get("vehicle_model"), meta["track_name"]

    def versions(self, sid: str) -> dict:
        with _mapped():
            car, track = self._car_track(sid)
            vs = list_versions(self._recordings, car, track, Path(self._settings().setups_root))
            out = []
            for v in vs:
                prev = previous_version(vs, v) if v.named else None
                times = [l.lap_time for l in v.laps if l.lap_time]
                out.append({
                    "setup_id": v.setup_id, "label": v.label, "number": v.number, "named": v.named,
                    "ambiguous": v.ambiguous, "valid_laps": v.valid_laps, "excluded_laps": v.excluded_laps,
                    "best_lap": _num(min(times)) if times else None,
                    "previous_id": prev.setup_id if prev else None,
                    "previous_label": prev.label if prev else None,
                })
            return {"car": car, "track": track, "versions": out}

    def compare(self, sid: str, old, new) -> dict:
        if not isinstance(old, str) or not isinstance(new, str) or not old or not new:
            raise ApiError(400, "informe as duas versões (old e new)")
        if old == new:
            raise ApiError(400, "escolha duas versões diferentes: é a mesma nos dois lados")
        with _mapped():
            car, track = self._car_track(sid)
            settings = self._settings()
            c = compare_by_id(self._recordings, self._app_dir, Path(settings.setups_root), car, track,
                              old, new, settings)
            return asdict(c)

    def save_unnamed(self, sid: str, setup_id) -> dict:
        if not isinstance(setup_id, str) or not setup_id:
            raise ApiError(400, "informe a versão (setup_id)")
        with _mapped(), self._write_lock:
            car, track = self._car_track(sid)
            settings = self._settings()
            try:
                path = save_unnamed_version(self._recordings, Path(settings.setups_root), car, track, setup_id)
            except ValueError as e:
                raise ApiError(409, str(e)) from None
            return {"saved": str(path), "name": path.stem}

    # --- sensações e zona ---------------------------------------------------

    def set_feeling(self, sid: str, lap: int, corner: int, phase: str, feeling: str | None) -> dict:
        with _mapped(), self._write_lock:
            d = self._session_dir(sid)
            laps = {l["lap"] for l in read_meta(d)["laps"]}
            if lap not in laps:
                raise ApiError(404, f"volta {lap} não existe nesta sessão")
            if phase not in (*PHASES, ZEBRA):
                raise ApiError(422, f"fase inválida: {phase}")
            if feeling is not None and feeling not in (ZEBRA_FEELINGS if phase == ZEBRA else FEELINGS):
                raise ApiError(422, f"sensação inválida para {phase}: {feeling}")
            if not isinstance(corner, int) or isinstance(corner, bool) or corner < 1:
                raise ApiError(422, f"curva inválida: {corner}")
            set_feeling(d, lap, corner, phase, feeling)
            self._refresh_chat_problems(sid, d)
            return {str(c): dict(ph) for c, ph in load_feelings(d).get(lap, {}).items()}

    def set_lap_excluded(self, sid: str, lap: int, excluded: bool) -> dict:
        with _mapped(), self._write_lock:
            d = self._session_dir(sid)
            if not isinstance(lap, int) or isinstance(lap, bool):
                raise ApiError(422, f"volta inválida: {lap}")
            if not isinstance(excluded, bool):
                raise ApiError(422, "excluded deve ser verdadeiro ou falso")
            if lap not in {l["lap"] for l in read_meta(d)["laps"]}:
                raise ApiError(404, f"volta {lap} não existe nesta sessão")
            set_excluded(d, lap, excluded)
            return {"lap": lap, "excluded": excluded}

    def calibrate(self, sid: str) -> dict:
        with _mapped():
            zone = calibrate(self._session_dir(sid), self._app_dir, self._settings())
            return {"low": zone.low, "high": zone.high, "text": zone.describe(), "laps": zone.laps}

    # --- sugestões ----------------------------------------------------------

    def suggest(self, sid: str, base: str | None = None, mode: str = "regras") -> dict:
        with _mapped():
            if mode not in ("regras", "ia"):
                raise ApiError(422, f"modo inválido: {mode}")
            d = self._session_dir(sid)
            settings = self._settings()
            if base is not None and not isinstance(base, str):
                raise ApiError(422, "nome do setup base inválido")
            base_path = self._base_path(d, settings, base) if base else None
            try:
                r = suggest_for_session(d, self._app_dir, settings, base_path)
            except ValueError as e:
                raise ApiError(422, _ui_text(str(e))) from None
            origin, ai_note, provider_label = "regras", None, None
            if mode == "ia" and r.problems:  # sem problema não há o que pedir: poupa a chamada e a espera
                provider_label = PROVIDERS[settings.ai_provider].label
                try:
                    provider = self._provider_factory(settings, self._keys())
                except ProviderError as e:
                    ai_note = str(e)
                else:
                    outcome = ask(provider, r, settings)  # demora: fora do lock
                    origin, ai_note = outcome.origin, outcome.note
                    r = replace(r, proposals=outcome.proposals, opportunities=find_opportunities(
                        r.laps, r.problems, r.base_doc, r.ranges, settings, outcome.proposals))
            sid_ = secrets.token_urlsafe(9)
            with self._write_lock:
                self._suggestions[sid_] = (r, settings)
                self._trim_suggestions()
            return self._suggestion_payload(r, settings, sid_, origin, ai_note, provider_label)

    def _suggestion_payload(
        self, r: SuggestResult, settings: CoachSettings, sid_: str, origin: str, ai_note: str | None,
        provider_label: str | None,
    ) -> dict:
        def payload(i: int, p) -> dict:
            old, new = describe_change(r, p.changes[0])
            return {
                "index": i, "label": p.label, "old": old, "new": new, "clicks": abs(p.delta), "delta": p.delta,
                "category": p.category, "reasons": list(p.reasons), "corners": list(p.changes[0].corners),
                "changes": [{"section": c.section, "key": c.key, "old_index": c.old_index,
                             "new_index": c.new_index} for c in p.changes],
            }

        proposals = [payload(i, p) for i, p in enumerate(r.proposals)]
        opportunities = [payload(len(r.proposals) + j, p) for j, p in enumerate(r.opportunities)]
        return {
            "id": sid_,
            "setup_label": r.setup_label,
            "base_file": r.base_path.name,
            "laps_used": r.laps_used,
            "zone": {"low": r.zone.low, "high": r.zone.high, "text": r.zone.describe()},
            "warnings": list(r.warnings),
            "proposals": proposals,
            "opportunities": opportunities,
            "margins": {"front_mm": _num(r.margins.get("front")), "rear_mm": _num(r.margins.get("rear")),
                        "floor_min_mm": settings.floor_min_mm,
                        "needed_mm": settings.floor_min_mm + settings.opportunity_margin_mm},
            "kerb": [{**row, "vel": _num(row["vel"]), "vert": _num(row["vert"])} for row in r.kerb],
            "nothing_to_change": not r.problems and not r.proposals,
            "quiet": quiet_categories(r, settings),
            "unaddressed": [{"corner": p.corner, "phase": p.phase, "kind": p.kind,
                             "text": KIND_TEXT.get(p.kind, p.kind)} for p in unaddressed(r)],
            "floor_min_mm": _num(r.floor_min_mm),
            "wheelspin_max": _num(r.wheelspin_max),
            "origin": origin,
            "ai_note": ai_note,
            "provider": provider_label,
        }

    def bases(self, sid: str) -> dict:
        """Arquivos .svm da pasta da pista (mais recentes primeiro), para escolher o setup base."""
        with _mapped():
            track = read_meta(self._session_dir(sid))["track_name"]
            folder = Path(self._settings().setups_root) / track
            files = sorted(folder.glob("*.svm"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.is_dir() else []
            return {"track": track, "files": [p.stem for p in files]}

    def _base_path(self, session_dir: Path, settings: CoachSettings, base: str) -> Path:
        name = base[:-4] if base.lower().endswith(".svm") else base
        if not name or name != Path(name).name or any(c in name for c in "/\\:"):
            raise ApiError(422, "nome do setup base inválido")
        track = read_meta(session_dir)["track_name"]
        path = Path(settings.setups_root) / track / f"{name}.svm"
        if not path.is_file():
            raise ApiError(404, f"setup base não encontrado: {name}")
        return path

    def _trim_suggestions(self) -> None:
        """Mantém só as últimas KEEP_SUGGESTIONS, sem nunca soltar a lista onde o chat junta as mudanças."""
        protected = set(self._chat_suggestions.values())
        while len(self._suggestions) > KEEP_SUGGESTIONS:
            victim = next((k for k in self._suggestions if k not in protected), None)
            if victim is None:
                break
            del self._suggestions[victim]

    def _refresh_chat_problems(self, sid: str, d) -> None:
        """Uma sensação nova muda os problemas: a lista do chat é conferida contra eles ao salvar."""
        sug_id = self._chat_suggestions.get(sid)
        entry = self._suggestions.get(sug_id) if sug_id else None
        if entry is None:
            return
        try:
            fresh = suggest_for_session(d, self._app_dir, entry[1])
        except ValueError:
            return
        if fresh.base_path == entry[0].base_path:
            self._suggestions[sug_id] = (replace(entry[0], problems=fresh.problems), entry[1])

    def save_suggestion(self, suggestion_id: str, accept) -> dict:
        with _mapped(), self._write_lock:
            entry = self._suggestions.get(suggestion_id)
            if entry is None:
                raise ApiError(404, "sugestão expirada ou já usada; gere as sugestões de novo")
            result, settings = entry
            chosen_from = result.proposals + result.opportunities
            n = len(chosen_from)
            if (
                not isinstance(accept, list)
                or not accept
                or any(not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < n for i in accept)
                or len(set(accept)) != len(accept)
            ):
                raise ApiError(400, f"escolha ao menos uma proposta, sem repetir (0 a {n - 1})")
            subset = [chosen_from[i] for i in sorted(accept)]
            errors = validate(subset, result.base_doc, result.ranges, result.problems, settings, margins=result.margins)
            if errors:
                raise ApiError(400, "; ".join(errors))
            try:
                path = apply(replace(result, proposals=subset), self._app_dir, settings)
            except (ValueError, FileExistsError) as e:
                self._suggestions.pop(suggestion_id, None)
                raise ApiError(409, str(e)) from None
            self._suggestions.pop(suggestion_id, None)
            return {"saved": str(path), "name": path.stem}

    # --- chat com a IA ------------------------------------------------------

    @staticmethod
    def _chat_dict(m: chatmod.ChatMessage) -> dict:
        return asdict(m)

    def _chat_payload(self, sid: str, **extra) -> dict:
        d = self._session_dir(sid)
        return {
            "messages": [self._chat_dict(m) for m in chatmod.load_chat(d)],
            "archived": chatmod.list_archive(d),
            "busy": sid in self._chat_busy,
            **extra,
        }

    def chat(self, sid: str) -> dict:
        with _mapped():
            return self._chat_payload(sid)

    def chat_send(self, sid: str, text, lap=None, retry: bool = False) -> dict:
        with _mapped():
            d = self._session_dir(sid)
            if retry is not True and retry is not False:
                raise ApiError(422, "retry inválido")
            if lap is not None and (not isinstance(lap, int) or isinstance(lap, bool)):
                raise ApiError(422, "volta inválida")
            if not retry:
                if not isinstance(text, str) or not text.strip():
                    raise ApiError(422, "escreva uma pergunta")
                if len(text) > MAX_CHAT_TEXT:
                    raise ApiError(422, f"a pergunta passa de {MAX_CHAT_TEXT} caracteres")
            settings = self._settings()
            with self._write_lock:
                if sid in self._chat_busy:
                    raise ApiError(409, "a IA ainda está respondendo; espere a resposta")
                self._chat_busy.add(sid)
            try:
                with self._write_lock:
                    if retry:
                        if not chatmod.drop_last_error(d):
                            raise ApiError(422, "não há erro para tentar de novo")
                        messages = chatmod.load_chat(d)
                        if not messages or messages[-1].role != "user":
                            raise ApiError(422, "não há pergunta para tentar de novo")
                        question, history = messages[-1].text, chatmod.history_for_prompt(messages[:-1])
                    else:
                        question, history = text.strip(), chatmod.history_for_prompt(chatmod.load_chat(d))
                        chatmod.append_message(d, chatmod.ChatMessage(
                            chatmod.new_message_id(), "user", question, _now(), []))
                error, note, reply = None, None, None
                try:
                    provider = self._provider_factory(settings, self._keys())
                    ctx, result = chat_context(d, self._app_dir, settings, lap)
                    reply = provider.complete(CHAT_SYSTEM_PROMPT, build_chat_prompt(ctx, history, question),
                                              json_mode=False)
                except (ProviderError, SessionBusy) as e:
                    error = str(e) or "A IA não respondeu."
                except Exception:  # noqa: BLE001 - nada do provedor (chaves, caminhos) vai para a tela
                    error = "A IA não respondeu."
                if error is None:
                    answer, raw_actions, note = split_reply(reply if isinstance(reply, str) else "")
                    if not answer and not raw_actions and not note:
                        error = "A IA devolveu uma resposta vazia."
                with self._write_lock:
                    if error is not None:
                        chatmod.append_message(d, chatmod.ChatMessage(chatmod.new_message_id(), "error", error, _now(), []))
                    else:
                        actions = self._chat_actions(raw_actions or [], ctx, result, settings, lap)
                        text_out = f"{answer}\n\n({note})" if note and answer else answer or (f"({note})" if note else "")
                        chatmod.append_message(d, chatmod.ChatMessage(
                            chatmod.new_message_id(), "assistant", text_out, _now(), actions))
                return self._chat_payload(sid, error=error, note=note)
            finally:
                with self._write_lock:
                    self._chat_busy.discard(sid)

    def _chat_actions(self, raw_actions: list, ctx: dict, result, settings: CoachSettings, open_lap) -> list:
        corners = {c["corner"] for c in ctx.get("corners", [])}
        valid_laps = {l["lap"] for l in ctx.get("session_laps", []) if l["valid"]}
        out = []
        for raw in raw_actions:
            kind = raw.get("kind") if isinstance(raw, dict) else None
            args, error = {}, None
            try:
                if kind == "feeling":
                    args = check_feeling(raw, corners=corners, valid_laps=valid_laps, open_lap=open_lap)
                elif kind == "change":
                    if result is None:
                        raise ValueError("setup não identificado: não dá para propor mudança de setup")
                    prop = check_change(raw, result, settings)
                    old, new = describe_change(result, prop.changes[0])
                    args = {"param": prop.param, "delta": prop.delta, "reason": str(raw.get("reason", "")).strip(),
                            "corners": list(prop.changes[0].corners), "label": prop.label, "old": old, "new": new}
                else:
                    raise ValueError("tipo de ação desconhecido")
            except ValueError as e:
                error = str(e)
            out.append(chatmod.ChatAction(
                chatmod.new_message_id(), kind if kind in ("feeling", "change") else "feeling",
                args if error is None else {}, "recusada" if error else "pendente", error))
        return out

    def chat_apply(self, sid: str, message_id: str, action_id: str) -> dict:
        with _mapped(), self._write_lock:
            d = self._session_dir(sid)
            found = next((a for m in chatmod.load_chat(d) if m.id == message_id for a in m.actions if a.id == action_id), None)
            if found is None:
                raise LookupError("ação não encontrada")
            if found.status == "recusada":
                raise ApiError(409, found.error or "ação recusada")
            if found.status == "confirmada":
                return {"action": asdict(found)}
            if found.kind == "feeling":
                a = found.args
                feelings = self.set_feeling(sid, a["lap"], a["corner"], a["phase"], a["feeling"])
                done = chatmod.update_action(d, message_id, action_id, "confirmada")
                return {"action": asdict(done), "feelings": feelings, "lap": a["lap"]}
            settings = self._settings()
            try:
                result = suggest_for_session(d, self._app_dir, settings)
            except ValueError as e:
                raise ApiError(422, _ui_text(str(e))) from None
            try:
                prop = check_change(found.args, result, settings)
            except ValueError as e:
                raise ApiError(422, str(e)) from None
            sug_id = self._chat_suggestions.get(sid)
            entry = self._suggestions.get(sug_id) if sug_id else None
            current = list(entry[0].proposals) if entry and entry[0].base_path == result.base_path else []
            if any(p.param == prop.param for p in current):
                raise ApiError(422, f"{prop.label} já está na lista do chat")
            merged = current + [prop]
            if len(merged) > settings.max_changes:
                raise ApiError(422, f"o chat já tem {len(current)} mudança(s) na lista (máximo {settings.max_changes} por vez)")
            errors = validate(merged, result.base_doc, result.ranges, result.problems, settings, margins=result.margins)
            if errors:
                raise ApiError(422, "; ".join(errors))
            r2 = replace(result, proposals=merged, opportunities=[])
            if not entry or entry[0].base_path != result.base_path:
                sug_id = secrets.token_urlsafe(9)
            self._suggestions[sug_id] = (r2, settings)
            self._suggestions.move_to_end(sug_id)
            self._chat_suggestions[sid] = sug_id
            self._trim_suggestions()
            done = chatmod.update_action(d, message_id, action_id, "confirmada")
            return {"action": asdict(done), "suggestion": self._suggestion_payload(r2, settings, sug_id, "chat", None, None)}

    def chat_new(self, sid: str) -> dict:
        with _mapped(), self._write_lock:
            d = self._session_dir(sid)
            if sid in self._chat_busy:
                raise ApiError(409, "a IA ainda está respondendo; espere a resposta")
            chatmod.archive_current(d)
            return self._chat_payload(sid)

    def chat_archive(self, sid: str, archive_id: str) -> dict:
        with _mapped():
            d = self._session_dir(sid)
            return {"id": archive_id, "messages": [self._chat_dict(m) for m in chatmod.read_archive(d, archive_id)]}

    def chat_archive_delete(self, sid: str, archive_id: str) -> dict:
        with _mapped(), self._write_lock:
            chatmod.delete_archive(self._session_dir(sid), archive_id)
            return self._chat_payload(sid)

    # --- configurações ------------------------------------------------------

    def _settings(self) -> CoachSettings:
        s = load_settings(self._app_dir)
        # --setups na linha de comando vale para tudo (gravação e sugestões)
        return replace(s, setups_root=str(self._setups_override)) if self._setups_override else s

    def get_settings(self) -> dict:
        with _mapped():
            return asdict(self._settings())

    def put_settings(self, values: dict) -> dict:
        with _mapped(), self._write_lock:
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
            atomic_write_text(path, json.dumps(current, ensure_ascii=False, indent=2))
            out = asdict(self._settings())
            in_use = self._service.setups_root if self._service is not None else None
            out["restart_needed"] = in_use is not None and Path(in_use) != Path(out["setups_root"])
            return out

    # --- IA -----------------------------------------------------------------

    def _keys(self) -> KeyStore:
        if self._keys_store is None:
            self._keys_store = KeyStore()
        return self._keys_store

    def _has_key(self, provider: str) -> bool:
        try:
            return self._keys().has(provider)
        except Exception:  # noqa: BLE001 - cofre indisponível = sem chave
            return False

    def ai_status(self) -> dict:
        """Provedor ativo e o que cada um precisa. Nunca devolve uma chave."""
        s = self._settings()
        providers = []
        for p in PROVIDERS.values():
            has = self._has_key(p.id) if p.needs_key else False
            if p.needs_key:
                available = has
            else:
                from .core.llm.claude_cli import find_claude

                available = find_claude() is not None
            providers.append({"id": p.id, "label": p.label, "needs_key": p.needs_key, "has_key": has,
                              "available": available, "privacy": p.privacy})
        return {"provider": s.ai_provider, "model": s.ai_model, "timeout_s": s.ai_timeout_s, "providers": providers}

    def put_ai_key(self, provider, key) -> dict:
        with _mapped(), self._write_lock:
            info = PROVIDERS.get(provider) if isinstance(provider, str) else None
            if info is None or not info.needs_key:
                raise ApiError(422, "este provedor não usa chave de API")
            if not isinstance(key, str):
                raise ApiError(422, "a chave deve ser um texto")
            try:
                self._keys().set(info.id, key.strip())
            except Exception:  # noqa: BLE001 - nada do erro do cofre vaza (poderia conter a chave)
                raise ApiError(503, "o cofre de chaves do Windows não respondeu; tente de novo") from None
            return self.ai_status()

    def test_ai(self) -> dict:
        """Pede um "ok" ao provedor ativo. O erro do provedor é conteúdo (200), não falha de HTTP."""
        settings = self._settings()
        try:
            provider = self._provider_factory(settings, self._keys())
        except Exception as e:  # noqa: BLE001 - sem chave, cofre indisponível...
            return {"ok": False, "message": str(e) or type(e).__name__}
        ok, message = check_connection(provider, PROVIDERS[settings.ai_provider].label)
        return {"ok": ok, "message": message}

    @staticmethod
    def _coerce(key: str, v):
        default = getattr(CoachSettings, key)
        if isinstance(v, bool):
            raise ApiError(422, f"{key}: valor inválido")
        if key == "ai_provider":
            if v not in PROVIDERS:
                raise ApiError(422, f"{key}: escolha um dos provedores da lista")
            return v
        if key == "ai_model":
            if not isinstance(v, str) or not MODEL_NAME_RE.match(v.strip()):
                raise ApiError(422, f"{key}: use só letras, números e . _ : / - [ ] (até 100 caracteres) ou deixe vazio")
            return v.strip()
        if key == "ai_timeout_s":
            if not isinstance(v, int) or not 10 <= v <= 600:
                raise ApiError(422, f"{key}: entre 10 e 600 segundos")
            return v
        if isinstance(default, str):
            if not isinstance(v, str) or not v.strip():
                raise ApiError(422, f"{key}: informe um texto")
            if key == "setups_root" and not Path(v).is_dir():
                raise ApiError(422, f"{key}: a pasta não existe")
            return v
        if key == "compare_min_laps":
            if not isinstance(v, int):
                raise ApiError(422, f"{key}: informe um número inteiro")
            if not 2 <= v <= 50:
                raise ApiError(422, f"{key}: entre 2 e 50 voltas")
            return v
        if key == "kerb_min_laps":
            if not isinstance(v, int) or isinstance(v, bool):
                raise ApiError(422, f"{key}: informe um número inteiro")
            if not 1 <= v <= 50:
                raise ApiError(422, f"{key}: entre 1 e 50 voltas")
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
        if key == "compare_std_drop_frac" and not 0 < v <= 1:
            raise ApiError(422, f"{key}: entre 0 e 1 (ex.: 0.10 = 10%)")
        if key in ("kerb_calm_factor", "compare_kerb_tol_frac") and not 0 < v <= 1:
            raise ApiError(422, f"{key}: entre 0 e 1 (ex.: 0.7 = 70%)")
        if key in ("kerb_vert_max", "kerb_vel_max", "opportunity_margin_mm") and v <= 0:
            raise ApiError(422, f"{key}: maior que zero")
        if key in ("compare_tol_fuel_l", "compare_tol_track_c", "compare_tol_press_kpa") and v <= 0:
            raise ApiError(422, f"{key}: maior que zero")
        if key in ("neutral_k", "floor_min_mm", "high_speed_kmh", "neutral_min_halfwidth_deg") and v <= 0:
            if not (key == "floor_min_mm" and v == 0):
                raise ApiError(422, f"{key}: maior que zero")
        return v
