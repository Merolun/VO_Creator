"""Typed error hierarchy shared by every module.

Every error raised on purpose by VO Creator derives from `VoCreatorError`, so the
UI can catch one type and show its message. Messages are in English; the UI maps
error types (and their attributes) to French text when it needs to.
"""


class VoCreatorError(Exception):
    """Base class of every error raised on purpose by VO Creator."""


# --- Spreadsheet ------------------------------------------------------------


class SpreadsheetError(VoCreatorError):
    """The spreadsheet cannot be read or is not a valid VO spreadsheet."""


class SheetNotFoundError(SpreadsheetError):
    """The requested sheet does not exist in the workbook."""

    def __init__(self, sheet_name: str, available: tuple[str, ...]) -> None:
        self.sheet_name = sheet_name
        self.available = available
        super().__init__(f"Sheet {sheet_name!r} not found; available sheets: {', '.join(available)}")


class HeaderRowNotFoundError(SpreadsheetError):
    """No row of the sheet contains the mandatory `SOUND FILE REFERENCE` header."""

    def __init__(self, sheet_name: str) -> None:
        self.sheet_name = sheet_name
        super().__init__(f"Sheet {sheet_name!r} has no 'SOUND FILE REFERENCE' header row")


class MissingColumnError(SpreadsheetError):
    """A mandatory column is absent from the header row."""

    def __init__(self, sheet_name: str, column: str) -> None:
        self.sheet_name = sheet_name
        self.column = column
        super().__init__(f"Sheet {sheet_name!r} has no {column!r} column")


class InvalidVariationError(SpreadsheetError):
    """A `VARIATIONS` cell is not a positive integer where one is needed."""

    def __init__(self, row_number: int, value: object) -> None:
        self.row_number = row_number
        self.value = value
        super().__init__(f"Row {row_number}: invalid VARIATIONS value {value!r}")


# --- Prompt building --------------------------------------------------------


class PromptError(VoCreatorError):
    """The text sent to ElevenLabs cannot be built from an entry."""


class InvalidIntensityError(PromptError):
    """A numeric intensity is outside the configured scale."""

    def __init__(self, file_name: str, value: str, scale: int) -> None:
        self.file_name = file_name
        self.value = value
        self.scale = scale
        super().__init__(f"{file_name}: intensity {value!r} is outside the 1-{scale} scale")


# --- ElevenLabs -------------------------------------------------------------


class ElevenLabsError(VoCreatorError):
    """ElevenLabs rejected a request for a reason that retrying will not fix.

    Raised as is for requests rejected for other reasons than the subclasses
    (invalid voice_id, validation error...): the pipeline marks the file as failed
    without retrying and goes on with the batch.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        self.status = status
        super().__init__(message)


class RetryableNetworkError(ElevenLabsError):
    """Network failure, timeout, rate limit or transient server error: retrying may succeed."""


class AuthenticationError(ElevenLabsError):
    """The API key is missing, invalid or not allowed: the whole batch must stop."""


class QuotaExceededError(ElevenLabsError):
    """The account has no credits or quota left: the whole batch must stop."""


class OutputFormatNotAllowedError(ElevenLabsError):
    """The subscription does not allow the requested output format (e.g. pcm_48000)."""


# --- Audio, REAPER, configuration, pipeline ---------------------------------


class AudioFormatError(VoCreatorError):
    """Audio data does not match the expected format (16-bit mono PCM)."""


class TemplateError(VoCreatorError):
    """The REAPER template cannot be read or is not a REAPER project."""


class ConfigError(VoCreatorError):
    """The configuration file exists but is not valid JSON or has invalid values."""


class MissingVoiceError(VoCreatorError):
    """At least one selected character has no voice_id assigned."""

    def __init__(self, characters: tuple[str, ...]) -> None:
        self.characters = characters
        super().__init__(f"No voice assigned to: {', '.join(characters)}")
