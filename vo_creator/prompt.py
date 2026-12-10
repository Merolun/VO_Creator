"""Building the text sent to ElevenLabs eleven_v3 from an entry. Owner: ticket #4."""

from vo_creator.errors import InvalidIntensityError
from vo_creator.models import INTENSITY_SCALES, PromptResult, PromptSettings, VoEntry

INTENSITY_WORDS = ("slightly", "mildly", "moderately", "very", "extremely")
"""Words for intensity steps, weakest first; a scale of 10 uses each word for two numbers."""
FIRST_VARIATION = 1


def build_prompt(entry: VoEntry, settings: PromptSettings) -> PromptResult:
    """Build the final text `[<intensity> <mood>] <text>` for one entry. Pure function.

    Rules:
    - Text: `revised`, else the first non-empty line of `suggested`, else `literal`.
    - No text: onomatopoeia from the first rule of `settings.onomatopoeia` whose
      keyword matches a `_`-separated token of `file_name` (case-insensitive), else
      `settings.default_onomatopoeia`; the sound is `sounds[(variation - 1) % len(sounds)]`
      and `needs_review` is True.
    - Mood: kept as is if already wrapped in `[...]`, else wrapped; no tag when empty.
    - Intensity: a number 1..scale maps to slightly, mildly, moderately, very,
      extremely (scale 10: same words by pairs 1-2, 3-4...); a non-numeric value is
      used as is; the word goes inside the tag before the mood ("[extremely angry]").
      Intensity without mood gives "[<intensity>]".
    - The tag and the text are separated by one space; no tag gives the text alone.

    Args:
        entry: The entry to voice.
        settings: Intensity scale and onomatopoeia table.

    Returns:
        The final text and whether it is a placeholder to review.

    Raises:
        InvalidIntensityError: A numeric intensity is outside 1..`settings.intensity_scale`.
        ValueError: The intensity scale is not 5 or 10, a sound list is empty, or the
            variation is below 1.
    """
    _check_settings(settings)
    if entry.variation < FIRST_VARIATION:
        raise ValueError(f"{entry.file_name}: variation must be >= {FIRST_VARIATION}, got {entry.variation}")
    text, needs_review = _spoken_text(entry, settings)
    tag = _tag(entry, settings.intensity_scale)
    return PromptResult(f"{tag} {text}" if tag else text, needs_review)


def _check_settings(settings: PromptSettings) -> None:
    if settings.intensity_scale not in INTENSITY_SCALES:
        raise ValueError(f"intensity_scale must be one of {INTENSITY_SCALES}, got {settings.intensity_scale}")
    if not settings.default_onomatopoeia or any(not rule.sounds for rule in settings.onomatopoeia):
        raise ValueError("every onomatopoeia rule and the default need at least one sound")


def _spoken_text(entry: VoEntry, settings: PromptSettings) -> tuple[str, bool]:
    text = _source_text(entry)
    if text:
        return text, False
    return _onomatopoeia(entry, settings), True


def _source_text(entry: VoEntry) -> str:
    # Order of preference: revised wording, then the first suggestion, then the original line.
    for candidate in (entry.revised, _first_line(entry.suggested), entry.literal):
        if candidate:
            return candidate
    return ""


def _first_line(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def _onomatopoeia(entry: VoEntry, settings: PromptSettings) -> str:
    sounds = _matching_sounds(entry.file_name, settings)
    return sounds[(entry.variation - FIRST_VARIATION) % len(sounds)]


def _matching_sounds(file_name: str, settings: PromptSettings) -> tuple[str, ...]:
    tokens = {token.lower() for token in file_name.split("_")}
    for rule in settings.onomatopoeia:
        if any(keyword.lower() in tokens for keyword in rule.keywords):
            return rule.sounds
    return settings.default_onomatopoeia


def _tag(entry: VoEntry, scale: int) -> str:
    words = " ".join(word for word in (_intensity_word(entry, scale), _mood_words(entry.mood)) if word)
    return f"[{words}]" if words else ""


def _mood_words(mood: str) -> str:
    stripped = mood.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        return stripped[1:-1].strip()
    return stripped


def _intensity_word(entry: VoEntry, scale: int) -> str:
    value = entry.intensity.strip()
    if not value.isdecimal():
        return value
    return _scale_word(entry.file_name, value, int(value), scale)


def _scale_word(file_name: str, value: str, number: int, scale: int) -> str:
    if not 1 <= number <= scale:
        raise InvalidIntensityError(file_name, value, scale)
    step = scale // len(INTENSITY_WORDS)
    return INTENSITY_WORDS[(number - 1) // step]
