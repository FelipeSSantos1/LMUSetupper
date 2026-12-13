"""Servidor HTTP local da janela: API JSON, eventos SSE e arquivos estáticos.

Só escuta em 127.0.0.1. Como a API pode gravar arquivos na pasta do jogo, uma página
qualquer aberta no navegador não pode mandar nada para ela: o cabeçalho Host é
conferido em todos os pedidos (contra DNS rebinding) e as escritas exigem o token
desta execução (entregue só dentro do index.html) e Content-Type JSON (que o
navegador não envia entre origens sem pré-voo, e não respondemos a pré-voo)."""

from __future__ import annotations

import json
import logging
import queue
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .api import ApiError, CoachApi

MAX_BODY = 64 * 1024
REQUEST_TIMEOUT_S = 10.0  # um cliente que promete corpo e não manda não prende a thread
KEEPALIVE_S = 1.0  # também é como o servidor percebe que o navegador fechou a conexão
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}
log = logging.getLogger(__name__)


class _Bad(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


def _need(body: dict, *names: str) -> list:
    missing = [n for n in names if n not in body]
    if missing:
        raise _Bad(400, f"campo ausente: {', '.join(missing)}")
    return [body[n] for n in names]


def _routes(api: CoachApi):
    """(método, regex, função(grupos, corpo)) — o corpo é {} quando não houver."""
    return [
        ("GET", r"/api/status", lambda g, b: api.status()),
        ("GET", r"/api/sessions", lambda g, b: api.sessions()),
        ("GET", r"/api/sessions/([^/]+)", lambda g, b: api.session(g[0])),
        ("DELETE", r"/api/sessions/([^/]+)", lambda g, b: api.delete_session(g[0])),
        ("GET", r"/api/sessions/([^/]+)/laps/(\d+)", lambda g, b: api.lap(g[0], int(g[1]))),
        ("PUT", r"/api/sessions/([^/]+)/laps/(\d+)/excluded",
         lambda g, b: api.set_lap_excluded(g[0], int(g[1]), _need(b, "excluded")[0])),
        ("GET", r"/api/sessions/([^/]+)/virtual", lambda g, b: api.virtual(g[0])),
        ("GET", r"/api/sessions/([^/]+)/bases", lambda g, b: api.bases(g[0])),
        ("GET", r"/api/sessions/([^/]+)/versions", lambda g, b: api.versions(g[0])),
        ("GET", r"/api/sessions/([^/]+)/compare", lambda g, b: api.compare(g[0], b.get("old"), b.get("new"))),
        ("POST", r"/api/sessions/([^/]+)/versions/([^/]+)/save", lambda g, b: api.save_unnamed(g[0], g[1])),
        ("PUT", r"/api/sessions/([^/]+)/feelings",
         lambda g, b: api.set_feeling(g[0], *_need(b, "lap", "corner", "phase", "feeling"))),
        ("POST", r"/api/sessions/([^/]+)/calibrate", lambda g, b: api.calibrate(g[0])),
        ("POST", r"/api/sessions/([^/]+)/suggest", lambda g, b: api.suggest(g[0], b.get("base"), b.get("mode", "regras"))),
        ("POST", r"/api/suggestions/([^/]+)/save",
         lambda g, b: api.save_suggestion(g[0], _need(b, "accept")[0])),
        ("GET", r"/api/sessions/([^/]+)/chat", lambda g, b: api.chat(g[0])),
        ("POST", r"/api/sessions/([^/]+)/chat",
         lambda g, b: api.chat_send(g[0], b.get("text"), b.get("lap"), b.get("retry", False))),
        ("POST", r"/api/sessions/([^/]+)/chat/actions/([^/]+)/([^/]+)/apply",
         lambda g, b: api.chat_apply(g[0], g[1], g[2])),
        ("POST", r"/api/sessions/([^/]+)/chat/new", lambda g, b: api.chat_new(g[0])),
        ("GET", r"/api/sessions/([^/]+)/chat/archive/([^/]+)", lambda g, b: api.chat_archive(g[0], g[1])),
        ("DELETE", r"/api/sessions/([^/]+)/chat/archive/([^/]+)", lambda g, b: api.chat_archive_delete(g[0], g[1])),
        ("GET", r"/api/settings", lambda g, b: api.get_settings()),
        ("PUT", r"/api/settings", lambda g, b: api.put_settings(b)),
        ("GET", r"/api/ai", lambda g, b: api.ai_status()),
        ("PUT", r"/api/ai/key", lambda g, b: api.put_ai_key(*_need(b, "provider", "key"))),
        ("POST", r"/api/ai/test", lambda g, b: api.test_ai()),
    ]


class CoachServer:
    def __init__(self, api: CoachApi, web_dir: Path, *, port: int = 0, token: str | None = None):
        self._api = api
        self._web = Path(web_dir).resolve()
        self._want_port = port
        self.token = token or secrets.token_urlsafe(24)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._closing = threading.Event()
        self._routes = [(m, re.compile(rx + r"$"), fn) for m, rx, fn in _routes(api)]

    @property
    def port(self) -> int:
        if self._httpd is None:
            raise RuntimeError("servidor não iniciado")
        return self._httpd.server_address[1]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> None:
        class Httpd(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False  # no Windows, reuse deixaria outro programa dividir a porta

        self._closing.clear()
        self._httpd = Httpd(("127.0.0.1", self._want_port), self._handler())
        self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.05}, name="coach-server", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._closing.set()
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5.0)

    # --- manipulador --------------------------------------------------------

    def _handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            timeout = REQUEST_TIMEOUT_S

            def log_message(self, *args):  # sem ruído no terminal
                pass

            def do_GET(self):
                self._serve("GET")

            def do_POST(self):
                self._serve("POST")

            def do_PUT(self):
                self._serve("PUT")

            def do_DELETE(self):
                self._serve("DELETE")

            # --- respostas ---
            def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _json(self, status: int, payload):
                try:
                    body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
                except (TypeError, ValueError):
                    log.exception("resposta não serializável")
                    status, body = 500, b'{"error": "erro interno"}'
                self._send(status, body, "application/json; charset=utf-8")

            # --- pedido ---
            def _allowed_host(self) -> bool:
                host = self.headers.get("Host", "")
                return host in (f"127.0.0.1:{server.port}", f"localhost:{server.port}")

            def _query(self) -> dict:
                """Parâmetros da URL de um GET (o primeiro valor de cada um)."""
                return {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}

            def _read_raw(self) -> bytes:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    raise _Bad(400, "Content-Length inválido") from None
                if length < 0:
                    raise _Bad(400, "Content-Length inválido")
                if length > MAX_BODY:
                    raise _Bad(413, "corpo grande demais")
                try:
                    return self.rfile.read(length) if length else b""
                except (TimeoutError, OSError):
                    raise _Bad(408, "o corpo do pedido não chegou a tempo") from None

            def _body(self) -> dict:
                if self._raw_error is not None:
                    raise self._raw_error
                raw = self._raw
                if not raw.strip():
                    return {}
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise _Bad(400, "JSON inválido") from None
                if not isinstance(data, dict):
                    raise _Bad(400, "o corpo deve ser um objeto JSON")
                return data

            def _serve(self, method: str):
                # O corpo é lido antes de qualquer resposta (inclusive 403): fechar a conexão com o
                # corpo ainda chegando faz o Windows derrubar a resposta (WinError 10053).
                self._raw, self._raw_error = b"", None
                if method != "GET":
                    try:
                        self._raw = self._read_raw()
                    except _Bad as e:
                        self._raw_error = e
                try:
                    if not self._allowed_host():
                        return self._json(403, {"error": "host não permitido"})
                    if method != "GET":
                        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                        given = self.headers.get("X-Coach-Token") or ""
                        if ctype != "application/json" or not secrets.compare_digest(given, server.token):
                            return self._json(403, {"error": "pedido não autorizado"})
                    path = urlsplit(self.path).path
                    if method == "GET" and path == "/api/events":
                        return self._events()
                    for m, rx, fn in server._routes:
                        match = rx.match(path)
                        if m == method and match:
                            groups = [unquote(g) for g in match.groups()]
                            body = self._body() if method != "GET" else self._query()
                            return self._json(200, fn(groups, body))
                    if method == "GET" and not path.startswith("/api/"):
                        return self._static(path)
                    self._json(404, {"error": "rota não encontrada"})
                except _Bad as e:
                    self._json(e.status, {"error": e.message})
                except ApiError as e:
                    self._json(e.status, {"error": e.message})
                except (BrokenPipeError, ConnectionError):
                    pass
                except Exception:  # noqa: BLE001 - nunca vazar detalhes internos para a página
                    log.exception("erro interno em %s %s", method, self.path)
                    try:
                        self._json(500, {"error": "erro interno"})
                    except OSError:
                        pass

            def _static(self, path: str):
                rel = unquote(path).lstrip("/") or "index.html"
                if "\\" in rel or ".." in Path(rel).parts:
                    return self._json(404, {"error": "não encontrado"})
                target = (server._web / rel).resolve()
                if not target.is_relative_to(server._web) or not target.is_file():
                    return self._json(404, {"error": "não encontrado"})
                data = target.read_bytes()
                ctype = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
                extra = {}
                if target.name == "index.html":
                    meta = f'<meta name="coach-token" content="{server.token}">'.encode()
                    data = data.replace(b"</head>", meta + b"</head>", 1) if b"</head>" in data else meta + data
                    extra["Content-Security-Policy"] = CSP
                self._send(200, data, ctype, extra)

            def _events(self):
                q: queue.Queue = queue.Queue()
                unsubscribe = server._api.subscribe(q.put)
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()

                    def send(status: dict):
                        data = json.dumps(status, ensure_ascii=False, allow_nan=False)
                        self.wfile.write(f"event: status\ndata: {data}\n\n".encode("utf-8"))
                        self.wfile.flush()

                    send(server._api.status())
                    while not server._closing.is_set():
                        try:
                            send(q.get(timeout=KEEPALIVE_S))
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionError, OSError):
                    pass
                finally:
                    unsubscribe()

        return Handler
