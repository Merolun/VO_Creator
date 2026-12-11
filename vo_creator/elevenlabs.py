"""ElevenLabs contracts: narrow protocols used by the pipeline and the UI, shared types, error mapping.

Real implementations: `elevenlabs_tts.py` (ticket #6) and `elevenlabs_voice_design.py`
(ticket #7). Test double: `fake_elevenlabs.py`.
"""

import enum
import json
from dataclasses import dataclass
from typing import Protocol

from vo_creator.errors import (
    AuthenticationError,
    ElevenLabsError,
    OutputFormatNotAllowedError,
    QuotaExceededError,
    RetryableNetworkError,
)
from vo_creator.http_transport import HttpResponse

API_BASE_URL = "https://api.elevenlabs.io"
API_KEY_HEADER = "xi-api-key"
API_KEY_ENV_VAR = "ELEVENLABS_API_KEY"
TTS_MODEL_ID = "eleven_v3"

HTTP_OK_RANGE = range(200, 300)
HTTP_UNAUTHORIZED = 401
HTTP_PAYMENT_REQUIRED = 402
HTTP_FORBIDDEN = 403
HTTP_CONFLICT = 409
HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVER_ERROR_MIN = 500
# Error codes from https://elevenlabs.io/docs/developers/resources/errors ("status" is the legacy field).
AUTH_ERROR_CODES = frozenset({"invalid_api_key", "missing_api_key"})
QUOTA_ERROR_CODES = frozenset({"insufficient_credits", "quota_exceeded"})


class OutputFormat(enum.Enum):
    """Raw PCM output formats requested from ElevenLabs (16-bit mono little-endian)."""

    PCM_48000 = "pcm_48000"
    PCM_24000 = "pcm_24000"

    @property
    def sample_rate(self) -> int:
        """Sample rate in Hz."""
        return int(self.value.removeprefix("pcm_"))


PREFERRED_FORMAT = OutputFormat.PCM_48000
FALLBACK_FORMAT = OutputFormat.PCM_24000


@dataclass(frozen=True)
class SynthesisResult:
    """Synthesized speech.

    Attributes:
        pcm: Raw 16-bit signed little-endian mono PCM.
        sample_rate: Sample rate of `pcm` in Hz.
    """

    pcm: bytes
    sample_rate: int


@dataclass(frozen=True)
class Credits:
    """Character credits of the current billing period.

    Attributes:
        used: Characters already used (`character_count`).
        limit: Characters allowed in the period (`character_limit`).
    """

    used: int
    limit: int

    @property
    def remaining(self) -> int:
        """Characters still available, never negative."""
        return max(self.limit - self.used, 0)


@dataclass(frozen=True)
class VoicePreview:
    """One Voice Design proposal.

    Attributes:
        generated_voice_id: Identifier to pass to `VoiceDesigner.create_voice`.
        wav_audio: Complete WAV file content, playable with `winsound.PlaySound(..., SND_MEMORY)`.
    """

    generated_voice_id: str
    wav_audio: bytes


class SpeechSynthesizer(Protocol):
    """Text-to-speech, used by the pipeline."""

    def synthesize(self, text: str, voice_id: str, output_format: OutputFormat) -> SynthesisResult:
        """Synthesize `text` (sent as is, audio tags included) with model `eleven_v3`.

        No internal fallback: the caller (pipeline) retries with `FALLBACK_FORMAT`.

        Raises:
            RetryableNetworkError: Network failure, timeout, rate limit, transient server error.
            AuthenticationError: Invalid or missing API key.
            QuotaExceededError: No credits left.
            OutputFormatNotAllowedError: The subscription refuses `output_format`.
            ElevenLabsError: Any other rejection (e.g. unknown voice_id); not retryable.
        """
        ...


class VoiceDesigner(Protocol):
    """Voice Design, used by the UI to create one voice per character."""

    def design_voice(self, description: str) -> tuple[VoicePreview, ...]:
        """Generate voice proposals (normally 3) from a free-text description.

        Raises:
            ValueError: `description` is empty.
            ElevenLabsError: Same subclasses as `SpeechSynthesizer.synthesize`.
        """
        ...

    def create_voice(self, generated_voice_id: str, name: str, description: str) -> str:
        """Save a proposal as a voice of the account and return its voice_id.

        Raises:
            ValueError: An argument is empty.
            ElevenLabsError: Same subclasses as `SpeechSynthesizer.synthesize`.
        """
        ...


class AccountChecker(Protocol):
    """Account information, used by the UI to test the API key."""

    def credits(self) -> Credits:
        """Return the character credits of the current period.

        Raises:
            ElevenLabsError: Same subclasses as `SpeechSynthesizer.synthesize` (an invalid key gives `AuthenticationError`).
        """
        ...


def raise_for_status(response: HttpResponse) -> None:
    """Raise the typed error matching an ElevenLabs error response; do nothing on 2xx.

    Raises:
        OutputFormatNotAllowedError: Error code or message about the output format.
        QuotaExceededError: HTTP 402 or a credits/quota error code.
        AuthenticationError: HTTP 401/403 or an API key error code.
        RetryableNetworkError: HTTP 409, 429 or 5xx.
        ElevenLabsError: Any other non-2xx status.
    """
    if response.status in HTTP_OK_RANGE:
        return
    code, message = _error_code_and_message(response.body)
    text = f"ElevenLabs HTTP {response.status}: {message or code or 'no details'}"
    if "output_format" in code or "output format" in message.lower():
        raise OutputFormatNotAllowedError(text, response.status)
    if response.status == HTTP_PAYMENT_REQUIRED or code in QUOTA_ERROR_CODES:
        raise QuotaExceededError(text, response.status)
    if response.status in (HTTP_UNAUTHORIZED, HTTP_FORBIDDEN) or code in AUTH_ERROR_CODES:
        raise AuthenticationError(text, response.status)
    if response.status in (HTTP_CONFLICT, HTTP_TOO_MANY_REQUESTS) or response.status >= HTTP_SERVER_ERROR_MIN:
        raise RetryableNetworkError(text, response.status)
    raise ElevenLabsError(text, response.status)


def _error_code_and_message(body: bytes) -> tuple[str, str]:
    """Extract (code, message) from `{"detail": {...}}`, `{"detail": [...]}` or a non-JSON body."""
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return "", body.decode("utf-8", "replace")[:200]
    if isinstance(detail, dict):
        code = str(detail.get("code") or detail.get("status") or "")
        return code, str(detail.get("message") or "")
    return "", str(detail or "")
