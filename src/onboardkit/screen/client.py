"""The screen's one way to the data: the API."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx


class RefusedError(Exception):
    """The API would not do it; the message says why."""


class Client:
    def __init__(self, url: str) -> None:
        # Never through a proxy: the API is on this machine.
        self._http = httpx.Client(base_url=url, timeout=300, trust_env=False)

    def _answer(self, response: httpx.Response) -> Any:
        if response.is_success:
            return response.json()
        try:
            body = response.json()
        except ValueError:
            body = {}
        raise RefusedError(str(body.get("error") or body.get("detail") or response.text))

    def get(self, *parts: object, **params: Any) -> Any:
        given = {k: v for k, v in params.items() if v is not None}
        return self._answer(self._http.get(_path(parts), params=given))

    def post(self, *parts: object, **body: object) -> Any:
        return self._answer(self._http.post(_path(parts), json=body))


def _path(parts: tuple[object, ...]) -> str:
    # A firm's name may hold spaces and the like.
    return "/" + "/".join(quote(str(part), safe="") for part in parts)
