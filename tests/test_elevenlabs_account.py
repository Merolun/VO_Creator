import json
import unittest

from vo_creator.elevenlabs import Credits
from vo_creator.elevenlabs_account import ElevenLabsAccountClient
from vo_creator.errors import AuthenticationError, ElevenLabsError
from vo_creator.fake_elevenlabs import FAKE_CREDITS, FakeElevenLabs
from vo_creator.http_transport import HttpRequest, HttpResponse


class FakeTransport:
    def __init__(self, status: int, body: bytes) -> None:
        self.status, self.body = status, body
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest, timeout_seconds: float) -> HttpResponse:
        self.requests.append(request)
        return HttpResponse(self.status, {}, self.body)


def _client(status: int, body: object) -> tuple[ElevenLabsAccountClient, FakeTransport]:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    transport = FakeTransport(status, raw)
    return ElevenLabsAccountClient("test-key", transport), transport


class CreditsTest(unittest.TestCase):
    def test_request_and_parsed_credits(self) -> None:
        client, transport = _client(200, {"character_count": 1200, "character_limit": 30000, "tier": "creator"})
        self.assertEqual(client.credits(), Credits(1200, 30000))
        request = transport.requests[0]
        self.assertEqual((request.method, request.url), ("GET", "https://api.elevenlabs.io/v1/user/subscription"))
        self.assertEqual(request.headers["xi-api-key"], "test-key")

    def test_remaining_is_never_negative(self) -> None:
        self.assertEqual(Credits(31000, 30000).remaining, 0)
        self.assertEqual(Credits(1200, 30000).remaining, 28800)

    def test_invalid_key_is_an_authentication_error(self) -> None:
        client, _ = _client(401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}})
        with self.assertRaises(AuthenticationError):
            client.credits()

    def test_malformed_response(self) -> None:
        client, _ = _client(200, {"tier": "free"})
        with self.assertRaises(ElevenLabsError):
            client.credits()

    def test_empty_key_is_rejected(self) -> None:
        with self.assertRaises(AuthenticationError):
            ElevenLabsAccountClient("", FakeTransport(200, b"{}"))

    def test_fake_returns_fixed_credits(self) -> None:
        self.assertEqual(FakeElevenLabs().credits(), FAKE_CREDITS)


if __name__ == "__main__":
    unittest.main()
