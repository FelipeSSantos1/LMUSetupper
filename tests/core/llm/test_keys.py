import pytest

from lmu_setup_coach.core.llm.keys import KeyStore, scrub


class FakeBackend:
    def __init__(self):
        self.data = {}

    def get_password(self, service, user):
        return self.data.get((service, user))

    def set_password(self, service, user, password):
        self.data[(service, user)] = password

    def delete_password(self, service, user):
        if (service, user) not in self.data:
            raise KeyError(user)
        del self.data[(service, user)]


def test_roundtrip_and_has():
    ks = KeyStore(FakeBackend())
    assert ks.get("deepseek") is None and not ks.has("deepseek")
    ks.set("deepseek", "sk-abc")
    assert ks.get("deepseek") == "sk-abc" and ks.has("deepseek")


def test_set_empty_key_deletes_and_delete_is_idempotent():
    ks = KeyStore(FakeBackend())
    ks.set("gemini", "k1")
    ks.set("gemini", "")
    assert not ks.has("gemini")
    ks.delete("gemini")  # já não existe: não levanta


def test_keys_are_per_provider():
    ks = KeyStore(FakeBackend())
    ks.set("deepseek", "a")
    ks.set("gemini", "b")
    assert (ks.get("deepseek"), ks.get("gemini")) == ("a", "b")


def test_scrub_removes_key_everywhere():
    assert scrub("401 sk-abc123 bad sk-abc123", "sk-abc123") == "401 *** bad ***"
    assert scrub("sem chave", None) == "sem chave"
    assert scrub("sem chave", "") == "sem chave"


def test_store_never_writes_a_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ks = KeyStore(FakeBackend())
    ks.set("deepseek", "sk-abc")
    assert list(tmp_path.iterdir()) == []


def test_service_name_is_fixed():
    be = FakeBackend()
    KeyStore(be).set("gemini", "k")
    assert list(be.data) == [("LMUSetupCoach", "gemini")]


def test_vault_failure_becomes_provider_error_without_secrets():
    from lmu_setup_coach.core.llm.base import ProviderError

    class Broken:
        def get_password(self, service, name):
            raise RuntimeError("win32cred exploded: C:\\Users\\alguem\\segredo")

    with pytest.raises(ProviderError, match="cofre de chaves") as e:
        KeyStore(Broken()).get("deepseek")
    assert "alguem" not in str(e.value) and "win32cred" not in str(e.value)
