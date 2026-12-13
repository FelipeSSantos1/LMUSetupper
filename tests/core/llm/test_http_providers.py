import sys
from types import SimpleNamespace

import pytest

from lmu_setup_coach.core.llm.base import ProviderError
from lmu_setup_coach.core.llm.deepseek import BASE_URL, DEFAULT_MODEL as DS_MODEL, DeepSeekProvider
from lmu_setup_coach.core.llm.gemini import DEFAULT_MODEL as GM_MODEL, GeminiProvider


class FakeOpenAI:
    def __init__(self, content='{"changes": []}', exc=None):
        self.content, self.exc, self.calls, self.made = content, exc, [], {}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def factory(self, api_key, base_url, timeout):
        self.made = {"api_key": api_key, "base_url": base_url, "timeout": timeout}
        return self

    def _create(self, **kw):
        self.calls.append(kw)
        if self.exc:
            raise self.exc
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


class FakeGenai:
    def __init__(self, text='{"changes": []}', exc=None):
        self.text, self.exc, self.calls, self.made = text, exc, [], {}
        self.models = SimpleNamespace(generate_content=self._gen)

    def factory(self, api_key, timeout):
        self.made = {"api_key": api_key, "timeout": timeout}
        return self

    def _gen(self, **kw):
        self.calls.append(kw)
        if self.exc:
            raise self.exc
        return SimpleNamespace(text=self.text)


def deepseek(fake, model=""):
    return DeepSeekProvider("sk-secret", model, 45, client_factory=fake.factory)


def gemini(fake, model=""):
    return GeminiProvider("AIza-secret", model, 45, client_factory=fake.factory)


def test_deepseek_uses_base_url_and_json_mode():
    f = FakeOpenAI()
    assert deepseek(f).complete("SIS", "USU") == '{"changes": []}'
    assert f.made == {"api_key": "sk-secret", "base_url": BASE_URL, "timeout": 45}
    kw = f.calls[0]
    assert kw["model"] == DS_MODEL and kw["response_format"] == {"type": "json_object"}
    assert kw["messages"] == [{"role": "system", "content": "SIS"}, {"role": "user", "content": "USU"}]
    deepseek(f, "outro-modelo").complete("s", "u")
    assert f.calls[1]["model"] == "outro-modelo"


def test_free_text_mode_drops_json_format():
    # O chat responde em texto livre: o DeepSeek recusa json_object (400) se o prompt não diz "json".
    f = FakeOpenAI("Olá")
    assert deepseek(f).complete("SIS", "USU", json_mode=False) == "Olá"
    assert "response_format" not in f.calls[0]
    g = FakeGenai("Olá")
    assert gemini(g).complete("SIS", "USU", json_mode=False) == "Olá"
    assert "response_mime_type" not in g.calls[0]["config"]
    assert g.calls[0]["config"]["system_instruction"] == "SIS"


def test_gemini_uses_json_mime():
    f = FakeGenai()
    assert gemini(f).complete("SIS", "USU") == '{"changes": []}'
    assert f.made == {"api_key": "AIza-secret", "timeout": 45}
    kw = f.calls[0]
    assert kw["model"] == GM_MODEL and kw["contents"] == "USU"
    assert kw["config"]["system_instruction"] == "SIS" and kw["config"]["response_mime_type"] == "application/json"


@pytest.mark.parametrize("content", [None, "", "     "])
def test_empty_content_is_provider_error(content):
    with pytest.raises(ProviderError, match="vazia"):
        deepseek(FakeOpenAI(content)).complete("s", "u")
    with pytest.raises(ProviderError, match="vazia"):
        gemini(FakeGenai(content)).complete("s", "u")


@pytest.mark.parametrize("make_provider,fake_cls,secret", [
    (deepseek, FakeOpenAI, "sk-secret"), (gemini, FakeGenai, "AIza-secret"),
])
def test_key_is_scrubbed_from_sdk_errors(make_provider, fake_cls, secret):
    f = fake_cls(exc=RuntimeError(f"boom with {secret} inside"))
    with pytest.raises(ProviderError) as e:
        make_provider(f).complete("s", "u")
    assert secret not in str(e.value) and "***" in str(e.value)


class HttpError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.status_code = status


@pytest.mark.parametrize("status,needle", [(401, "chave"), (403, "chave"), (429, "limite")])
def test_http_codes_have_friendly_messages(status, needle):
    for p in (deepseek(FakeOpenAI(exc=HttpError(status))), gemini(FakeGenai(exc=HttpError(status)))):
        with pytest.raises(ProviderError, match=needle):
            p.complete("s", "u")


def test_timeout_has_friendly_message():
    class APITimeoutError(Exception):
        pass

    with pytest.raises(ProviderError, match="demorou"):
        deepseek(FakeOpenAI(exc=APITimeoutError("x"))).complete("s", "u")
    with pytest.raises(ProviderError, match="demorou"):
        gemini(FakeGenai(exc=TimeoutError())).complete("s", "u")


def test_missing_sdk_says_how_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "openai", None)
    monkeypatch.setitem(sys.modules, "google", None)
    monkeypatch.setitem(sys.modules, "google.genai", None)
    with pytest.raises(ProviderError, match=r'pip install -e "\.\[ai\]"'):
        DeepSeekProvider("k", "", 30).complete("s", "u")
    with pytest.raises(ProviderError, match=r'pip install -e "\.\[ai\]"'):
        GeminiProvider("k", "", 30).complete("s", "u")


def test_error_message_without_known_class_still_has_provider_name():
    with pytest.raises(ProviderError, match="DeepSeek"):
        deepseek(FakeOpenAI(exc=ValueError("estranho"))).complete("s", "u")
    with pytest.raises(ProviderError, match="Gemini"):
        gemini(FakeGenai(exc=ValueError("estranho"))).complete("s", "u")


def test_deepseek_sdk_does_not_retry_silently(monkeypatch):
    import types

    seen = {}

    class FakeOpenAIClass:
        def __init__(self, **kw):
            seen.update(kw)

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAIClass))
    from lmu_setup_coach.core.llm.deepseek import _default_client

    _default_client("k", BASE_URL, 45)
    assert seen["max_retries"] == 0 and seen["timeout"] == 45
