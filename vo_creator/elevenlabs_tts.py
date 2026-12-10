"""Real ElevenLabs text-to-speech client. Owner: ticket #6."""

from vo_creator.elevenlabs import OutputFormat, SynthesisResult
from vo_creator.http_transport import HttpTransport

DEFAULT_TIMEOUT_SECONDS = 120.0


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
        raise NotImplementedError

    def synthesize(self, text: str, voice_id: str, output_format: OutputFormat) -> SynthesisResult:
        """See `vo_creator.elevenlabs.SpeechSynthesizer.synthesize`; errors are mapped by `raise_for_status`."""
        raise NotImplementedError
