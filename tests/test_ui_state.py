import unittest
from pathlib import Path

from tests.fixture_files import TEMPLATE_PATH
from vo_creator import errors
from vo_creator.config import DEFAULT_ONOMATOPOEIA, VoiceAssignment, AppConfig
from vo_creator.elevenlabs import Credits
from vo_creator.models import PromptResult, PromptSettings, VoEntry
from vo_creator.pipeline import CharacterPlan, FailedFile, Plan, PlannedFile, ProgressEvent, ProgressKind, RunReport
from vo_creator.ui_state import (
    CharacterList,
    FormValues,
    build_execution_request,
    build_plan_request,
    describe_error,
    folder_warnings,
    format_credits,
    format_onomatopoeia,
    format_progress,
    format_report,
    parse_onomatopoeia,
    preview_rows,
    row_status,
    to_config,
    validate_form,
)

SETTINGS = PromptSettings(5, DEFAULT_ONOMATOPOEIA, ("Hmph.",))


def entry(name: str, character: str) -> VoEntry:
    return VoEntry(name, name, "Dialog", character, "", "", "", "", "", 1, 1)


def make_list() -> CharacterList:
    return CharacterList((entry("a1", "Anna"), entry("a2", "Anna"), entry("b1", "Bob"), entry("c1", "Cleo")))


def make_form(**changes: object) -> FormValues:
    values = dict(
        spreadsheet_path=str(TEMPLATE_PATH), sheet_name="S", assets_root="", template_path=str(TEMPLATE_PATH),
        output_root="out", prompt=SETTINGS,
    )
    return FormValues(**{**values, **changes})


class CharacterListTest(unittest.TestCase):
    def test_rows_count_files_in_order(self) -> None:
        self.assertEqual([(r.name, r.file_count) for r in make_list().rows], [("Anna", 2), ("Bob", 1), ("Cleo", 1)])

    def test_merge_renames_entries_and_counts(self) -> None:
        characters = make_list()
        characters.merge(["Bob", "Cleo"], "Duo")
        self.assertEqual([(r.name, r.file_count) for r in characters.rows], [("Anna", 2), ("Duo", 2)])
        self.assertEqual([e.character for e in characters.entries], ["Anna", "Anna", "Duo", "Duo"])

    def test_rename_onto_existing_name_merges(self) -> None:
        characters = make_list()
        characters.merge(["Bob"], " Anna ")
        self.assertEqual([(r.name, r.file_count) for r in characters.rows], [("Anna", 3), ("Cleo", 1)])

    def test_merge_rejects_blank_or_unknown(self) -> None:
        characters = make_list()
        with self.assertRaises(ValueError):
            characters.merge(["Bob"], "  ")
        with self.assertRaises(ValueError):
            characters.merge(["Nobody"], "X")
        self.assertEqual(len(characters.rows), 3)

    def test_check_state(self) -> None:
        characters = make_list()
        characters.set_checked("Bob", False)
        self.assertEqual(characters.checked_names, ("Anna", "Cleo"))
        characters.set_checked("Bob", True)
        self.assertEqual(characters.checked_names, ("Anna", "Bob", "Cleo"))

    def test_folder_detection(self) -> None:
        found = {"Anna": (Path("x/Anna"),), "Bob": (Path("x/b1"), Path("y/b2"))}
        characters = make_list()
        characters.detect_folders(Path("x"), lambda _root, name: found.get(name, ()))
        folders = {r.name: (r.candidates, r.folder) for r in characters.rows}
        self.assertEqual(folders["Anna"][1], Path("x/Anna"))
        self.assertIsNone(folders["Bob"][1])
        self.assertEqual(len(folders["Bob"][0]), 2)
        self.assertEqual(folder_warnings(characters), ["Aucun dossier trouvé pour : Cleo. Tous les fichiers seront générés."])
        characters.set_folder("Bob", Path("y/b2"))
        self.assertEqual(characters.rows[1].folder, Path("y/b2"))


class ValidationTest(unittest.TestCase):
    VOICES = {n: VoiceAssignment("v-" + n) for n in ("Anna", "Bob", "Cleo")}

    def test_valid_form_has_no_problem(self) -> None:
        self.assertEqual(validate_form(make_form(), make_list(), self.VOICES), [])

    def test_missing_voice_of_checked_character_refuses(self) -> None:
        voices = {"Anna": VoiceAssignment("v"), "Bob": VoiceAssignment("")}
        problems = validate_form(make_form(), make_list(), voices)
        self.assertEqual(problems, ["Aucune voix pour : Bob, Cleo."])

    def test_unchecked_character_needs_no_voice(self) -> None:
        characters = make_list()
        characters.set_checked("Cleo", False)
        self.assertEqual(validate_form(make_form(), characters, {"Anna": VoiceAssignment("a"), "Bob": VoiceAssignment("b")}), [])

    def test_ambiguous_folder_must_be_chosen(self) -> None:
        characters = make_list()
        characters.detect_folders(Path("x"), lambda _r, name: (Path("1"), Path("2")) if name == "Bob" else ())
        problems = validate_form(make_form(), characters, self.VOICES)
        self.assertEqual(problems, ["Plusieurs dossiers possibles, choisissez-en un pour : Bob."])

    def test_form_problems_and_no_character(self) -> None:
        characters = make_list()
        for name in ("Anna", "Bob", "Cleo"):
            characters.set_checked(name, False)
        form = make_form(spreadsheet_path="nope.xlsx", sheet_name="", template_path="", output_root=" ")
        self.assertEqual(len(validate_form(form, characters, {})), 5)


class RequestsTest(unittest.TestCase):
    def test_plan_request_uses_checked_characters_and_folders(self) -> None:
        characters = make_list()
        characters.detect_folders(Path("x"), lambda _r, name: (Path("x") / name,) if name == "Anna" else ())
        characters.set_checked("Bob", False)
        request = build_plan_request(make_form(force_regeneration=True), characters)
        self.assertEqual(request.characters, ("Anna", "Cleo"))
        self.assertEqual(dict(request.character_folders), {"Anna": Path("x/Anna"), "Cleo": None})
        self.assertEqual(request.output_root, Path("out"))
        self.assertTrue(request.force_regeneration)

    def test_execution_request(self) -> None:
        request = build_execution_request(make_form(), {"Anna": VoiceAssignment("v1")}, ["Anna"])
        self.assertEqual(dict(request.voices), {"Anna": "v1"})
        self.assertEqual(request.template_path, TEMPLATE_PATH)

    def test_to_config_keeps_voices_and_never_the_key(self) -> None:
        config = to_config(make_form(assets_root=" "), AppConfig(), {"Anna": VoiceAssignment("v", "grave")})
        self.assertIsNone(config.assets_root)
        self.assertEqual(config.voices["Anna"].description, "grave")
        self.assertFalse(any("key" in field for field in vars(config)))


class OnomatopoeiaTest(unittest.TestCase):
    def test_round_trip_of_default_table(self) -> None:
        text = format_onomatopoeia(SETTINGS)
        self.assertEqual(parse_onomatopoeia(text, 5), SETTINGS)

    def test_parse_by_hand(self) -> None:
        settings = parse_onomatopoeia("Hit, Hurt = Ugh! | Agh!\n\n* = Hmm", 10)
        self.assertEqual(settings.intensity_scale, 10)
        self.assertEqual(settings.onomatopoeia[0].keywords, ("Hit", "Hurt"))
        self.assertEqual(settings.onomatopoeia[0].sounds, ("Ugh!", "Agh!"))
        self.assertEqual(settings.default_onomatopoeia, ("Hmm",))

    def test_invalid_tables_are_refused(self) -> None:
        for text in ("Hit = ", "no separator", "Hit = Ugh!"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_onomatopoeia(text, 5)


class MessagesTest(unittest.TestCase):
    def test_error_types_map_to_french(self) -> None:
        cases = [
            (errors.SheetNotFoundError("X", ("A",)), "Onglet « X » introuvable."),
            (errors.MissingColumnError("X", "GROUP"), "L'onglet « X » n'a pas de colonne « GROUP »."),
            (errors.InvalidVariationError(7, "abc"), "Ligne 7 : valeur de VARIATIONS invalide ('abc')."),
            (errors.MissingVoiceError(("A", "B")), "Aucune voix pour : A, B."),
            (errors.InvalidIntensityError("f", "9", 5), "f : intensité « 9 » hors de l'échelle 1-5."),
        ]
        for error, expected in cases:
            with self.subTest(error=type(error).__name__):
                self.assertEqual(describe_error(error), expected)

    def test_elevenlabs_errors_are_distinguished(self) -> None:
        self.assertTrue(describe_error(errors.AuthenticationError("bad")).startswith("Clé API refusée"))
        self.assertTrue(describe_error(errors.QuotaExceededError("none")).startswith("Crédits"))
        self.assertTrue(describe_error(errors.RetryableNetworkError("x")).startswith("Problème réseau"))
        self.assertTrue(describe_error(errors.ElevenLabsError("x")).startswith("ElevenLabs a refusé"))
        self.assertTrue(describe_error(RuntimeError("boom")).startswith("Erreur"))

    def test_progress_line(self) -> None:
        event = ProgressEvent(ProgressKind.FAILED, 2, 5, "Vo_A_01", "timeout")
        self.assertEqual(format_progress(event), "[2/5] Échec Vo_A_01 timeout")

    def test_report(self) -> None:
        report = RunReport(("a",), ("b", "c"), (FailedFile("d", "boom"),), ("a",), (Path("p.rpp"),), True, "quota")
        text = format_report(report)
        for expected in ("Générés : 1", "Sautés (déjà présents) : 2", "  - d : boom", "À vérifier (onomatopées) : 1", "Projet : p.rpp", "Lot arrêté : quota"):
            self.assertIn(expected, text)



class CreditsAndCancelTest(unittest.TestCase):
    def test_credits_text(self) -> None:
        self.assertEqual(format_credits(Credits(1500, 10000)), "✅ Clé valide : 8 500 caractères restants sur 10 000")

    def test_report_mentions_cancellation(self) -> None:
        report = RunReport(("a",), (), (), (), (), False, None, True)
        self.assertIn("annulée par l'utilisateur", format_report(report))


class StatusTest(unittest.TestCase):
    def test_status_of_each_situation(self) -> None:
        characters = make_list()
        characters.detect_folders(Path("x"), lambda _r, name: (Path("a"), Path("b")) if name == "Cleo" else ())
        characters.set_checked("Bob", False)
        voices = {"Cleo": VoiceAssignment("v3")}
        statuses = {row.name: row_status(row, voices) for row in characters.rows}
        self.assertEqual(statuses, {"Anna": "⚠ Voix manquante", "Bob": "— Exclu", "Cleo": "⚠ Dossier à choisir"})

    def test_ready_once_voice_and_folder_are_set(self) -> None:
        characters = make_list()
        characters.detect_folders(Path("x"), lambda _r, name: (Path("a"), Path("b")) if name == "Cleo" else ())
        characters.set_folder("Cleo", Path("a"))
        row = next(r for r in characters.rows if r.name == "Cleo")
        self.assertEqual(row_status(row, {"Cleo": VoiceAssignment("v3")}), "✅ Prêt")


class PreviewTest(unittest.TestCase):
    def test_one_row_per_file_with_text_and_review_flag(self) -> None:
        files = (
            PlannedFile(entry("Vo_A_Anna_Hit_01", "Anna"), PromptResult("[hurt] Ugh!", True)),
            PlannedFile(entry("Vo_A_Anna_Hello_01", "Anna"), PromptResult("[warm] Hello.", False)),
        )
        plan = Plan((CharacterPlan("Anna", None, files, ()),))
        rows = [(r.file_name, r.text, r.needs_review) for r in preview_rows(plan)]
        self.assertEqual(rows, [("Vo_A_Anna_Hit_01", "[hurt] Ugh!", True), ("Vo_A_Anna_Hello_01", "[warm] Hello.", False)])


if __name__ == "__main__":
    unittest.main()
