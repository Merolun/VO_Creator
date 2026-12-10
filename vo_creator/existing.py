"""Detection of sound files that already exist and must not be generated again. Owner: ticket #8."""

from pathlib import Path

from vo_creator.layout import AUDIO_FOLDER_NAME

AUDIO_EXTENSIONS = frozenset({".wav", ".ogg", ".mp3", ".flac", ".aif", ".aiff", ".m4a"})


def find_character_folders(assets_root: Path, character: str) -> tuple[Path, ...]:
    """Find the folders of a character under the assets root.

    Searches `assets_root` recursively for directories whose name equals
    `character`, ignoring case (e.g. `<root>/Allies/Testchar`).

    Args:
        assets_root: Root of the Wwise Originals voice assets, e.g. `...\\Voices\\English(US)`.
        character: Character name as deduced from the spreadsheet.

    Returns:
        Matching folders sorted by path; empty when none (or when `assets_root`
        does not exist), several when the choice is ambiguous.

    Raises:
        ValueError: `character` is empty.
    """
    _require_name(character)
    wanted = character.lower()
    matches = [folder for folder in _directories_under(assets_root) if folder.name.lower() == wanted]
    return tuple(sorted(matches))


def find_existing_names(character_folder: Path | None, character_output: Path) -> frozenset[str]:
    """Return the names of sound files already present for a character.

    Collects, recursively, audio files (any common audio extension such as .wav,
    .ogg, .mp3, .flac, .aif/.aiff, any case) from:
    - `character_folder` (the character's Originals folder), when not None;
    - every directory named `Audio` (any case) under `character_output`, i.e. the
      previous generations (see `vo_creator.layout`).
    Missing folders contribute nothing.

    Args:
        character_folder: The chosen character folder, or None when none was found.
        character_output: `layout.character_output_folder(output_root, character)`.

    Returns:
        File names without extension, lowercased, to compare with
        `VoEntry.file_name.lower()`.
    """
    folders = [] if character_folder is None else [character_folder]
    folders += _audio_folders_under(character_output)
    return frozenset(path.stem.lower() for folder in folders for path in _audio_files_under(folder))


def _require_name(character: str) -> None:
    if not character:
        raise ValueError("Character name must not be empty")


def _directories_under(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return [path for path in root.rglob("*") if path.is_dir()]


def _audio_folders_under(root: Path) -> list[Path]:
    audio_name = AUDIO_FOLDER_NAME.lower()
    return [folder for folder in _directories_under(root) if folder.name.lower() == audio_name]


def _audio_files_under(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return [path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS]
