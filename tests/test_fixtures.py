import tempfile
import unittest
from pathlib import Path

import openpyxl

from tests.fixture_files import SHEET_LATE_HEADER, SHEET_VO_SCHEME, TEMPLATE_PATH, build_test_workbook


class FixturesTest(unittest.TestCase):
    def test_workbook_layout(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            workbook = openpyxl.load_workbook(build_test_workbook(Path(folder)), read_only=True)
            try:
                self.assertEqual(workbook[SHEET_VO_SCHEME].cell(6, 1).value, "SOUND FILE REFERENCE")
                self.assertEqual(workbook[SHEET_VO_SCHEME].cell(12, 9).value, "Don’t…")
                self.assertEqual(workbook[SHEET_LATE_HEADER].cell(9, 2).value, "SOUND FILE REFERENCE")
            finally:
                workbook.close()

    def test_template_has_master_fx_tracks_and_render_lines(self) -> None:
        text = TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<REAPER_PROJECT"))
        self.assertIn("<MASTERFXLIST", text)
        self.assertIn("RENDER_PATTERN $track$itemnumber", text)
        self.assertEqual(text.count("<TRACK "), 3)


if __name__ == "__main__":
    unittest.main()
