"""End-to-end tests of `plan_run` and `execute_run` with the fake client, a synthetic workbook and template."""

import re
import tempfile
import unittest
import wave
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests.fixture_files import SHEET_VO_SCHEME, TEMPLATE_PATH, build_test_workbook
from tests.test_prompt import SETTINGS_5
from vo_creator import pipeline
from vo_creator.elevenlabs import OutputFormat
from vo_creator.errors import (
    AuthenticationError,
    ElevenLabsError,
    MissingVoiceError,
    QuotaExceededError,
    RetryableNetworkError,
    TemplateError,
)
from vo_creator.fake_elevenlabs import FakeElevenLabs
from vo_creator.pipeline import ExecutionRequest, PlanRequest, ProgressKind, execute_run, plan_run
from vo_creator.spreadsheet import read_sheet

NOW = datetime(2026, 3, 4, 15, 7)
STAMP = "2026-03-04_1507"
CLIP_SECONDS = 0.5
EXISTING = "Vo_Ally_Testchar_Dialog_Greeting_01"
# Hand-written: Testchar files in spreadsheet order, minus the existing Greeting_01.
TESTCHAR_FILES = [
    "Vo_Ally_Testchar_Dialog_Greeting_02",
    "Vo_Ally_Testchar_Dialog_Greeting_03",
    "Vo_Ally_Testchar_Dialog_Anger_01",
    "Vo_Ally_Testchar_Combat_Attack_01",
    "Vo_Ally_Testchar_Combat_Attack_02",
    "Vo_Ally_Testchar_Combat_Attack_03",
    "Vo_Ally_Testchar_Reactions_Hurt_01",
]
TESTCHAR_TEXTS = [
    "[friendly] Hey, you!",
    "Good day.",
    "[angry, restrained] Don’t…",
    "[fierce] Hah!",
    "[fierce] Hyah!",
    "[fierce] Hrah!",
    "Ugh!",
]
TESTCHAR_CHARS = 100  # 20 + 9 + 26 + 13 + 14 + 14 + 4
GREETING_03_TEXT = TESTCHAR_TEXTS[1]


class PipelineCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.entries = read_sheet(build_test_workbook(root), SHEET_VO_SCHEME).entries
        self.folder = root / "Originals" / "Allies" / "Testchar"
        self.folder.mkdir(parents=True)
        (self.folder / f"{EXISTING.lower()}.WAV").write_bytes(b"x")
        self.output = root / "out"
        self.events: list[pipeline.ProgressEvent] = []
        self.sleeps: list[float] = []
        self.client = FakeElevenLabs(duration_seconds=CLIP_SECONDS)
        self.clock_calls = 0

    def clock(self) -> datetime:
        self.clock_calls += 1
        return NOW

    def plan(self, characters=("Testchar",), force=False) -> pipeline.Plan:
        folders = {"Testchar": self.folder}
        request = PlanRequest(characters, folders, self.output, SETTINGS_5, force)
        return plan_run(self.entries, request)

    def run_plan(self, plan: pipeline.Plan | None = None, voices=None, template=TEMPLATE_PATH,
                 should_stop=lambda: False) -> pipeline.RunReport:
        voices = {"Testchar": "v-test", "Otherchar": "v-other"} if voices is None else voices
        request = ExecutionRequest(voices, template, self.output)
        return execute_run(plan or self.plan(), request, self.client, self.clock, self.events.append,
                           self.sleeps.append, should_stop)

    def run_folder(self, character: str = "Testchar") -> Path:
        return self.output / character / f"{character}_{STAMP}"

    def kinds(self) -> list[ProgressKind]:
        return [event.kind for event in self.events]


class PlanTest(PipelineCase):
    def test_skips_existing_file_and_totals(self) -> None:
        plan = self.plan()
        character = plan.characters[0]
        self.assertEqual([f.entry.file_name for f in character.to_generate], TESTCHAR_FILES)
        self.assertEqual([e.file_name for e in character.skipped_existing], [EXISTING])
        self.assertEqual((plan.total_files, plan.total_characters), (7, TESTCHAR_CHARS))

    def test_texts_are_built_with_the_prompt_rules(self) -> None:
        texts = [f.prompt.text for f in self.plan().characters[0].to_generate]
        self.assertEqual(texts, TESTCHAR_TEXTS)

    def test_force_regeneration_keeps_existing_files(self) -> None:
        plan = self.plan(force=True)
        self.assertEqual(plan.total_files, 8)
        self.assertEqual(plan.characters[0].skipped_existing, ())

    def test_previous_run_audio_is_skipped(self) -> None:
        audio = self.run_folder() / "Audio"
        audio.mkdir(parents=True)
        (audio / f"{TESTCHAR_FILES[0]}.wav").write_bytes(b"x")
        self.assertEqual(self.plan().total_files, 6)

    def test_no_folder_means_everything_is_generated(self) -> None:
        request = PlanRequest(("Testchar",), {}, self.output, SETTINGS_5)
        self.assertEqual(plan_run(self.entries, request).total_files, 8)

    def test_unknown_character_is_rejected(self) -> None:
        request = PlanRequest(("Nobody",), {}, self.output, SETTINGS_5)
        with self.assertRaises(ValueError):
            plan_run(self.entries, request)


class GenerationTest(PipelineCase):
    def test_texts_voice_and_format_sent_to_the_client(self) -> None:
        self.run_plan()
        self.assertEqual(self.client.synthesized_texts, TESTCHAR_TEXTS)
        self.assertEqual({(c.args[1], c.args[2]) for c in self.client.calls}, {("v-test", OutputFormat.PCM_48000)})

    def test_wavs_are_written_with_the_right_duration(self) -> None:
        self.run_plan()
        audio = self.run_folder() / "Audio"
        self.assertEqual(sorted(p.name for p in audio.iterdir()), sorted(f"{n}.wav" for n in TESTCHAR_FILES))
        with wave.open(str(audio / f"{TESTCHAR_FILES[0]}.wav")) as wav:
            # 0.5 s at 48 kHz = 24000 frames
            self.assertEqual((wav.getframerate(), wav.getnframes(), wav.getnchannels()), (48000, 24000, 1))

    def test_report_contents(self) -> None:
        report = self.run_plan()
        self.assertEqual(report.generated, tuple(TESTCHAR_FILES))
        self.assertEqual(report.skipped_existing, (EXISTING,))
        self.assertEqual((report.failed, report.stopped_reason, report.used_fallback_format), ((), None, False))
        self.assertEqual(report.needs_review, tuple(TESTCHAR_FILES[3:]))
        self.assertEqual(report.projects, (self.run_folder() / f"Testchar_{STAMP}.rpp",))

    def test_progress_is_reported_per_file_then_project(self) -> None:
        self.run_plan()
        self.assertEqual(self.kinds(), [ProgressKind.GENERATED] * 7 + [ProgressKind.PROJECT_WRITTEN])
        self.assertEqual([e.done for e in self.events[:7]], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual({e.total for e in self.events}, {7})
        self.assertEqual(self.events[0].subject, TESTCHAR_FILES[0])

    def test_clock_is_read_once_for_the_whole_run(self) -> None:
        self.run_plan(self.plan(("Testchar", "Otherchar")))
        self.assertEqual(self.clock_calls, 1)

    def test_forced_run_generates_the_existing_file_too(self) -> None:
        report = self.run_plan(self.plan(force=True))
        self.assertEqual(report.generated, (EXISTING, *TESTCHAR_FILES))
        self.assertEqual(report.skipped_existing, ())

    def test_nothing_to_generate_writes_no_project(self) -> None:
        plan = pipeline.Plan((pipeline.CharacterPlan("Testchar", self.folder, (), tuple(self.entries[:1])),))
        report = self.run_plan(plan)
        self.assertEqual((report.projects, self.client.calls), ((), []))
        self.assertFalse(self.output.exists())


class ProjectTest(PipelineCase):
    def read_project(self, character: str = "Testchar") -> str:
        return (self.run_folder(character) / f"{character}_{STAMP}.rpp").read_text(encoding="utf-8")

    def test_tracks_positions_and_regions(self) -> None:
        self.run_plan()
        text = self.read_project()
        tracks = re.findall(r"^  <TRACK .*\n    NAME (\S+)", text, re.MULTILINE)
        self.assertEqual(tracks, [
            "****DIALOG*****", "Vo_Ally_Testchar_Dialog_Greeting_", "Vo_Ally_Testchar_Dialog_Anger_",
            "****COMBAT*****", "Vo_Ally_Testchar_Combat_Attack_",
            "****REACTIONS*****", "Vo_Ally_Testchar_Reactions_Hurt_",
        ])
        positions = re.findall(r"POSITION (\S+)", text)
        # 0.5 s items, 2 s gap: start n = 2.5 * n
        self.assertEqual(positions, ["0", "2.5", "5", "7.5", "10", "12.5", "15"])
        regions = re.findall(r'^  MARKER \d+ \S+ (\S+) 1 0 1 R', text, re.MULTILINE)
        self.assertEqual([r for r in regions if r != '""'], TESTCHAR_FILES)

    def test_item_sources_and_render_settings(self) -> None:
        self.run_plan()
        text = self.read_project()
        self.assertIn(f'FILE "Audio\\{TESTCHAR_FILES[0]}.wav"', text)
        self.assertIn(f'RENDER_FILE "{self.folder}"' if " " in str(self.folder) else f"RENDER_FILE {self.folder}", text)
        self.assertIn("RENDER_PATTERN $region", text)

    def test_only_generated_files_are_in_the_project(self) -> None:
        self.run_plan()
        self.assertNotIn(EXISTING, self.read_project())

    def test_one_project_per_character_and_template_render_kept_without_folder(self) -> None:
        report = self.run_plan(self.plan(("Testchar", "Otherchar")))
        self.assertEqual(len(report.projects), 2)
        other = self.read_project("Otherchar")
        self.assertIn("VO_Enemy_Otherchar_Dialog_Taunt_01", other)
        self.assertIn(r"RENDER_FILE C:\Demo\Originals\Voices\English(US)\Allies\Oldchar\Dialog", other)
        self.assertEqual(self.client.synthesized_texts[-1], "[mocking] Is that all?")


class RetryTest(PipelineCase):
    def test_network_error_is_retried_with_growing_pauses(self) -> None:
        self.client.queue_error(RetryableNetworkError("boom"), times=2)
        report = self.run_plan()
        self.assertEqual(report.generated, tuple(TESTCHAR_FILES))
        self.assertEqual(self.sleeps, [2.0, 4.0])
        self.assertEqual(self.kinds().count(ProgressKind.RETRYING), 2)
        self.assertEqual(self.client.synthesized_texts[:3], [TESTCHAR_TEXTS[0]] * 3)

    def test_file_is_failed_after_three_retries_and_run_goes_on(self) -> None:
        self.client.queue_error(RetryableNetworkError("down"), times=4)
        report = self.run_plan()
        self.assertEqual([f.file_name for f in report.failed], [TESTCHAR_FILES[0]])
        self.assertEqual(report.failed[0].reason, "down")
        self.assertEqual(report.generated, tuple(TESTCHAR_FILES[1:]))
        self.assertEqual(self.sleeps, [2.0, 4.0, 6.0])
        self.assertFalse((self.run_folder() / "Audio" / f"{TESTCHAR_FILES[0]}.wav").exists())
        self.assertNotIn(TESTCHAR_FILES[0], self.read_text_of_project())
        self.assertEqual(self.events[3].kind, ProgressKind.FAILED)
        self.assertEqual(self.events[3].done, 1)

    def read_text_of_project(self) -> str:
        return (self.run_folder() / f"Testchar_{STAMP}.rpp").read_text(encoding="utf-8")

    def test_other_api_error_is_failed_without_retry(self) -> None:
        self.client.fail_on_text(GREETING_03_TEXT, ElevenLabsError("unknown voice", 404))
        report = self.run_plan()
        self.assertEqual([f.file_name for f in report.failed], [TESTCHAR_FILES[1]])
        self.assertEqual(self.client.synthesized_texts.count(GREETING_03_TEXT), 1)
        self.assertEqual(self.sleeps, [])
        self.assertEqual(len(report.generated), 6)


    def test_empty_audio_is_failed_and_no_project_is_written(self) -> None:
        self.client = FakeElevenLabs(duration_seconds=0)
        report = self.run_plan()
        self.assertEqual(len(report.failed), 7)
        self.assertEqual((report.generated, report.projects), ((), ()))


class CancelTest(PipelineCase):
    def test_cancel_stops_after_current_file_and_writes_project(self) -> None:
        report = self.run_plan(self.plan(("Testchar", "Otherchar")),
                               should_stop=lambda: ProgressKind.GENERATED in self.kinds())
        self.assertEqual(report.generated, (TESTCHAR_FILES[0],))
        self.assertTrue(report.cancelled)
        self.assertIsNone(report.stopped_reason)
        self.assertEqual(len(report.projects), 1)
        self.assertEqual(self.kinds().count(ProgressKind.CANCELLED), 1)
        self.assertEqual(self.client.synthesized_texts, TESTCHAR_TEXTS[:1])

    def test_not_cancelled_by_default(self) -> None:
        self.assertFalse(self.run_plan().cancelled)


class StopTest(PipelineCase):
    def test_authentication_error_stops_the_batch_and_still_writes_projects(self) -> None:
        self.client.fail_on_text(GREETING_03_TEXT, AuthenticationError("bad key", 401))
        report = self.run_plan(self.plan(("Testchar", "Otherchar")))
        self.assertEqual(report.generated, (TESTCHAR_FILES[0],))
        self.assertEqual(report.stopped_reason, "bad key")
        self.assertEqual(report.failed, ())
        self.assertEqual(self.client.synthesized_texts, TESTCHAR_TEXTS[:2])
        self.assertEqual(self.kinds(), [ProgressKind.GENERATED, ProgressKind.STOPPED, ProgressKind.PROJECT_WRITTEN])
        project = (self.run_folder() / f"Testchar_{STAMP}.rpp").read_text(encoding="utf-8")
        self.assertIn(TESTCHAR_FILES[0], project)
        self.assertNotIn(TESTCHAR_FILES[1], project)
        self.assertFalse(self.run_folder("Otherchar").exists())

    def test_quota_error_on_first_file_writes_no_project(self) -> None:
        self.client.queue_error(QuotaExceededError("no credits", 402))
        report = self.run_plan()
        self.assertEqual((report.generated, report.projects, report.stopped_reason), ((), (), "no credits"))
        self.assertEqual(len(self.client.calls), 1)


class FormatFallbackTest(PipelineCase):
    def test_refused_48k_switches_to_24k_for_the_rest_of_the_run(self) -> None:
        self.client.refused_formats = frozenset({OutputFormat.PCM_48000})
        report = self.run_plan()
        self.assertTrue(report.used_fallback_format)
        self.assertEqual(report.generated, tuple(TESTCHAR_FILES))
        formats = [c.args[2] for c in self.client.calls]
        self.assertEqual(formats[:2], [OutputFormat.PCM_48000, OutputFormat.PCM_24000])
        self.assertEqual(formats.count(OutputFormat.PCM_48000), 1)
        self.assertEqual(self.kinds().count(ProgressKind.FORMAT_FALLBACK), 1)
        path = self.run_folder() / "Audio" / f"{TESTCHAR_FILES[0]}.wav"
        with wave.open(str(path)) as wav:
            self.assertEqual((wav.getframerate(), wav.getnframes()), (24000, 12000))

    def test_both_formats_refused_fails_each_file(self) -> None:
        self.client.refused_formats = frozenset(OutputFormat)
        report = self.run_plan()
        self.assertEqual(len(report.failed), 7)
        self.assertEqual(report.generated, ())


class SafetyTest(PipelineCase):
    def test_missing_voice_is_raised_before_any_call(self) -> None:
        with self.assertRaises(MissingVoiceError) as caught:
            self.run_plan(voices={})
        self.assertEqual(caught.exception.characters, ("Testchar",))
        self.assertEqual(self.client.calls, [])

    def test_bad_template_is_raised_before_any_call(self) -> None:
        bad = self.output.parent / "bad.rpp"
        bad.write_text("not a project", encoding="utf-8")
        for path in (bad, self.output.parent / "missing.rpp"):
            with self.assertRaises(TemplateError):
                self.run_plan(template=path)
        self.assertEqual(self.client.calls, [])

    def test_failed_write_leaves_no_truncated_or_temporary_file(self) -> None:
        with mock.patch("vo_creator.pipeline.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.run_plan()
        audio = self.run_folder() / "Audio"
        self.assertEqual(list(audio.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
