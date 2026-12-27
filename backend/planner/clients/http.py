"""Shared HTTP plumbing for the third-party API clients."""

from __future__ import annotations

import logging
import time
from functools import lru_cache
from typing import Any

import httpx
from django.conf import settings

from ..exceptions import UpstreamError

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {502, 503, 504}


@lru_cache(maxsize=1)
def shared_client() -> httpx.Client:
    """One pooled client per process; httpx clients are thread-safe."""
    return httpx.Client(
        timeout=httpx.Timeout(settings.HTTP_TIMEOUT_SECONDS, connect=10.0),
        headers={"User-Agent": settings.HTTP_USER_AGENT, "Accept": "application/json"},
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        follow_redirects=True,
    )


def get_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    *,
    provider: str,
    retries: int = 2,
    ok_statuses: tuple[int, ...] = (200,),
) -> tuple[int, Any]:
    """GET a JSON document, retrying transient failures.

    Returns ``(status_code, payload)`` for any status in ``ok_statuses`` so a
    caller can interpret provider-specific error bodies (e.g. HTTP 400 with a
    reason). Anything else raises :class:`UpstreamError`.
    """
    last_error = "no response"
    for attempt in range(retries + 1):
        try:
            response = client.get(url, params=params)
        except httpx.HTTPError as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        else:
            if response.status_code in ok_statuses:
                try:
                    return response.status_code, response.json()
                except ValueError as exc:
                    raise UpstreamError(f"{provider} returned an unreadable response.") from exc
            if response.status_code == 429:
                raise UpstreamError(
                    f"{provider} is rate-limiting requests right now. Please retry in a minute."
                )
            last_error = f"HTTP {response.status_code}"
            if response.status_code not in RETRYABLE_STATUS:
                break
        if attempt < retries:
            time.sleep(0.4 * (attempt + 1))
    logger.warning("%s request failed: %s (%s)", provider, last_error, url)
    raise UpstreamError(f"{provider} is unavailable right now ({last_error}). Please retry.")
