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
