"""Where a generation run writes its files. Shared by the pipeline and the existing-file detection.

Layout of one run for one character:

    <output_root>/<character>/<prefix>_<character>_<YYYY-MM-DD_HHMM>/
        <prefix>_<character>_<YYYY-MM-DD_HHMM>.rpp
        Audio/<file_name>.wav

Each run gets its own folder, so a later run (even forced) never overwrites the
media of an earlier project.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

AUDIO_FOLDER_NAME = "Audio"
TIMESTAMP_FORMAT = "%Y-%m-%d_%H%M"
PROJECT_EXTENSION = ".rpp"


@dataclass(frozen=True)
class RunPaths:
    """Paths of one run for one character.

    Attributes:
        folder: Run folder holding the project and its audio.
        project_file: The .rpp file.
        audio_folder: Folder of the generated WAV files.
    """

    folder: Path
    project_file: Path
    audio_folder: Path


def character_output_folder(output_root: Path, character: str) -> Path:
    """Return the folder holding every run of a character (`<output_root>/<character>`)."""
    return output_root / character


def run_paths(output_root: Path, prefix: str, character: str, started_at: datetime) -> RunPaths:
    """Return the paths of a run, named `<prefix>_<character>_<YYYY-MM-DD_HHMM>`.

    Args:
        output_root: Generation output folder chosen by the user.
        prefix: Project prefix from the configuration, e.g. "Demo".
        character: Character name, e.g. "Testchar".
        started_at: Run start time from the injected clock.

    Raises:
        ValueError: `prefix` or `character` is empty.
    """
    if not prefix or not character:
        raise ValueError("Project prefix and character must not be empty")
    stem = f"{prefix}_{character}_{started_at.strftime(TIMESTAMP_FORMAT)}"
    folder = character_output_folder(output_root, character) / stem
    return RunPaths(folder, folder / f"{stem}{PROJECT_EXTENSION}", folder / AUDIO_FOLDER_NAME)
