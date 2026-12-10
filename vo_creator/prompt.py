"""Building the text sent to ElevenLabs eleven_v3 from an entry. Owner: ticket #4."""

from vo_creator.models import PromptResult, PromptSettings, VoEntry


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
    """
    raise NotImplementedError
