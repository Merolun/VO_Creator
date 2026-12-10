"""Reading a VO spreadsheet (.xlsx) into expected sound files. Owner: ticket #3."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from vo_creator.errors import (
    HeaderRowNotFoundError,
    InvalidVariationError,
    MissingColumnError,
    SheetNotFoundError,
    SpreadsheetError,
)
from vo_creator.models import SheetContents, VoEntry

_HEADER_KEY = "SOUND FILE REFERENCE"
_FILE_PREFIX = "vo_"
_CHAR_SCHEME_TOKEN = "char"
_NUMBER_SUFFIX = re.compile(r"_(\d+)$")
_MOOD_ALIASES = ("MOOD / DIRECTION", "MOOD", "DIRECTION")
_MANDATORY = (_HEADER_KEY, "GROUP", "LITERAL UTTERANCE")
_OPTIONAL = ("SUBGROUP #1", "REVISED", "SUGGESTED UTTERANCE(S)", "VARIATIONS", "MOOD INTENSITY")
_MIN_VARIATION_DIGITS = 2
_ROLE_CHARACTER_TOKENS = 3  # Vo_<Role>_<Character>


@contextmanager
def _open_workbook(workbook_path: Path) -> Iterator[openpyxl.Workbook]:
    try:
        workbook = openpyxl.load_workbook(workbook_path, read_only=True)
    except (OSError, BadZipFile, InvalidFileException, KeyError) as error:
        raise SpreadsheetError(f"Cannot read workbook {str(workbook_path)!r}: {error}") from error
    try:
        yield workbook
    finally:
        workbook.close()


def list_sheets(workbook_path: Path) -> tuple[str, ...]:
    """Return the sheet names of a workbook, in workbook order.

    Args:
        workbook_path: Path of the .xlsx file.

    Raises:
        SpreadsheetError: The file is missing or is not a readable .xlsx workbook.
    """
    with _open_workbook(workbook_path) as workbook:
        return tuple(workbook.sheetnames)


def read_sheet(workbook_path: Path, sheet_name: str) -> SheetContents:
    """Read one sheet and return its expected sound files and characters.

    Rules:
    - The header row is the first row with a cell equal to `SOUND FILE REFERENCE`.
      Header matching ignores case and collapses inner whitespace ("SOUND  NOTES").
    - Mandatory columns: `SOUND FILE REFERENCE`, `GROUP`, `LITERAL UTTERANCE`.
      Optional (empty values when absent): `SUBGROUP #1`, `REVISED`,
      `SUGGESTED UTTERANCE(S)`, `VARIATIONS`, mood (`MOOD / DIRECTION`, `MOOD` or
      `DIRECTION`), intensity (`Mood Intensity`). `STATUS*` and other columns are ignored.
    - Only rows whose name starts with `Vo_` (any case) are files; section title
      rows ("Dialog - Anger") and empty rows are skipped.
    - A name ending in `_<digits>` is taken as is (its number is the variation).
      Otherwise `VARIATIONS = N` yields `<name>_01` .. `<name>_N` (two digits
      minimum); an empty `VARIATIONS` means 1.
    - The track prefix is the file name without its final number (ends with `_`).
    - Character: for names `Vo_<Role>_<Character>_...` the third token
      ("Vo_Ally_Testchar_Dialog_Anger_01" -> "Testchar"); for names starting
      with `Vo_Char_` (any case), `<GROUP>_<SUBGROUP #1>`
      ("VO_CHAR_ONO_HUMANOID_BEAST_T1_HURT", GROUP "BEAST", SUBGROUP "TYPE1" -> "BEAST_TYPE1").

    Args:
        workbook_path: Path of the .xlsx file.
        sheet_name: Exact sheet name, as returned by `list_sheets`.

    Returns:
        The entries in spreadsheet order and the characters in order of first appearance.

    Raises:
        SpreadsheetError: The file is missing or unreadable.
        SheetNotFoundError: No sheet has this name.
        HeaderRowNotFoundError: No `SOUND FILE REFERENCE` header row.
        MissingColumnError: A mandatory column is absent.
        InvalidVariationError: `VARIATIONS` is not a positive integer on an unsuffixed file row.
    """
    with _open_workbook(workbook_path) as workbook:
        if sheet_name not in workbook.sheetnames:
            raise SheetNotFoundError(sheet_name, tuple(workbook.sheetnames))
        rows = [tuple(row) for row in workbook[sheet_name].iter_rows(values_only=True)]
    return _parse_rows(sheet_name, rows)


def _parse_rows(sheet_name: str, rows: list[tuple]) -> SheetContents:
    header_index = next((i for i, row in enumerate(rows) if _HEADER_KEY in map(_normalize, row)), None)
    if header_index is None:
        raise HeaderRowNotFoundError(sheet_name)
    columns = _locate_columns(sheet_name, rows[header_index])
    entries: list[VoEntry] = []
    for index in range(header_index + 1, len(rows)):
        entries.extend(_entries_of_row(rows[index], index + 1, columns))
    characters = tuple(dict.fromkeys(entry.character for entry in entries))
    return SheetContents(tuple(entries), characters)


def _normalize(value: object) -> str:
    return " ".join(str(value).split()).upper() if isinstance(value, str) else ""


def _locate_columns(sheet_name: str, header: tuple) -> dict[str, int]:
    positions: dict[str, int] = {}
    for position, cell in enumerate(header):
        positions.setdefault(_normalize(cell), position)  # first column wins on duplicates
    for column in _MANDATORY:
        if column not in positions:
            raise MissingColumnError(sheet_name, column)
    columns = {key: positions[key] for key in _MANDATORY + _OPTIONAL if key in positions}
    mood = next((alias for alias in _MOOD_ALIASES if alias in positions), None)
    if mood is not None:
        columns["MOOD"] = positions[mood]
    return columns


def _text(row: tuple, columns: dict[str, int], key: str) -> str:
    position = columns.get(key)
    value = row[position] if position is not None and position < len(row) else None
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _entries_of_row(row: tuple, row_number: int, columns: dict[str, int]) -> list[VoEntry]:
    name = _text(row, columns, _HEADER_KEY)
    if not name.lower().startswith(_FILE_PREFIX):
        return []
    group = _text(row, columns, "GROUP")
    character = _character_of(name, group, _text(row, columns, "SUBGROUP #1"))
    fields = dict(
        group=group,
        character=character,
        revised=_text(row, columns, "REVISED"),
        suggested=_text(row, columns, "SUGGESTED UTTERANCE(S)"),
        literal=_text(row, columns, "LITERAL UTTERANCE"),
        mood=_text(row, columns, "MOOD"),
        intensity=_text(row, columns, "MOOD INTENSITY"),
        row_number=row_number,
    )
    return [
        VoEntry(file_name=file_name, track_prefix=_NUMBER_SUFFIX.sub("_", file_name), variation=variation, **fields)
        for file_name, variation in _expand_variations(name, _text(row, columns, "VARIATIONS"), row_number)
    ]


def _expand_variations(name: str, variations: str, row_number: int) -> list[tuple[str, int]]:
    suffix = _NUMBER_SUFFIX.search(name)
    if suffix:
        return [(name, int(suffix.group(1)))]
    count = _parse_variation_count(variations, row_number)
    return [(f"{name}_{n:0{_MIN_VARIATION_DIGITS}d}", n) for n in range(1, count + 1)]


def _parse_variation_count(variations: str, row_number: int) -> int:
    if not variations:
        return 1
    if not variations.isdecimal() or int(variations) < 1:
        raise InvalidVariationError(row_number, variations)
    return int(variations)


def _character_of(name: str, group: str, subgroup: str) -> str:
    tokens = name.split("_")
    if len(tokens) >= _ROLE_CHARACTER_TOKENS and tokens[1].lower() != _CHAR_SCHEME_TOKEN:
        return tokens[2]
    return "_".join(part for part in (group, subgroup) if part)
