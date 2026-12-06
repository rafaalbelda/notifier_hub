"""Media player state snapshot and resume helpers for Notifier Hub."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.core import HomeAssistant

from . import helpers as h
from .const import CONF_RESUME_MEDIA

_LOGGER = logging.getLogger(__name__)

# Home Assistant MediaPlayerEntityFeature bitmasks (kept numeric to avoid optional imports).
_FEATURE_SEEK = 2
_FEATURE_SELECT_SOURCE = 2048
_FEATURE_SHUFFLE_SET = 32768
_FEATURE_REPEAT_SET = 262144

_REPRODUCIBLE_PREFIXES = (
    "http://",
    "https://",
    "media-source://",
    "/local/",
    "/media/",
    "spotify:",
    "library://",
    "music_assistant://",
)


@dataclass(slots=True)
class MediaPlayerSnapshot:
    """Captured state and playback attributes for a media_player entity."""

    entity_id: str
    state: str
    volume_level: float | None = None
    is_volume_muted: bool | None = None
    media_content_id: str | None = None
    media_content_type: str | None = None
    source: str | None = None
    app_id: str | None = None
    app_name: str | None = None
    media_position: float | None = None
    media_duration: float | None = None
    shuffle: bool | None = None
    repeat: str | None = None
    supported_features: int = 0


def should_resume_media(
    channel_data: dict[str, Any] | None,
    base_data: dict[str, Any] | None,
    config: dict[str, Any] | None,
) -> bool:
    """Resolve whether previous media playback should be resumed after an announcement."""
    if isinstance(channel_data, dict) and "resume" in channel_data:
        return h.check_bool(channel_data.get("resume"))
    if isinstance(base_data, dict) and "resume" in base_data:
        return h.check_bool(base_data.get("resume"))
    if isinstance(config, dict):
        return h.check_bool(config.get(CONF_RESUME_MEDIA, False))
    return False


def is_reproducible_media_id(media_content_id: str | None) -> bool:
    """Return True if a media_content_id looks like a URI/source that play_media can replay."""
    raw = str(media_content_id or "").strip()
    if not raw:
        return False
    lower = raw.lower()
    return any(lower.startswith(prefix) for prefix in _REPRODUCIBLE_PREFIXES)


def _as_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def capture_media_snapshots(hass: HomeAssistant, players: list[str]) -> dict[str, MediaPlayerSnapshot]:
    """Capture current state and playback metadata for each media_player."""
    snapshots: dict[str, MediaPlayerSnapshot] = {}
    for player in players:
        state_obj = hass.states.get(player)
        if state_obj is None:
            continue
        attrs = getattr(state_obj, "attributes", {}) or {}
        try:
            features = int(attrs.get("supported_features") or 0)
        except (TypeError, ValueError):
            features = 0
        snapshots[player] = MediaPlayerSnapshot(
            entity_id=player,
            state=str(getattr(state_obj, "state", "") or "").lower(),
            volume_level=_as_optional_float(attrs.get("volume_level")),
            is_volume_muted=attrs.get("is_volume_muted") if isinstance(attrs.get("is_volume_muted"), bool) else None,
            media_content_id=str(attrs["media_content_id"]) if attrs.get("media_content_id") else None,
            media_content_type=str(attrs["media_content_type"]) if attrs.get("media_content_type") else None,
            source=str(attrs["source"]) if attrs.get("source") else None,
            app_id=str(attrs["app_id"]) if attrs.get("app_id") else None,
            app_name=str(attrs["app_name"]) if attrs.get("app_name") else None,
            media_position=_as_optional_float(attrs.get("media_position")),
            media_duration=_as_optional_float(attrs.get("media_duration")),
            shuffle=attrs.get("shuffle") if isinstance(attrs.get("shuffle"), bool) else None,
            repeat=str(attrs["repeat"]) if attrs.get("repeat") else None,
            supported_features=features,
        )
    return snapshots


async def _restore_player_playback(hass: HomeAssistant, hub: Any, snap: MediaPlayerSnapshot) -> None:
    """Attempt to restore source, playback, position, and playback modes for one player."""
    current = hass.states.get(snap.entity_id)
    current_state = str(getattr(current, "state", "") or "").lower() if current is not None else ""
    current_attrs = (getattr(current, "attributes", {}) or {}) if current is not None else {}

    if snap.is_volume_muted is not None and current_attrs.get("is_volume_muted") != snap.is_volume_muted:
        await hass.services.async_call(
            "media_player",
            "volume_mute",
            {"entity_id": snap.entity_id, "is_volume_muted": snap.is_volume_muted},
            blocking=False,
        )

    if snap.state != "playing":
        return

    resumed = False
    if current_state == "paused" and snap.media_content_id and current_attrs.get("media_content_id") == snap.media_content_id:
        h.log_debug(hub, _LOGGER, "Resuming paused playback on %s", snap.entity_id)
        await hass.services.async_call(
            "media_player",
            "media_play",
            {"entity_id": snap.entity_id},
            blocking=False,
        )
        resumed = True
    elif is_reproducible_media_id(snap.media_content_id):
        h.log_debug(hub, _LOGGER, "Replaying media_content_id on %s (%s)", snap.entity_id, snap.media_content_id)
        await hass.services.async_call(
            "media_player",
            "play_media",
            {
                "entity_id": snap.entity_id,
                "media_content_id": snap.media_content_id,
                "media_content_type": snap.media_content_type or "music",
            },
            blocking=False,
        )
        resumed = True
        if (
            snap.media_position is not None
            and snap.media_duration is not None
            and snap.media_duration > 0
            and 0 < snap.media_position < snap.media_duration
            and (snap.supported_features & _FEATURE_SEEK)
        ):
            await hass.services.async_call(
                "media_player",
                "media_seek",
                {"entity_id": snap.entity_id, "seek_position": snap.media_position},
                blocking=False,
            )
    else:
        h.log_debug(
            hub,
            _LOGGER,
            "Skipping media resume on %s: source/media_content_id is not reproducible (%s)",
            snap.entity_id,
            snap.media_content_id or snap.app_name or snap.source,
        )

    if not resumed:
        return

    if snap.source and (snap.supported_features & _FEATURE_SELECT_SOURCE) and current_attrs.get("source") != snap.source:
        await hass.services.async_call(
            "media_player",
            "select_source",
            {"entity_id": snap.entity_id, "source": snap.source},
            blocking=False,
        )
    if snap.shuffle is not None and (snap.supported_features & _FEATURE_SHUFFLE_SET):
        await hass.services.async_call(
            "media_player",
            "shuffle_set",
            {"entity_id": snap.entity_id, "shuffle": snap.shuffle},
            blocking=False,
        )
    if snap.repeat and (snap.supported_features & _FEATURE_REPEAT_SET):
        await hass.services.async_call(
            "media_player",
            "repeat_set",
            {"entity_id": snap.entity_id, "repeat": snap.repeat},
            blocking=False,
        )


async def restore_media_snapshots(
    hass: HomeAssistant,
    hub: Any,
    snapshots: dict[str, MediaPlayerSnapshot],
    *,
    resume: bool,
    restore_volume: bool = True,
) -> None:
    """Restore saved volumes and optionally resume prior playback without raising into the queue."""
    for player, snap in snapshots.items():
        try:
            if restore_volume and snap.volume_level is not None:
                await hass.services.async_call(
                    "media_player",
                    "volume_set",
                    {"entity_id": player, "volume_level": snap.volume_level},
                    blocking=False,
                )
            if resume:
                await _restore_player_playback(hass, hub, snap)
        except Exception as err:  # noqa: BLE001
            h.log_debug(hub, _LOGGER, "Media snapshot restore failed for %s: %s", player, err)
