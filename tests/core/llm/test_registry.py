import pytest

from lmu_setup_coach.core.llm.base import PROVIDERS, ProviderError
from lmu_setup_coach.core.llm.keys import KeyStore
from lmu_setup_coach.core.llm.registry import make_provider
from lmu_setup_coach.core.settings import CoachSettings
from tests.core.llm.test_keys import FakeBackend


def test_catalog_has_the_three_providers():
    assert set(PROVIDERS) == {"claude_cli", "deepseek", "gemini"}
    assert PROVIDERS["claude_cli"].needs_key is False
    assert PROVIDERS["deepseek"].needs_key and PROVIDERS["gemini"].needs_key
    assert "Gemini" in PROVIDERS["gemini"].label and "gratuito" in PROVIDERS["gemini"].privacy


def test_missing_key_message_names_the_provider():
    with pytest.raises(ProviderError) as e:
        make_provider(CoachSettings(ai_provider="deepseek"), KeyStore(FakeBackend()))
    assert "DeepSeek" in str(e.value) and "chave" in str(e.value)


def test_claude_cli_needs_no_key():
    made = {}
    p = make_provider(CoachSettings(ai_provider="claude_cli"), KeyStore(FakeBackend()),
                      factories={"claude_cli": lambda s, k: made.setdefault("p", "falso")})
    assert p == "falso"


def test_factories_are_used():
    ks = KeyStore(FakeBackend())
    ks.set("deepseek", "k")
    assert make_provider(CoachSettings(ai_provider="deepseek"), ks,
                         factories={"deepseek": lambda s, k: "falso"}) == "falso"


def test_check_connection_reports_ok_and_errors():
    from lmu_setup_coach.core.llm.check import check_connection

    class Ok:
        def complete(self, system, user):
            return '{"ok": true}'

    class Bad:
        def complete(self, system, user):
            raise ProviderError("DeepSeek: chave recusada (401).")

    class Odd:
        def complete(self, system, user):
            raise RuntimeError()

    ok, msg = check_connection(Ok(), "Gemini (chave de API)")
    assert ok and msg.startswith("Gemini (chave de API): respondeu em ") and msg.endswith(" s.")
    assert check_connection(Bad(), "x") == (False, "DeepSeek: chave recusada (401).")
    assert check_connection(Odd(), "x") == (False, "RuntimeError")
