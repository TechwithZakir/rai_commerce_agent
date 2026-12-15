"""Shared HTTP for store adapters: HTTPS only, a timeout, bounded retries, and errors with no URL or key in them."""

from __future__ import annotations

import time
from urllib.parse import urlparse

TIMEOUT = 30
RETRIES = 2
RETRY_STATUSES = (429, 500, 502, 503, 504)
MAX_WAIT = 5.0
MAX_PAGES = 100


class StoreError(Exception):
    """A plain message safe to show the shop owner. Never contains a URL, key or response body."""


class TransportError(Exception):
    """The network call itself failed (no answer)."""


def _default_transport(url, headers, params, auth):
    import requests  # imported here so unit tests run without it

    try:
        r = requests.get(
            url, headers=headers, params=params, auth=auth, timeout=TIMEOUT, allow_redirects=False
        )
    except requests.RequestException as exc:
        raise TransportError from exc
    try:
        data = r.json() if r.content else None
    except ValueError:
        data = None
    return r.status_code, data, dict(r.headers)


def _default_post(url, headers, body, form):
    import requests

    try:
        r = requests.post(url, headers=headers, json=body, data=form, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException as exc:
        raise TransportError from exc
    try:
        data = r.json() if r.content else None
    except ValueError:
        data = None
    return r.status_code, data, dict(r.headers)


class Client:
    def __init__(
        self,
        base: str,
        headers: dict | None = None,
        auth=None,
        transport=None,
        sleep=time.sleep,
        post_transport=None,
    ):
        parsed = urlparse(base)
        if parsed.scheme != "https" or not parsed.hostname:
            raise StoreError("The store address must start with https://")
        self.base = base.rstrip("/")
        self.headers = {"Accept": "application/json", **(headers or {})}
        self.auth = auth
        self.transport = transport or _default_transport
        self.post_transport = post_transport or _default_post
        self.sleep = sleep

    def _request(self, send):
        for attempt in range(RETRIES + 1):
            try:
                status, data, headers = send()
            except TransportError as exc:
                if attempt < RETRIES:
                    self.sleep(1)
                    continue
                raise StoreError("Could not reach the store.") from exc
            if status in RETRY_STATUSES and attempt < RETRIES:
                self.sleep(min(MAX_WAIT, _retry_after(headers)))
                continue
            if status in (200, 204):
                return data, headers
            raise StoreError(_explain(status))
        raise StoreError("The store did not answer.")

    def get(self, path: str, params: dict | None = None):
        """Returns (json or None, response headers)."""
        return self._request(lambda: self.transport(self.base + path, self.headers, params, self.auth))

    def post(
        self, path: str, json: dict | None = None, form: dict | None = None, headers: dict | None = None
    ):
        """POST a JSON or form body. Returns (json or None, response headers)."""
        merged = {**self.headers, **(headers or {})}
        return self._request(lambda: self.post_transport(self.base + path, merged, json, form))


def _retry_after(headers: dict) -> float:
    for key, value in headers.items():
        if key.lower() in ("retry-after", "x-rate-limit-time-reset-ms"):
            try:
                v = float(value)
            except (TypeError, ValueError):
                break
            return v / 1000 if key.lower().endswith("ms") else v
    return 1.0


def _explain(status: int) -> str:
    if status in (401, 403):
        return "The store refused the keys. Check that they are correct and have read access."
    if status == 404:
        return "The store did not find that address. Check the store address or id."
    if status == 429:
        return "The store is limiting requests. Try again later."
    if 300 <= status < 400:
        return "The store redirected the request. Check the store address."
    return f"The store answered with an error ({status})."
