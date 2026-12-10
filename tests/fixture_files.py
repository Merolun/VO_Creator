"""Synthetic test fixtures: a small VO workbook (built with openpyxl) and a minimal REAPER template.

No real project data: characters, lines and paths are invented.

Sheets of the workbook built by `build_test_workbook`:
- SHEET_VO_SCHEME ("Testchar"): explanation rows 1-4, header row 6 with
  `MOOD / DIRECTION`, `REVISED`, `CONTEXT`, `SOUND  NOTES` (double space),
  `STATUS:APPROVED`; section title rows; one unsuffixed name with VARIATIONS 3;
  an upper-case `VO_` name for a second character (Otherchar); typographic text.
- SHEET_CHAR_SCHEME ("Creatures"): `VO_CHAR_...` names without suffix,
  characters from GROUP + SUBGROUP #1, `MOOD` and `Mood Intensity` columns,
  VARIATIONS stored as text ("2") and as a number (2), no `REVISED` column.
- SHEET_LATE_HEADER ("Direction"): header row 9, columns in another order,
  `DIRECTION` alias, an explanation cell that mentions SOUND FILE REFERENCE
  without being equal to it, free-text mood.
- SHEET_BAD_VARIATION, SHEET_NO_HEADER, SHEET_MISSING_LITERAL: error cases.
"""

from pathlib import Path

import openpyxl

FIXTURES_DIR = Path(__file__).parent / "fixtures"
TEMPLATE_PATH = FIXTURES_DIR / "template.rpp"
WORKBOOK_NAME = "demo_vo.xlsx"

SHEET_VO_SCHEME = "Testchar"
SHEET_CHAR_SCHEME = "Creatures"
SHEET_LATE_HEADER = "Direction"
SHEET_BAD_VARIATION = "Bad_Variation"
SHEET_NO_HEADER = "No_Header"
SHEET_MISSING_LITERAL = "Missing_Literal"

_EXPLANATIONS = [
    [None, None, None, None, None, "Optional title"],
    ["Columns with green fields are expected to be filled."],
    ["Columns with blue fields can be removed."],
    ["Row 5 is used to set default values."],
    [],
]

_VO_SCHEME_HEADER = [
    "SOUND FILE REFERENCE", "GROUP", "SUBGROUP #1", "SUBGROUP #2", "SOUND  NOTES", "LINE TYPE",
    "LINE SUB TYPE", "CONTEXT", "LITERAL UTTERANCE", "REVISED", "SUGGESTED UTTERANCE(S)",
    "VARIATIONS", "MOOD / DIRECTION", "STATUS:APPROVED",
]
# Columns:          name, group, sub1, sub2, notes, type, subtype, context, literal, revised, suggested, variations, mood, status
_VO_SCHEME_ROWS = [
    ["Dialog - Greeting", None, None, None, None, None, None, "A short hello.", None, None, None, None, None, None],
    ["Vo_Ally_Testchar_Dialog_Greeting_01", "Dialog", None, None, None, None, None, None, "Hello there.", None, None, None, "[cheerful]", None],
    ["Vo_Ally_Testchar_Dialog_Greeting_02", "Dialog", None, None, None, None, None, None, "Hi.", "Hey, you!", None, None, "friendly", "Approved"],
    ["Vo_Ally_Testchar_Dialog_Greeting_03", "Dialog", None, None, None, None, None, None, "Morning.", None, "Good day.\nWell met.", None, None, None],
    ["Dialog - Anger", None, None, None, None, None, None, None, None, None, None, None, None, None],
    ["Vo_Ally_Testchar_Dialog_Anger_01", "Dialog", None, None, None, None, None, None, "Don’t…", None, None, None, "[angry, restrained]", None],
    [],
    ["Combat - Attack", None, None, None, None, None, None, None, None, None, None, None, None, None],
    ["Vo_Ally_Testchar_Combat_Attack", "Combat", None, None, None, None, None, None, None, None, None, 3, "[fierce]", None],
    ["Reactions - Hurt", None, None, None, None, None, None, None, None, None, None, None, None, None],
    ["Vo_Ally_Testchar_Reactions_Hurt_01", "Reactions", None, None, None, None, None, None, None, None, None, None, None, None],
    ["VO_Enemy_Otherchar_Dialog_Taunt_01", "Dialog", None, None, None, None, None, None, "Is that all?", None, None, None, "[mocking]", None],
]

_CHAR_SCHEME_HEADER = [
    "SOUND FILE REFERENCE", "GROUP", "SUBGROUP #1", "SUBGROUP #2", "SOUND  NOTES", "LINE TYPE",
    "LINE SUB TYPE", "LITERAL UTTERANCE", "SUGGESTED UTTERANCE(S)", "VARIATIONS", "MOOD",
    "Mood Intensity", "STATUS",
]
# Columns:          name, group, sub1, sub2, notes, type, subtype, literal, suggested, variations, mood, intensity, status
_CHAR_SCHEME_ROWS = [
    [" BEAST HURT", None, None, None, None, None, None, None, None, None, None, None, None],
    ["VO_CHAR_ONO_HUMANOID_BEAST_T1_HURT", "BEAST", "TYPE1", "HURT", "Short pain sound", "In-Game", "ONO", None, None, "2", "Pain", "5", "Ready"],
    ["VO_CHAR_ONO_HUMANOID_BEAST_T2_HURT", "BEAST", "TYPE2", "HURT", "Short pain sound", "In-Game", "ONO", None, None, 2, "Pain", 3, "Ready"],
    ["BEAST ATTACK", None, None, None, None, None, None, None, None, None, None, None, None],
    ["VO_CHAR_ONO_HUMANOID_BEAST_T1_ATK", "BEAST", "TYPE1", "ATTACK", "Short attack sound", "In-Game", "ONO", None, None, "1", "Angry", "very", "Ready"],
]

_LATE_HEADER_SHEET = [
    ["Header row is the one whose cell is SOUND FILE REFERENCE (see below)."],
    [], [], [], [], [], [], [],
    ["GROUP", "SOUND FILE REFERENCE", "DIRECTION", "LITERAL UTTERANCE", "VARIATIONS", "Mood Intensity"],
    ["Dialog", "Vo_Npc_Demochar_Dialog_Hello_01", "Happy but hesitant", "Well, hello.", None, None],
]

_MINIMAL_HEADER = ["SOUND FILE REFERENCE", "GROUP", "LITERAL UTTERANCE", "VARIATIONS", "MOOD"]
_BAD_VARIATION_SHEET = [_MINIMAL_HEADER, ["Vo_Ally_Testchar_Dialog_Bad", "Dialog", "Oops.", "abc", None]]
_NO_HEADER_SHEET = [["Some notes"], ["Vo_Ally_Testchar_Dialog_Lost_01", "Dialog", "Lost."]]
_MISSING_LITERAL_SHEET = [["SOUND FILE REFERENCE", "GROUP", "MOOD"], ["Vo_Ally_Testchar_Dialog_X_01", "Dialog", "calm"]]


def build_test_workbook(folder: Path) -> Path:
    """Write the synthetic workbook into `folder` and return its path."""
    sheets = {
        SHEET_VO_SCHEME: _EXPLANATIONS + [_VO_SCHEME_HEADER] + _VO_SCHEME_ROWS,
        SHEET_CHAR_SCHEME: _EXPLANATIONS[:4] + [[None] * 5 + ["In-Game", "VO"]] + [_CHAR_SCHEME_HEADER] + _CHAR_SCHEME_ROWS,
        SHEET_LATE_HEADER: _LATE_HEADER_SHEET,
        SHEET_BAD_VARIATION: _BAD_VARIATION_SHEET,
        SHEET_NO_HEADER: _NO_HEADER_SHEET,
        SHEET_MISSING_LITERAL: _MISSING_LITERAL_SHEET,
    }
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets.items():
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
    path = folder / WORKBOOK_NAME
    workbook.save(path)
    return path
