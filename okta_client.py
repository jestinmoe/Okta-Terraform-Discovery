"""
okta_client.py — thin, read-only Okta management API client.

Handles authentication (SSWS token), cursor pagination via the RFC-5988
``Link`` header, and 429 rate-limit backoff using ``X-Rate-Limit-Reset``.
Nothing in this module ever performs a write (POST/PUT/DELETE) — discovery is
strictly read-only against the tenant.
"""
from __future__ import annotations

import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def _log(level: str, msg: str) -> None:
    print(f"[{level}] {msg}", file=sys.stderr, flush=True)


def info(msg: str) -> None:
    _log("INFO", msg)


def warn(msg: str) -> None:
    _log("WARN", msg)


class OktaClient:
    """Minimal read-only client for the Okta management API."""

    def __init__(
        self,
        org_name: str,
        api_token: str,
        base_url: str = "okta.com",
        *,
        default_limit: int = 200,
        max_backoff: int = 60,
        courtesy_delay: float = 0.05,
    ) -> None:
        if not org_name:
            raise ValueError("org_name is required (e.g. dev-12345)")
        if not api_token:
            raise ValueError("api_token is required")
        self.base = f"https://{org_name}.{base_url}"
        self._token = api_token
        self.default_limit = default_limit
        self.max_backoff = max_backoff
        self.courtesy_delay = courtesy_delay

    # ── low-level request ────────────────────────────────────────────────────
    def _request(self, url: str) -> tuple[int, Any, dict[str, str]]:
        """Perform a single GET. Returns (status, parsed_json_or_None, headers)."""
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"SSWS {self._token}",
                "Accept": "application/json",
                "User-Agent": "mn-okta-discover/1.0",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read()
                headers = {k.lower(): v for k, v in resp.headers.items()}
                body = _parse_json(raw)
                return resp.status, body, headers
        except urllib.error.HTTPError as e:
            raw = e.read()
            headers = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
            body = _parse_json(raw)
            return e.code, body, headers

    def _get_with_backoff(self, url: str) -> tuple[int, Any, dict[str, str]]:
        """GET with exponential 429 backoff. Non-200/429 statuses return as-is."""
        attempt = 0
        while True:
            attempt += 1
            status, body, headers = self._request(url)
            if status == 429:
                reset = headers.get("x-rate-limit-reset", "")
                now = int(time.time())
                try:
                    reset_i = int(reset)
                except ValueError:
                    reset_i = 0
                wait = reset_i - now + 1 if reset_i > now else attempt * 2
                wait = min(wait, self.max_backoff)
                warn(f"Rate-limited. Waiting {wait}s before retry (attempt {attempt})...")
                time.sleep(wait)
                continue
            return status, body, headers

    # ── public helpers ───────────────────────────────────────────────────────
    def get_all(self, path: str, limit: int | None = None) -> list[dict]:
        """
        Fetch every page of a list endpoint. Follows ``Link: rel="next"``.
        Returns a flat list. On any non-200 first response, logs and returns [].
        """
        limit = limit or self.default_limit
        sep = "&" if "?" in path else "?"
        url = f"{self.base}{path}{sep}limit={limit}"
        results: list[dict] = []

        while url:
            status, body, headers = self._get_with_backoff(url)
            if status != 200:
                warn(f"HTTP {status} for {url} — skipping this resource type")
                return results if results else []
            if isinstance(body, list):
                results.extend(body)
            elif body is not None:
                # Some list endpoints wrap results; caller usually uses get_object
                # for those, but tolerate a single object here.
                results.append(body)
            url = _next_link(headers.get("link", ""))
            if url:
                time.sleep(self.courtesy_delay)
        return results

    def get_object(self, path: str) -> Any:
        """
        Fetch a single endpoint that returns an object (or wrapped list). On any
        non-200 status returns {} so callers can no-op safely.
        """
        url = f"{self.base}{path}"
        status, body, _ = self._get_with_backoff(url)
        if status != 200:
            warn(f"HTTP {status} for {url} — skipping")
            return {}
        return body if body is not None else {}


def _parse_json(raw: bytes) -> Any:
    import json

    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def _next_link(link_header: str) -> str:
    """Extract the URL from a Link header entry with rel="next"."""
    if not link_header:
        return ""
    # Header looks like: <https://…?after=X>; rel="next", <…>; rel="self"
    for part in link_header.split(","):
        section = part.split(";")
        if len(section) < 2:
            continue
        url_part = section[0].strip().strip("<>").strip()
        rel_ok = any('rel="next"' in s.strip() or "rel=next" in s.strip() for s in section[1:])
        if rel_ok:
            return url_part
    return ""
