"""Small JSON-over-HTTP helper with safe retries."""

from __future__ import annotations

import time

import requests

from .base import BackendError

RETRY_STATUS = {429, 500, 502, 503, 504}


class Http:
    def __init__(self, base: str, headers: dict[str, str], session=None, sleep=time.sleep):
        self.base = base
        self.headers = headers
        self.session = session or requests.Session()
        self.sleep = sleep

    def request(self, method: str, path: str, *, headers=None, **kwargs) -> requests.Response:
        url = path if path.startswith("https://") else self.base + path
        # 429 means the call was rejected, so any method can be repeated. After a 5xx the
        # write may have happened: repeating a POST could create a duplicate.
        for attempt in range(4):
            try:
                response = self.session.request(
                    method, url, headers={**self.headers, **(headers or {})}, timeout=30, **kwargs
                )
            except requests.RequestException as exc:
                # The exception type only: its message can contain the full URL.
                raise BackendError(f"{method} {path}: {type(exc).__name__}") from None
            retry = response.status_code == 429 or (
                response.status_code in RETRY_STATUS and method != "POST"
            )
            if not retry or attempt == 3:
                break
            self.sleep(2**attempt)
        if response.status_code >= 400:
            hint = " Run plan again before retrying." if method == "POST" else ""
            raise BackendError(
                f"{method} {path}: HTTP {response.status_code} {response.text[:200]}{hint}"
            )
        return response
