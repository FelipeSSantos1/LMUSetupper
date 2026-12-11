import http.client
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

from lmu_setup_coach.server import CoachServer

WEB = Path(__file__).parent.parent / "lmu_setup_coach" / "web"
FILES = ("index.html", "app.js", "style.css", "strings.js")
SVG_NS = "http://www.w3.org/2000/svg"  # identificador de namespace, não é um pedido de rede


def read(name: str) -> str:
    return (WEB / name).read_text("utf-8")


def _node() -> str | None:
    return shutil.which("node") or next(
        (p for p in (r"C:\Program Files\nodejs\node.exe",) if Path(p).exists()), None
    )


def test_index_references_local_assets_only():
    html = read("index.html")
    for asset in ("app.js", "style.css", "strings.js"):
        assert re.search(rf'(src|href)="{re.escape(asset)}"', html), asset
    assert html.index('src="strings.js"') < html.index('src="app.js"')


def test_no_external_requests():
    for name in FILES:
        text = read(name).replace(SVG_NS, "")
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        text = re.sub(r"(?m)^\s*//.*$", "", text)
        assert not re.search(r"https?://|//cdn|@import|url\(\s*['\"]?http", text), name


class _Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, bool]] = []
        self.bad: list[str] = []
        self.data_t: set[str] = set()

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if "data-t" in d:
            self.data_t.add(d["data-t"])
        if tag not in ("meta", "link", "br", "input", "img"):
            self.stack.append((tag, "data-t" in d))

    def handle_endtag(self, tag):
        while self.stack:
            if self.stack.pop()[0] == tag:
                break

    def handle_data(self, data):
        if not data.strip():
            return
        tags = [t for t, _ in self.stack]
        if "script" in tags or "style" in tags:
            return
        if not any(flag for _, flag in self.stack):
            self.bad.append(data.strip())


def _keys() -> set[str]:
    return set(re.findall(r"(?m)^  (\w+):", read("strings.js")))


def test_every_T_key_used_exists():
    keys = _keys()
    used = set(re.findall(r"\bT\.(\w+)", read("app.js")))
    assert used and used <= keys, used - keys
    p = _Visible()
    p.feed(read("index.html"))
    assert p.bad == [], p.bad
    assert p.data_t <= keys, p.data_t - keys


def test_strings_has_no_unused_keys():
    used = set(re.findall(r"\bT\.(\w+)", read("app.js")))
    p = _Visible()
    p.feed(read("index.html"))
    assert _keys() - used - p.data_t == set()


@pytest.mark.skipif(_node() is None, reason="node não instalado")
@pytest.mark.parametrize("name", ["app.js", "strings.js"])
def test_javascript_syntax(name):
    r = subprocess.run([_node(), "--check", str(WEB / name)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_server_serves_all_assets():
    class Api:
        def status(self):
            return {"state": "parado"}

        def subscribe(self, cb):
            return lambda: None

    s = CoachServer(Api(), WEB, token="t")
    s.start()
    try:
        for path, ctype in [("/", "text/html"), ("/app.js", "text/javascript"),
                            ("/strings.js", "text/javascript"), ("/style.css", "text/css")]:
            c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
            c.request("GET", path)
            r = c.getresponse()
            body = r.read()
            c.close()
            assert r.status == 200 and r.getheader("Content-Type").startswith(ctype), path
            assert body, path
        c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
        c.request("GET", "/")
        assert b'name="coach-token" content="t"' in c.getresponse().read()
        c.close()
    finally:
        s.stop()


def test_settings_fields_match_core():
    from dataclasses import fields

    from lmu_setup_coach.core.settings import CoachSettings

    js = read("app.js")
    block = js[js.index("const SETTINGS_FIELDS"): js.index("];", js.index("const SETTINGS_FIELDS"))]
    keys = re.findall(r'key:\s*"(\w+)"', block)
    # os campos ai_* são editados na seção de IA (própria), não na lista geral
    assert sorted(keys) == sorted(f.name for f in fields(CoachSettings) if not f.name.startswith("ai_"))
    strings = read("strings.js")
    labels = strings[strings.index("settingLabel:"): strings.index("},", strings.index("settingLabel:"))]
    assert sorted(re.findall(r"(\w+):", labels.split("{", 1)[1])) == sorted(keys)


def test_js_api_calls_match_server_routes():
    from lmu_setup_coach.server import _routes

    class Dummy:
        def __getattr__(self, name):
            return lambda *a, **k: None

    routes = [(m, re.compile(rx + "$")) for m, rx, _ in _routes(Dummy())]
    calls = re.findall(r'api(?:Retry)?\("(GET|POST|PUT)",\s*[`"](/api/[^`"?]*)[`"]', read("app.js"))
    assert len(calls) >= 8, calls
    for method, path in calls:
        concrete = re.sub(r"\$\{[^}]*\}", "1", path)
        assert any(m == method and rx.match(concrete) for m, rx in routes), (method, path)
    needed = {("POST", "/api/sessions/1/suggest"), ("POST", "/api/suggestions/1/save"),
              ("GET", "/api/settings"), ("PUT", "/api/settings")}
    seen = {(m, re.sub(r"\$\{[^}]*\}", "1", p)) for m, p in calls}
    assert needed <= seen, needed - seen


def _js_function(src: str, name: str) -> str:
    start = src.index(name)
    depth, i = 0, src.index("{", start)
    for j in range(i, len(src)):
        depth += src[j] == "{"
        depth -= src[j] == "}"
        if depth == 0:
            return src[start:j + 1]
    raise AssertionError(name)


def test_lap_pick_discards_responses_of_earlier_clicks():
    js = read("app.js")
    assert "++state.seq" in _js_function(js, "function renderLaps")


def test_load_lap_does_not_blank_the_panel_while_waiting():
    body = _js_function(read("app.js"), "async function loadLap")
    before_await = body[: body.index("await")]
    assert "state.detail = null" not in before_await.replace("if (state.lap == null) state.detail = null;", "")


def test_feeling_goes_to_the_lap_that_is_on_screen():
    body = _js_function(read("app.js"), "function setFeeling")
    assert "lap: state.lap" not in body
    assert "state.detail" in body and "shown.lap" in body


def test_suggest_button_does_not_pass_the_click_event_as_base():
    js = read("app.js")
    assert 'addEventListener("click", runSuggest)' not in js
    assert 'addEventListener("click", () => runSuggest())' in js
