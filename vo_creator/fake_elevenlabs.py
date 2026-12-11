"""Deterministic in-memory ElevenLabs client for tests and UI development (no network, no credits)."""

from collections import deque
from dataclasses import dataclass

from vo_creator.audio import SAMPLE_WIDTH_BYTES, pcm_to_wav
from vo_creator.elevenlabs import Credits, OutputFormat, SynthesisResult, VoicePreview
from vo_creator.errors import ElevenLabsError, OutputFormatNotAllowedError

DEFAULT_DURATION_SECONDS = 1.0
DEFAULT_PREVIEW_COUNT = 3
FAKE_CREDITS = Credits(used=1500, limit=10000)
PREVIEW_SAMPLE_RATE = 24000


@dataclass(frozen=True)
class FakeCall:
    """One recorded call: method name and its arguments in signature order."""

    method: str
    args: tuple[object, ...]


class FakeElevenLabs:
    """Implements `SpeechSynthesizer`, `VoiceDesigner` and `AccountChecker` (credits are `FAKE_CREDITS`).

    Every call, including failed ones, is appended to `calls` before any error is raised.
    Synthesis returns silent PCM of `duration_seconds` at the format's sample rate.
    Previews are ids "preview-1".."preview-N" with silent WAV audio; created voices
    are "voice-1", "voice-2"... in creation order.

    Failure simulation, checked in this order on each call:
    1. `refused_formats`: `synthesize` always raises `OutputFormatNotAllowedError` for them.
    2. `fail_on_text(text, error)`: `synthesize` always raises `error` for that exact text.
    3. `queue_error(error, times)`: the next `times` calls (any method) raise `error`.
    """

    def __init__(
        self,
        duration_seconds: float = DEFAULT_DURATION_SECONDS,
        refused_formats: frozenset[OutputFormat] = frozenset(),
        preview_count: int = DEFAULT_PREVIEW_COUNT,
    ) -> None:
        """Create a fake client.

        Args:
            duration_seconds: Duration of every synthesized clip and preview.
            refused_formats: Output formats the simulated subscription refuses.
            preview_count: Number of proposals returned by `design_voice`.

        Raises:
            ValueError: `duration_seconds` is negative or `preview_count` is below 1.
        """
        if duration_seconds < 0 or preview_count < 1:
            raise ValueError("duration_seconds must be >= 0 and preview_count >= 1")
        self.duration_seconds = duration_seconds
        self.refused_formats = refused_formats
        self.preview_count = preview_count
        self.calls: list[FakeCall] = []
        self._queued_errors: deque[ElevenLabsError] = deque()
        self._text_errors: dict[str, ElevenLabsError] = {}
        self._created_voices = 0

    def queue_error(self, error: ElevenLabsError, times: int = 1) -> None:
        """Make the next `times` calls (any method) raise `error`."""
        self._queued_errors.extend([error] * times)

    def fail_on_text(self, text: str, error: ElevenLabsError) -> None:
        """Make every `synthesize` call with exactly this text raise `error`."""
        self._text_errors[text] = error

    @property
    def synthesized_texts(self) -> list[str]:
        """Texts of every `synthesize` call, in call order (failed calls included)."""
        return [str(call.args[0]) for call in self.calls if call.method == "synthesize"]

    def synthesize(self, text: str, voice_id: str, output_format: OutputFormat) -> SynthesisResult:
        """See `SpeechSynthesizer.synthesize`."""
        self.calls.append(FakeCall("synthesize", (text, voice_id, output_format)))
        if output_format in self.refused_formats:
            raise OutputFormatNotAllowedError(f"Fake: {output_format.value} not allowed", 403)
        if text in self._text_errors:
            raise self._text_errors[text]
        self._raise_queued_error()
        return SynthesisResult(self._silence(output_format.sample_rate), output_format.sample_rate)

    def design_voice(self, description: str) -> tuple[VoicePreview, ...]:
        """See `VoiceDesigner.design_voice`."""
        self.calls.append(FakeCall("design_voice", (description,)))
        if not description.strip():
            raise ValueError("Voice description must not be empty")
        self._raise_queued_error()
        wav = pcm_to_wav(self._silence(PREVIEW_SAMPLE_RATE), PREVIEW_SAMPLE_RATE)
        return tuple(VoicePreview(f"preview-{n}", wav) for n in range(1, self.preview_count + 1))

    def create_voice(self, generated_voice_id: str, name: str, description: str) -> str:
        """See `VoiceDesigner.create_voice`."""
        self.calls.append(FakeCall("create_voice", (generated_voice_id, name, description)))
        if not (generated_voice_id and name and description):
            raise ValueError("generated_voice_id, name and description must not be empty")
        self._raise_queued_error()
        self._created_voices += 1
        return f"voice-{self._created_voices}"

    def credits(self) -> Credits:
        """See `AccountChecker.credits`."""
        self.calls.append(FakeCall("credits", ()))
        self._raise_queued_error()
        return FAKE_CREDITS

    def _raise_queued_error(self) -> None:
        if self._queued_errors:
            raise self._queued_errors.popleft()

    def _silence(self, sample_rate: int) -> bytes:
        return bytes(round(self.duration_seconds * sample_rate) * SAMPLE_WIDTH_BYTES)
