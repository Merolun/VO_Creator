import unittest
from dataclasses import replace

from vo_creator.errors import InvalidIntensityError
from vo_creator.models import OnomatopoeiaRule, PromptSettings, VoEntry
from vo_creator.prompt import build_prompt

# Ticket #4 onomatopoeia table, written out by hand.
ONOMATOPOEIA = (
    OnomatopoeiaRule(("Attack",), ("Hah!", "Hyah!", "Hrah!")),
    OnomatopoeiaRule(("Effort",), ("Hngh!", "Hup!")),
    OnomatopoeiaRule(("Hit", "Hurt"), ("Ugh!", "Agh!")),
    OnomatopoeiaRule(("Death",), ("Aaargh…",)),
    OnomatopoeiaRule(("Dazed", "Confused"), ("Uhhh…?",)),
    OnomatopoeiaRule(("Poisoned",), ("Khh… khh…",)),
    OnomatopoeiaRule(("Sleep",), ("Zzz…",)),
)
SETTINGS_5 = PromptSettings(5, ONOMATOPOEIA, ("Hmph.",))
SETTINGS_10 = PromptSettings(10, ONOMATOPOEIA, ("Hmph.",))
FILE_NAME = "Vo_Ally_Testchar_Dialog_Anger_01"


def entry(**fields: object) -> VoEntry:
    """Entry with empty text and mood, variation 1 of a dialogue file, unless overridden."""
    base = VoEntry(
        file_name=FILE_NAME,
        track_prefix="Vo_Ally_Testchar_Dialog_Anger_",
        group="Dialog",
        character="Testchar",
        revised="",
        suggested="",
        literal="",
        mood="",
        intensity="",
        variation=1,
        row_number=7,
    )
    return replace(base, **fields)


class TextSourceTest(unittest.TestCase):
    def test_revised_wins_over_suggested_and_literal(self) -> None:
        result = build_prompt(entry(revised="No!", suggested="Never!", literal="No way."), SETTINGS_5)
        self.assertEqual(result.text, "No!")
        self.assertFalse(result.needs_review)

    def test_first_non_empty_suggestion_line_wins_over_literal(self) -> None:
        result = build_prompt(entry(suggested="\n  \nNever!\nNo!", literal="No way."), SETTINGS_5)
        self.assertEqual(result.text, "Never!")

    def test_literal_used_when_no_revision_or_suggestion(self) -> None:
        result = build_prompt(entry(suggested=" \n ", literal="No way."), SETTINGS_5)
        self.assertEqual(result.text, "No way.")

    def test_typographic_characters_are_kept(self) -> None:
        result = build_prompt(entry(literal="Je n’arrive pas… encore"), SETTINGS_5)
        self.assertEqual(result.text, "Je n’arrive pas… encore")


class OnomatopoeiaTest(unittest.TestCase):
    def test_keyword_gives_sound_and_needs_review(self) -> None:
        result = build_prompt(entry(file_name="Vo_Monster_Testchar_Reaction_Hit_01"), SETTINGS_5)
        self.assertEqual(result.text, "Ugh!")
        self.assertTrue(result.needs_review)

    def test_sound_alternates_with_variation(self) -> None:
        names = ("Vo_Monster_Testchar_Reaction_Hit_01", "Vo_Monster_Testchar_Reaction_Hit_02", "Vo_Monster_Testchar_Reaction_Hit_03")
        texts = [build_prompt(entry(file_name=name, variation=n), SETTINGS_5).text for n, name in enumerate(names, 1)]
        self.assertEqual(texts, ["Ugh!", "Agh!", "Ugh!"])

    def test_three_sound_rule_wraps_around(self) -> None:
        result = build_prompt(entry(file_name="Vo_Ally_Testchar_Reaction_Attack_04", variation=4), SETTINGS_5)
        self.assertEqual(result.text, "Hah!")

    def test_keyword_matches_whole_token_only(self) -> None:
        result = build_prompt(entry(file_name="Vo_Monster_Testchar_Reaction_Hitch_01"), SETTINGS_5)
        self.assertEqual(result.text, "Hmph.")

    def test_keyword_matching_ignores_case(self) -> None:
        result = build_prompt(entry(file_name="vo_monster_testchar_reaction_SLEEP_01"), SETTINGS_5)
        self.assertEqual(result.text, "Zzz…")

    def test_first_matching_rule_in_table_order_wins(self) -> None:
        result = build_prompt(entry(file_name="Vo_Testchar_Attack_Death_01"), SETTINGS_5)
        self.assertEqual(result.text, "Hah!")

    def test_no_keyword_gives_default_sound(self) -> None:
        result = build_prompt(entry(file_name="Vo_Monster_Testchar_Reaction_Idle_01"), SETTINGS_5)
        self.assertEqual(result.text, "Hmph.")
        self.assertTrue(result.needs_review)

    def test_text_entry_is_not_review_even_with_keyword(self) -> None:
        result = build_prompt(entry(file_name="Vo_Monster_Testchar_Reaction_Hit_01", literal="Ouch"), SETTINGS_5)
        self.assertEqual(result.text, "Ouch")
        self.assertFalse(result.needs_review)


class MoodTest(unittest.TestCase):
    def test_plain_mood_is_wrapped(self) -> None:
        result = build_prompt(entry(literal="No!", mood="angry"), SETTINGS_5)
        self.assertEqual(result.text, "[angry] No!")

    def test_bracketed_mood_is_kept(self) -> None:
        result = build_prompt(entry(literal="No!", mood="[angry]"), SETTINGS_5)
        self.assertEqual(result.text, "[angry] No!")

    def test_empty_mood_gives_no_tag(self) -> None:
        result = build_prompt(entry(literal="No!"), SETTINGS_5)
        self.assertEqual(result.text, "No!")


class IntensityTest(unittest.TestCase):
    def test_scale_5_numbers_map_to_words(self) -> None:
        words = [
            build_prompt(entry(literal="No!", mood="angry", intensity=str(n)), SETTINGS_5).text
            for n in (1, 2, 3, 4, 5)
        ]
        self.assertEqual(
            words,
            [
                "[slightly angry] No!",
                "[mildly angry] No!",
                "[moderately angry] No!",
                "[very angry] No!",
                "[extremely angry] No!",
            ],
        )

    def test_scale_10_numbers_map_by_pairs(self) -> None:
        words = [
            build_prompt(entry(literal="No!", mood="angry", intensity=str(n)), SETTINGS_10).text
            for n in range(1, 11)
        ]
        self.assertEqual(
            words,
            [
                "[slightly angry] No!",
                "[slightly angry] No!",
                "[mildly angry] No!",
                "[mildly angry] No!",
                "[moderately angry] No!",
                "[moderately angry] No!",
                "[very angry] No!",
                "[very angry] No!",
                "[extremely angry] No!",
                "[extremely angry] No!",
            ],
        )

    def test_text_intensity_is_used_as_is(self) -> None:
        result = build_prompt(entry(literal="No!", mood="angry", intensity="very"), SETTINGS_5)
        self.assertEqual(result.text, "[very angry] No!")

    def test_intensity_without_mood_gives_bare_tag(self) -> None:
        result = build_prompt(entry(literal="No!", intensity="4"), SETTINGS_5)
        self.assertEqual(result.text, "[very] No!")

    def test_intensity_goes_inside_bracketed_mood(self) -> None:
        result = build_prompt(entry(literal="No!", mood="[angry]", intensity="5"), SETTINGS_5)
        self.assertEqual(result.text, "[extremely angry] No!")

    def test_out_of_scale_numbers_raise(self) -> None:
        for settings, value in ((SETTINGS_5, "6"), (SETTINGS_5, "0"), (SETTINGS_10, "11")):
            with self.subTest(scale=settings.intensity_scale, value=value):
                with self.assertRaises(InvalidIntensityError):
                    build_prompt(entry(literal="No!", intensity=value), settings)

    def test_unsupported_scale_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            build_prompt(entry(literal="No!"), PromptSettings(7, ONOMATOPOEIA, ("Hmph.",)))

    def test_zero_variation_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            build_prompt(entry(literal="No!", variation=0), SETTINGS_5)


class FormatTest(unittest.TestCase):
    def test_example_from_docstring(self) -> None:
        result = build_prompt(entry(literal="No!", mood="angry", intensity="5"), SETTINGS_5)
        self.assertEqual(result.text, "[extremely angry] No!")
        self.assertFalse(result.needs_review)

    def test_review_placeholder_with_mood_and_intensity(self) -> None:
        result = build_prompt(entry(file_name="Vo_Ally_Testchar_Reaction_Death_01", mood="pained", intensity="2"), SETTINGS_5)
        self.assertEqual(result.text, "[mildly pained] Aaargh…")
        self.assertTrue(result.needs_review)


if __name__ == "__main__":
    unittest.main()
