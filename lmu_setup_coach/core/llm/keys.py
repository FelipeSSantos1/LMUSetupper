"""Chaves de API no Windows Credential Manager (via keyring). Nunca em arquivo."""

from __future__ import annotations

SERVICE = "LMUSetupCoach"


class KeyStore:
    def __init__(self, backend=None):
        if backend is None:
            import keyring

            backend = keyring
        self._backend = backend

    def get(self, provider: str) -> str | None:
        return self._backend.get_password(SERVICE, provider) or None

    def has(self, provider: str) -> bool:
        return self.get(provider) is not None

    def set(self, provider: str, key: str) -> None:
        if not key:
            self.delete(provider)
            return
        self._backend.set_password(SERVICE, provider, key)

    def delete(self, provider: str) -> None:
        try:
            self._backend.delete_password(SERVICE, provider)
        except Exception:  # noqa: BLE001 - não existir já é o resultado pedido
            pass


def scrub(text: str, key: str | None) -> str:
    """Tira a chave de um texto (mensagens de erro de SDK às vezes a ecoam)."""
    return text.replace(key, "***") if key else text
