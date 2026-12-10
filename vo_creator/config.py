"""User settings stored in a local `config.json`, outside the repository. Never holds the API key."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from vo_creator.errors import ConfigError
from vo_creator.models import INTENSITY_SCALES, OnomatopoeiaRule, PromptSettings

APP_FOLDER_NAME = "VO_Creator"
CONFIG_FILE_NAME = "config.json"
DEFAULT_INTENSITY_SCALE = 5
DEFAULT_ONOMATOPOEIA = (
    OnomatopoeiaRule(("Attack",), ("Hah!", "Hyah!", "Hrah!")),
    OnomatopoeiaRule(("Effort",), ("Hngh!", "Hup!")),
    OnomatopoeiaRule(("Hit", "Hurt"), ("Ugh!", "Agh!")),
    OnomatopoeiaRule(("Death",), ("Aaargh…",)),
    OnomatopoeiaRule(("Dazed", "Confused"), ("Uhhh…?",)),
    OnomatopoeiaRule(("Poisoned",), ("Khh… khh…",)),
    OnomatopoeiaRule(("Sleep",), ("Zzz…",)),
)
DEFAULT_FALLBACK_ONOMATOPOEIA = ("Hmph.",)
_PATH_KEYS = ("spreadsheet_path", "assets_root", "template_path", "output_root")


@dataclass(frozen=True)
class VoiceAssignment:
    """Voice of one character: ElevenLabs voice_id and the description used to design it ("" if pasted)."""

    voice_id: str
    description: str = ""


@dataclass(frozen=True)
class AppConfig:
    """Every remembered setting. Paths are None until chosen. Treat `voices` as read-only."""

    spreadsheet_path: Path | None = None
    sheet_name: str = ""
    assets_root: Path | None = None
    template_path: Path | None = None
    output_root: Path | None = None
    project_prefix: str = ""
    prompt: PromptSettings = PromptSettings(
        DEFAULT_INTENSITY_SCALE, DEFAULT_ONOMATOPOEIA, DEFAULT_FALLBACK_ONOMATOPOEIA
    )
    voices: dict[str, VoiceAssignment] = field(default_factory=dict)


def default_config_path() -> Path:
    """Return `%APPDATA%\\VO_Creator\\config.json` (home folder when APPDATA is unset)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_FOLDER_NAME / CONFIG_FILE_NAME


def load_config(path: Path) -> AppConfig:
    """Load the settings; a missing file or missing keys give default values. Unknown keys are ignored.

    Raises:
        ConfigError: The file is unreadable, not a JSON object, or has a value of the wrong type
            (including an intensity scale other than 5 or 10).
    """
    if not path.exists():
        return AppConfig()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError(f"Cannot read {path}: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a JSON object")
    try:
        return _from_dict(data)
    except (TypeError, ValueError, AttributeError, KeyError) as error:
        raise ConfigError(f"Invalid value in {path}: {error}") from error


def save_config(config: AppConfig, path: Path) -> None:
    """Write the settings as UTF-8 JSON, creating the folder; replaces the file atomically.

    Raises:
        ConfigError: The file cannot be written (the previous file, if any, is left untouched).
    """
    text = json.dumps(_to_dict(config), ensure_ascii=False, indent=2)
    temporary = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise ConfigError(f"Cannot write {path}: {error}") from error


def _to_dict(config: AppConfig) -> dict:
    # Whitelist of fields: the API key can never be serialized.
    data: dict = {key: _path_text(getattr(config, key)) for key in _PATH_KEYS}
    data["sheet_name"] = config.sheet_name
    data["project_prefix"] = config.project_prefix
    data["intensity_scale"] = config.prompt.intensity_scale
    data["onomatopoeia"] = [{"keywords": list(r.keywords), "sounds": list(r.sounds)} for r in config.prompt.onomatopoeia]
    data["default_onomatopoeia"] = list(config.prompt.default_onomatopoeia)
    data["voices"] = {name: {"voice_id": v.voice_id, "description": v.description} for name, v in config.voices.items()}
    return data


def _from_dict(data: dict) -> AppConfig:
    defaults = AppConfig()
    paths = {key: _optional_path(data.get(key)) for key in _PATH_KEYS}
    return AppConfig(
        **paths,
        sheet_name=_text(data.get("sheet_name", defaults.sheet_name)),
        project_prefix=_text(data.get("project_prefix", defaults.project_prefix)),
        prompt=_prompt_settings(data, defaults.prompt),
        voices={_text(name): _voice(value) for name, value in data.get("voices", {}).items()},
    )


def _prompt_settings(data: dict, defaults: PromptSettings) -> PromptSettings:
    scale = data.get("intensity_scale", defaults.intensity_scale)
    if scale not in INTENSITY_SCALES or isinstance(scale, bool):
        raise ValueError(f"intensity_scale must be one of {INTENSITY_SCALES}, got {scale!r}")
    if "onomatopoeia" in data:
        rules = tuple(OnomatopoeiaRule(_texts(r["keywords"]), _texts(r["sounds"])) for r in data["onomatopoeia"])
    else:
        rules = defaults.onomatopoeia
    fallback = _texts(data["default_onomatopoeia"]) if "default_onomatopoeia" in data else defaults.default_onomatopoeia
    # Prompt building picks sounds by index: an empty list would have nothing to pick.
    if not fallback or any(not rule.sounds or not rule.keywords for rule in rules):
        raise ValueError("onomatopoeia rules and default_onomatopoeia need at least one value")
    return PromptSettings(scale, rules, fallback)


def _voice(value: dict) -> VoiceAssignment:
    return VoiceAssignment(_text(value["voice_id"]), _text(value.get("description", "")))


def _optional_path(value: object) -> Path | None:
    return None if value in (None, "") else Path(_text(value))


def _path_text(value: Path | None) -> str | None:
    return None if value is None else str(value)


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"expected a string, got {value!r}")
    return value


def _texts(values: object) -> tuple[str, ...]:
    if not isinstance(values, list):
        raise TypeError(f"expected a list of strings, got {values!r}")
    return tuple(_text(value) for value in values)
