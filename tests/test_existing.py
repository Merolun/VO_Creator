import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from vo_creator.existing import find_character_folders, find_existing_names
from vo_creator.layout import character_output_folder, run_paths


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()


class FindCharacterFoldersTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "English(US)"
        self.root.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_no_folder_gives_no_candidate(self) -> None:
        (self.root / "Allies" / "Other").mkdir(parents=True)
        self.assertEqual(find_character_folders(self.root, "Testchar"), ())

    def test_missing_root_gives_no_candidate(self) -> None:
        self.assertEqual(find_character_folders(self.root / "absent", "Testchar"), ())

    def test_single_nested_folder_is_found(self) -> None:
        folder = self.root / "Allies" / "Testchar"
        folder.mkdir(parents=True)
        self.assertEqual(find_character_folders(self.root, "Testchar"), (folder,))

    def test_name_match_ignores_case(self) -> None:
        folder = self.root / "Enemies" / "TESTCHAR"
        folder.mkdir(parents=True)
        self.assertEqual(find_character_folders(self.root, "testChar"), (folder,))

    def test_partial_name_does_not_match(self) -> None:
        (self.root / "Allies" / "Testchar2").mkdir(parents=True)
        self.assertEqual(find_character_folders(self.root, "Testchar"), ())

    def test_several_candidates_are_sorted(self) -> None:
        second = self.root / "Npc" / "Testchar"
        first = self.root / "Allies" / "Testchar"
        second.mkdir(parents=True)
        first.mkdir(parents=True)
        self.assertEqual(find_character_folders(self.root, "Testchar"), (first, second))

    def test_files_named_like_character_are_ignored(self) -> None:
        _touch(self.root / "Allies" / "Testchar")
        self.assertEqual(find_character_folders(self.root, "Testchar"), ())

    def test_empty_name_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            find_character_folders(self.root, "")


class FindExistingNamesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.originals = base / "Originals" / "Testchar"
        self.output = character_output_folder(base / "Out", "Testchar")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_nothing_exists_gives_empty_set(self) -> None:
        self.assertEqual(find_existing_names(None, self.output), frozenset())

    def test_originals_audio_files_are_listed_recursively(self) -> None:
        _touch(self.originals / "Vo_Ally_Testchar_Dialog_Anger_01.wav")
        _touch(self.originals / "Sub" / "Vo_Ally_Testchar_Hit_01.OGG")
        self.assertEqual(
            find_existing_names(self.originals, self.output),
            frozenset({"vo_ally_testchar_dialog_anger_01", "vo_ally_testchar_hit_01"}),
        )

    def test_non_audio_files_are_ignored(self) -> None:
        _touch(self.originals / "notes.txt")
        _touch(self.originals / "Vo_Ally_Testchar_Hit_01.wav.bak")
        self.assertEqual(find_existing_names(self.originals, self.output), frozenset())

    def test_every_common_audio_extension_counts(self) -> None:
        for extension in (".wav", ".ogg", ".mp3", ".flac", ".aif", ".aiff", ".m4a"):
            _touch(self.originals / f"Name{extension}")
        self.assertEqual(find_existing_names(self.originals, self.output), frozenset({"name"}))

    def test_missing_character_folder_contributes_nothing(self) -> None:
        self.assertEqual(find_existing_names(self.originals / "absent", self.output), frozenset())

    def test_previous_generation_audio_folders_are_counted(self) -> None:
        previous = run_paths(self.output.parent, "Demo", "Testchar", datetime(2026, 3, 7, 9, 5))
        _touch(previous.audio_folder / "Vo_Ally_Testchar_Hit_02.wav")
        self.assertEqual(find_existing_names(None, self.output), frozenset({"vo_ally_testchar_hit_02"}))

    def test_audio_folder_name_ignores_case(self) -> None:
        _touch(self.output / "Demo_Testchar_2026-03-07_0905" / "audio" / "Vo_Ally_Testchar_Hit_03.mp3")
        self.assertEqual(find_existing_names(None, self.output), frozenset({"vo_ally_testchar_hit_03"}))

    def test_project_file_outside_audio_folder_is_not_a_name(self) -> None:
        _touch(self.output / "Demo_Testchar_2026-03-07_0905" / "Demo_Testchar_2026-03-07_0905.rpp")
        self.assertEqual(find_existing_names(None, self.output), frozenset())

    def test_originals_and_generations_are_merged(self) -> None:
        _touch(self.originals / "Vo_Ally_Testchar_Hit_01.wav")
        _touch(self.output / "Demo_Testchar_2026-03-07_0905" / "Audio" / "Vo_Ally_Testchar_Hit_02.wav")
        self.assertEqual(
            find_existing_names(self.originals, self.output),
            frozenset({"vo_ally_testchar_hit_01", "vo_ally_testchar_hit_02"}),
        )


if __name__ == "__main__":
    unittest.main()
