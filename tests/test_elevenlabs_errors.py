import json
import unittest

from vo_creator.elevenlabs import OutputFormat, raise_for_status
from vo_creator.errors import (
    AuthenticationError,
    ElevenLabsError,
    OutputFormatNotAllowedError,
    QuotaExceededError,
    RetryableNetworkError,
)
from vo_creator.http_transport import HttpResponse


def _response(status: int, detail: object = None) -> HttpResponse:
    body = json.dumps({"detail": detail}).encode() if detail is not None else b"oops"
    return HttpResponse(status, {}, body)


class RaiseForStatusTest(unittest.TestCase):
    def test_success_does_not_raise(self) -> None:
        raise_for_status(HttpResponse(200, {}, b"pcm"))

    def test_mapping(self) -> None:
        cases = [
            (_response(401, {"code": "invalid_api_key", "message": "Invalid API key"}), AuthenticationError),
            (_response(403, {"code": "authorization_error", "message": "Forbidden"}), AuthenticationError),
            (_response(402, {"code": "insufficient_credits", "message": "Not enough credits"}), QuotaExceededError),
            (_response(401, {"status": "quota_exceeded", "message": "Quota exceeded"}), QuotaExceededError),
            (_response(400, {"code": "invalid_output_format", "message": "Not supported"}), OutputFormatNotAllowedError),
            (_response(403, {"message": "Your subscription does not allow this output format"}), OutputFormatNotAllowedError),
            (_response(429, {"code": "rate_limit_exceeded", "message": "Wait"}), RetryableNetworkError),
            (_response(409, {"code": "conflict", "message": "Retry"}), RetryableNetworkError),
            (_response(503), RetryableNetworkError),
            (_response(404, {"code": "voice_not_found", "message": "No voice"}), ElevenLabsError),
            (_response(422, [{"loc": ["body", "text"], "msg": "field required"}]), ElevenLabsError),
        ]
        for response, expected in cases:
            with self.subTest(status=response.status, body=response.body):
                with self.assertRaises(expected) as caught:
                    raise_for_status(response)
                self.assertIs(type(caught.exception), expected)
                self.assertEqual(caught.exception.status, response.status)


class OutputFormatTest(unittest.TestCase):
    def test_sample_rates(self) -> None:
        self.assertEqual(OutputFormat.PCM_48000.sample_rate, 48000)
        self.assertEqual(OutputFormat.PCM_24000.sample_rate, 24000)


if __name__ == "__main__":
    unittest.main()
