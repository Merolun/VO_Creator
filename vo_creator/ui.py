"""tkinter user interface (French texts), thin layer over the pipeline and the clients. Owner: ticket #9.

May be split into a `vo_creator/ui/` package by its owner; `main` stays the entry point.
"""


def main() -> None:
    """Open the main window and run the tkinter event loop until it is closed.

    Builds its dependencies itself: config from `config.default_config_path()`,
    API key from the `ELEVENLABS_API_KEY` environment variable or typed in the UI
    (never saved), real ElevenLabs clients over `UrllibTransport`, `datetime.now`
    as clock. Generation runs in a worker thread; progress events are passed to
    the tkinter thread through a queue.
    """
    raise NotImplementedError
