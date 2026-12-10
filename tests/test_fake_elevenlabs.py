import io
import unittest
import wave

from vo_creator.elevenlabs import OutputFormat
from vo_creator.errors import (
    AuthenticationError,
    ElevenLabsError,
    OutputFormatNotAllowedError,
    QuotaExceededError,
    RetryableNetworkError,
)
from vo_creator.fake_elevenlabs import FakeCall, FakeElevenLabs


class FakeSynthesisTest(unittest.TestCase):
    def test_returns_silent_pcm_of_known_duration(self) -> None:
        result = FakeElevenLabs(duration_seconds=0.5).synthesize("[calm] Hi.", "voice-1", OutputFormat.PCM_48000)
        self.assertEqual(result.sample_rate, 48000)
        self.assertEqual(len(result.pcm), 48000)  # 0.5 s * 48000 Hz * 2 bytes
        self.assertEqual(set(result.pcm), {0})

    def test_records_calls(self) -> None:
        fake = FakeElevenLabs()
        fake.synthesize("A", "v1", OutputFormat.PCM_24000)
        fake.synthesize("B", "v2", OutputFormat.PCM_48000)
        self.assertEqual(fake.calls[0], FakeCall("synthesize", ("A", "v1", OutputFormat.PCM_24000)))
        self.assertEqual(fake.synthesized_texts, ["A", "B"])

    def test_refused_format(self) -> None:
        fake = FakeElevenLabs(refused_formats=frozenset({OutputFormat.PCM_48000}))
        with self.assertRaises(OutputFormatNotAllowedError):
            fake.synthesize("A", "v1", OutputFormat.PCM_48000)
        self.assertEqual(fake.synthesize("A", "v1", OutputFormat.PCM_24000).sample_rate, 24000)

    def test_queued_errors_are_raised_in_order_then_success(self) -> None:
        fake = FakeElevenLabs()
        fake.queue_error(RetryableNetworkError("down"), times=2)
        fake.queue_error(QuotaExceededError("empty"))
        for expected in (RetryableNetworkError, RetryableNetworkError, QuotaExceededError):
            with self.assertRaises(expected):
                fake.synthesize("A", "v1", OutputFormat.PCM_48000)
        fake.synthesize("A", "v1", OutputFormat.PCM_48000)
        self.assertEqual(len(fake.calls), 4)

    def test_every_typed_error_can_be_simulated_per_text(self) -> None:
        errors = (RetryableNetworkError("n"), AuthenticationError("a"), QuotaExceededError("q"),
                  OutputFormatNotAllowedError("f"), ElevenLabsError("other"))
        fake = FakeElevenLabs()
        for index, error in enumerate(errors):
            fake.fail_on_text(f"text {index}", error)
        for index, error in enumerate(errors):
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(type(error)):
                    fake.synthesize(f"text {index}", "v1", OutputFormat.PCM_48000)
                with self.assertRaises(type(error)):  # always, not once
                    fake.synthesize(f"text {index}", "v1", OutputFormat.PCM_48000)
        fake.synthesize("other text", "v1", OutputFormat.PCM_48000)


class FakeVoiceDesignTest(unittest.TestCase):
    def test_design_returns_playable_wav_previews(self) -> None:
        previews = FakeElevenLabs(duration_seconds=0.25).design_voice("Gruff old dwarf")
        self.assertEqual([p.generated_voice_id for p in previews], ["preview-1", "preview-2", "preview-3"])
        with wave.open(io.BytesIO(previews[0].wav_audio)) as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 24000))
            self.assertEqual(wav.getnframes(), 6000)  # 0.25 s * 24000 Hz

    def test_create_voice_numbers_voices_and_records_call(self) -> None:
        fake = FakeElevenLabs()
        self.assertEqual(fake.create_voice("preview-2", "Testchar", "Gruff"), "voice-1")
        self.assertEqual(fake.create_voice("preview-1", "Otherchar", "Soft"), "voice-2")
        self.assertEqual(fake.calls[0], FakeCall("create_voice", ("preview-2", "Testchar", "Gruff")))

    def test_queued_error_applies_to_voice_design(self) -> None:
        fake = FakeElevenLabs()
        fake.queue_error(AuthenticationError("bad key"))
        with self.assertRaises(AuthenticationError):
            fake.design_voice("Gruff")
        fake.queue_error(QuotaExceededError("empty"))
        with self.assertRaises(QuotaExceededError):
            fake.create_voice("preview-1", "Testchar", "Gruff")

    def test_empty_arguments_are_rejected(self) -> None:
        fake = FakeElevenLabs()
        with self.assertRaises(ValueError):
            fake.design_voice("  ")
        with self.assertRaises(ValueError):
            fake.create_voice("preview-1", "", "Gruff")


if __name__ == "__main__":
    unittest.main()
