import io
import unittest
import wave

from vo_creator.audio import pcm_duration_seconds, pcm_to_wav
from vo_creator.errors import AudioFormatError


class AudioTest(unittest.TestCase):
    def test_duration(self) -> None:
        self.assertEqual(pcm_duration_seconds(bytes(96000), 48000), 1.0)  # 48000 samples * 2 bytes
        self.assertEqual(pcm_duration_seconds(bytes(12000), 24000), 0.25)

    def test_wav_wraps_pcm_unchanged(self) -> None:
        pcm = bytes([1, 0, 2, 0, 3, 0])
        with wave.open(io.BytesIO(pcm_to_wav(pcm, 24000))) as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 24000))
            self.assertEqual(wav.readframes(3), pcm)

    def test_invalid_pcm_raises(self) -> None:
        with self.assertRaises(AudioFormatError):
            pcm_to_wav(bytes(3), 24000)
        with self.assertRaises(AudioFormatError):
            pcm_duration_seconds(bytes(2), 0)


if __name__ == "__main__":
    unittest.main()
