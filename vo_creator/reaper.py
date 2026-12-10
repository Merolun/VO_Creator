"""Writing a REAPER project (.rpp text) from a template and generated files. Owner: ticket #5."""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PureWindowsPath

from vo_creator.errors import TemplateError

ITEM_GAP_SECONDS = 2.0
RENDER_PATTERN = "$region"
SECTION_TRACK_FORMAT = "****{group}*****"
PROJECT_TAG = "<REAPER_PROJECT"
_TRACK_TAG = "<TRACK"
_EXTENSIONS_TAG = "<EXTENSIONS"
_TRACK_BODY = (
    "PEAKCOL 16576", "VOLPAN 1 0 -1 -1 1", "MUTESOLO 0 0 0", "ISBUS 0 0", "NCHAN 2", "FX 1",
)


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
    if not template_text.startswith(PROJECT_TAG):
        raise TemplateError("The template does not start with <REAPER_PROJECT")
    if any(item.duration_seconds <= 0 for item in items):
        raise ValueError("Item durations must be positive")
    newline = "\r\n" if "\r\n" in template_text else "\n"
    kept, index = _strip_tracks(template_text.splitlines())
    placed = _place_items(items)
    new_lines = _region_lines(placed, guid_factory) + _track_lines(placed, guid_factory)
    kept[index:index] = new_lines
    kept = _set_render(kept, render_folder)
    trailing = newline if template_text.endswith(("\n", "\r")) else ""
    return newline.join(kept) + trailing


def _quote(value: str) -> str:
    """Quote a value the way REAPER does: only when empty or containing blanks or quotes."""
    if value and not any(c in value for c in ' "\t'):
        return value
    return '"' + value.replace('"', "'") + '"'


def _number(value: float) -> str:
    return f"{value:.12g}"


def _strip_tracks(lines: list[str]) -> tuple[list[str], int]:
    """Drop the top-level TRACK blocks; return the other lines and the insertion index."""
    kept: list[str] = []
    depth = 0
    in_track = False
    first_track = extensions = None
    for line in lines:
        text = line.strip()
        was_depth = depth
        depth += text.startswith("<") - (text == ">")
        if in_track:
            in_track = depth > 1
            continue
        if was_depth == 1 and text.startswith(_TRACK_TAG):
            first_track = len(kept) if first_track is None else first_track
            in_track = True
            continue
        if was_depth == 1 and text.startswith(_EXTENSIONS_TAG) and extensions is None:
            extensions = len(kept)
        kept.append(line)
    fallback = len(kept) - 1 if extensions is None else extensions
    return kept, fallback if first_track is None else first_track


def _place_items(items: Sequence[ReaperItem]) -> list[tuple[ReaperItem, float]]:
    """Pair each item with its start: 0 s, then ITEM_GAP_SECONDS after the previous end."""
    placed = []
    start = 0.0
    for item in items:
        placed.append((item, start))
        start += item.duration_seconds + ITEM_GAP_SECONDS
    return placed


def _track_lines(placed: list[tuple[ReaperItem, float]], guid_factory: Callable[[], str]) -> list[str]:
    """Section tracks and prefix tracks (with their items) in order of first appearance."""
    groups: dict[str, dict[str, list[tuple[ReaperItem, float]]]] = {}
    for item, start in placed:
        groups.setdefault(item.group, {}).setdefault(item.track_name, []).append((item, start))
    lines: list[str] = []
    for group, tracks in groups.items():
        if group:
            lines += _track_block(SECTION_TRACK_FORMAT.format(group=group.upper()), [], guid_factory)
        for name, track_items in tracks.items():
            lines += _track_block(name, track_items, guid_factory)
    return lines


def _track_block(name: str, items: list[tuple[ReaperItem, float]], guid_factory: Callable[[], str]) -> list[str]:
    guid = guid_factory()
    lines = [f"  <TRACK {guid}", f"    NAME {_quote(name)}"]
    lines += [f"    {setting}" for setting in _TRACK_BODY]
    lines += [f"    TRACKID {guid}", "    MAINSEND 1 0"]
    for item, start in items:
        lines += _item_lines(item, start, guid_factory)
    return lines + ["  >"]


def _item_lines(item: ReaperItem, start: float, guid_factory: Callable[[], str]) -> list[str]:
    return [
        "    <ITEM",
        f"      POSITION {_number(start)}",
        "      SNAPOFFS 0",
        f"      LENGTH {_number(item.duration_seconds)}",
        "      LOOP 0",
        "      MUTE 0",
        "      SEL 0",
        f"      IGUID {guid_factory()}",
        f"      NAME {_quote(item.wav_path.name)}",
        f"      GUID {guid_factory()}",
        "      <SOURCE WAVE",
        f'        FILE "{item.wav_path}"',
        "      >",
        "    >",
    ]


def _region_lines(placed: list[tuple[ReaperItem, float]], guid_factory: Callable[[], str]) -> list[str]:
    """Each region is a start MARKER carrying the name and an end MARKER with the same id and no name."""
    lines = []
    for number, (item, start) in enumerate(placed, start=1):
        guid = guid_factory()
        end = start + item.duration_seconds
        lines.append(f"  MARKER {number} {_number(start)} {_quote(item.file_name)} 1 0 1 R {guid} 0")
        lines.append(f'  MARKER {number} {_number(end)} "" 1 0 1 R {guid} 0')
    return lines


def _set_render(lines: list[str], render_folder: PureWindowsPath | None) -> list[str]:
    """Replace or add the RENDER_PATTERN and RENDER_FILE settings (after the header line)."""
    settings = {"RENDER_PATTERN": RENDER_PATTERN}
    if render_folder is not None:
        settings["RENDER_FILE"] = _quote(str(render_folder))
    for key, value in settings.items():
        new_line = f"  {key} {value}"
        index = next((i for i, line in enumerate(lines) if line.strip().startswith(key + " ")), None)
        if index is None:
            lines.insert(1, new_line)
        else:
            lines[index] = new_line
    return lines
