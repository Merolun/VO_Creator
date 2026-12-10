"""Data types shared between the spreadsheet reader, the prompt builder, the config and the pipeline."""

from dataclasses import dataclass

INTENSITY_SCALES = (5, 10)
"""Allowed values of `PromptSettings.intensity_scale` (scale 1-5 or 1-10)."""


@dataclass(frozen=True)
class VoEntry:
    """One expected sound file, after expansion of the variations.

    Text fields hold the cell content stripped of surrounding whitespace, with
    typographic characters (’, …) untouched, and "" when the cell or the column
    is absent. Numeric cells are converted with `str()` ("5", not "5.0" for
    integral values).

    Attributes:
        file_name: Final file name without extension, e.g. "Vo_Ally_Testchar_Dialog_Anger_01".
        track_prefix: File name without its final variation number, e.g. "Vo_Ally_Testchar_Dialog_Anger_".
        group: `GROUP` cell, e.g. "Dialog"; "" when empty.
        character: Deduced character name, e.g. "Testchar" or "BEAST_TYPE1".
        revised: `REVISED` cell.
        suggested: `SUGGESTED UTTERANCE(S)` cell (may hold several proposals, one per line).
        literal: `LITERAL UTTERANCE` cell.
        mood: Mood cell (`MOOD / DIRECTION`, `MOOD` or `DIRECTION`), as written.
        intensity: `Mood Intensity` cell, as written ("5", "very", or "").
        variation: 1-based variation number taken from the final `_NN` suffix.
        row_number: 1-based spreadsheet row the entry comes from, for error messages.
    """

    file_name: str
    track_prefix: str
    group: str
    character: str
    revised: str
    suggested: str
    literal: str
    mood: str
    intensity: str
    variation: int
    row_number: int


@dataclass(frozen=True)
class SheetContents:
    """Result of reading one sheet.

    Attributes:
        entries: Expected files in spreadsheet order.
        characters: Distinct `VoEntry.character` values, in order of first appearance.
    """

    entries: tuple[VoEntry, ...]
    characters: tuple[str, ...]


@dataclass(frozen=True)
class OnomatopoeiaRule:
    """Placeholder sounds used for entries without text whose name contains a keyword.

    Attributes:
        keywords: Keywords matched case-insensitively against the `_`-separated
            tokens of the file name, e.g. ("Hit", "Hurt").
        sounds: Sounds picked in turn by variation number, e.g. ("Ugh!", "Agh!").
    """

    keywords: tuple[str, ...]
    sounds: tuple[str, ...]


@dataclass(frozen=True)
class PromptSettings:
    """User settings that drive prompt building.

    Attributes:
        intensity_scale: 5 or 10 (see `INTENSITY_SCALES`).
        onomatopoeia: Rules tried in order; the first rule with a matching keyword wins.
        default_onomatopoeia: Sounds used when no rule matches.
    """

    intensity_scale: int
    onomatopoeia: tuple[OnomatopoeiaRule, ...]
    default_onomatopoeia: tuple[str, ...]


@dataclass(frozen=True)
class PromptResult:
    """Text to send to ElevenLabs for one entry.

    Attributes:
        text: Final text, e.g. "[extremely angry] No!".
        needs_review: True when the text is an onomatopoeia placeholder (entry without text).
    """

    text: str
    needs_review: bool
