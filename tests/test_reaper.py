"""Tests of the REAPER project writer, through `build_project` and a re-read of its output."""

import itertools
import re
import unittest
from pathlib import PureWindowsPath

from tests.fixture_files import TEMPLATE_PATH
from vo_creator.errors import TemplateError
from vo_creator.reaper import ReaperItem, build_project

RENDER = PureWindowsPath(r"C:\Out Put\Originals\Testchar")
TEMPLATE = TEMPLATE_PATH.read_text(encoding="utf-8")


def _item(name: str, track: str, group: str, duration: float) -> ReaperItem:
    return ReaperItem(name, track, group, PureWindowsPath("Audio") / f"{name}.wav", duration)


ITEMS = [
    _item("Vo_A_Dialog_Hi_01", "Vo_A_Dialog_Hi_", "Dialog", 1.5),
    _item("Vo_A_Combat_Hit_01", "Vo_A_Combat_Hit_", "Combat", 2.0),
    _item("Vo_A_Dialog_Hi_02", "Vo_A_Dialog_Hi_", "Dialog", 0.5),
    _item("Vo_A_Dialog_Bye_01", "Vo_A_Dialog_Bye_", "Dialog", 1.0),
]


def _counter_guids():
    numbers = itertools.count(1)
    return lambda: "{%08X-0000-0000-0000-000000000000}" % next(numbers)


def _track_names(text: str) -> list[str]:
    return re.findall(r"^  <TRACK .*\n    NAME (\S+)", text, re.MULTILINE)


def _build(items=ITEMS, render=RENDER) -> str:
    return build_project(TEMPLATE, items, render, _counter_guids())


class SectionsAndTracksTest(unittest.TestCase):
    def test_sections_then_prefix_tracks_in_first_appearance_order(self) -> None:
        self.assertEqual(
            _track_names(_build()),
            [
                "****DIALOG*****", "Vo_A_Dialog_Hi_", "Vo_A_Dialog_Bye_",
                "****COMBAT*****", "Vo_A_Combat_Hit_",
            ],
        )

    def test_template_tracks_are_replaced(self) -> None:
        self.assertNotIn("Oldchar", _build())
        self.assertNotIn("0A0A0A0A-0000", _build())

    def test_item_without_group_gets_no_section(self) -> None:
        text = _build([_item("Vo_X_01", "Vo_X_", "", 1.0)])
        self.assertEqual(_track_names(text), ["Vo_X_"])

    def test_no_items_leaves_no_track(self) -> None:
        text = _build([])
        self.assertEqual(_track_names(text), [])
        self.assertIn("<EXTENSIONS", text)


class ItemsAndRegionsTest(unittest.TestCase):
    def test_items_are_staggered_with_two_seconds_gap(self) -> None:
        text = _build()
        pairs = re.findall(r"POSITION (\S+)\n.*\n {6}LENGTH (\S+)", text)
        self.assertEqual(pairs, [("0", "1.5"), ("7.5", "0.5"), ("10", "1"), ("3.5", "2")])

    def test_item_source_is_the_given_wav_path(self) -> None:
        self.assertIn('FILE "Audio\\Vo_A_Dialog_Hi_01.wav"', _build())

    def test_items_sit_on_their_own_track(self) -> None:
        text = _build()
        dialog_hi = text.split("NAME Vo_A_Dialog_Hi_\n")[1].split("\n  >\n")[0]
        self.assertEqual(dialog_hi.count("<ITEM"), 2)

    def test_regions_are_named_and_bound_to_items(self) -> None:
        markers = re.findall(r"^  MARKER (\d+) (\S+) (\S+) 1 0 1 R \{\S+\} 0$", _build(), re.MULTILINE)
        self.assertEqual(markers, [
            ("1", "0", "Vo_A_Dialog_Hi_01"), ("1", "1.5", '""'),
            ("2", "3.5", "Vo_A_Combat_Hit_01"), ("2", "5.5", '""'),
            ("3", "7.5", "Vo_A_Dialog_Hi_02"), ("3", "8", '""'),
            ("4", "10", "Vo_A_Dialog_Bye_01"), ("4", "11", '""'),
        ])

    def test_guids_are_all_distinct(self) -> None:
        text = _build()
        tracks = re.findall(r"<TRACK (\{\S+\})", text)
        items = re.findall(r"(?:IGUID|GUID) (\{\S+\})", text)
        self.assertEqual(len(tracks) + len(items), 5 + 8)
        self.assertEqual(len(set(tracks + items)), len(tracks) + len(items))

    def test_non_positive_duration_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _build([_item("Vo_X_01", "Vo_X_", "G", 0.0)])


class SettingsTest(unittest.TestCase):
    def test_render_settings(self) -> None:
        text = _build()
        self.assertIn("  RENDER_PATTERN $region\n", text)
        self.assertNotIn("$track$itemnumber", text)
        self.assertIn('  RENDER_FILE "C:\\Out Put\\Originals\\Testchar"\n', text)

    def test_none_render_folder_keeps_template_file(self) -> None:
        self.assertIn("RENDER_FILE C:\\Demo\\Originals\\Voices", _build(render=None))

    def test_missing_render_lines_are_added(self) -> None:
        template = "<REAPER_PROJECT 0.1\n  TEMPO 120 4 4\n>\n"
        text = build_project(template, ITEMS[:1], RENDER, _counter_guids())
        self.assertIn("  RENDER_PATTERN $region\n", text)
        self.assertIn("  RENDER_FILE ", text)

    def test_master_chain_and_header_are_kept(self) -> None:
        start = TEMPLATE.index("  MASTER_FX 1")
        end = TEMPLATE.index("  <TRACK")
        self.assertIn(TEMPLATE[start:end], _build())
        self.assertTrue(_build().startswith(TEMPLATE.splitlines()[0]))

    def test_crlf_template_stays_crlf(self) -> None:
        text = build_project(TEMPLATE.replace("\n", "\r\n"), ITEMS, RENDER)
        self.assertNotRegex(text, r"(?<!\r)\n")

    def test_blocks_are_balanced(self) -> None:
        lines = [line.strip() for line in _build().splitlines()]
        opened = sum(line.startswith("<") for line in lines)
        self.assertEqual(opened, lines.count(">"))

    def test_invalid_template_is_rejected(self) -> None:
        with self.assertRaises(TemplateError):
            build_project("not a project", ITEMS, RENDER)


if __name__ == "__main__":
    unittest.main()
