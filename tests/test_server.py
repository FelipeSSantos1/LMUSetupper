import http.client
import json
import socket
import time

import pytest

from lmu_setup_coach.api import ApiError
from lmu_setup_coach.server import CoachServer

TOKEN = "tok-test"
JSON_H = {"Content-Type": "application/json", "X-Coach-Token": TOKEN}


class FakeApi:
    def __init__(self):
        self.calls = []
        self.subs = []

    def status(self):
        return {"state": "parado"}

    def sessions(self):
        return [{"id": "s1"}]

    def session(self, sid):
        self.calls.append(("session", sid))
        if sid == "conflito":
            raise ApiError(409, "base mudou")
        if sid == "nan":
            return {"x": float("nan")}
        if sid == "bug":
            raise RuntimeError("segredo interno")
        return {"id": sid}

    def lap(self, sid, lap):
        self.calls.append(("lap", sid, lap))
        return {"lap": lap}

    def virtual(self, sid):
        self.calls.append(("virtual", sid))
        return {"virtual": True, "lap": None}

    def set_lap_excluded(self, sid, lap, excluded):
        self.calls.append(("excluded", sid, lap, excluded))
        return {"lap": lap, "excluded": excluded}

    def set_feeling(self, sid, lap, corner, phase, feeling):
        self.calls.append(("feeling", sid, lap, corner, phase, feeling))
        return {"ok": True}

    def versions(self, sid):
        self.calls.append(("versions", sid))
        return {"versions": []}

    def compare(self, sid, old, new):
        self.calls.append(("compare", sid, old, new))
        if sid == "conflito":
            raise ApiError(400, "mesma versão")
        return {"verdict": "inconclusivo"}

    def save_unnamed(self, sid, setup_id):
        self.calls.append(("save_unnamed", sid, setup_id))
        return {"name": "N_V2"}

    def calibrate(self, sid):
        self.calls.append(("calibrate", sid))
        return {"text": "z"}

    def suggest(self, sid, base=None, mode="regras"):
        self.calls.append(("suggest", sid, base, mode))
        return {"id": "x"}

    def ai_status(self):
        return {"provider": "claude_cli"}

    def put_ai_key(self, provider, key):
        self.calls.append(("ai_key", provider, key))
        return {"provider": "claude_cli"}

    def test_ai(self):
        self.calls.append(("ai_test",))
        return {"ok": True, "message": "ok"}

    def save_suggestion(self, suggestion_id, accept):
        self.calls.append(("save", suggestion_id, accept))
        return {"name": "N_V2"}

    def chat(self, sid):
        self.calls.append(("chat", sid))
        return {"messages": [], "archived": [], "busy": False}

    def chat_send(self, sid, text, lap=None, retry=False):
        self.calls.append(("chat_send", sid, text, lap, retry))
        return {"messages": [], "error": None, "note": None}

    def chat_apply(self, sid, message_id, action_id):
        self.calls.append(("chat_apply", sid, message_id, action_id))
        return {"action": {"status": "confirmada"}}

    def chat_new(self, sid):
        self.calls.append(("chat_new", sid))
        return {"messages": [], "archived": []}

    def chat_archive(self, sid, archive_id):
        self.calls.append(("chat_archive", sid, archive_id))
        return {"id": archive_id, "messages": []}

    def delete_session(self, sid):
        self.calls.append(("delete_session", sid))
        return {"sessions": []}

    def chat_archive_delete(self, sid, archive_id):
        self.calls.append(("chat_archive_delete", sid, archive_id))
        return {"archived": []}

    def get_settings(self):
        return {"max_changes": 3}

    def put_settings(self, values):
        self.calls.append(("settings", values))
        return values

    def subscribe(self, cb):
        self.subs.append(cb)
        return lambda: self.subs.remove(cb) if cb in self.subs else None


@pytest.fixture
def web(tmp_path):
    d = tmp_path / "web"
    d.mkdir()
    (d / "index.html").write_text("<html><head><title>t</title></head><body>oi</body></html>", "utf-8")
    (d / "app.js").write_text("console.log(1)", "utf-8")
    (d / "style.css").write_text("body{}", "utf-8")
    (tmp_path / "segredo.txt").write_text("nao sirva", "utf-8")
    return d


@pytest.fixture
def srv(web):
    api = FakeApi()
    s = CoachServer(api, web, token=TOKEN)
    s.start()
    s.fake = api
    yield s
    s.stop()


def req(s, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
    data = None if body is None else (body if isinstance(body, (bytes, str)) else json.dumps(body))
    c.request(method, path, body=data, headers=headers or {})
    r = c.getresponse()
    raw = r.read()
    c.close()
    return r, raw


def jreq(s, method, path, body=None, headers=None):
    r, raw = req(s, method, path, body, headers)
    return r.status, (json.loads(raw) if raw else None)


def test_server_binds_loopback_only(srv):
    assert srv.url == f"http://127.0.0.1:{srv.port}/"
    assert srv._httpd.server_address[0] == "127.0.0.1"


def test_get_routes_reach_api(srv):
    assert jreq(srv, "GET", "/api/status") == (200, {"state": "parado"})
    assert jreq(srv, "GET", "/api/sessions") == (200, [{"id": "s1"}])
    assert jreq(srv, "GET", "/api/sessions/abc") == (200, {"id": "abc"})
    assert jreq(srv, "GET", "/api/sessions/abc/laps/3") == (200, {"lap": 3})
    assert jreq(srv, "GET", "/api/settings") == (200, {"max_changes": 3})
    assert ("lap", "abc", 3) in srv.fake.calls


def test_session_id_is_url_decoded_before_api(srv):
    jreq(srv, "GET", "/api/sessions/a%2Fb")
    assert ("session", "a/b") in srv.fake.calls


@pytest.mark.parametrize("path", ["/api/status", "/api/sessions", "/"])
def test_wrong_host_header_is_403_on_get(srv, path):
    r, _ = req(srv, "GET", path, headers={"Host": "evil.example"})
    assert r.status == 403
    r, _ = req(srv, "GET", path, headers={"Host": f"127.0.0.1:{srv.port + 1}"})
    assert r.status == 403


def test_wrong_host_header_is_403_on_post(srv):
    r, _ = req(srv, "POST", "/api/sessions/a/calibrate", "{}", {**JSON_H, "Host": "evil.example"})
    assert r.status == 403
    assert srv.fake.calls == []


def test_localhost_host_header_is_accepted(srv):
    r, _ = req(srv, "GET", "/api/status", headers={"Host": f"localhost:{srv.port}"})
    assert r.status == 200


@pytest.mark.parametrize("headers", [
    {"Content-Type": "application/json"},
    {"Content-Type": "application/json", "X-Coach-Token": "errado"},
    {"Content-Type": "text/plain", "X-Coach-Token": TOKEN},
    {"X-Coach-Token": TOKEN},
])
def test_writes_need_token_and_json_content_type(srv, headers):
    for method, path in [("POST", "/api/sessions/a/calibrate"), ("PUT", "/api/settings"),
                         ("POST", "/api/suggestions/x/save"), ("PUT", "/api/sessions/a/feelings")]:
        r, _ = req(srv, method, path, "{}", headers)
        assert r.status == 403, (method, path)
    assert srv.fake.calls == []


def test_writes_with_token_reach_api(srv):
    assert jreq(srv, "PUT", "/api/sessions/s/feelings",
                {"lap": 1, "corner": 5, "phase": "entrada", "feeling": "understeer"}, JSON_H)[0] == 200
    assert jreq(srv, "POST", "/api/sessions/s/calibrate", None, JSON_H)[0] == 200
    assert jreq(srv, "POST", "/api/sessions/s/suggest", {"base": "B"}, JSON_H)[0] == 200
    assert jreq(srv, "POST", "/api/sessions/s/suggest", None, JSON_H)[0] == 200
    assert jreq(srv, "POST", "/api/suggestions/x1/save", {"accept": [0, 2]}, JSON_H) == (200, {"name": "N_V2"})
    assert jreq(srv, "PUT", "/api/settings", {"max_changes": 2}, JSON_H) == (200, {"max_changes": 2})
    assert srv.fake.calls == [
        ("feeling", "s", 1, 5, "entrada", "understeer"),
        ("calibrate", "s"),
        ("suggest", "s", "B", "regras"),
        ("suggest", "s", None, "regras"),
        ("save", "x1", [0, 2]),
        ("settings", {"max_changes": 2}),
    ]


def test_static_traversal_is_404(srv):
    for path in ["/../segredo.txt", "/..%2fsegredo.txt", "/%2e%2e/segredo.txt", "/..%5csegredo.txt",
                 "/%2e%2e%2fsegredo.txt"]:
        r, raw = req(srv, "GET", path)
        assert r.status == 404, path
        assert b"nao sirva" not in raw


def test_static_files_and_content_types(srv):
    r, raw = req(srv, "GET", "/app.js")
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/javascript") and raw == b"console.log(1)"
    r, _ = req(srv, "GET", "/style.css")
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/css")
    assert req(srv, "GET", "/nada.js")[0].status == 404


def test_index_contains_token_csp_and_no_store(srv):
    r, raw = req(srv, "GET", "/")
    assert r.status == 200
    assert f'<meta name="coach-token" content="{TOKEN}">'.encode() in raw
    assert r.getheader("Cache-Control") == "no-store"
    assert "default-src 'self'" in r.getheader("Content-Security-Policy")
    assert r.getheader("Access-Control-Allow-Origin") is None
    assert req(srv, "GET", "/index.html")[1] == raw


def test_api_error_maps_status_and_json_message(srv):
    assert jreq(srv, "GET", "/api/sessions/conflito") == (409, {"error": "base mudou"})


def test_unexpected_error_is_500_without_details(srv):
    status, body = jreq(srv, "GET", "/api/sessions/bug")
    assert status == 500 and "segredo" not in json.dumps(body)


def test_non_finite_numbers_are_500_not_invalid_json(srv):
    assert jreq(srv, "GET", "/api/sessions/nan")[0] == 500


def test_invalid_json_body_is_400(srv):
    assert jreq(srv, "PUT", "/api/settings", "{nao é json", JSON_H)[0] == 400
    assert jreq(srv, "PUT", "/api/sessions/s/feelings", "[1]", JSON_H)[0] == 400
    assert srv.fake.calls == []


def test_missing_body_fields_is_400(srv):
    assert jreq(srv, "PUT", "/api/sessions/s/feelings", {"lap": 1}, JSON_H)[0] == 400
    assert jreq(srv, "POST", "/api/suggestions/x/save", {}, JSON_H)[0] == 400


def test_body_over_64kb_is_413(srv):
    s = socket.create_connection(("127.0.0.1", srv.port), timeout=5)
    s.sendall((f"POST /api/sessions/a/suggest HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\n"
               f"Content-Type: application/json\r\nX-Coach-Token: {TOKEN}\r\nContent-Length: 70000\r\n\r\n").encode())
    assert s.recv(64).startswith(b"HTTP/1.0 413")
    s.close()
    assert srv.fake.calls == []


def test_negative_content_length_is_400_and_never_reads_forever(srv):
    for host in (f"127.0.0.1:{srv.port}", "evil.com"):
        s = socket.create_connection(("127.0.0.1", srv.port), timeout=3)
        s.sendall((f"POST /api/sessions/a/suggest HTTP/1.1\r\nHost: {host}\r\n"
                   f"Content-Type: application/json\r\nX-Coach-Token: {TOKEN}\r\nContent-Length: -1\r\n\r\n").encode())
        first = s.recv(64)  # sem o conserto, o servidor espera o EOF e isto estoura o timeout de 3 s
        assert first.startswith(b"HTTP/1.0 400") or first.startswith(b"HTTP/1.0 403"), first
        s.close()
    assert srv.fake.calls == []


def test_a_stalled_body_does_not_hold_a_thread_forever(web, monkeypatch):
    from lmu_setup_coach import server as server_mod

    monkeypatch.setattr(server_mod, "REQUEST_TIMEOUT_S", 0.4)
    s = CoachServer(FakeApi(), web, token=TOKEN)
    s.start()
    try:
        c = socket.create_connection(("127.0.0.1", s.port), timeout=3)
        c.sendall((f"POST /api/sessions/a/suggest HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\n"
                   f"Content-Type: application/json\r\nX-Coach-Token: {TOKEN}\r\nContent-Length: 500\r\n\r\n").encode())
        first = c.recv(64)  # promete 500 bytes e não manda nenhum: o servidor desiste e responde
        assert first.startswith(b"HTTP/1.0 408"), first
        c.close()
    finally:
        s.stop()


def test_unknown_route_is_404(srv):
    assert jreq(srv, "GET", "/api/nada")[0] == 404
    assert jreq(srv, "POST", "/api/status", "{}", JSON_H)[0] == 404


def _read_event(resp):
    lines = []
    while True:
        line = resp.fp.readline().decode()
        if line == "\n":
            if lines:
                return lines
            continue
        if line.startswith(":"):
            continue
        lines.append(line.rstrip("\n"))


def test_sse_sends_status_then_changes_and_unsubscribes(srv):
    c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    c.request("GET", "/api/events")
    r = c.getresponse()
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/event-stream")
    first = _read_event(r)
    assert first[0] == "event: status" and json.loads(first[1][6:]) == {"state": "parado"}
    assert len(srv.fake.subs) == 1
    srv.fake.subs[0]({"state": "gravando"})
    second = _read_event(r)
    assert json.loads(second[1][6:]) == {"state": "gravando"}
    r.close()  # fecha de verdade: a resposta é quem segura o socket
    c.close()
    end = time.monotonic() + 5
    while srv.fake.subs and time.monotonic() < end:
        time.sleep(0.05)
    assert srv.fake.subs == []


def test_sse_wrong_host_is_403(srv):
    r, _ = req(srv, "GET", "/api/events", headers={"Host": "evil.example"})
    assert r.status == 403 and srv.fake.subs == []


def test_stop_releases_port_and_ends_sse(web):
    api = FakeApi()
    s = CoachServer(api, web, token=TOKEN)
    s.start()
    c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
    c.request("GET", "/api/events")
    _read_event(c.getresponse())
    port = s.port
    s.stop()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1)
    end = time.monotonic() + 5
    while api.subs and time.monotonic() < end:
        time.sleep(0.05)
    assert api.subs == []


def test_port_in_use_raises_oserror(web):
    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    try:
        s = CoachServer(FakeApi(), web, port=busy.getsockname()[1])
        with pytest.raises(OSError):
            s.start()
    finally:
        busy.close()


def test_ai_routes_exist_and_writes_need_the_token(srv):
    assert jreq(srv, "GET", "/api/ai")[0] == 200
    assert jreq(srv, "PUT", "/api/ai/key", {"provider": "gemini", "key": "k"})[0] == 403  # sem token
    assert jreq(srv, "POST", "/api/ai/test", {})[0] == 403
    s, _ = jreq(srv, "PUT", "/api/ai/key", {"provider": "gemini", "key": "k"}, JSON_H)
    assert s == 200 and ("ai_key", "gemini", "k") in srv.fake.calls
    assert jreq(srv, "POST", "/api/ai/test", {}, JSON_H)[0] == 200
    assert jreq(srv, "PUT", "/api/ai/key", {"provider": "gemini"}, JSON_H)[0] == 400  # falta a chave


def test_suggest_route_passes_mode(srv):
    jreq(srv, "POST", "/api/sessions/s1/suggest", {"mode": "ia"}, JSON_H)
    jreq(srv, "POST", "/api/sessions/s1/suggest", {}, JSON_H)
    assert ("suggest", "s1", None, "ia") in srv.fake.calls and ("suggest", "s1", None, "regras") in srv.fake.calls


def test_rejected_post_with_body_always_gets_its_403(srv):
    """403 antes de ler o corpo: o servidor fechava a conexão enquanto o cliente ainda enviava o corpo
    e o Windows derrubava a resposta (WinError 10053)."""
    for _ in range(300):
        r, _ = req(srv, "POST", "/api/sessions/a/calibrate", "{}",
                   {"Host": "evil.example", "Content-Type": "application/json", "X-Coach-Token": TOKEN})
        assert r.status == 403
        r, _ = req(srv, "PUT", "/api/settings", "{}", {"Content-Type": "text/plain", "X-Coach-Token": TOKEN})
        assert r.status == 403


def test_versions_and_compare_routes(srv):
    assert jreq(srv, "GET", "/api/sessions/s1/versions") == (200, {"versions": []})
    assert jreq(srv, "GET", "/api/sessions/s1/compare?old=a%20b&new=c") == (200, {"verdict": "inconclusivo"})
    assert jreq(srv, "GET", "/api/sessions/conflito/compare?old=a&new=a")[0] == 400
    assert jreq(srv, "GET", "/api/sessions/s1/compare") == (200, {"verdict": "inconclusivo"})
    assert ("compare", "s1", "a b", "c") in srv.fake.calls and ("compare", "s1", None, None) in srv.fake.calls


def test_save_unnamed_needs_token_and_json(srv):
    path = "/api/sessions/s1/versions/u1/save"
    for headers in ({}, {"Content-Type": "application/json"},
                    {"Content-Type": "application/json", "X-Coach-Token": "errado"},
                    {"Content-Type": "text/plain", "X-Coach-Token": TOKEN}):
        assert req(srv, "POST", path, "{}", headers)[0].status == 403
    assert not any(c[0] == "save_unnamed" for c in srv.fake.calls)
    assert jreq(srv, "POST", path, None, JSON_H) == (200, {"name": "N_V2"})
    assert ("save_unnamed", "s1", "u1") in srv.fake.calls


def test_exclude_lap_route_needs_token_and_json(srv):
    path = "/api/sessions/s1/laps/3/excluded"
    assert jreq(srv, "PUT", path, {"excluded": True})[0] == 403  # sem token
    status, body = jreq(srv, "PUT", path, {"excluded": True}, JSON_H)
    assert status == 200 and body == {"lap": 3, "excluded": True}
    assert ("excluded", "s1", 3, True) in srv.fake.calls
    assert jreq(srv, "PUT", path, {}, JSON_H)[0] == 400  # campo ausente


def test_virtual_lap_route(srv):
    assert jreq(srv, "GET", "/api/sessions/s1/virtual") == (200, {"virtual": True, "lap": None})
    assert ("virtual", "s1") in srv.fake.calls


def test_chat_routes_call_the_api(srv):
    assert jreq(srv, "GET", "/api/sessions/s1/chat")[0] == 200
    st, _ = jreq(srv, "POST", "/api/sessions/s1/chat", {"text": "oi", "lap": 3, "retry": True}, JSON_H)
    assert st == 200 and ("chat_send", "s1", "oi", 3, True) in srv.fake.calls
    jreq(srv, "POST", "/api/sessions/s1/chat", {"text": "sem volta"}, JSON_H)
    assert ("chat_send", "s1", "sem volta", None, False) in srv.fake.calls
    assert jreq(srv, "POST", "/api/sessions/s1/chat/actions/m1/a1/apply", {}, JSON_H)[0] == 200
    assert ("chat_apply", "s1", "m1", "a1") in srv.fake.calls
    assert jreq(srv, "POST", "/api/sessions/s1/chat/new", {}, JSON_H)[0] == 200
    assert jreq(srv, "GET", "/api/sessions/s1/chat/archive/chat_20261212_101500")[0] == 200
    assert ("chat_archive", "s1", "chat_20261212_101500") in srv.fake.calls


def test_chat_routes_require_token_and_json_for_post_and_delete(srv):
    for method, path in (("POST", "/api/sessions/s1/chat"), ("POST", "/api/sessions/s1/chat/new"),
                         ("POST", "/api/sessions/s1/chat/actions/m1/a1/apply"),
                         ("DELETE", "/api/sessions/s1/chat/archive/chat_20261212_101500")):
        assert jreq(srv, method, path, {}, {"Content-Type": "application/json"})[0] == 403  # sem token
        assert jreq(srv, method, path, {}, {"X-Coach-Token": TOKEN})[0] == 403  # sem JSON
        assert jreq(srv, method, path, {}, {"Content-Type": "application/json", "X-Coach-Token": "errado"})[0] == 403
    assert not any(c[0].startswith("chat") for c in srv.fake.calls)


def test_delete_route_removes_the_archive(srv):
    st, body = jreq(srv, "DELETE", "/api/sessions/s1/chat/archive/chat_20261212_101500", {}, JSON_H)
    assert st == 200 and body == {"archived": []}
    assert ("chat_archive_delete", "s1", "chat_20261212_101500") in srv.fake.calls


def test_delete_session_route_needs_token_and_calls_the_api(srv):
    assert jreq(srv, "DELETE", "/api/sessions/s1", {}, {"Content-Type": "application/json"})[0] == 403
    assert not any(c[0] == "delete_session" for c in srv.fake.calls)
    st, body = jreq(srv, "DELETE", "/api/sessions/s1", {}, JSON_H)
    assert st == 200 and body == {"sessions": []}
    assert ("delete_session", "s1") in srv.fake.calls
