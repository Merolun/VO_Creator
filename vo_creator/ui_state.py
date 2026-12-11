"""Non-graphical state and rules of the user interface (French messages). Owner: ticket #9.

No tkinter here: character list, form validation, request building, French
texts for errors, progress events and reports.
"""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from vo_creator import errors
from vo_creator.config import AppConfig
from vo_creator.elevenlabs import Credits
from vo_creator.models import INTENSITY_SCALES, OnomatopoeiaRule, PromptSettings, VoEntry
from vo_creator.pipeline import (
    ExecutionRequest,
    Plan,
    PlanRequest,
    ProgressEvent,
    ProgressKind,
    RunReport,
)

FolderFinder = Callable[[Path, str], tuple[Path, ...]]

_RULE_SEPARATOR = "="
_LIST_SEPARATOR = "|"
_DEFAULT_MARK = "*"
STATUS_READY = "✅ Prêt"
STATUS_EXCLUDED = "— Exclu"
STATUS_NO_VOICE = "⚠ Voix manquante"
STATUS_PICK_FOLDER = "⚠ Dossier à choisir"


@dataclass
class CharacterRow:
    """A detected character as shown in the list."""

    name: str
    file_count: int
    checked: bool = True
    candidates: tuple[Path, ...] = ()
    folder: Path | None = None


@dataclass
class CharacterList:
    """Characters of a sheet with rename, merge, selection and folder choice.

    `entries` always carries the current (renamed) character of each file.
    """

    entries: tuple[VoEntry, ...]
    _unchecked: set[str] = field(default_factory=set)
    _folders: dict[str, tuple[tuple[Path, ...], Path | None]] = field(default_factory=dict)

    @property
    def rows(self) -> tuple[CharacterRow, ...]:
        """Rows in order of first appearance."""
        counts = Counter(e.character for e in self.entries)
        rows = []
        for name, count in counts.items():
            candidates, folder = self._folders.get(name, ((), None))
            rows.append(CharacterRow(name, count, name not in self._unchecked, candidates, folder))
        return tuple(rows)

    @property
    def checked_names(self) -> tuple[str, ...]:
        """Names of the checked characters, in display order."""
        return tuple(r.name for r in self.rows if r.checked)

    def merge(self, names: Iterable[str], target: str) -> None:
        """Rename `names` to `target`; with several names (or an existing target) they are merged.

        Raises:
            ValueError: `target` is blank or a name is unknown.
        """
        sources = set(names)
        target = target.strip()
        known = {e.character for e in self.entries}
        if not target or not sources or not sources <= known:
            raise ValueError("Nom de personnage vide ou inconnu.")
        self.entries = tuple(replace(e, character=target) if e.character in sources else e for e in self.entries)
        for name in sources | {target}:
            self._folders.pop(name, None)
        self._unchecked -= sources | {target}

    def set_checked(self, name: str, checked: bool) -> None:
        """Check or uncheck a character."""
        (self._unchecked.discard if checked else self._unchecked.add)(name)

    def set_folder(self, name: str, folder: Path | None) -> None:
        """Choose the Originals folder of a character among its candidates (or None)."""
        candidates, _ = self._folders.get(name, ((), None))
        self._folders[name] = (candidates, folder)

    def detect_folders(self, assets_root: Path | None, finder: FolderFinder) -> None:
        """Look for the folder of every character; a single candidate is chosen automatically."""
        self._folders.clear()
        if assets_root is None:
            return
        for row in self.rows:
            found = finder(assets_root, row.name)
            self._folders[row.name] = (found, found[0] if len(found) == 1 else None)


@dataclass(frozen=True)
class FormValues:
    """Raw values of the settings form (paths as typed)."""

    spreadsheet_path: str
    sheet_name: str
    assets_root: str
    template_path: str
    output_root: str
    prompt: PromptSettings
    force_regeneration: bool = False


def _path_or_none(text: str) -> Path | None:
    return Path(text.strip()) if text.strip() else None


def to_config(form: FormValues, previous: AppConfig, voices: dict) -> AppConfig:
    """Build the config to save from the form and the voices (never the API key)."""
    return replace(
        previous,
        spreadsheet_path=_path_or_none(form.spreadsheet_path),
        sheet_name=form.sheet_name,
        assets_root=_path_or_none(form.assets_root),
        template_path=_path_or_none(form.template_path),
        output_root=_path_or_none(form.output_root),
        prompt=form.prompt,
        voices=dict(voices),
    )


def format_onomatopoeia(settings: PromptSettings) -> str:
    """Render the onomatopoeia table as editable text, one rule per line."""
    join = f" {_LIST_SEPARATOR} ".join
    lines = [f"{', '.join(r.keywords)} {_RULE_SEPARATOR} {join(r.sounds)}" for r in settings.onomatopoeia]
    lines.append(f"{_DEFAULT_MARK} {_RULE_SEPARATOR} {join(settings.default_onomatopoeia)}")
    return "\n".join(lines)


def parse_onomatopoeia(text: str, intensity_scale: int) -> PromptSettings:
    """Parse the text produced by `format_onomatopoeia`.

    Raises:
        ValueError: Malformed line, missing sounds or keywords, or no default line (French message).
    """
    rules: list[OnomatopoeiaRule] = []
    default: tuple[str, ...] = ()
    for line in filter(None, (raw.strip() for raw in text.splitlines())):
        left, sep, right = line.partition(_RULE_SEPARATOR)
        sounds = tuple(s.strip() for s in right.split(_LIST_SEPARATOR) if s.strip())
        keywords = tuple(k.strip() for k in left.split(",") if k.strip())
        if not sep or not sounds or not keywords:
            raise ValueError(f"Ligne d'onomatopées invalide : « {line} ».")
        if keywords == (_DEFAULT_MARK,):
            default = sounds
        else:
            rules.append(OnomatopoeiaRule(keywords, sounds))
    if not default:
        raise ValueError(f"Il manque la ligne par défaut (« {_DEFAULT_MARK} {_RULE_SEPARATOR} ... »).")
    return PromptSettings(intensity_scale, tuple(rules), default)


def validate_form(form: FormValues, characters: CharacterList, voices: dict) -> list[str]:
    """Return the French problems that forbid planning a run; empty when ready."""
    problems = []
    if not _is_file(form.spreadsheet_path):
        problems.append("Choisissez un tableur .xlsx existant.")
    if not form.sheet_name:
        problems.append("Choisissez un onglet.")
    if not _is_file(form.template_path):
        problems.append("Choisissez un gabarit .rpp existant.")
    if not form.output_root.strip():
        problems.append("Choisissez un dossier de sortie.")
    if form.prompt.intensity_scale not in INTENSITY_SCALES:
        problems.append("Échelle d'intensité invalide.")
    problems += _character_problems(characters, voices)
    return problems


def _is_file(text: str) -> bool:
    return bool(text.strip()) and Path(text.strip()).is_file()


def _character_problems(characters: CharacterList, voices: dict) -> list[str]:
    checked = [r for r in characters.rows if r.checked]
    if not checked:
        return ["Cochez au moins un personnage."]
    problems = []
    no_voice = [r.name for r in checked if not _has_voice(r.name, voices)]
    if no_voice:
        problems.append(f"Aucune voix pour : {', '.join(no_voice)}.")
    ambiguous = [r.name for r in checked if _needs_folder_choice(r)]
    if ambiguous:
        problems.append(f"Plusieurs dossiers possibles, choisissez-en un pour : {', '.join(ambiguous)}.")
    return problems


def _has_voice(name: str, voices: dict) -> bool:
    return bool(voices.get(name) and voices[name].voice_id)


def _needs_folder_choice(row: CharacterRow) -> bool:
    return len(row.candidates) > 1 and row.folder is None


def row_status(row: CharacterRow, voices: dict) -> str:
    """Return the French readiness status of a character, as shown in the character list.

    Unchecked characters are "excluded"; a checked one is ready only with a voice and,
    when several Originals folders match, a chosen folder.
    """
    if not row.checked:
        return STATUS_EXCLUDED
    if not _has_voice(row.name, voices):
        return STATUS_NO_VOICE
    if _needs_folder_choice(row):
        return STATUS_PICK_FOLDER
    return STATUS_READY


@dataclass(frozen=True)
class PreviewRow:
    """One file of the pre-generation preview: its name, the exact text sent, and whether it is a placeholder sound."""

    file_name: str
    text: str
    needs_review: bool


def preview_rows(plan: Plan) -> tuple[PreviewRow, ...]:
    """Return one preview row per file to generate, in plan order."""
    return tuple(
        PreviewRow(f.entry.file_name, f.prompt.text, f.prompt.needs_review)
        for character in plan.characters
        for f in character.to_generate
    )


def folder_warnings(characters: CharacterList) -> list[str]:
    """French warnings for checked characters without any folder (everything will be generated)."""
    names = [r.name for r in characters.rows if r.checked and not r.candidates]
    if not names:
        return []
    return [f"Aucun dossier trouvé pour : {', '.join(names)}. Tous les fichiers seront générés."]


def build_plan_request(form: FormValues, characters: CharacterList) -> PlanRequest:
    """Build the pipeline plan request from the validated form and character list."""
    rows = {r.name: r for r in characters.rows}
    names = characters.checked_names
    return PlanRequest(
        characters=names,
        character_folders={n: rows[n].folder for n in names},
        output_root=Path(form.output_root.strip()),
        prompt_settings=form.prompt,
        force_regeneration=form.force_regeneration,
    )


def build_execution_request(form: FormValues, voices: dict, characters: Iterable[str]) -> ExecutionRequest:
    """Build the pipeline execution request for the given characters."""
    return ExecutionRequest(
        voices={name: voices[name].voice_id for name in characters},
        template_path=Path(form.template_path.strip()),
        output_root=Path(form.output_root.strip()),
    )


def describe_error(error: Exception) -> str:
    """Return a French message for any error shown to the user."""
    match error:
        case errors.SheetNotFoundError():
            return f"Onglet « {error.sheet_name} » introuvable."
        case errors.HeaderRowNotFoundError():
            return f"L'onglet « {error.sheet_name} » n'a pas de ligne d'en-têtes « SOUND FILE REFERENCE »."
        case errors.MissingColumnError():
            return f"L'onglet « {error.sheet_name} » n'a pas de colonne « {error.column} »."
        case errors.InvalidVariationError():
            return f"Ligne {error.row_number} : valeur de VARIATIONS invalide ({error.value!r})."
        case errors.SpreadsheetError():
            return f"Tableur illisible : {error}"
        case errors.InvalidIntensityError():
            return f"{error.file_name} : intensité « {error.value} » hors de l'échelle 1-{error.scale}."
        case errors.AuthenticationError():
            return f"Clé API refusée par ElevenLabs. {error}"
        case errors.QuotaExceededError():
            return f"Crédits ElevenLabs épuisés. {error}"
        case errors.RetryableNetworkError():
            return f"Problème réseau avec ElevenLabs. {error}"
        case errors.ElevenLabsError():
            return f"ElevenLabs a refusé la requête. {error}"
        case errors.TemplateError():
            return f"Gabarit REAPER illisible : {error}"
        case errors.ConfigError():
            return f"Configuration invalide : {error}"
        case errors.MissingVoiceError():
            return f"Aucune voix pour : {', '.join(error.characters)}."
        case OSError():
            return f"Erreur de fichier : {error}"
        case _:
            return f"Erreur : {error}"


_EVENT_TEXT = {
    ProgressKind.GENERATED: "Généré",
    ProgressKind.RETRYING: "Nouvel essai",
    ProgressKind.FAILED: "Échec",
    ProgressKind.FORMAT_FALLBACK: "Repli en WAV 24 kHz (le forfait refuse le 48 kHz)",
    ProgressKind.PROJECT_WRITTEN: "Projet écrit",
    ProgressKind.STOPPED: "Lot arrêté",
    ProgressKind.CANCELLED: "Génération annulée",
}


def format_progress(event: ProgressEvent) -> str:
    """Return one French journal line for a progress event."""
    parts = [f"[{event.done}/{event.total}]", _EVENT_TEXT[event.kind]]
    parts += [part for part in (event.subject, event.detail) if part]
    return " ".join(parts)


def format_plan_summary(file_count: int, character_count: int) -> str:
    """Return the summary shown above the preview, before spending credits."""
    return f"{file_count} fichier(s) à générer, {character_count} caractère(s) à envoyer à ElevenLabs."


def format_report(report: RunReport) -> str:
    """Return the French end-of-run report."""
    lines = [
        f"Générés : {len(report.generated)}",
        f"Sautés (déjà présents) : {len(report.skipped_existing)}",
        f"Échecs : {len(report.failed)}",
        *(f"  - {f.file_name} : {f.reason}" for f in report.failed),
        f"À vérifier (onomatopées) : {len(report.needs_review)}",
        *(f"  - {name}" for name in report.needs_review),
        *(f"Projet : {path}" for path in report.projects),
    ]
    if report.used_fallback_format:
        lines.append("Repli en WAV 24 kHz utilisé.")
    if report.stopped_reason:
        lines.append(f"Lot arrêté : {report.stopped_reason}")
    if report.cancelled:
        lines.append("Génération annulée par l'utilisateur : les fichiers restants n'ont pas été générés.")
    return "\n".join(lines)


def format_credits(credits: Credits) -> str:
    """Return the French result of a successful API key test."""
    return f"✅ Clé valide : {credits.remaining:,} caractères restants sur {credits.limit:,}".replace(",", " ")
