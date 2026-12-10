import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from vo_creator.errors import RetryableNetworkError
from vo_creator.http_transport import HttpRequest, UrllibTransport

TIMEOUT_SECONDS = 5.0


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        status = 401 if self.path == "/denied" else 200
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body + self.headers["xi-api-key"].encode())

    def log_message(self, *args: object) -> None:
        pass


class UrllibTransportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def test_success_and_error_statuses_are_returned(self) -> None:
        transport = UrllibTransport()
        for path, status in (("/ok", 200), ("/denied", 401)):
            with self.subTest(path=path):
                request = HttpRequest("POST", self.base + path, {"xi-api-key": "k"}, b"body-")
                response = transport.send(request, TIMEOUT_SECONDS)
                self.assertEqual((response.status, response.body), (status, b"body-k"))

    def test_connection_failure_is_retryable(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            closed_port = probe.getsockname()[1]
        with self.assertRaises(RetryableNetworkError):
            UrllibTransport().send(HttpRequest("GET", f"http://127.0.0.1:{closed_port}/"), TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
