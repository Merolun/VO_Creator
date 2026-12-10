"""Reading a VO spreadsheet (.xlsx) into expected sound files. Owner: ticket #3."""

from pathlib import Path

from vo_creator.models import SheetContents


def list_sheets(workbook_path: Path) -> tuple[str, ...]:
    """Return the sheet names of a workbook, in workbook order.

    Args:
        workbook_path: Path of the .xlsx file.

    Raises:
        SpreadsheetError: The file is missing or is not a readable .xlsx workbook.
    """
    raise NotImplementedError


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
    raise NotImplementedError
