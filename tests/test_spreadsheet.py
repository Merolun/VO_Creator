import os
import tempfile
import unittest
from pathlib import Path

from tests.fixture_files import (
    SHEET_BAD_VARIATION,
    SHEET_CHAR_SCHEME,
    SHEET_LATE_HEADER,
    SHEET_MISSING_LITERAL,
    SHEET_NO_HEADER,
    SHEET_VO_SCHEME,
    build_test_workbook,
)
from vo_creator.errors import (
    HeaderRowNotFoundError,
    InvalidVariationError,
    MissingColumnError,
    SheetNotFoundError,
    SpreadsheetError,
)
from vo_creator.spreadsheet import list_sheets, read_sheet

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_DIR = Path(os.environ.get("VO_CREATOR_EXAMPLE_DIR", REPO_ROOT / "Source Exemple"))
EXPECTED_EXAMPLE_FILES = 282
EXPECTED_EXAMPLE_PREFIXES = 93


class SpreadsheetTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workbook = build_test_workbook(Path(folder.name))

    def names(self, sheet: str) -> list[str]:
        return [entry.file_name for entry in read_sheet(self.workbook, sheet).entries]

    def test_list_sheets_keeps_workbook_order(self) -> None:
        self.assertEqual(list_sheets(self.workbook)[:3], (SHEET_VO_SCHEME, SHEET_CHAR_SCHEME, SHEET_LATE_HEADER))

    def test_vo_scheme_filters_sections_and_expands_variations(self) -> None:
        self.assertEqual(
            self.names(SHEET_VO_SCHEME),
            [
                "Vo_Ally_Testchar_Dialog_Greeting_01",
                "Vo_Ally_Testchar_Dialog_Greeting_02",
                "Vo_Ally_Testchar_Dialog_Greeting_03",
                "Vo_Ally_Testchar_Dialog_Anger_01",
                "Vo_Ally_Testchar_Combat_Attack_01",
                "Vo_Ally_Testchar_Combat_Attack_02",
                "Vo_Ally_Testchar_Combat_Attack_03",
                "Vo_Ally_Testchar_Reactions_Hurt_01",
                "VO_Enemy_Otherchar_Dialog_Taunt_01",
            ],
        )

    def test_vo_scheme_fields(self) -> None:
        contents = read_sheet(self.workbook, SHEET_VO_SCHEME)
        self.assertEqual(contents.characters, ("Testchar", "Otherchar"))
        second, third, anger, attack_3 = (contents.entries[i] for i in (1, 2, 3, 6))
        self.assertEqual((second.revised, second.literal, second.mood, second.row_number), ("Hey, you!", "Hi.", "friendly", 9))
        self.assertEqual(third.suggested, "Good day.\nWell met.")
        self.assertEqual(anger.literal, "Don’t…")
        self.assertEqual(anger.mood, "[angry, restrained]")
        self.assertEqual(
            (attack_3.track_prefix, attack_3.variation, attack_3.group, attack_3.row_number),
            ("Vo_Ally_Testchar_Combat_Attack_", 3, "Combat", 15),
        )

    def test_char_scheme_uses_group_and_subgroup(self) -> None:
        contents = read_sheet(self.workbook, SHEET_CHAR_SCHEME)
        self.assertEqual(contents.characters, ("BEAST_TYPE1", "BEAST_TYPE2"))
        self.assertEqual(
            [(e.file_name, e.character, e.intensity, e.mood) for e in contents.entries],
            [
                ("VO_CHAR_ONO_HUMANOID_BEAST_T1_HURT_01", "BEAST_TYPE1", "5", "Pain"),
                ("VO_CHAR_ONO_HUMANOID_BEAST_T1_HURT_02", "BEAST_TYPE1", "5", "Pain"),
                ("VO_CHAR_ONO_HUMANOID_BEAST_T2_HURT_01", "BEAST_TYPE2", "3", "Pain"),
                ("VO_CHAR_ONO_HUMANOID_BEAST_T2_HURT_02", "BEAST_TYPE2", "3", "Pain"),
                ("VO_CHAR_ONO_HUMANOID_BEAST_T1_ATK_01", "BEAST_TYPE1", "very", "Angry"),
            ],
        )
        self.assertEqual(contents.entries[0].track_prefix, "VO_CHAR_ONO_HUMANOID_BEAST_T1_HURT_")
        self.assertEqual(contents.entries[0].revised, "")

    def test_late_header_and_direction_alias(self) -> None:
        (entry,) = read_sheet(self.workbook, SHEET_LATE_HEADER).entries
        self.assertEqual(
            (entry.file_name, entry.character, entry.mood, entry.literal, entry.row_number),
            ("Vo_Npc_Demochar_Dialog_Hello_01", "Demochar", "Happy but hesitant", "Well, hello.", 10),
        )

    def test_errors(self) -> None:
        with self.assertRaises(SheetNotFoundError) as caught:
            read_sheet(self.workbook, "Nope")
        self.assertEqual(caught.exception.sheet_name, "Nope")
        with self.assertRaises(HeaderRowNotFoundError):
            read_sheet(self.workbook, SHEET_NO_HEADER)
        with self.assertRaises(MissingColumnError) as missing:
            read_sheet(self.workbook, SHEET_MISSING_LITERAL)
        self.assertEqual(missing.exception.column, "LITERAL UTTERANCE")
        with self.assertRaises(InvalidVariationError) as invalid:
            read_sheet(self.workbook, SHEET_BAD_VARIATION)
        self.assertEqual((invalid.exception.row_number, invalid.exception.value), (2, "abc"))

    def test_unreadable_file(self) -> None:
        missing = self.workbook.with_name("missing.xlsx")
        not_xlsx = self.workbook.with_name("broken.xlsx")
        not_xlsx.write_text("not a workbook", encoding="utf-8")
        for path in (missing, not_xlsx):
            with self.assertRaises(SpreadsheetError):
                list_sheets(path)
            with self.assertRaises(SpreadsheetError):
                read_sheet(path, "x")


@unittest.skipUnless(EXAMPLE_DIR.is_dir() and any(EXAMPLE_DIR.glob("*.xlsx")), "example spreadsheet folder not available")
class ExampleSpreadsheetTest(unittest.TestCase):
    def test_example_sheet_has_expected_files_and_prefixes(self) -> None:
        workbook = next(EXAMPLE_DIR.glob("*.xlsx"))
        sizes = {}
        for sheet in list_sheets(workbook):
            try:
                entries = read_sheet(workbook, sheet).entries
            except SpreadsheetError:
                continue  # sheets that are not VO sheets
            sizes[sheet] = (len(entries), len({e.track_prefix for e in entries}))
        self.assertIn((EXPECTED_EXAMPLE_FILES, EXPECTED_EXAMPLE_PREFIXES), sizes.values())


if __name__ == "__main__":
    unittest.main()
