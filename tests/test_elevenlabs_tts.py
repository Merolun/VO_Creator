import json
import unittest

from vo_creator.audio import pcm_duration_seconds, pcm_to_wav
from vo_creator.elevenlabs import OutputFormat
from vo_creator.elevenlabs_tts import ElevenLabsSpeechClient
from vo_creator.errors import (
    AuthenticationError,
    ElevenLabsError,
    OutputFormatNotAllowedError,
    QuotaExceededError,
    RetryableNetworkError,
)
from vo_creator.http_transport import HttpRequest, HttpResponse

API_KEY = "test-key"
HALF_SECOND_24K_PCM = bytes(24000)  # 12000 samples * 2 bytes


class _Transport:
    def __init__(self, response: HttpResponse | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest, timeout_seconds: float) -> HttpResponse:
        self.requests.append(request)
        if self.error:
            raise self.error
        assert self.response is not None
        return self.response


def _error(status: int, detail: dict) -> HttpResponse:
    return HttpResponse(status, {}, json.dumps({"detail": detail}).encode())


class SpeechClientTest(unittest.TestCase):
    def _client(self, **kwargs) -> tuple[ElevenLabsSpeechClient, _Transport]:
        transport = _Transport(**kwargs)
        return ElevenLabsSpeechClient(API_KEY, transport), transport

    def test_request_is_built_as_documented(self) -> None:
        client, transport = self._client(response=HttpResponse(200, {}, b"\0\0"))
        client.synthesize("[angry] Héllo", "voice/1", OutputFormat.PCM_48000)
        request = transport.requests[0]
        self.assertEqual("POST", request.method)
        self.assertEqual(
            "https://api.elevenlabs.io/v1/text-to-speech/voice%2F1?output_format=pcm_48000", request.url
        )
        self.assertEqual(API_KEY, request.headers["xi-api-key"])
        self.assertEqual({"text": "[angry] Héllo", "model_id": "eleven_v3"}, json.loads(request.body))

    def test_result_carries_pcm_and_rate_usable_for_wav_duration(self) -> None:
        client, _ = self._client(response=HttpResponse(200, {}, HALF_SECOND_24K_PCM))
        result = client.synthesize("Hi", "v", OutputFormat.PCM_24000)
        self.assertEqual(24000, result.sample_rate)
        self.assertEqual(0.5, pcm_duration_seconds(result.pcm, result.sample_rate))
        self.assertTrue(pcm_to_wav(result.pcm, result.sample_rate).startswith(b"RIFF"))

    def test_error_mapping(self) -> None:
        cases = [
            (_error(401, {"code": "invalid_api_key", "message": "bad"}), AuthenticationError),
            (_error(402, {"code": "insufficient_credits", "message": "none"}), QuotaExceededError),
            (_error(400, {"code": "invalid_output_format", "message": "no"}), OutputFormatNotAllowedError),
            (_error(429, {"code": "rate_limit_exceeded", "message": "wait"}), RetryableNetworkError),
            (_error(404, {"code": "voice_not_found", "message": "none"}), ElevenLabsError),
        ]
        for response, expected in cases:
            with self.subTest(status=response.status):
                client, _ = self._client(response=response)
                with self.assertRaises(expected):
                    client.synthesize("Hi", "v", OutputFormat.PCM_48000)

    def test_transport_failure_propagates_as_retryable(self) -> None:
        client, _ = self._client(error=RetryableNetworkError("down"))
        with self.assertRaises(RetryableNetworkError):
            client.synthesize("Hi", "v", OutputFormat.PCM_48000)

    def test_invalid_inputs(self) -> None:
        with self.assertRaises(AuthenticationError):
            ElevenLabsSpeechClient(" ", _Transport())
        client, transport = self._client()
        for text, voice in (("", "v"), ("Hi", " ")):
            with self.subTest(text=text, voice=voice), self.assertRaises(ValueError):
                client.synthesize(text, voice, OutputFormat.PCM_48000)
        self.assertEqual([], transport.requests)


if __name__ == "__main__":
    unittest.main()
