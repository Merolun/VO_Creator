import contextlib
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from vo_creator.errors import AuthenticationError
from vo_creator.fake_elevenlabs import FakeElevenLabs
from vo_creator.ui import FAKE_CLIENT_ENV_VAR, App, BackgroundRunner, make_clients


class WindowTest(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available")
        self.addCleanup(self._destroy_root)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def _destroy_root(self) -> None:
        with contextlib.suppress(tk.TclError):  # already closed by the test
            self.root.destroy()

    def test_window_starts_and_closes(self) -> None:
        app = App(self.root, self.folder / "config.json", env={})
        self.root.update()
        app._close()
        self.assertTrue((self.folder / "config.json").is_file())

    def test_api_key_is_prefilled_from_environment_but_never_saved(self) -> None:
        app = App(self.root, self.folder / "config.json", env={"ELEVENLABS_API_KEY": "secret-key"})
        self.root.update()
        app._save()
        self.assertEqual(app._vars["api_key"].get(), "secret-key")
        self.assertNotIn("secret-key", (self.folder / "config.json").read_text(encoding="utf-8"))

    def test_runner_delivers_events_and_result_in_tk_thread(self) -> None:
        runner = BackgroundRunner(self.root)
        received: list[object] = []
        runner.submit(lambda emit: (emit("step"), "result")[1], received.append, received.append, received.append)
        for _ in range(100):
            self.root.update()
            if len(received) == 2:
                break
            self.root.after(10)
        self.assertEqual(received, ["step", "result"])

    def test_runner_reports_errors(self) -> None:
        runner = BackgroundRunner(self.root)
        received: list[object] = []

        def fail(_emit: object) -> None:
            raise ValueError("boom")

        runner.submit(fail, received.append, received.append, received.append)
        for _ in range(100):
            self.root.update()
            if received:
                break
            self.root.after(10)
        self.assertIsInstance(received[0], ValueError)


class ClientFactoryTest(unittest.TestCase):
    def test_dev_flag_selects_fake_client(self) -> None:
        synthesizer, designer, account = make_clients("", {FAKE_CLIENT_ENV_VAR: "1"})
        self.assertIs(account, designer)
        self.assertIsInstance(synthesizer, FakeElevenLabs)
        self.assertIs(synthesizer, designer)

    def test_api_key_with_line_breaks_is_rejected(self) -> None:
        with self.assertRaises(AuthenticationError):
            make_clients('File "x.py", line 1\nRuntimeError', {})


if __name__ == "__main__":
    unittest.main()
