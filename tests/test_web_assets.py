import http.client
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

from lmu_setup_coach.server import CoachServer

WEB = Path(__file__).parent.parent / "lmu_setup_coach" / "web"
CSS_FILES = ("css/tokens.css", "css/base.css", "css/components.css", "css/screens.css")
FILES = ("index.html", "js/main.js", *CSS_FILES, "strings.js")
SVG_NS = "http://www.w3.org/2000/svg"  # identificador de namespace, não é um pedido de rede


def read(name: str) -> str:
    return (WEB / name).read_text("utf-8")


def web_files(*suffixes: str) -> list[Path]:
    return sorted(p for p in WEB.rglob("*") if p.is_file() and (not suffixes or p.suffix in suffixes))


def all_js() -> str:
    return "\n".join(p.read_text("utf-8") for p in web_files(".js") if p.name != "strings.js")


def _css_order() -> list[str]:
    hrefs = re.findall(r'<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"', read("index.html"))
    assert hrefs, "index.html sem <link rel=\"stylesheet\" href=...>"
    return hrefs


def all_css() -> str:
    return "\n".join(read(h) for h in _css_order())


def _node() -> str | None:
    return shutil.which("node") or next(
        (p for p in (r"C:\Program Files\nodejs\node.exe",) if Path(p).exists()), None
    )


def test_index_references_local_assets_only():
    html = read("index.html")
    for asset in ("js/main.js", *CSS_FILES, "strings.js"):
        assert re.search(rf'(src|href)="{re.escape(asset)}"', html), asset
    assert re.findall(r'<link rel="stylesheet" href="([^"]+)"', html) == list(CSS_FILES)
    assert "style.css" not in html and not (WEB / "style.css").exists()
    assert html.index('src="strings.js"') < html.index('type="module" src="js/main.js"')
    assert not (WEB / "app.js").exists()


def test_only_main_runs_code_on_load():
    users = [p.relative_to(WEB).as_posix() for p in web_files(".js") if "DOMContentLoaded" in p.read_text("utf-8")]
    assert users == ["js/main.js"], users


def test_no_external_requests():
    names = [p.relative_to(WEB).as_posix() for ext in ("html", "js", "css", "svg") for p in WEB.rglob(f"*.{ext}")]
    assert set(FILES) <= set(names)
    for name in names:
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
    used = set(re.findall(r"\bT\.(\w+)", all_js()))
    assert used and used <= keys, used - keys
    p = _Visible()
    p.feed(read("index.html"))
    assert p.bad == [], p.bad
    assert p.data_t <= keys, p.data_t - keys


def test_strings_has_no_unused_keys():
    used = set(re.findall(r"\bT\.(\w+)", all_js()))
    p = _Visible()
    p.feed(read("index.html"))
    assert _keys() - used - p.data_t == set()


@pytest.mark.skipif(_node() is None, reason="node não instalado")
@pytest.mark.parametrize("path", web_files(".js"), ids=lambda p: p.relative_to(WEB).as_posix())
def test_javascript_syntax(path):
    r = subprocess.run([_node(), "--check", str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(_node() is None, reason="node não instalado")
def test_javascript_unit_tests():
    root = Path(__file__).parent.parent
    files = sorted(str(p.relative_to(root)) for p in (root / "tests" / "web").glob("*.test.mjs"))
    assert files
    r = subprocess.run([_node(), "--test", *files], cwd=root, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_page_uses_the_helpers():
    js = all_js()
    assert re.search(r'import\s*\{[^}]*\}\s*from\s*"\./(js/)?helpers\.js"', js)
    for fn in ("pickDefaultSession(", "balanceText(", "zoneGap(", "cornerRefLabel("):
        assert fn in js, fn


def test_server_serves_all_assets():
    class Api:
        def status(self):
            return {"state": "parado"}

        def subscribe(self, cb):
            return lambda: None

    s = CoachServer(Api(), WEB, token="t")
    s.start()
    try:
        for path, ctype in [("/", "text/html"), ("/js/main.js", "text/javascript"),
                            ("/strings.js", "text/javascript"), ("/css/tokens.css", "text/css"),
                            ("/js/helpers.js", "text/javascript")]:
            c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
            c.request("GET", path)
            r = c.getresponse()
            body = r.read()
            c.close()
            assert r.status == 200 and r.getheader("Content-Type").startswith(ctype), path
            assert body, path
            if path == "/css/tokens.css":
                assert b"--bg" in body
            if path == "/js/helpers.js":
                assert b"export" in body
            if path == "/js/main.js":
                assert b"import" in body
        c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
        c.request("GET", "/")
        assert b'name="coach-token" content="t"' in c.getresponse().read()
        c.close()
    finally:
        s.stop()


def test_settings_fields_match_core():
    from dataclasses import fields

    from lmu_setup_coach.core.settings import CoachSettings

    js = all_js()
    block = js[js.index("const SETTINGS_FIELDS"): js.index("];", js.index("const SETTINGS_FIELDS"))]
    keys = re.findall(r'key:\s*"(\w+)"', block)
    # os campos ai_* são editados na seção de IA (própria), não na lista geral
    assert sorted(keys) == sorted(f.name for f in fields(CoachSettings) if not f.name.startswith("ai_"))
    strings = read("strings.js")
    labels = strings[strings.index("settingLabel:"): strings.index("},", strings.index("settingLabel:"))]
    assert sorted(re.findall(r"(\w+):", labels.split("{", 1)[1])) == sorted(keys)


def test_settings_sections_cover_every_form_field():
    js = all_js()
    block = js[js.index("const SETTINGS_FIELDS"): js.index("];", js.index("const SETTINGS_FIELDS"))]
    keys = re.findall(r'key:\s*"(\w+)"', block)
    helpers = read("js/helpers.js")
    sections = helpers[helpers.index("export const SETTINGS_SECTIONS"): helpers.index("];", helpers.index("export const SETTINGS_SECTIONS"))]
    in_sections = re.findall(r'"(\w+)"', sections.split("[", 1)[1])
    in_sections = [k for k in in_sections if k not in {"analise", "zebras", "comparacao", "pastas", "ia"}]
    assert sorted(in_sections) == sorted(keys + ["ai_provider", "ai_model", "ai_timeout_s"])
    help_block = read("strings.js")
    help_block = help_block[help_block.index("settingHelp:"): help_block.index("},", help_block.index("settingHelp:"))]
    assert sorted(re.findall(r"(?m)^\s{4}(\w+):", help_block.split("{", 1)[1])) == sorted(in_sections)


def test_unit_field_inner_input_beats_generic_field_input():
    css = read("css/screens.css")
    assert re.search(r"\.field \.input-unit input\s*\{[^}]*border:\s*0", css)
    assert re.search(r"\.field \.input-unit input:focus-visible\s*\{[^}]*outline:\s*none", css)
    assert not re.search(r"(?m)^\.input-unit input", css)


def test_settings_errors_open_the_section_and_footer_stays_outside_the_scroll():
    js = all_js()
    body = _js_function(js, "function showFieldError")
    assert "settingsSectionOf(" in body and "showSettingsSection(" in body and ".focus()" in body
    html = read("index.html")
    dialog = html[html.index('<dialog id="settings-dialog"'): html.index("</dialog>", html.index('<dialog id="settings-dialog"'))]
    assert dialog.index('id="settings-panels"') < dialog.index('class="settings-footer"')
    # o rodapé (erro geral e botões) não está dentro do contêiner que rola
    panels_end = dialog.index('class="settings-footer"')
    assert 'id="settings-save"' in dialog[panels_end:] and 'id="settings-error"' in dialog[panels_end:]
    assert 'id="settings-save"' not in dialog[:panels_end]
    css = read("css/components.css")
    assert re.search(r"#settings-panels\s*\{[^}]*overflow-y:\s*auto", css)
    assert not re.search(r"\.settings-footer\s*\{[^}]*overflow", css)
    assert 'aria-orientation="vertical"' in dialog and "vertical: true" in js


def test_js_api_calls_match_server_routes():
    from lmu_setup_coach.server import _routes

    class Dummy:
        def __getattr__(self, name):
            return lambda *a, **k: None

    routes = [(m, re.compile(rx + "$")) for m, rx, _ in _routes(Dummy())]
    calls = re.findall(r'api(?:Retry)?\("(GET|POST|PUT|DELETE)",\s*[`"](/api/[^`"?]*)[`"]', all_js())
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
    js = all_js()
    assert "++state.seq" in _js_function(js, "function pickLap")


def test_load_lap_does_not_blank_the_panel_while_waiting():
    body = _js_function(all_js(), "async function loadLap")
    before_await = body[: body.index("await")]
    assert "state.detail = null" not in before_await.replace("if (state.lap == null) state.detail = null;", "")


def test_feeling_goes_to_the_lap_that_is_on_screen():
    body = _js_function(all_js(), "function setFeeling")
    assert "lap: state.lap" not in body
    assert "state.detail" in body and "shown.lap" in body


def test_suggest_button_does_not_pass_the_click_event_as_base():
    js = all_js()
    assert 'addEventListener("click", runSuggest)' not in js
    assert 'addEventListener("click", () => runSuggest())' in js


def test_suggest_buttons_go_through_one_rule():
    html, js = read("index.html"), all_js()
    # começam desligados: só liberam quando a sessão aberta tem volta válida
    for bid in ("btn-suggest", "btn-suggest-ai"):
        assert re.search(r'<button id="%s"[^>]*\bdisabled\b' % bid, html), bid
    sync = _js_function(js, "function syncSuggestButtons")
    assert "suggestButtonsView(" in sync and "aria-busy" in sync and "state.sessionId" in sync
    run = _js_function(js, "async function runSuggestNow")
    assert ".disabled = false" not in run and "disabled = true" not in run and "withBusy" not in run
    render = _js_function(js, "function renderAll")
    assert "syncSuggestButtons()" in render and "needValidLap" not in render and ".disabled = noLap" not in render


# ---------- IA (Plano 5, Tarefa 6) ----------


def test_ai_button_exists_and_uses_mode_ia():
    html, js = read("index.html"), all_js()
    assert re.search(r'<button id="btn-suggest-ai"[^>]*>.*?<span[^>]*data-t="suggestAi"', html, re.S)
    assert 'addEventListener("click", () => runSuggest(null, "ia"))' in js
    assert 'addEventListener("click", runSuggest' not in js
    body = _js_function(js, "async function runSuggestNow")
    assert 'mode: "ia"' in body and "state.suggestMode = mode" in body
    # a escolha do setup base repete o modo que o piloto usou
    assert "runSuggest(select.value, state.suggestMode)" in _js_function(js, "function renderBaseChoice")


def test_ai_strings_exist_in_strings_js():
    keys = _keys()
    for needed in ("suggestAi", "suggestingAi", "originRules", "originAi", "aiProvider", "aiModel",
                   "aiTimeout", "aiKey", "aiKeySave", "aiKeyDelete", "aiKeySaved", "aiKeyMissing", "aiTest",
                   "aiTesting", "aiPrivacyCommon", "aiNoKeyNeeded"):
        assert needed in keys, needed
    p = _Visible()
    p.feed(read("index.html"))
    assert {"suggestAi", "aiTest"} <= p.data_t


def test_key_field_is_write_only():
    html, js = read("index.html"), all_js()
    field = re.search(r'<input[^>]*id="ai-key"[^>]*>', html).group(0)
    assert 'type="password"' in field and 'autocomplete="off"' in field and "value=" not in field
    # o campo só recebe "" (limpar); nada vindo da API é jogado nele
    assigns = re.findall(r'\$\("#ai-key"\)\.value\s*=\s*([^;]+);', js)
    assert assigns and all(a.strip() == '""' for a in assigns), assigns
    assert 'setAttribute("value"' not in js


def test_ai_privacy_text_mentions_gemini_free_tier():
    from lmu_setup_coach.core.llm.base import PROVIDERS

    assert "plano gratuito" in PROVIDERS["gemini"].privacy and "estatísticas" in PROVIDERS["gemini"].privacy
    # a página mostra o texto que o servidor manda, e o aviso comum fica sempre visível
    js = all_js()
    assert re.search(r"\.privacy\b", js) and "T.aiPrivacyCommon" in js
    assert "#ai-privacy" in js


def test_ai_routes_are_called_from_the_page():
    js = all_js()
    seen = set(re.findall(r'api(?:Retry)?\("(GET|POST|PUT|DELETE)",\s*[`"](/api/ai[^`"?]*)[`"]', js))
    assert {("GET", "/api/ai"), ("PUT", "/api/ai/key"), ("POST", "/api/ai/test")} <= seen, seen


def test_ai_settings_validation_errors_show_next_to_their_field():
    html = read("index.html")
    for key in ("ai_provider", "ai_model", "ai_timeout_s"):
        assert f'data-field="{key}"' in html, key


def test_ai_test_button_saves_ai_fields_before_testing():
    body = _js_function(all_js(), "async function testAi")
    assert body.index('"PUT", "/api/settings"') < body.index('"POST", "/api/ai/test"')
    assert "aiSettingsBody()" in body
    fields = _js_function(all_js(), "function aiSettingsBody")
    assert "ai_provider" in fields and "ai_model" in fields and "ai_timeout_s" in fields


def test_origin_label_and_note_are_rendered():
    body = _js_function(all_js(), "function renderSuggestions")
    assert "T.originAi" in body and "T.originRules" in body and "ai_note" in body


def test_provider_label_is_shortened_in_the_origin_line():
    js = all_js()
    assert "T.originAi(shortProvider(r.provider))" in js
    assert "function shortProvider" in js


def test_hidden_attribute_wins_over_display_rules():
    # .field { display: grid } esconderia o rótulo da chave se o [hidden] perdesse a disputa
    assert re.search(r"\[hidden\]\s*\{\s*display:\s*none\s*!important", all_css())
    assert '$("#ai-key").closest("label").hidden = !needsKey' in all_js()


def test_versions_section_present_with_text_in_strings():
    html = read("index.html")
    assert 'id="panel-versoes"' in html and 'id="version-list"' in html and 'id="compare-panel"' in html
    strings = read("strings.js")
    for key in ("versionsEmpty", "versionUnnamed", "compareWithPrev", "saveUnnamed", "verdict"):
        assert re.search(rf"(?m)^  {key}:", strings), key


def test_verdict_badge_has_text_not_only_color():
    js, css, strings = all_js(), all_css(), read("strings.js")
    assert "T.verdict[" in js
    block = strings[strings.index("  verdict:"): strings.index("},", strings.index("  verdict:"))]
    for word in ("Melhor", "Pior", "Inconclusivo"):
        assert word in block, word
    for v in ("melhor", "pior", "inconclusivo"):
        assert f".verdict-{v}" in css, v
        assert re.search(rf"{v}\s*:", block), v


def test_compare_values_are_rendered_as_text_not_html():
    js = all_js()
    assert "innerHTML" not in js


def test_lap_list_has_exclude_button_that_does_not_select_the_lap():
    js = all_js()
    assert "/excluded" in js and '"PUT"' in js
    assert 'class: "lap-x"' in js and "stopPropagation" in js
    assert "T.excludeLap(" in js and "T.restoreLap(" in js


def test_virtual_lap_is_read_only_and_built_from_the_virtual_route():
    js = all_js()
    assert "/virtual" in js and "normalize()" in js and "virtual-card" in js
    assert "shown.virtual" in js  # marcar sensação na volta virtual não faz nada
    assert "T.votes(" in js and "T.virtualNote(" in js


def test_ok_button_is_a_real_mark_that_stays_pressed():
    js = all_js()
    css = all_css()
    assert 'button(T.feelOk, "neutro", "ok")' in js
    assert 'String(current === value)' in js  # o botão marcado aparece pintado, OK inclusive
    assert 'button[aria-pressed="true"].ok' in css


def test_page_shows_the_setup_of_the_session_and_the_excluded_laps():
    html = (WEB / "index.html").read_text("utf-8")
    js = all_js()
    assert 'id="session-setups"' not in html  # o setup de cada volta agora é o cabeçalho do grupo na lista
    assert "setup_laps" in js and "groupLaps(" in js and "lap-group-head" in js
    assert "excluded_laps" in js and "T.versionLine(v.valid_laps, time, v.excluded_laps)" in js and "fmtTime(v.best_lap)" in js


def test_page_shows_opportunities_margins_and_kerb():
    js = all_js()
    strings = (WEB / "strings.js").read_text("utf-8")
    assert 'id: "opportunities"' in js and "r.opportunities" in js and "T.marginFront" in js and "T.marginNeeded(" in js
    assert "T.opportunitiesEmpty" in js and "T.kerbLine(" in js and "kerb_limits" in js
    for key in ("opportunitiesTitle", "marginFront", "marginNeeded", "opportunitiesEmpty", "kerbLine"):
        assert f"{key}:" in strings
    # a opção de salvar vale também só com oportunidades
    assert "r.opportunities.length" in js


def test_compare_page_shows_the_kerb_table_only_with_checks():
    js = all_js()
    strings = (WEB / "strings.js").read_text("utf-8")
    assert "r.kerb_checks?.length" in js and "T.kerbTitle" in js and "T.kerbOk[String(k.ok)]" in js
    for key in ("kerbTitle", "kerbCheckHead", "kerbOk"):
        assert f"{key}:" in strings


# --- interface compacta (lista de voltas e coluna do mapa) ------------------------


def test_invalid_laps_are_one_compact_red_line_without_a_time():
    js = all_js()
    css = all_css()
    assert 'class: "lap-bad"' in js and ".lap-off" in css and ".lap-bad" in css
    assert "var(--bad)" in _rule(css, ".lap-off")


def test_lap_setup_name_is_the_group_header_and_unknown_setups_are_named():
    body = _js_function(all_js(), "function groupSection")
    assert "g.label ?? T.setupUnknown" in body and "T.lapsCount(" in body


def test_map_column_is_a_grid_and_the_svg_fills_its_cell():
    css = all_css()
    js = all_js()
    assert "viewBox" in js and "mapViewBox(" in js  # o enquadramento sai do traçado e dos marcadores
    center = _rule(css, "#center")
    assert "display: grid" in center and "minmax(0, 1fr)" in center and "overflow: hidden" in center
    mm = _rule(css, "#minimap")
    assert "width: 100%" in mm and "height: 100%" in mm
    assert 'preserveAspectRatio="xMidYMid meet"' in read("index.html")
    main = css.split("main {", 1)[1].split("}", 1)[0]
    assert "minmax(380px, 440px)" in main  # as abas nunca ficam abaixo de 380 px


def test_map_footer_has_legend_chips_and_zone_popover():
    html = read("index.html")
    assert 'id="map-footer"' in html and 'id="legend"' not in html and 'id="calibrate"' not in html
    chip = re.search(r'<button[^>]*id="zone-chip"[^>]*>', html)
    assert chip and "aria-haspopup" in chip.group(0)
    pop = html.split('id="zone-pop"', 1)[1]
    assert 'id="calibrate-go"' in pop and 'id="calibrate-uses"' in pop


def test_map_has_no_fixed_height_hack():
    assert "--map-h" not in all_css() + all_js() and "--map-ratio" not in all_css() + all_js()


def test_map_draws_phase_segments():
    js = read("js/map.js")
    assert re.search(r'import \{[^}]*phaseSlices[^}]*placeMarkers[^}]*\} from "\./mapgeo\.js"', js)
    assert "startMark(" in js and "phaseSlices(" in js


# --- interface: resumo da volta, sugestões no topo, filtro, melhor volta, contexto na barra --------------


def test_lap_setup_name_is_a_small_subtitle_on_its_own_line():
    css = all_css()
    # o nome do setup é o cabeçalho do grupo, pequeno e numa linha só
    rule = _rule(css, ".lap-group-name")
    assert "text-overflow: ellipsis" in rule and "font-size: var(--fs-sm)" in rule


def test_columns_by_width_band():
    css = all_css()
    main = css.split("main {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns: 250px minmax(0, 1fr) minmax(380px, 440px)" in main
    assert "250px minmax(0, 1fr) minmax(380px, 440px) 380px" in css
    assert "280px minmax(0, 1fr) 480px 440px" in css
    assert "minmax(0, 1fr) minmax(360px, 420px)" in css


def test_lap_summary_sits_above_the_map_and_counts_the_corner_sides():
    html = (WEB / "index.html").read_text("utf-8")
    js = all_js()
    assert html.index('id="lap-summary"') < html.index('id="minimap"')
    assert "function renderSummary" in js and "T.summaryCounts(" in js and "worstSide(" in js


def test_versions_tab_opens_on_compare():
    js = all_js()
    assert 'setTab("versoes")' in js and '$("#versions")' not in js


def test_best_lap_is_marked_and_invalid_laps_are_collapsed():
    html = (WEB / "index.html").read_text("utf-8")
    js = all_js()
    css = all_css()
    assert 'id="only-valid"' not in html and "onlyValid" not in js  # as inválidas ficam na linha recolhida
    assert "bestLap" in js and ".lap-row.best" in css
    # a melhor volta ignora as excluídas e as inválidas: só as válidas entram nos grupos
    assert "const valid = laps.filter((l) => l.valid)" in read("js/helpers.js")


def test_session_menu_structure():
    html = read("index.html")
    js = all_js()
    assert re.search(r'<button id="session-button"[^>]*aria-haspopup="listbox"[^>]*aria-controls="session-menu"', html)
    assert re.search(r'id="session-menu"[^>]*role="listbox"', html)
    assert 'id="state-context"' not in html and "renderContext" not in js
    assert 'id="session-select"' not in html and "session-select" not in js
    assert "ctrlKey" in js and '"k"' in js  # atalho Ctrl+K
    # trocar de sessão não mexe na aba escolhida
    assert "state.tab" not in _js_function(js, "export async function selectSession")


def test_laps_delete_button_does_not_cover_the_delta():
    css = all_css()
    row = _rule(css, ".lap-row")
    assert "grid-template-columns: auto minmax(min-content, 1fr) auto 24px" in row  # coluna própria para o ×
    assert '"name time delta x"' in row and '"bar bar bar bar"' in row
    x = _rule(css, ".lap-row .lap-x")
    assert "grid-area: x" in x and "position: absolute" not in x
    # a linha nunca quebra: rótulo, tempo e delta ficam numa linha só ("Volta 12" não vira duas)
    for sel in (".lap-name", ".lap-time", ".lap-delta"):
        assert "white-space: nowrap" in _rule(css, sel), sel


def test_scrollbars_follow_the_dark_theme():
    css = all_css()
    assert "color-scheme: dark" in css  # controles e rolagem nativos escuros
    assert "scrollbar-color:" in css and "scrollbar-width:" in css
    assert "::-webkit-scrollbar-thumb" in css  # WebView2/Chromium mais antigo


def test_proposal_line_shows_signed_clicks_and_explains_the_signs():
    js = all_js()
    strings = (WEB / "strings.js").read_text("utf-8")
    assert "T.proposalClicks(p.delta)" in js and "T.clicksHint" in js
    assert "proposalClicks:" in strings and "clicksHint:" in strings and "≈" in strings


def test_corner_panel_has_unstable_on_kerb_buttons_that_stay_pressed():
    js = all_js()
    strings = (WEB / "strings.js").read_text("utf-8")
    assert "function zebraButtons" in js and 'setFeeling(cornerNumber, "zebra"' in js
    assert '"instavel"' in js and "zebra_feeling" in js
    for key in ("zebraFeelUnstable", "zebraFeelTitle"):
        assert f"{key}:" in strings
    assert "T.feelingShown(T.zebraFeelName[corner.zebra_feeling])" in js and "zebraFeelName:" in strings


# ---------- chat com a IA ----------


def test_chat_panel_exists_between_suggestions_and_versions():
    html = read("index.html")
    assert html.index('id="suggestions"') < html.index('id="chat"') < html.index('id="panel-versoes"')


def test_right_column_is_tabs():
    html = read("index.html")
    assert re.search(r'<div id="tabs"[^>]*role="tablist"|<div[^>]*role="tablist"[^>]*id="tabs"', html)
    ids = ("curva", "sugestoes", "chat", "versoes")
    for i in ids:
        assert re.search(rf'<button[^>]*role="tab"[^>]*id="tab-{i}"[^>]*aria-controls="panel-{i}"|'
                         rf'<button[^>]*id="tab-{i}"[^>]*role="tab"[^>]*aria-controls="panel-{i}"', html), i
        assert re.search(rf'<(?:div|section)[^>]*id="panel-{i}"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-{i}"|'
                         rf'<(?:div|section)[^>]*role="tabpanel"[^>]*id="panel-{i}"[^>]*aria-labelledby="tab-{i}"', html), i
    assert html.count('role="tab"') == 4
    assert html.count('role="tabpanel"') == 4 + 5  # as 5 seções das Configurações também são painéis

    def inside(panel: str, child: str) -> bool:
        start = html.index(f'id="panel-{panel}"')
        nxt = [html.index(f'id="panel-{o}"') for o in ids if html.index(f'id="panel-{o}"') > start]
        end = min(nxt) if nxt else len(html)
        return child in html[start:end]

    assert inside("curva", 'id="corner-panel"')
    assert inside("sugestoes", 'id="suggestions"')
    assert inside("chat", 'id="chat"')
    assert inside("versoes", 'id="version-list"') and inside("versoes", 'id="compare-panel"')
    assert '<details id="versions"' not in html


def test_chat_strings_exist():
    strings = read("strings.js")
    for key in ("chatTitle", "chatPlaceholder", "chatSend", "chatThinking", "chatRetry", "chatNew", "chatNewConfirm",
                "chatArchived", "chatDeleteForever", "chatDeleteConfirm", "chatPrivacy", "chatConfirm", "chatRefused",
                "chatBack", "originChat", "chatActionFeeling", "chatFeelName"):
        assert re.search(rf"\b{key}\s*:", strings), key
    assert "pensando…" in strings


def test_chat_loading_indicator_is_wired():
    js, css = all_js(), all_css()
    assert "startedAt" in js and "setInterval" in js and "clearInterval" in js and "T.chatThinking(" in js
    assert 'role: "status"' in _js_function(js, "function renderChat")
    assert "@keyframes" in css and ".chat-spinner" in css and "prefers-reduced-motion" in css


def test_chat_send_disables_send_and_new_while_busy():
    body = _js_function(all_js(), "function renderChat")
    assert "chat.busy" in body and body.count("disabled") >= 2


def test_chat_sends_open_lap_and_never_for_virtual():
    send = _js_function(all_js(), "async function sendChat")
    assert "state.virtual" in send and "state.detail" in send and "lap" in send


def test_chat_cards_use_apply_endpoint_and_refresh_suggestions():
    js = all_js()
    apply_fn = _js_function(js, "async function applyAction")
    assert "/apply" in apply_fn and "state.suggestion = " in apply_fn and "renderSuggestions()" in apply_fn
    assert "loadLap(" in apply_fn  # a sensação confirmada aparece no mapa
    assert "T.originChat" in _js_function(js, "function renderSuggestions")


def test_chat_archive_actions_confirm_before_destroying():
    js = all_js()
    assert "confirmDialog(T.chatNewConfirm, T.chatNew)" in _js_function(js, "async function newChat")
    assert "confirmDialog(T.chatDeleteConfirm, T.chatDeleteForever, { danger: true })" in _js_function(js, "async function deleteArchived")
    # confirmação destrutiva usa o botão de perigo; as demais, o primário
    dlg = read("js/ui/confirm.js")
    assert "danger" in dlg and '"btn-danger"' in dlg and '"btn-primary"' in dlg
    assert not re.search(r"(?<![\w.$])confirm\(", js)
    assert '"DELETE"' in _js_function(js, "async function deleteArchived")


def test_chat_enter_sends_and_shift_enter_breaks_line():
    body = _js_function(all_js(), "function renderChat")
    assert 'e.key === "Enter"' in body and "!e.shiftKey" in body and "isComposing" in body
    assert "ctrlKey" not in body
    assert 'id="confirm-dialog"' in read("index.html")


def test_chat_session_switch_resets_chat_state():
    js = all_js()
    sel = _js_function(js, "export async function selectSession")
    assert "switchTo(id)" in sel and "loadSession()" in sel
    # a sessão aberta que some da lista (excluída) zera tudo do mesmo jeito que uma troca
    assert "switchTo(" in _js_function(js, "export async function loadSessions")
    reset = _js_function(js, "function switchTo")
    assert "resetChat()" in reset and "dropStaleSession()" in reset
    for line in ("state.lap = null", "state.corner = null", "state.suggestion = null", "state.versions = null", "state.compare = null"):
        assert line in reset, line


def _rule(css: str, selector: str) -> str:
    m = re.search(r"^" + re.escape(selector) + r" \{([^}]*)\}", css, re.M)
    assert m, selector
    return m.group(1)


def test_page_never_scrolls_and_the_bar_never_wraps():
    css = all_css()
    body = _rule(css, "body")
    assert "grid-template-rows" in body and "100dvh" in body and "overflow: hidden" in body
    assert "100vh - 45px" not in css
    # a coluna única não cresce com o conteúdo da barra: os botões ficam à vista
    assert "grid-template-columns: minmax(0, 1fr)" in body
    assert "nowrap" in _rule(css, "#topbar")


def test_topbar_has_one_primary_action():
    html = read("index.html")
    bar = re.search(r'<header id="topbar">(.*?)</header>', html, re.S).group(1)
    primaries = re.findall(r'<button id="([^"]+)"[^>]*class="[^"]*btn-primary', bar)
    assert primaries == ["btn-suggest"]
    for ident in ("session-button", "session-menu", "conn", "conn-pop", "btn-suggest-ai", "btn-settings"):
        assert f'id="{ident}"' in bar, ident


def test_topbar_actions_stay_visible_at_narrow_widths():
    css = all_css()
    wrap = _rule(css, "#conn-wrap")
    assert "flex: 0 1 auto" in wrap and "min-width: 0" in wrap
    pill = _rule(css, ".pill")
    assert "max-width: 100%" in pill and "min-width: 0" in pill
    text = _rule(css, "#conn-text")
    assert "overflow: hidden" in text and "text-overflow: ellipsis" in text and "white-space: nowrap" in text
    assert "min-width: 0" in text
    # abaixo de 1100 px os dois botões de sugestão ficam só com o ícone
    narrow = re.search(r"@media \(max-width: 1099.98px\) \{(.*?)\n\}", css, re.S).group(1)
    m = re.search(r"#btn-suggest \.label, #btn-suggest-ai \.label \{([^}]*)\}", narrow)
    assert m and "display: none" in m.group(1)
    init = _js_function(all_js(), "function init")
    assert 'setAttribute("aria-label", T.suggestGo)' in init and 'setAttribute("aria-label", T.suggestAi)' in init


def test_topbar_action_tips_are_right_aligned():
    tip = _rule(all_css(), "#actions [data-tip]:hover::after, #actions [data-tip]:focus-visible::after")
    assert "left: auto" in tip and "right: 0" in tip and "transform: none" in tip


def test_pill_without_help_is_not_announced_as_a_popup():
    body = _js_function(all_js(), "function renderStatus")
    assert 'removeAttribute("aria-expanded")' in body and 'removeAttribute("aria-controls")' in body
    assert 'setAttribute("aria-controls", "conn-pop")' in body


def test_suggestions_are_never_squeezed():
    css = all_css()
    rule = _rule(css, "#suggestions")
    assert "flex: 1" in rule and "min-height: 0" in rule and "max-height" not in rule
    assert "overflow: auto" in rule


def test_suggest_footer_is_outside_the_scrolling_list():
    html, css = read("index.html"), all_css()
    start = html.index('id="panel-sugestoes"')
    end = html.index('id="panel-chat"')
    panel = html[start:end]
    assert panel.index('id="suggestions"') < panel.index('id="suggest-footer"')
    assert re.search(r'<section id="suggestions"[^>]*></section>\s*<footer id="suggest-footer"', panel)
    assert "overflow: auto" in _rule(css, "#suggestions")
    assert "overflow: hidden" in _rule(css, "#panel-sugestoes")
    assert re.search(r"#panel-sugestoes:not\(\[hidden\]\) \{[^}]*display: flex; flex-direction: column", css)
    assert "overflow" not in _rule(css, "#suggest-footer")


def test_suggestions_empty_state_points_to_the_toolbar_buttons():
    empty = _js_function(all_js(), "function emptyState")
    assert "T.suggestionsEmpty" in empty
    assert "T.suggestAi" not in empty and "T.suggestGo" not in empty


def test_reasons_collapse_after_three():
    item = _js_function(all_js(), "function proposalItem")
    assert '"details"' in item and "<= 3" in item


def test_suggest_labels_and_busy_come_from_the_open_session():
    js = all_js()
    sync = _js_function(js, "export function syncSuggestButtons")
    assert "T.suggestingAi" in sync and "working" in sync and "textContent" in sync
    body = _js_function(js, "async function runSuggestNow")
    assert "suggestLabelPlan" not in js and "textContent" not in body
    # erro de uma sessão que já não está aberta não vira aviso
    catch = body[body.index("catch (e)"):body.index("finally")]
    assert catch.index("sid !== state.sessionId") < catch.index("toast(")


def test_run_suggest_has_the_toolbar_guards_and_one_request_at_a_time():
    guard = _js_function(all_js(), "async function runSuggest")
    assert "suggestNoLap()" in guard and "inFlight.has(sid)" in guard and "return;" in guard
    # o estado vazio não repete os botões do topo
    empty = _js_function(all_js(), "function emptyState")
    assert "runSuggest" not in empty and "<button" not in empty and '"button"' not in empty


def test_empty_state_is_redrawn_after_the_in_flight_flag_is_cleared():
    guard = _js_function(all_js(), "async function runSuggest")
    fin = guard[guard.index("finally"):]
    assert fin.index("inFlight.delete(sid)") < fin.index("renderSuggestions()") < fin.index("syncSuggestButtons()")


def test_new_suggestion_resets_saved_state_before_rendering():
    body = _js_function(all_js(), "async function runSuggestNow")
    ok = body[body.index("state.suggestion = r"):]
    assert ok.index("state.saved = null") < ok.index("renderSuggestions()")
    assert ok.index("state.saveError = null") < ok.index("renderSuggestions()")


def test_status_texts_keep_the_full_text_in_the_title():
    js = all_js()
    assert "title" in _js_function(js, "function renderStatus") and "title" in _js_function(js, "function renderSessionButton")


def test_server_serves_fonts(tmp_path):
    (tmp_path / "fonts").mkdir()
    (tmp_path / "index.html").write_text("<html></html>", "utf-8")
    (tmp_path / "fonts" / "x.woff2").write_bytes(b"wOF2")

    class Api:
        def status(self):
            return {"state": "parado"}

        def subscribe(self, cb):
            return lambda: None

    s = CoachServer(Api(), tmp_path, token="t")
    s.start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
        c.request("GET", "/fonts/x.woff2")
        r = c.getresponse()
        body = r.read()
        c.close()
        assert r.status == 200 and r.getheader("Content-Type") == "font/woff2"
        assert body == b"wOF2"
    finally:
        s.stop()


# ---------- tokens, tipografia e fontes (etapa 2, tarefa 3) ----------

COLOR_TOKENS = {
    "bg": "#0d1117", "surface-1": "#10151d", "surface-2": "#131922", "surface-3": "#1a212c",
    "line": "#1e2530", "line-strong": "#2a3340", "text-strong": "#e6eaf0", "text": "#aab4c3",
    "text-muted": "#8f9aab", "accent": "#2ee6d6", "on-accent": "#04201d", "us": "#4ea1ff", "os": "#ff9a3c",
    "neutral": "#aab4c3", "neutral-fill": "#3a4452", "ok": "#45d483", "bad": "#ff5d5d", "warn": "#f5c84c",
    "best": "#b57bff", "scroll-hover": "#566172",
}
FONT_FILES = [f"inter-latin-{w}-normal.woff2" for w in (400, 500, 600, 700)] + [
    f"jetbrains-mono-latin-{w}-normal.woff2" for w in (400, 500, 600)]


def _bodies(css: str) -> list[tuple[str, str]]:
    """Pares (seletor, corpo) de cada bloco, inclusive os de dentro de @media."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(m.group(1).strip(), m.group(2)) for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)]


def _outside_tokens() -> list[tuple[str, str]]:
    return [b for name in CSS_FILES if name != "css/tokens.css" for b in _bodies(read(name))]


def test_tokens_have_the_spec_values():
    tokens = read("css/tokens.css")
    for name, value in COLOR_TOKENS.items():
        assert re.search(rf"--{re.escape(name)}:\s*{value}\b", tokens, re.I), name
    for token in ("fs-xs: 12px", "fs-sm: 13px", "fs-md: 14px", "fs-lg: 16px", "fs-xl: 20px", "fs-2xl: 28px",
                  "sp-1: 4px", "sp-2: 8px", "sp-3: 12px", "sp-4: 16px", "sp-6: 24px", "sp-8: 32px",
                  "r-sm: 6px", "r-md: 10px", "r-pill: 999px", "dur: 160ms"):
        assert re.search(rf"--{re.escape(token)}\b", tokens), token


def test_colors_only_come_from_tokens():
    for selector, body in _outside_tokens():
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b", body), selector
        assert not re.search(r"\brgba?\(", body), selector
    for p in web_files(".js"):
        if p.name != "strings.js":
            assert not re.search(r"""["']#[0-9a-fA-F]{3,8}["']""", p.read_text("utf-8")), p.name


def test_font_sizes_follow_the_scale():
    found = 0
    for selector, body in _outside_tokens():
        for size in re.findall(r"font-size:\s*([^;]+)", body):
            found += 1
            assert size.strip().startswith("var(--fs-"), (selector, size)
        for shorthand in re.findall(r"(?<![-\w])font:\s*([^;]+)", body):
            assert "var(--fs-" in shorthand or shorthand.strip() == "inherit", (selector, shorthand)
    assert found >= 10


def test_purple_is_only_for_the_best_lap():
    used = [s for s, body in _bodies(all_css()) if "var(--best)" in body]
    assert used
    for selector in used:
        assert "best" in selector, selector


def test_unstable_kerb_is_yellow():
    bodies = dict(_bodies(all_css()))
    body = next(b for s, b in bodies.items() if s == 'button[aria-pressed="true"].unstable')
    assert "var(--warn)" in body and "var(--best)" not in body


def test_fonts_are_bundled_with_fallback():
    for name in FONT_FILES:
        assert (WEB / "fonts" / name).stat().st_size > 10_000, name
    for licence in ("LICENSE-Inter.txt", "LICENSE-JetBrainsMono.txt"):
        assert "SIL Open Font License" in read(f"fonts/{licence}"), licence
    base = read("css/base.css")
    assert "font-display: swap" in base
    for name in FONT_FILES:
        assert f'url("../fonts/{name}")' in base, name
    body = _rule(base, "body")
    assert '"Inter"' in body and '"Segoe UI"' in body and "tabular-nums" in body
    assert '"JetBrains Mono"' in _rule(base, ".mono") and "Consolas" in _rule(base, ".mono")

    class Api:
        def status(self):
            return {"state": "parado"}

        def subscribe(self, cb):
            return lambda: None

    s = CoachServer(Api(), WEB, token="t")
    s.start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
        c.request("GET", "/fonts/inter-latin-400-normal.woff2")
        r = c.getresponse()
        r.read()
        c.close()
        assert r.status == 200 and r.getheader("Content-Type") == "font/woff2"
    finally:
        s.stop()


def test_map_empty_text_uses_a_class_not_a_color():
    js = all_js()
    assert 'class: "map-empty"' in js and ".map-empty" in all_css()


def test_lap_times_use_the_mono_font():
    for name in ("laps", "versions"):
        assert re.search(r'class: "[^"]*\bmono\b', read(f"js/{name}.js")), name


# ---------- ícones e componentes (etapa 2, tarefa 4) ----------


def test_icon_sprite_has_every_icon_used():
    sprite = read("icons/icons.svg")
    names = set(re.findall(r'\bicon\(\s*"([\w-]+)"', all_js())) | set(re.findall(r"#i-([\w-]+)", read("index.html")))
    assert names
    for name in names:
        assert f'<symbol id="i-{name}"' in sprite, name
    assert "ISC" in read("icons/LICENSE-Lucide.txt")


def test_every_page_button_has_a_variant():
    buttons = re.findall(r"<button\b[^>]*>", read("index.html"))
    assert buttons
    for tag in buttons:
        if 'class="pill"' in tag or 'id="zone-chip"' in tag or 'class="tab"' in tag:  # pílula de conexão, chip da zona e abas (variante .tab) não são .btn
            continue
        assert re.search(r'class="btn btn-(primary|secondary|ghost|danger)\b', tag), tag


def test_toasts_stack_bottom_right():
    assert 'id="toasts"' in read("index.html")
    rule = _rule(all_css(), ".toast-stack")
    assert "bottom:" in rule and "right:" in rule


def test_motion_respects_reduced_motion():
    assert "prefers-reduced-motion: reduce" in all_css()


def test_busy_retry_notice_is_a_transient_info_toast():
    body = _js_function(all_js(), "async function apiRetry")
    assert "toast(T.busy, { kind: \"info\" })" in body
    pop = read("js/ui/popover.js")
    assert "setOpen(false)" in pop and pop.count("closeAndFocus()") == 1  # só o Esc chama; clique fora não move o foco


def test_calibrate_popover_says_which_setup_it_uses():
    assert 'id="calibrate-uses"' in read("index.html").split('id="zone-pop"', 1)[1]
    body = _js_function(all_js(), "renderZone")
    assert "calibration" in body and "T.calibrateUses" in body and "calibrate-go" in body


def test_layout_breakpoints():
    css = all_css()
    for query in ("@media (min-width: 1700px)", "@media (min-width: 2200px)", "@media (max-width: 1099.98px)"):
        assert query in css, query
    html = read("index.html")
    assert re.search(r'<section id="chat-col"[^>]*></section>', html)
    assert '<button id="lap-picker"' in html


def test_page_never_scrolls():
    body = _rule(all_css(), "body")
    assert "overflow: hidden" in body and re.search(r"height: 100d?vh", body)


def test_toast_action():
    src = read("js/ui/toast.js")
    body = src[src.index("export function toast"):]
    assert "opts.action" in body and ".run(" in body
    assert "try {" in body and "finally" in body
    assert body.index("finally") > body.index(".run(")
    # um clique = uma ação: o botão desliga antes do await
    assert body.index("disabled = true") < body.index("await opts.action.run(")
    # saída com fade, desligada com prefers-reduced-motion
    assert "prefers-reduced-motion" in src and "leaving" in src
    rule = _rule(all_css(), ".toast.leaving")
    assert "var(--dur)" in rule and "toast-out" in rule


def test_undo_restores_in_the_original_session():
    laps = read("js/laps.js")
    assert "export async function setLapExcluded(lap, excluded, sid = state.sessionId)" in laps
    assert "if (sid === state.sessionId)" in laps
    assert "setLapExcluded(lap, false, sid)" in laps
    assert "T.undo" in laps


def test_empty_states():
    html, js, css = read("index.html"), all_js(), all_css()
    assert 'id="map-empty"' in html
    assert "lastValidSession" in read("js/map.js") and "selectSession" in read("js/map.js")
    for k in ("emptyStep1", "emptyStep2", "emptyStep3", "noValidLaps", "openLastValid"):
        assert f"T.{k}" in js, k
    assert "<ol" in js or '"ol"' in js
    assert _rule(css, "#map-empty")


def test_laps_list_structure():
    html = read("index.html")
    js = all_js()
    css = all_css()
    # o #session-select sai na Task 4 (seletor de sessão em cartões)
    for gone in ("only-valid", "btn-normalize", "session-setups"):
        assert f'id="{gone}"' not in html, gone
    assert "onlyValid" not in js and "virtualShown" not in js
    rule = _rule(css, ".lap-row .lap-x")
    assert "opacity: 0" in rule or "visibility: hidden" in rule
    assert ":hover" in css and ".lap-row:hover .lap-x" in css and ".lap-row:focus-within .lap-x" in css


def test_lap_menu_moves_and_returns_keyboard_focus():
    body = _js_function(read("js/layout.js"), "export function setupLapPicker")
    set_open = _js_function(body, "const setOpen")
    assert ".focus()" in set_open and "lap-row" in set_open and "virtual-card" in set_open  # abre: foco na lista
    assert "btn.focus()" in set_open and "narrow.matches" in set_open  # fecha: foco volta ao botão


def test_hidden_laps_row_remembers_open_state_per_session():
    body = _js_function(read("js/laps.js"), "function hiddenSection")
    assert "hiddenOpen" in body and "state.sessionId" in body and '"toggle"' in body


def test_corner_panel_uses_phase_cards():
    js = (WEB / "js" / "corner.js").read_text("utf-8")
    assert 'class: "phase-card"' in js and 'class: "ruler"' in js
    assert 'h("table"' not in js and "<table" not in js


def test_virtual_corner_cards_are_read_only():
    # a decisão mora numa função pura testada em panels.test.mjs; aqui só confere que os cartões a usam
    js = (WEB / "js" / "corner.js").read_text("utf-8")
    assert "export function cardHasFeelingButtons" in (WEB / "js" / "helpers.js").read_text("utf-8")
    assert js.count("cardHasFeelingButtons(detail)") == 2  # cartão da fase e sensação da zebra
    assert "T.votes(" in js and "T.feelingShown(" in js


def test_compare_table_groups_balance_by_phase():
    js = (WEB / "js" / "versions.js").read_text("utf-8")
    assert "colspan" in js and "deltaClass" in js


def test_best_version_uses_best_color_only_there():
    css = all_css()
    used = {s for s, body in _bodies(css) if "var(--best)" in body}
    allowed = {
        ".lap-row.best .lap-name, .lap-row.best .lap-time, .lap-row.best .lap-delta",
        ".badge-best", ".version-best", "#version-list .tl-dot.version-best",
    }
    assert used == allowed


def test_chat_action_clicks_chip_is_styled():
    chat, css = read("js/chat.js"), all_css()
    m = re.search(r'h\("span", \{ class: "([^"]+)" \}, T\.proposalClicks\(x\.delta\)\)', chat)
    assert m, "chat.js deve mostrar T.proposalClicks num span com classe"
    for cls in m.group(1).split():
        assert re.search(rf"\.{re.escape(cls)}\b", css), f"classe '{cls}' do chat sem regra de CSS"


def test_kerb_badge_shows_the_metric_that_crossed_the_limit():
    js = read("js/corner.js")
    assert "T.kerbStrongVert(" in js and "T.kerbStrongVel(" in js and "lim.vel" in js


def test_proposal_checkbox_updates_only_the_footer():
    body = _js_function(read("js/suggestions.js"), "export function proposalItem")
    assert "renderFooter(state.suggestion)" in body and "renderSuggestions()" not in body


# ---------- chat: balões, Markdown seguro, perguntas sugeridas (etapa 5) ----------


def test_chat_renders_assistant_markdown_safely_and_user_as_plain_text():
    js = read("js/chat.js")
    assert "innerHTML" not in js and "parseMarkdown(" in js
    assert "from \"./markdown.js\"" in js
    msg = _js_function(js, "export function chatMessage")
    assert msg.count("parseMarkdown(") == 1
    # só a IA passa pelo Markdown; a mensagem do usuário e o erro ficam como texto
    assert re.search(r'role === "assistant"[^\n]*parseMarkdown\(|parseMarkdown\([^\n]*\n?[^\n]*role === "assistant"', msg)
    md = read("js/markdown.js")
    assert "document" not in md and not re.search(r"\bT\.", md) and "innerHTML" not in md


def test_chat_suggested_questions_only_in_empty_conversation():
    js, strings = read("js/chat.js"), read("strings.js")
    assert re.search(r"chatSuggestions\s*:\s*\[", strings)
    body = _js_function(js, "export function renderChat")
    assert "T.chatSuggestions" in body
    m = re.search(r"if \(([^\n]*)\) \{?[^\n]*\n?[^\n]*T\.chatSuggestions", body)
    assert m and "messages.length" in m.group(1) and "busy" in m.group(1)
    # clicar preenche a caixa e foca; não envia
    fn = _js_function(js, "function fillSuggestion")
    assert "focus()" in fn and "sendChat" not in fn


def test_chat_textarea_grows_up_to_five_lines():
    js, css = read("js/chat.js"), all_css()
    assert "scrollHeight" in _js_function(js, "function growInput")
    rule = _rule(css, ".chat-form textarea")
    assert "max-height" in rule and "5" in rule and "overflow-y: auto" in rule


def test_chat_header_menu_has_new_and_previous_and_uses_ellipsis_icon():
    js, strings = read("js/chat.js"), read("strings.js")
    assert "bindPopover(" in js and 'icon("ellipsis"' in js
    assert 'id="i-ellipsis"' in read("icons/icons.svg")
    assert "T.chatNew" in js and "T.chatArchived" in js and "showArchived" in js
    assert re.search(r"\bchatMenu\s*:", strings)


def test_chat_bubbles_and_action_state_icons():
    js, css = read("js/chat.js"), all_css()
    for cls in (".chat-msg.user", ".chat-msg.assistant", ".chat-banner", ".chat-suggestions"):
        assert cls in css, cls
    card = _js_function(js, "export function chatActionCard")
    assert "btn btn-primary" in card and 'icon("check")' in card and 'icon("x")' in card
    assert "state.chat !== chat" in _js_function(js, "export async function openArchived")


def test_chat_move_between_tab_and_column_keeps_scroll_and_focus():
    js = read("js/layout.js")
    fn = _js_function(js, "export function setupLayout")
    assert "scrollTop" in js and "chat-input" in js and "tab-chat" in js
    assert "captureChatView" in fn and "restoreChatView" in fn


def test_chat_menu_archived_item_disabled_while_viewing_and_focus_returns():
    js = read("js/chat.js")
    body = _js_function(js, "export function renderChat")
    assert re.search(r"itemOld\.disabled = chat\.busy \|\| viewing != null", body)
    assert "closeChatMenu()" in body.split("const hadFocus")[0]  # ramo oculto fecha o menu
    head = _js_function(js, "function chatHead")
    assert "trigger.focus()" in head
    assert "ResizeObserver" in js and "growInput(" in _js_function(js, "function watchChatSize")
    assert "$(\"#chat-input\")?.focus()" in _js_function(js, "export async function newChat")


def test_loading_is_visible_skeleton_bar_and_busy_spinner():
    css = all_css()
    sess, mp, laps = read("js/sessions.js"), read("js/map.js"), read("js/laps.js")
    assert ".skeleton" in css and "skeleton" in laps and "skeleton" in mp
    assert 'class="loading-bar"' in read("index.html") and ".loading-bar" in css
    # a barra liga em loadSession/loadLap e desliga no finally, só pela carga mais nova
    for name in ("export async function loadSession()", "export async function loadLap("):
        body = _js_function(sess, name)
        assert "startLoading(" in body and "finally" in body and "endLoading(" in body.split("finally")[1]
    assert "state.loading?.seq === my" in _js_function(sess, "function endLoading")
    # sem nada a mostrar (troca de sessão) o conteúdo antigo sai e entra o esqueleto
    i = css.index("@media (prefers-reduced-motion: reduce) {\n  .skeleton")
    reduced = css[i:css.index("\n}", i)]
    assert ".skeleton" in reduced and ".loading-bar" in reduced
    # a troca de sessão limpa resumo, zona, calibrar e botões de sugestão (nada acionável da sessão antiga)
    assert "dropStaleSession()" in _js_function(sess, "function switchTo")
    assert "switchTo(" in _js_function(sess, "export async function loadSessions")
    assert "state.overview = null" in _js_function(sess, "function dropStaleSession")
    stale = _js_function(sess, "function clearStaleView")
    for call in ("renderSummary()", "renderZone()", "syncSuggestButtons()", "renderPanel()", '$("#zone-pop").hidden = true'):
        assert call in stale, call
    # spinner em todo botão ocupado
    assert re.search(r"^\.btn\.is-busy::after \{[^}]*animation: btn-spin", css, re.M)


def test_short_transitions_on_tabs_menus_and_selection():
    css = all_css()
    for sel in (".tabpanel:not([hidden])", ".popover:not([hidden])"):
        assert re.search(re.escape(sel) + r" \{[^}]*animation:[^}]*var\(--dur\)", css), sel
    for sel in (".lap-row", ".session-card", ".tab"):
        assert re.search(r"^" + re.escape(sel) + r" \{[^}]*transition:[^}]*var\(--dur\)", css, re.M), sel
    assert re.search(r"\.corner circle\.sel[^{]*\{[^}]*animation:[^}]*var\(--dur\)", css)
    assert not re.search(r"@keyframes pop-in \{[^}]*\d+px", css)
    # nada de transição de layout
    assert not re.search(r"transition:[^;}]*\b(width|height|margin|padding|top|left)\b", css)
    # quem espera o fim de animação tem prazo próprio (com "reduzir movimento" o evento nunca vem)
    assert "transitionend" not in all_js()
    assert "animationend" not in all_js() or "setTimeout" in read("js/ui/toast.js")


def test_keyboard_shortcuts_are_wired_once_through_keys_js():
    main = read("js/main.js")
    assert 'from "./keys.js"' in main
    assert len(re.findall(r'addEventListener\("keydown"', main)) == 1
    assert "dialog[open]" in main and "dialog[open]" in read("js/sessions.js")
    assert "shouldHandleKey" in main and "digitPlan" in main and "stepLap" in main
    assert "selectCorner" in main and "export function selectCorner" in read("js/map.js")


def test_lap_list_is_a_listbox_of_options():
    html = read("index.html")
    assert re.search(r'id="laps"[^>]*role="listbox"', html)
    laps = read("js/laps.js")
    assert laps.count('role: "option"') == 2  # cartão da virtual e linhas das voltas


def test_session_menu_closes_on_tab_and_keeps_focus_on_rebuild():
    js = read("js/sessions.js")
    assert '"focusout"' in js and 'e.key === "Tab"' in js
    assert "focusedId" in js
    assert "btn.focus()" in _js_function(js, "export function setupSessionMenu")


def test_digit_timer_rechecks_context_and_groups_are_labelled():
    main = read("js/main.js")
    assert "digitPlan" in main and "sid !== state.sessionId" in main and "e.repeat" in main
    laps = read("js/laps.js")
    assert 'role: "group"' in laps and '"aria-labelledby": nameId' in laps


def _css_rule(css: str, selector: str) -> str:
    return "\n".join(body for sel, body in _bodies(css) if selector in [x.strip() for x in sel.split(",")])


def test_map_markers_carry_a_u_or_o_badge_besides_colour():
    js = read("js/map.js")
    assert "T.sideLetter" in js and "side-badge" in js
    strings = read("strings.js")
    assert re.search(r'sideLetter: \{ understeer: "U", oversteer: "O" \}', strings)
    css = all_css()
    assert "var(--us)" in _css_rule(css, ".corner.us .badge-bg") and "var(--os)" in _css_rule(css, ".corner.os .badge-bg")
    assert "var(--bg)" in _css_rule(css, ".corner .badge-letter")
    # neutro e "sem zona" não têm selinho: ele só nasce quando há letra para o lado
    assert "T.sideLetter[side]" in js


def test_selected_marker_is_drawn_last_and_keeps_keyboard_focus():
    js = read("js/map.js")
    assert "markerPlan(" in js and "corner-overlay" in js and '"aria-hidden": "true"' in js
    assert "pointer-events: none" in _css_rule(all_css(), ".corner-overlay")
    body = _js_function(js, "export function selectCorner")
    assert ".focus()" in body and "data-corner" in body
    assert "closed: true" in js and "phaseSlices(" in js


def test_popover_returns_close_traps_focus_and_has_no_duplicate_close():
    pop = read("js/ui/popover.js")
    assert "return closeAndFocus;" in pop and '"Tab"' in pop and ".focus()" in pop
    js = read("js/map.js")
    setup = _js_function(js, "export function setupCalibration")
    assert "const close = bindPopover(" in setup and "close()" in setup
    assert 'setAttribute("aria-expanded"' not in setup and "box.hidden = true" not in setup


def test_ruler_has_a_full_aria_label():
    js = read("js/corner.js")
    assert "rulerAriaLabel(" in js
    assert 'balanceText(p.balance_deg) ?? T.none },' not in js


def test_zone_chip_stays_on_one_line_and_timeline_axis_is_shared():
    css = all_css()
    assert "nowrap" in _css_rule(css, "#zone-chip")
    assert "--tl-axis" in css
    for sel in ("#version-list .tl-link::before", "#version-list .tl-card::before", "#version-list .tl-dot"):
        assert "var(--tl-axis)" in "\n".join(b for s_, b in _bodies(css) if sel in [x.strip() for x in s_.split(",")]), sel


def test_lap_list_uses_spacing_tokens_and_does_not_overflow():
    css = all_css()
    for sel in (".lap-row", ".virtual-card", ".lap-off", ".lap-restore"):
        body = _css_rule(css, sel)
        assert not re.search(r"(padding|gap|margin)[^;]*\b\d+px", body), (sel, body)
    assert "minmax(min-content, 1fr)" in _css_rule(css, ".lap-row") and "min-width: 8ch" in _css_rule(css, ".lap-time")
    tip = "\n".join(b for s_, b in _bodies(css) if ".virtual-card[data-tip]" in s_)
    assert "left: 0" in tip and "transform: none" in tip


def test_map_legend_wraps_in_narrow_columns():
    css = all_css()
    assert "flex-wrap: wrap" in _css_rule(css, ".legend")
    assert "nowrap" not in _css_rule(css, "#map-footer .legend")
    assert "nowrap" in _css_rule(css, "#map-footer .legend .chip")


def test_saving_state_is_tied_to_the_suggestion_being_saved():
    js = (WEB / "js" / "suggestions.js").read_text("utf-8")
    assert "let saving = false" not in js and "let savingFor = null" in js
    foot = _js_function(js, "function renderFooter")
    assert "savingShown(savingFor, r)" in foot
    save = _js_function(js, "export async function saveSuggestion")
    assert "savingFor = r" in save and "if (savingFor === r) savingFor = null" in save


def test_corner_panel_does_not_redraw_tabs_twice():
    js = (WEB / "js" / "corner.js").read_text("utf-8")
    assert "renderTabs" not in _js_function(js, "export function renderPanel")
    assert "renderTabs()" in _js_function((WEB / "js" / "sessions.js").read_text("utf-8"), "function clearStaleView")


def test_global_keys_skip_open_popovers_and_chat_menu_is_a_disclosure():
    main = read("js/main.js")
    assert "ownsKeys(e.target)" in main
    assert "OWN_KEYS_SELECTOR" in read("js/keys.js") and ".popover" in read("js/keys.js")
    assert "aria-haspopup" not in read("js/chat.js")


def test_settings_clear_stale_errors_on_open():
    js = read("js/settings.js")
    opened = js[js.index('$("#btn-settings").addEventListener'):js.index("dialog.showModal()")]
    assert 'querySelectorAll("small.error")' in opened and '$("#settings-error").textContent = ""' in opened


def test_unit_fields_show_the_accent_outline_on_focus():
    css = read("css/screens.css")
    m = re.search(r"\.input-unit:focus-within\s*\{([^}]*)\}", css)
    assert m and "outline: 2px solid var(--accent)" in m.group(1) and "outline-offset: 1px" in m.group(1)


def test_no_sessions_branch_invalidates_loads_in_flight():
    js = read("js/sessions.js")
    body = js[js.index("if (!state.sessions.length)"):js.index("state.sessionsEmpty = false")]
    assert "++state.seq" in body and body.index("++state.seq") < body.index("state.sessionId = null")


def test_undo_and_toast_close_keep_focus_in_the_page():
    laps = _js_function(read("js/laps.js"), "export async function setLapExcluded")
    assert '#laps [data-lap="${lap}"]' in laps and '$("#laps")' in laps and "!excluded" in laps
    assert 'id="laps" tabindex="-1"' in read("index.html")
    toast = read("js/ui/toast.js")
    assert "el.contains(document.activeElement)" in toast
    assert 'classList.contains("leaving")' in toast.split("export function toast")[1]
