"""Real ElevenLabs text-to-speech client. Owner: ticket #6."""

import json
import urllib.parse

from vo_creator.elevenlabs import (
    API_BASE_URL,
    API_KEY_HEADER,
    TTS_MODEL_ID,
    OutputFormat,
    SynthesisResult,
    raise_for_status,
)
from vo_creator.errors import AuthenticationError
from vo_creator.http_transport import HttpRequest, HttpTransport

DEFAULT_TIMEOUT_SECONDS = 120.0
TTS_PATH = "/v1/text-to-speech/"


class ElevenLabsSpeechClient:
    """`SpeechSynthesizer` calling `POST /v1/text-to-speech/{voice_id}` (output_format as query parameter)."""

    def __init__(self, api_key: str, transport: HttpTransport, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        """Create a client.

        Args:
            api_key: ElevenLabs API key, provided by the caller (environment or UI); never stored.
            transport: HTTP transport (`UrllibTransport` in production, a fake in tests).
            timeout_seconds: Timeout of one request.

        Raises:
            AuthenticationError: `api_key` is empty.
        """
        if not api_key.strip():
            raise AuthenticationError("ElevenLabs API key is empty")
        self._api_key = api_key
        self._transport = transport
        self._timeout_seconds = timeout_seconds

    def synthesize(self, text: str, voice_id: str, output_format: OutputFormat) -> SynthesisResult:
        """See `vo_creator.elevenlabs.SpeechSynthesizer.synthesize`; errors are mapped by `raise_for_status`.

        Raises:
            ValueError: `text` or `voice_id` is empty.
        """
        if not text.strip() or not voice_id.strip():
            raise ValueError("text and voice_id must not be empty")
        response = self._transport.send(self._build_request(text, voice_id, output_format), self._timeout_seconds)
        raise_for_status(response)
        return SynthesisResult(response.body, output_format.sample_rate)

    def _build_request(self, text: str, voice_id: str, output_format: OutputFormat) -> HttpRequest:
        query = urllib.parse.urlencode({"output_format": output_format.value})
        url = f"{API_BASE_URL}{TTS_PATH}{urllib.parse.quote(voice_id, safe='')}?{query}"
        body = json.dumps({"text": text, "model_id": TTS_MODEL_ID}).encode("utf-8")
        headers = {API_KEY_HEADER: self._api_key, "Content-Type": "application/json"}
        return HttpRequest("POST", url, headers, body)
