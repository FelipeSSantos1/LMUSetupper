"""Cliente do REST local do LMU (dados da garagem / setup atual)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

DEFAULT_URL = "http://localhost:6397"
GARAGE_PATH = "/rest/garage/getPlayerGarageData"


class GarageUnavailable(Exception):
    pass


def fetch_garage_data(base_url: str = DEFAULT_URL, timeout: float = 3.0) -> dict:
    url = base_url.rstrip("/") + GARAGE_PATH
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            body = resp.read()
    except (urllib.error.URLError, OSError) as e:
        raise GarageUnavailable(
            f"Não foi possível acessar o REST do LMU em {url} ({e}). O jogo está aberto?"
        ) from e
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError) as e:
        raise GarageUnavailable(f"O REST do LMU em {url} não respondeu com JSON.") from e
    if not isinstance(data, dict):
        raise GarageUnavailable(f"O REST do LMU em {url} respondeu um JSON inesperado.")
    return data
