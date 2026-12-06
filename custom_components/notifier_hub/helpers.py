from __future__ import annotations

import logging
import re
from typing import Any

TRUE_VALUES = {"true", "on", "yes", "1"}
FALSE_VALUES = {"false", "off", "no", "0"}
COMPANION_RAW_COMMANDS = frozenset(
    {
        "clear_notification",
        "request_location_update",
        "remove_channel",
    }
)

VOICE_AMPERSAND_BY_LANG = {
    "es": "y",
    "en": "and",
    "pt": "e",
    "fr": "et",
    "de": "und",
    "it": "e",
}

_RE_EMOJI = re.compile(
    r"[\U00010000-\U0010ffff"
    r"\u2600-\u27BF"
    r"\u2300-\u23FF"
    r"\u2B50\u2B55\u203C\u2049\u2139\u2194-\u21AA\u2934-\u2935\u3030\u303D\u3297\u3299"
    r"\uFE0E\uFE0F\u200D]+"
)
_RE_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]+\)")
_RE_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_RE_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_RE_SSML_TAG = re.compile(
    r"</?(?:speak|break|say-as|prosody|voice|lang|amazon:effect|audio|emphasis|p|s|sub|phoneme|w)\b[^>]*>",
    re.IGNORECASE,
)
_RE_CODE_FENCE = re.compile(r"```[\w-]*\n?(.*?)```", re.DOTALL)
_RE_INLINE_CODE = re.compile(r"`([^`]*)`")
_RE_MD_BOLD_ITALIC = re.compile(r"(\*\*|__|\*|~~)(.*?)\1", re.DOTALL)
_RE_MD_ITALIC_UNDERSCORE = re.compile(r"(?<!\w)_([^_\n]+)_(?!\w)")
_RE_MD_HEADING = re.compile(r"(?m)^\s{0,3}#{1,6}\s+")
_RE_MD_QUOTE = re.compile(r"(?m)^\s{0,3}>\s?")
_RE_MD_LIST = re.compile(r"(?m)^\s*[-*+]\s+")
_RE_PREFIX_BRACKET = re.compile(r"^\s*\[[^\]]{1,48}\]\s*")
_RE_PREFIX_TIMESTAMP = re.compile(r"^\s*\d{1,2}:\d{2}(?::\d{2})?\s*[-–:]\s*")
_RE_REPEAT_PUNCT = re.compile(r"([?!.,])(?:\s*\1)+")
_RE_PERIOD_SPACE = re.compile(r"(\s+\.|\s+\.\s+|\.)(?! )(?![^{<]*[}>])(?![^\d.]*\d)")


def check_bool(value: Any) -> bool:
    return str(value).lower() in TRUE_VALUES


def check_notify(value: Any) -> bool:
    return not (str(value).lower() in FALSE_VALUES or value == 0)


def is_companion_command(message: str) -> bool:
    """Return True if message is a Home Assistant Companion App command."""
    normalized = str(message or "").strip()
    return normalized.startswith("command_") or normalized in COMPANION_RAW_COMMANDS


def is_raw_mobile_request(data: dict[str, Any]) -> bool:
    """Return True if the notification payload should use raw mobile_app pass-through."""
    if check_bool(data.get("raw")):
        return True
    mobile = data.get("mobile")
    if isinstance(mobile, dict) and check_bool(mobile.get("raw")):
        return True
    return is_companion_command(str(data.get("message", "")))


def return_list(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, (tuple, set)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [v.strip() for v in str(value).split(",") if v.strip()]


def replace_regular(text: Any, substitutions: list[tuple[str, str]]) -> str:
    result = str(text or "").strip()
    for old, new in substitutions:
        result = re.sub(re.compile(old), new, result)
    return result


def remove_tags(text: Any) -> str:
    return re.sub(re.compile(r"<.*?>"), "", str(text or "").strip())


def has_numbers(text: Any) -> bool:
    return re.search(r"\d{2}:\d{2}|\d{4,}|\d{3,}\.\d", str(text or "")) is not None


def service_name(notify_name: str) -> str:
    item = notify_name.strip().lower()
    if item.startswith("notify."):
        item = item.replace("notify.", "", 1)
    item = re.sub(r"\s+", "_", item)
    item = item.replace(".", "_").replace("/", "_")
    return item


def normalize_notify_list(value: Any, defaults: list[str]) -> list[str]:
    if value is True or str(value).lower() in TRUE_VALUES or value == "":
        return defaults
    if not check_notify(value):
        return []
    return return_list(value)


def estimate_speech_duration(text: str, wait_time: float) -> float:
    clean = remove_tags(text)
    words = len(clean.split()) or 1
    chars = len(clean)
    duration = (words * 0.007) * 60
    if has_numbers(clean):
        duration += 4
    if (chars / words) > 7 and chars > 90:
        duration += 7
    return max(1.0, duration + wait_time)


def normalize_substitutions(value: Any) -> list[tuple[str, str]]:
    """Normalize custom text substitutions into a list of (pattern, replacement) tuples."""
    if not value:
        return []
    if isinstance(value, dict):
        return [(str(k), str(v)) for k, v in value.items() if str(k)]
    result: list[tuple[str, str]] = []
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, (list, tuple)) and len(item) >= 2 and str(item[0]):
                result.append((str(item[0]), str(item[1])))
            elif isinstance(item, dict) and "pattern" in item:
                result.append((str(item["pattern"]), str(item.get("replacement", ""))))
    return result


def clean_voice_text(
    text: Any,
    *,
    language: str = "es-ES",
    preserve_ssml: bool = False,
    strip_urls: bool = True,
    strip_prefixes: bool = True,
    custom_substitutions: Any = None,
) -> str:
    """Format a message for TTS/voice engines by stripping rich text, URLs, emojis, and prefixes."""
    result = str(text or "").strip()
    if not result:
        return ""

    # Preserve Markdown link labels before stripping URLs.
    result = _RE_MD_IMAGE.sub(r"\1", result)
    result = _RE_MD_LINK.sub(r"\1", result)

    if strip_urls:
        result = _RE_URL.sub("", result)

    # Protect SSML tags if requested, then strip remaining HTML/XML tags.
    ssml_tokens: list[str] = []
    if preserve_ssml:
        def _stash_ssml(match: re.Match[str]) -> str:
            token = f"\x00NHSSML{len(ssml_tokens)}\x00"
            ssml_tokens.append(match.group(0))
            return token

        result = _RE_SSML_TAG.sub(_stash_ssml, result)

    result = re.sub(r"<[^>]+>", "", result)

    # Strip Markdown formatting markers while keeping readable text.
    result = _RE_CODE_FENCE.sub(r"\1", result)
    result = _RE_INLINE_CODE.sub(r"\1", result)
    result = _RE_MD_HEADING.sub("", result)
    result = _RE_MD_QUOTE.sub("", result)
    result = _RE_MD_LIST.sub("", result)
    result = _RE_MD_BOLD_ITALIC.sub(r"\2", result)
    result = _RE_MD_ITALIC_UNDERSCORE.sub(r"\1", result)
    result = result.replace("*", "")

    if strip_prefixes:
        while _RE_PREFIX_BRACKET.match(result):
            result = _RE_PREFIX_BRACKET.sub("", result, count=1)
        result = _RE_PREFIX_TIMESTAMP.sub("", result, count=1)

    result = _RE_EMOJI.sub("", result)

    base_lang = str(language or "es-ES").split("-")[0].split("_")[0].lower()
    amp_word = VOICE_AMPERSAND_BY_LANG.get(base_lang, "and")
    result = re.sub(r"\s*&\s*", f" {amp_word} ", result)

    result = _RE_REPEAT_PUNCT.sub(r"\1", result)
    result = _RE_PERIOD_SPACE.sub(". ", result)
    result = re.sub(r"[\r\n\t|]+", " ", result)
    result = re.sub(r" +", " ", result).strip()

    subs = normalize_substitutions(custom_substitutions)
    if subs:
        result = replace_regular(result, subs)

    for idx, tag in enumerate(ssml_tokens):
        result = result.replace(f"\x00NHSSML{idx}\x00", tag)

    return result.strip()


def resolve_voice_message(
    channel_data: dict[str, Any] | None,
    base_data: dict[str, Any],
    *,
    language: str = "es-ES",
    preserve_ssml: bool = False,
    voice_clean: bool = True,
    custom_substitutions: Any = None,
) -> str:
    """Resolve and optionally clean the message for a voice/TTS channel."""
    ch = channel_data if isinstance(channel_data, dict) else {}
    raw: Any = ""
    for candidate in (
        ch.get("message_tts"),
        ch.get("message"),
        base_data.get("message_tts"),
        base_data.get("message"),
    ):
        if candidate is not None and str(candidate).strip():
            raw = candidate
            break

    text = str(raw or "").strip()
    if not text:
        return ""

    if "voice_clean" in ch:
        should_clean = check_bool(ch["voice_clean"])
    elif "voice_clean" in base_data:
        should_clean = check_bool(base_data["voice_clean"])
    else:
        should_clean = voice_clean

    if not should_clean:
        return text

    subs = ch.get("voice_substitutions", base_data.get("voice_substitutions", custom_substitutions))
    return clean_voice_text(
        text,
        language=language,
        preserve_ssml=preserve_ssml or "<speak>" in text.lower(),
        custom_substitutions=subs,
    )


def log_debug(hub: Any, logger: logging.Logger, message: str, *args: Any) -> None:
    """Emit debug logs when HA debug logging is enabled or CONF_DEBUG is active."""
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(message, *args)
    elif hub is not None and getattr(hub, "config", {}).get("debug", False):
        logger.info("[DEBUG] " + message, *args)
