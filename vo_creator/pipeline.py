"""Planning (no network) and executing a generation run. Owner: ticket #10.

Typical use by the UI:
    contents = spreadsheet.read_sheet(path, sheet)           # possibly with renamed characters
    plan = pipeline.plan_run(contents.entries, plan_request)  # shows file and character counts
    report = pipeline.execute_run(plan, execution_request, client, clock, on_progress)
"""

import enum
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from vo_creator.elevenlabs import SpeechSynthesizer
from vo_creator.models import PromptResult, PromptSettings, VoEntry

NETWORK_RETRY_COUNT = 3
"""Retries after a first failed attempt on `RetryableNetworkError` (4 attempts in all)."""


@dataclass(frozen=True)
class PlanRequest:
    """What to plan.

    Attributes:
        characters: Selected characters, in display order.
        character_folders: Chosen Originals folder per selected character; None
            (or absent) when none was found, which makes every file "to generate".
        output_root: Generation output folder (see `vo_creator.layout`).
        prompt_settings: Intensity scale and onomatopoeia table.
        force_regeneration: When True, existing files are not skipped.
    """

    characters: tuple[str, ...]
    character_folders: Mapping[str, Path | None]
    output_root: Path
    prompt_settings: PromptSettings
    force_regeneration: bool = False


@dataclass(frozen=True)
class PlannedFile:
    """A file to generate and the text to send for it."""

    entry: VoEntry
    prompt: PromptResult


@dataclass(frozen=True)
class CharacterPlan:
    """Plan of one character.

    Attributes:
        character: Character name.
        character_folder: Originals folder (render destination), or None.
        to_generate: Files to generate, in spreadsheet order.
        skipped_existing: Entries skipped because the file already exists.
    """

    character: str
    character_folder: Path | None
    to_generate: tuple[PlannedFile, ...]
    skipped_existing: tuple[VoEntry, ...]


@dataclass(frozen=True)
class Plan:
    """Plan of a run, one `CharacterPlan` per selected character in selection order."""

    characters: tuple[CharacterPlan, ...]

    @property
    def total_files(self) -> int:
        """Number of files to generate."""
        return sum(len(c.to_generate) for c in self.characters)

    @property
    def total_characters(self) -> int:
        """Number of text characters to send (sum of `len(prompt.text)`), i.e. the credit cost."""
        return sum(len(f.prompt.text) for c in self.characters for f in c.to_generate)


@dataclass(frozen=True)
class ExecutionRequest:
    """Settings needed to execute a plan.

    Attributes:
        voices: voice_id per character.
        template_path: REAPER template (.rpp).
        output_root: Same output folder as in `PlanRequest`.
        project_prefix: Project name prefix, e.g. "Demo".
    """

    voices: Mapping[str, str]
    template_path: Path
    output_root: Path
    project_prefix: str


class ProgressKind(enum.Enum):
    """Kind of a progress event."""

    GENERATED = "generated"
    RETRYING = "retrying"
    FAILED = "failed"
    FORMAT_FALLBACK = "format_fallback"
    PROJECT_WRITTEN = "project_written"
    STOPPED = "stopped"


@dataclass(frozen=True)
class ProgressEvent:
    """Progress notification, emitted from the worker thread.

    Attributes:
        kind: What happened.
        done: Files processed so far (generated or failed).
        total: `Plan.total_files`.
        subject: File name, or project path for PROJECT_WRITTEN, or "" for STOPPED.
        detail: Human-readable detail (error message...), may be "".
    """

    kind: ProgressKind
    done: int
    total: int
    subject: str
    detail: str = ""


@dataclass(frozen=True)
class FailedFile:
    """A file that could not be generated, with the error message."""

    file_name: str
    reason: str


@dataclass(frozen=True)
class RunReport:
    """Outcome of a run.

    Attributes:
        generated: File names written, in generation order.
        skipped_existing: File names skipped because they already existed.
        failed: Files given up after retries or rejected.
        needs_review: Generated file names whose text is an onomatopoeia placeholder.
        projects: .rpp files written (one per character with at least one generated file).
        used_fallback_format: True when pcm_48000 was refused and pcm_24000 used.
        stopped_reason: Message of the authentication/quota error that stopped the batch, or None.
    """

    generated: tuple[str, ...]
    skipped_existing: tuple[str, ...]
    failed: tuple[FailedFile, ...]
    needs_review: tuple[str, ...]
    projects: tuple[Path, ...]
    used_fallback_format: bool
    stopped_reason: str | None


def plan_run(entries: Sequence[VoEntry], request: PlanRequest) -> Plan:
    """Compute what a run would generate, without network.

    Keeps the entries of the selected characters, builds their text with
    `prompt.build_prompt`, and unless `force_regeneration` skips files found by
    `existing.find_existing_names` (Originals folder + previous runs).

    Raises:
        ValueError: A selected character has no entry.
        InvalidIntensityError: An entry has an out-of-scale intensity.
    """
    raise NotImplementedError


def execute_run(
    plan: Plan,
    request: ExecutionRequest,
    synthesizer: SpeechSynthesizer,
    clock: Callable[[], datetime],
    on_progress: Callable[[ProgressEvent], None],
    sleep: Callable[[float], None] = time.sleep,
) -> RunReport:
    """Generate the planned files and write one REAPER project per character.

    - Formats: `PREFERRED_FORMAT`; on `OutputFormatNotAllowedError` switch to
      `FALLBACK_FORMAT` for the rest of the run (FORMAT_FALLBACK event).
    - `RetryableNetworkError`: up to `NETWORK_RETRY_COUNT` retries (with `sleep`
      between them), then the file is failed and the run goes on. Other
      `ElevenLabsError`: file failed, no retry. `AuthenticationError` /
      `QuotaExceededError`: the run stops (STOPPED event, `stopped_reason` set);
      projects are still written for files generated so far.
    - Each WAV goes to `layout.run_paths(...).audio_folder / f"{file_name}.wav"`,
      written to a temporary file then renamed, so no truncated file is left.
    - `clock()` is called once per run; its value names every project of the run.
    - Projects contain only generated files and render to the character folder
      (template `RENDER_FILE` kept when the folder is None).

    Raises:
        MissingVoiceError: A planned character with files to generate has no voice (raised before any call).
        TemplateError: The template cannot be read (raised before any call).
        OSError: The output folder cannot be written.
    """
    raise NotImplementedError
