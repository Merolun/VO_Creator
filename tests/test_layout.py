import unittest
from datetime import datetime
from pathlib import Path

from vo_creator.layout import run_paths


class LayoutTest(unittest.TestCase):
    def test_run_paths(self) -> None:
        paths = run_paths(Path("C:/Out"), "Demo", "Testchar", datetime(2026, 3, 7, 9, 5, 42))
        folder = Path("C:/Out/Testchar/Demo_Testchar_2026-03-07_0905")
        self.assertEqual(paths.folder, folder)
        self.assertEqual(paths.project_file, folder / "Demo_Testchar_2026-03-07_0905.rpp")
        self.assertEqual(paths.audio_folder, folder / "Audio")

    def test_empty_prefix_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            run_paths(Path("C:/Out"), "", "Testchar", datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
