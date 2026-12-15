"""Shared HTTP client helper with timeouts, retries, backoff, and secret-safe errors."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

from .base import UpstreamProviderError

_SENSITIVE_QUERY_RE = re.compile(r"(access_token|api_key|token|key)=[^&\s]+", re.IGNORECASE)
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def sanitize_message(text: str) -> str:
    """Redact potential API tokens or keys from URLs or error text."""
    return _SENSITIVE_QUERY_RE.sub(r"\1=[REDACTED]", text)


def request_json(
    url: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout_s: float = 12.0,
    max_retries: int = 2,
    backoff_base_s: float = 0.4,
    provider_name: str = "Upstream service",
    transport: httpx.BaseTransport | None = None,
) -> Any:
    """Execute an HTTP request returning parsed JSON with retries and exponential backoff."""
    req_headers = {"Accept": "application/json", **(headers or {})}
    last_exc: Exception | None = None

    with httpx.Client(timeout=timeout_s, transport=transport) as client:
        for attempt in range(max_retries + 1):
            try:
                resp = client.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=req_headers,
                )
                if resp.status_code == 429:
                    retry_after = resp.headers.get("retry-after", "")
                    if (retry_after.isdigit() and int(retry_after) > 30) or "daily" in resp.text.lower():
                        raise UpstreamProviderError(f"{provider_name} returned HTTP 429.")
                if resp.status_code in _RETRYABLE_STATUS and attempt < max_retries:
                    time.sleep(backoff_base_s * (2**attempt))
                    continue
                if resp.status_code >= 400:
                    raise UpstreamProviderError(
                        f"{provider_name} returned HTTP {resp.status_code}."
                    )
                return resp.json()
            except UpstreamProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < max_retries:
                    time.sleep(backoff_base_s * (2**attempt))
                    continue
                raise UpstreamProviderError(
                    f"{provider_name} request failed: {sanitize_message(str(exc))}"
                ) from exc
            except ValueError as exc:
                raise UpstreamProviderError(
                    f"{provider_name} returned invalid JSON."
                ) from exc

    raise UpstreamProviderError(
        f"{provider_name} failed after retries: {sanitize_message(str(last_exc or ''))}"
    )
