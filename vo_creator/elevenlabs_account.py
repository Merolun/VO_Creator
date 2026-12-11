"""Real ElevenLabs account client: credits of the subscription, used to test the API key.

Verified against https://elevenlabs.io/docs/api-reference/user/subscription/get:
`GET /v1/user/subscription` returns `character_count` and `character_limit` (integers).
The status returned for an invalid key is not documented; `raise_for_status` maps 401/403.
"""

import json

from vo_creator.elevenlabs import API_BASE_URL, API_KEY_HEADER, Credits, raise_for_status
from vo_creator.errors import AuthenticationError, ElevenLabsError
from vo_creator.http_transport import HttpRequest, HttpTransport

DEFAULT_TIMEOUT_SECONDS = 30.0
SUBSCRIPTION_PATH = "/v1/user/subscription"


class ElevenLabsAccountClient:
    """`AccountChecker` calling `GET /v1/user/subscription`."""

    def __init__(self, api_key: str, transport: HttpTransport, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        """Create a client.

        Args:
            api_key: ElevenLabs API key, provided by the caller (environment or UI); never stored.
            transport: HTTP transport (`UrllibTransport` in production, a fake in tests).
            timeout_seconds: Timeout of the request.

        Raises:
            AuthenticationError: `api_key` is empty.
        """
        if not api_key:
            raise AuthenticationError("ElevenLabs API key is missing")
        self._api_key = api_key
        self._transport = transport
        self._timeout_seconds = timeout_seconds

    def credits(self) -> Credits:
        """See `vo_creator.elevenlabs.AccountChecker.credits`."""
        request = HttpRequest("GET", API_BASE_URL + SUBSCRIPTION_PATH, {API_KEY_HEADER: self._api_key}, None)
        response = self._transport.send(request, self._timeout_seconds)
        raise_for_status(response)
        try:
            payload = json.loads(response.body)
            return Credits(int(payload["character_count"]), int(payload["character_limit"]))
        except (ValueError, KeyError, TypeError) as error:
            raise ElevenLabsError(f"Unexpected subscription response: {error!r}", response.status) from error
