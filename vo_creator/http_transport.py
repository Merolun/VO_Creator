"""Minimal HTTP seam so the ElevenLabs clients can be tested without network."""

import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from vo_creator.errors import RetryableNetworkError


@dataclass(frozen=True)
class HttpRequest:
    """An HTTP request. `url` includes the query string."""

    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes | None = None


@dataclass(frozen=True)
class HttpResponse:
    """An HTTP response, whatever its status code."""

    status: int
    headers: Mapping[str, str]
    body: bytes


class HttpTransport(Protocol):
    """Sends HTTP requests."""

    def send(self, request: HttpRequest, timeout_seconds: float) -> HttpResponse:
        """Send a request and return the response, including 4xx/5xx responses.

        Raises:
            RetryableNetworkError: Connection failure or timeout (no response received).
        """
        ...


class UrllibTransport:
    """`HttpTransport` built on `urllib.request`."""

    def send(self, request: HttpRequest, timeout_seconds: float) -> HttpResponse:
        """See `HttpTransport.send`."""
        raw = urllib.request.Request(
            request.url, data=request.body, headers=dict(request.headers), method=request.method
        )
        try:
            with urllib.request.urlopen(raw, timeout=timeout_seconds) as reply:
                return HttpResponse(reply.status, dict(reply.headers), reply.read())
        except urllib.error.HTTPError as error:
            # HTTPError is a response: status mapping belongs to the caller.
            return HttpResponse(error.code, dict(error.headers), error.read())
        except OSError as error:  # URLError, timeouts, connection resets
            raise RetryableNetworkError(f"Network error: {error}") from error
