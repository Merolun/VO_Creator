"""Writing a REAPER project (.rpp text) from a template and generated files. Owner: ticket #5."""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PureWindowsPath

ITEM_GAP_SECONDS = 2.0
RENDER_PATTERN = "$region"
SECTION_TRACK_FORMAT = "****{group}*****"


@dataclass(frozen=True)
class ReaperItem:
    """One generated file to place in the project.

    Attributes:
        file_name: File name without extension; also the region name, e.g. "Vo_Ally_Testchar_Dialog_Anger_01".
        track_name: Track receiving the item: `VoEntry.track_prefix`.
        group: `VoEntry.group`; drives the section tracks.
        wav_path: Media path written as is in the item source, relative to the
            project folder (e.g. `Audio\\x.wav`) or absolute.
        duration_seconds: Item length (WAV duration), > 0.
    """

    file_name: str
    track_name: str
    group: str
    wav_path: PureWindowsPath
    duration_seconds: float


def new_guid() -> str:
    """Return a new REAPER GUID such as "{8DE98AB6-7BF0-4B23-A458-755B0C4646F7}"."""
    return "{" + str(uuid.uuid4()).upper() + "}"


def build_project(
    template_text: str,
    items: Sequence[ReaperItem],
    render_folder: PureWindowsPath | None,
    guid_factory: Callable[[], str] = new_guid,
) -> str:
    """Return the text of a project made from a template and the given items. Pure function.

    - Everything outside the `<TRACK` blocks is kept (header, master FX chain,
      settings); all template tracks are removed and replaced, at the place of the
      first template track (or before `<EXTENSIONS` / the final `>` if none).
    - Tracks: for each group in order of first appearance, a section track named
      `SECTION_TRACK_FORMAT` with the group in upper case ("Dialog" -> "****DIALOG*****"),
      then the tracks of that group in order of first appearance. Items with an
      empty group get no section track. Only tracks receiving an item are created.
    - Items: in the given order, the first at 0 s, each next one starting
      `ITEM_GAP_SECONDS` after the end of the previous one, whatever the track.
    - One region per item, with the item bounds, named `file_name`.
    - `RENDER_PATTERN` is set to `$region` and `RENDER_FILE` to `render_folder`
      (lines added to the header if missing); `render_folder` None keeps the
      template's `RENDER_FILE`.
    - Every track and item gets fresh GUIDs from `guid_factory`.

    Args:
        template_text: Content of the .rpp template.
        items: Items in spreadsheet order.
        render_folder: The character's Originals folder (render destination), or None.
        guid_factory: GUID source; injected for deterministic tests.

    Raises:
        TemplateError: The text does not start with `<REAPER_PROJECT`.
        ValueError: An item has a non-positive duration.
    """
    raise NotImplementedError
