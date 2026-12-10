import json
import tempfile
import unittest
from pathlib import Path

from vo_creator.config import AppConfig, VoiceAssignment, load_config, save_config
from vo_creator.errors import ConfigError
from vo_creator.models import OnomatopoeiaRule, PromptSettings


class ConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "sub" / "config.json"

    def test_missing_file_gives_defaults(self) -> None:
        config = load_config(self.path)
        self.assertEqual(config, AppConfig())
        self.assertEqual(config.prompt.intensity_scale, 5)
        self.assertEqual(config.prompt.default_onomatopoeia, ("Hmph.",))
        self.assertEqual(config.prompt.onomatopoeia[0], OnomatopoeiaRule(("Attack",), ("Hah!", "Hyah!", "Hrah!")))

    def test_save_then_load_round_trips(self) -> None:
        config = AppConfig(
            spreadsheet_path=Path("C:/Demo/vo.xlsx"),
            sheet_name="Testchar",
            output_root=Path("C:/Demo/Out"),
            project_prefix="Demo",
            prompt=PromptSettings(10, (OnomatopoeiaRule(("Jump",), ("Hop!",)),), ("Hm…",)),
            voices={"Testchar": VoiceAssignment("voice-1", "Gruff old dwarf")},
        )
        save_config(config, self.path)
        self.assertEqual(load_config(self.path), config)

    def test_missing_keys_take_defaults(self) -> None:
        self._write({"project_prefix": "Demo"})
        config = load_config(self.path)
        self.assertEqual(config.project_prefix, "Demo")
        self.assertEqual(config.prompt, AppConfig().prompt)
        self.assertIsNone(config.assets_root)

    def test_api_key_is_never_written(self) -> None:
        self._write({"api_key": "sk-secret", "ELEVENLABS_API_KEY": "sk-secret", "sheet_name": "A"})
        save_config(load_config(self.path), self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn("sk-secret", text)
        self.assertNotIn("api_key", text.lower())

    def test_invalid_json_raises_config_error(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ConfigError):
            load_config(self.path)

    def test_invalid_values_raise_config_error(self) -> None:
        for data in ([1, 2], {"intensity_scale": 7}, {"sheet_name": 3},
                     {"voices": {"A": {}}}, {"onomatopoeia": [{"keywords": ["X"], "sounds": []}]}):
            with self.subTest(data=data):
                self._write(data)
                with self.assertRaises(ConfigError):
                    load_config(self.path)

    def _write(self, data: object) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
