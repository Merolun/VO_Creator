"""Raw PCM helpers: every PCM buffer in VO Creator is 16-bit signed little-endian mono."""

import io
import wave

from vo_creator.errors import AudioFormatError

SAMPLE_WIDTH_BYTES = 2
CHANNELS = 1


def pcm_duration_seconds(pcm: bytes, sample_rate: int) -> float:
    """Return the duration of a 16-bit mono PCM buffer.

    Raises:
        AudioFormatError: Odd byte count or non-positive sample rate.
    """
    _check_pcm(pcm, sample_rate)
    return len(pcm) / (SAMPLE_WIDTH_BYTES * CHANNELS * sample_rate)


def pcm_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    """Wrap a 16-bit mono PCM buffer in a WAV container.

    Raises:
        AudioFormatError: Odd byte count or non-positive sample rate.
    """
    _check_pcm(pcm, sample_rate)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(CHANNELS)
        wav.setsampwidth(SAMPLE_WIDTH_BYTES)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buffer.getvalue()


def _check_pcm(pcm: bytes, sample_rate: int) -> None:
    if sample_rate <= 0:
        raise AudioFormatError(f"Sample rate must be positive, got {sample_rate}")
    if len(pcm) % SAMPLE_WIDTH_BYTES:
        raise AudioFormatError(f"16-bit PCM needs an even byte count, got {len(pcm)}")
