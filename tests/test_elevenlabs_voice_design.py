import base64
import io
import json
import unittest
import wave

from vo_creator.elevenlabs_voice_design import ElevenLabsVoiceDesignClient
from vo_creator.errors import AuthenticationError, ElevenLabsError, QuotaExceededError, RetryableNetworkError
from vo_creator.http_transport import HttpRequest, HttpResponse

PCM = b"\x01\x00\x02\x00" * 6
KEY = "test-key"


class FakeTransport:
    def __init__(self, status: int, body: object) -> None:
        self.status = status
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest, timeout_seconds: float) -> HttpResponse:
        self.requests.append(request)
        return HttpResponse(self.status, {}, self.body)


def _previews(count: int) -> dict:
    audio = base64.b64encode(PCM).decode()
    return {"text": "t", "previews": [{"audio_base_64": audio, "generated_voice_id": f"g{i}"} for i in range(count)]}


def _client(status: int, body: object) -> tuple[ElevenLabsVoiceDesignClient, FakeTransport]:
    transport = FakeTransport(status, body)
    return ElevenLabsVoiceDesignClient(KEY, transport), transport


class DesignVoiceTest(unittest.TestCase):
    def test_request_and_wav_previews(self) -> None:
        client, transport = _client(200, _previews(3))
        previews = client.design_voice("A gruff old dwarf")
        request = transport.requests[0]
        self.assertEqual(request.url, "https://api.elevenlabs.io/v1/text-to-voice/design?output_format=pcm_24000")
        self.assertEqual(request.headers["xi-api-key"], KEY)
        self.assertEqual(
            json.loads(request.body), {"voice_description": "A gruff old dwarf", "auto_generate_text": True}
        )
        self.assertEqual([p.generated_voice_id for p in previews], ["g0", "g1", "g2"])
        with wave.open(io.BytesIO(previews[0].wav_audio)) as wav:
            self.assertEqual((wav.getframerate(), wav.readframes(wav.getnframes())), (24000, PCM))

    def test_empty_description_is_rejected_without_request(self) -> None:
        client, transport = _client(200, _previews(3))
        with self.assertRaises(ValueError):
            client.design_voice("  ")
        self.assertEqual(transport.requests, [])

    def test_errors_are_typed(self) -> None:
        cases = ((401, AuthenticationError), (402, QuotaExceededError), (429, RetryableNetworkError), (422, ElevenLabsError))
        for status, error in cases:
            with self.subTest(status=status):
                client, _ = _client(status, {"detail": {"message": "no"}})
                with self.assertRaises(error):
                    client.design_voice("x")

    def test_malformed_response_is_an_error(self) -> None:
        for body in (b"not json", {"nope": 1}, {"previews": [{"audio_base_64": "!!", "generated_voice_id": "g"}]}):
            with self.subTest(body=body):
                client, _ = _client(200, body)
                with self.assertRaises(ElevenLabsError):
                    client.design_voice("x")


class CreateVoiceTest(unittest.TestCase):
    def test_request_and_voice_id(self) -> None:
        client, transport = _client(200, {"voice_id": "v42"})
        self.assertEqual(client.create_voice("g1", "Bob", "gruff"), "v42")
        request = transport.requests[0]
        self.assertEqual(request.url, "https://api.elevenlabs.io/v1/text-to-voice")
        self.assertEqual(
            json.loads(request.body), {"voice_name": "Bob", "voice_description": "gruff", "generated_voice_id": "g1"}
        )

    def test_empty_argument_is_rejected(self) -> None:
        client, _ = _client(200, {"voice_id": "v"})
        with self.assertRaises(ValueError):
            client.create_voice("g1", "", "d")

    def test_conflict_is_retryable_and_missing_voice_id_fails(self) -> None:
        client, _ = _client(409, {"detail": {"message": "in progress"}})
        with self.assertRaises(RetryableNetworkError):
            client.create_voice("g", "n", "d")
        client, _ = _client(200, {})
        with self.assertRaises(ElevenLabsError):
            client.create_voice("g", "n", "d")


class ConstructorTest(unittest.TestCase):
    def test_empty_key_is_rejected(self) -> None:
        with self.assertRaises(AuthenticationError):
            ElevenLabsVoiceDesignClient("", FakeTransport(200, {}))


if __name__ == "__main__":
    unittest.main()
