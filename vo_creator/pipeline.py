"""Planning (no network) and executing a generation run. Owner: ticket #10.

Typical use by the UI:
    contents = spreadsheet.read_sheet(path, sheet)           # possibly with renamed characters
    plan = pipeline.plan_run(contents.entries, plan_request)  # shows file and character counts
    report = pipeline.execute_run(plan, execution_request, client, clock, on_progress)
"""

import enum
import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PureWindowsPath

from vo_creator.audio import pcm_duration_seconds, pcm_to_wav
from vo_creator.elevenlabs import FALLBACK_FORMAT, PREFERRED_FORMAT, SpeechSynthesizer, SynthesisResult
from vo_creator.errors import (
    AudioFormatError,
    AuthenticationError,
    ElevenLabsError,
    MissingVoiceError,
    OutputFormatNotAllowedError,
    QuotaExceededError,
    RetryableNetworkError,
    TemplateError,
)
from vo_creator.existing import find_existing_names
from vo_creator.layout import AUDIO_FOLDER_NAME, RunPaths, character_output_folder, run_paths
from vo_creator.models import PromptResult, PromptSettings, VoEntry
from vo_creator.prompt import build_prompt
from vo_creator.reaper import ReaperItem, build_project

NETWORK_RETRY_COUNT = 3
"""Retries after a first failed attempt on `RetryableNetworkError` (4 attempts in all)."""

RETRY_DELAY_SECONDS = 2.0
"""Pause before the first retry; it grows linearly with the retry number."""

_TEMP_SUFFIX = ".tmp"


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
    """

    voices: Mapping[str, str]
    template_path: Path
    output_root: Path


class ProgressKind(enum.Enum):
    """Kind of a progress event."""

    GENERATED = "generated"
    RETRYING = "retrying"
    FAILED = "failed"
    FORMAT_FALLBACK = "format_fallback"
    PROJECT_WRITTEN = "project_written"
    STOPPED = "stopped"
    CANCELLED = "cancelled"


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
        cancelled: True when the user cancelled the run (`should_stop` returned True).
    """

    generated: tuple[str, ...]
    skipped_existing: tuple[str, ...]
    failed: tuple[FailedFile, ...]
    needs_review: tuple[str, ...]
    projects: tuple[Path, ...]
    used_fallback_format: bool
    stopped_reason: str | None
    cancelled: bool = False


def plan_run(entries: Sequence[VoEntry], request: PlanRequest) -> Plan:
    """Compute what a run would generate, without network.

    Keeps the entries of the selected characters, builds their text with
    `prompt.build_prompt`, and unless `force_regeneration` skips files found by
    `existing.find_existing_names` (Originals folder + previous runs).

    Raises:
        ValueError: A selected character has no entry.
        InvalidIntensityError: An entry has an out-of-scale intensity.
    """
    return Plan(tuple(_plan_character(name, entries, request) for name in request.characters))


def _plan_character(name: str, entries: Sequence[VoEntry], request: PlanRequest) -> CharacterPlan:
    own = [entry for entry in entries if entry.character == name]
    if not own:
        raise ValueError(f"No entry for character {name!r}")
    folder = request.character_folders.get(name)
    existing: frozenset[str] = frozenset()
    if not request.force_regeneration:
        existing = find_existing_names(folder, character_output_folder(request.output_root, name))
    skipped = tuple(e for e in own if e.file_name.lower() in existing)
    todo = tuple(
        PlannedFile(e, build_prompt(e, request.prompt_settings)) for e in own if e.file_name.lower() not in existing
    )
    return CharacterPlan(name, folder, todo, skipped)


def execute_run(
    plan: Plan,
    request: ExecutionRequest,
    synthesizer: SpeechSynthesizer,
    clock: Callable[[], datetime],
    on_progress: Callable[[ProgressEvent], None],
    sleep: Callable[[float], None] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
) -> RunReport:
    """Generate the planned files and write one REAPER project per character.

    - Cancellation: `should_stop()` is checked before each file; when True the run
      stops (CANCELLED event, `RunReport.cancelled`); the file being generated
      finishes and projects are still written for files generated so far.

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
    missing = tuple(c.character for c in plan.characters if c.to_generate and not request.voices.get(c.character))
    if missing:
        raise MissingVoiceError(missing)
    template = _read_template(request.template_path)
    return _Run(plan, request, synthesizer, on_progress, sleep, template, clock(), should_stop).execute()


def _read_template(path: Path) -> str:
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise TemplateError(f"Cannot read the template {path}: {error}") from error
    build_project(text, [], None)  # validates the template before any network call
    return text


class _Run:
    """State of one `execute_run` call."""

    def __init__(
        self,
        plan: Plan,
        request: ExecutionRequest,
        synthesizer: SpeechSynthesizer,
        on_progress: Callable[[ProgressEvent], None],
        sleep: Callable[[float], None],
        template: str,
        started_at: datetime,
        should_stop: Callable[[], bool],
    ) -> None:
        self.plan = plan
        self.request = request
        self.synthesizer = synthesizer
        self.on_progress = on_progress
        self.sleep = sleep
        self.template = template
        self.started_at = started_at
        self.should_stop = should_stop
        self.cancelled = False
        self.format = PREFERRED_FORMAT
        self.used_fallback = False
        self.stopped_reason: str | None = None
        self.done = 0
        self.generated: list[str] = []
        self.needs_review: list[str] = []
        self.failed: list[FailedFile] = []
        self.projects: list[Path] = []

    def execute(self) -> RunReport:
        for character in self.plan.characters:
            self._run_character(character)
            if self.stopped_reason is not None or self.cancelled:
                break
        skipped = tuple(e.file_name for c in self.plan.characters for e in c.skipped_existing)
        return RunReport(
            tuple(self.generated), skipped, tuple(self.failed), tuple(self.needs_review),
            tuple(self.projects), self.used_fallback, self.stopped_reason, self.cancelled,
        )

    def _emit(self, kind: ProgressKind, subject: str, detail: str = "") -> None:
        self.on_progress(ProgressEvent(kind, self.done, self.plan.total_files, subject, detail))

    def _run_character(self, character: CharacterPlan) -> None:
        if not character.to_generate:
            return
        name = character.character
        paths = run_paths(self.request.output_root, name, self.started_at)
        paths.audio_folder.mkdir(parents=True, exist_ok=True)
        items = []
        for planned in character.to_generate:
            if self.should_stop():
                self.cancelled = True
                self._emit(ProgressKind.CANCELLED, "")
                break
            try:
                item = self._generate_file(planned, self.request.voices[name], paths)
            except (AuthenticationError, QuotaExceededError) as error:
                self.stopped_reason = str(error)
                self._emit(ProgressKind.STOPPED, "", str(error))
                break
            if item is not None:
                items.append(item)
        if items:
            self._write_project(character, paths, items)

    def _generate_file(self, planned: PlannedFile, voice: str, paths: RunPaths) -> ReaperItem | None:
        name = planned.entry.file_name
        try:
            result = self._synthesize(planned, voice)
            wav = pcm_to_wav(result.pcm, result.sample_rate)
            duration = pcm_duration_seconds(result.pcm, result.sample_rate)
            if duration <= 0:
                # An empty clip cannot be placed as a REAPER item.
                raise AudioFormatError("ElevenLabs returned empty audio")
        except (AuthenticationError, QuotaExceededError):
            raise
        except (ElevenLabsError, AudioFormatError) as error:
            self.done += 1
            self.failed.append(FailedFile(name, str(error)))
            self._emit(ProgressKind.FAILED, name, str(error))
            return None
        _write_atomically(paths.audio_folder / f"{name}.wav", wav)
        self.done += 1
        self.generated.append(name)
        if planned.prompt.needs_review:
            self.needs_review.append(name)
        self._emit(ProgressKind.GENERATED, name)
        wav_path = PureWindowsPath(AUDIO_FOLDER_NAME) / f"{name}.wav"
        return ReaperItem(name, planned.entry.track_prefix, planned.entry.group, wav_path, duration)

    def _synthesize(self, planned: PlannedFile, voice: str) -> SynthesisResult:
        retries = 0
        while True:
            try:
                return self.synthesizer.synthesize(planned.prompt.text, voice, self.format)
            except OutputFormatNotAllowedError as error:
                if self.format is FALLBACK_FORMAT:
                    raise
                self._switch_to_fallback(str(error))
            except RetryableNetworkError as error:
                if retries >= NETWORK_RETRY_COUNT:
                    raise
                retries += 1
                self._emit(ProgressKind.RETRYING, planned.entry.file_name, str(error))
                self.sleep(RETRY_DELAY_SECONDS * retries)

    def _switch_to_fallback(self, detail: str) -> None:
        self.format = FALLBACK_FORMAT
        self.used_fallback = True
        self._emit(ProgressKind.FORMAT_FALLBACK, "", detail)

    def _write_project(self, character: CharacterPlan, paths: RunPaths, items: list[ReaperItem]) -> None:
        folder = None if character.character_folder is None else PureWindowsPath(character.character_folder)
        text = build_project(self.template, items, folder)
        paths.project_file.write_bytes(text.encode("utf-8"))  # bytes: keep the template's line endings
        self.projects.append(paths.project_file)
        self._emit(ProgressKind.PROJECT_WRITTEN, str(paths.project_file))


def _write_atomically(target: Path, data: bytes) -> None:
    """Write `data` to a temporary sibling then rename it, so `target` is never truncated."""
    temporary = target.with_name(target.name + _TEMP_SUFFIX)
    try:
        temporary.write_bytes(data)
        os.replace(temporary, target)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
