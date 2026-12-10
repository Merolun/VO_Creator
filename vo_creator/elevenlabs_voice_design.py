"""Real ElevenLabs Voice Design client. Owner: ticket #7."""

from vo_creator.elevenlabs import VoicePreview
from vo_creator.http_transport import HttpTransport

DEFAULT_TIMEOUT_SECONDS = 120.0


class ElevenLabsVoiceDesignClient:
    """`VoiceDesigner` calling `POST /v1/text-to-voice/design` and `POST /v1/text-to-voice`."""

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

    def design_voice(self, description: str) -> tuple[VoicePreview, ...]:
        """See `vo_creator.elevenlabs.VoiceDesigner.design_voice`; previews are converted to WAV."""
        raise NotImplementedError

    def create_voice(self, generated_voice_id: str, name: str, description: str) -> str:
        """See `vo_creator.elevenlabs.VoiceDesigner.create_voice`."""
        raise NotImplementedError
