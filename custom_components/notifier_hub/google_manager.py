from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from . import helpers as h
from .media_snapshot import MediaPlayerSnapshot, capture_media_snapshots, restore_media_snapshots, should_resume_media
from .const import (
    CONF_DEFAULT_LANGUAGE,
    CONF_GOOGLE_NOTIFY_SERVICE,
    CONF_GOOGLE_PLAYERS,
    CONF_GOOGLE_TTS_SERVICE,
    CONF_TTS_WAIT_TIME,
    DEFAULT_GOOGLE_NOTIFY_SERVICE,
    DEFAULT_GOOGLE_TTS_SERVICE,
)

_LOGGER = logging.getLogger(__name__)

GOOGLE_TRANSLATE_TLD_BY_LANGUAGE = {
    "en-us": "com",
    "en-gb": "co.uk",
    "en-uk": "co.uk",
    "en-au": "com.au",
    "en-ca": "ca",
    "en-in": "co.in",
    "en-ie": "ie",
    "en-za": "co.za",
    "fr-ca": "ca",
    "fr-fr": "fr",
    "pt": "pt",
    "pt-br": "com.br",
    "pt-pt": "pt",
    "es-es": "es",
    "es-us": "com",
}


def validate_tts_service(service_name: str) -> tuple[str, str]:
    """Validate and split a TTS service name, allowing only the 'tts' domain."""
    raw = str(service_name or "").strip()
    if not raw:
        raise ServiceValidationError("Invalid Google TTS service: value cannot be empty")
    if "." in raw:
        domain, service = raw.split(".", 1)
        domain = domain.strip().lower()
        service = service.strip()
        if domain != "tts" or not service or "." in service or any(ch.isspace() for ch in service):
            raise ServiceValidationError(
                f"Invalid Google TTS service '{raw}': only services in the 'tts' domain are allowed"
            )
        return "tts", service
    if any(ch.isspace() for ch in raw):
        raise ServiceValidationError(
            f"Invalid Google TTS service '{raw}': only services in the 'tts' domain are allowed"
        )
    return "tts", raw


class GoogleManager:
    """Google/Cast TTS manager for the Notifier Hub native integration."""

    def __init__(self, hass: HomeAssistant, hub) -> None:
        self.hass = hass
        self.hub = hub
        self._tasks: set[asyncio.Task[Any]] = set()

    def _schedule_task(self, coro: Coroutine[Any, Any, Any]) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def async_stop(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    def _as_google_dict(self, google: Any) -> dict[str, Any] | None:
        if google is True or str(google).lower() in h.TRUE_VALUES:
            return {}
        if not h.check_notify(google):
            return None
        if isinstance(google, dict):
            return dict(google)
        return {}

    def _all_google_players(self) -> list[str]:
        configured = [
            p
            for p in h.return_list(self.hub.config.get(CONF_GOOGLE_PLAYERS, []))
            if str(p).strip().lower() != "all"
        ]
        if configured:
            resolved = self._resolve_player_list(configured, allow_all=False)
            if resolved:
                return resolved
        return sorted(
            state.entity_id.lower()
            for state in self.hass.states.async_all("media_player")
        )

    def _resolve_player_list(self, players: list[str], allow_all: bool = True) -> list[str]:
        resolved: list[str] = []
        for player in players:
            raw = str(player).strip()
            lowered = raw.lower()
            if not raw:
                continue
            if lowered == "all":
                if allow_all:
                    resolved.extend(self._all_google_players())
            elif lowered.startswith("media_player."):
                resolved.append(lowered)
            elif lowered.startswith("group."):
                state = self.hass.states.get(raw) or self.hass.states.get(lowered)
                if state:
                    entities = state.attributes.get("entity_id", [])
                    resolved.extend(
                        [str(e).strip().lower() for e in entities if str(e).strip().lower().startswith("media_player.")]
                    )
            else:
                match = self._entity_from_friendly_name(raw)
                if match:
                    resolved.append(match.lower())
        return sorted(set(resolved))

    def _players(self, value: Any) -> list[str]:
        players = h.return_list(value) or h.return_list(self.hub.config.get(CONF_GOOGLE_PLAYERS, []))
        return self._resolve_player_list(players, allow_all=True)

    def _entity_from_friendly_name(self, name: str) -> str | None:
        target = str(name).lower()
        for state in self.hass.states.async_all("media_player"):
            if str(state.attributes.get("friendly_name", "")).lower() == target:
                return state.entity_id
        return None

    async def speak(self, google: Any, parent_data: dict[str, Any]) -> None:
        google_data = self._as_google_dict(google)
        if google_data is None:
            return

        language = str(google_data.get("language", self.hub.config.get(CONF_DEFAULT_LANGUAGE, "es-ES")))
        message = h.resolve_voice_message(
            google_data,
            parent_data,
            language=language,
            preserve_ssml=False,
            voice_clean=h.check_bool(self.hub.config.get("voice_clean", True)),
            custom_substitutions=self.hub.config.get("voice_substitutions"),
        )
        players = self._players(google_data.get("media_player", google_data.get("player", "")))
        notify_service = str(
            google_data.get(
                "notify_service",
                self.hub.config.get(CONF_GOOGLE_NOTIFY_SERVICE, DEFAULT_GOOGLE_NOTIFY_SERVICE),
            )
        )

        # Google Assistant notify mode, equivalent to the old GH "google assistant" mode.
        mode = str(google_data.get("mode", google_data.get("type", "tts"))).lower()
        if mode in {"google assistant", "assistant", "notify"}:
            await self._call_notify(notify_service, message)
            return

        resume = should_resume_media(google_data, parent_data, self.hub.config)

        media_content_id = str(google_data.get("media_content_id", ""))
        if media_content_id:
            if not players:
                self.hub.set_debug("Google Manager - players not found", {"google_error": "No media_player configured"})
                return
            h.log_debug(self.hub, _LOGGER, "Google scheduling play_media=%s players=%s", media_content_id, players)
            self._schedule_task(
                self._play_media(
                    {
                        "players": players,
                        "media_content_id": media_content_id,
                        "media_content_type": google_data.get("media_content_type", "music"),
                        "wait_time": float(google_data.get("wait_time", self.hub.config.get(CONF_TTS_WAIT_TIME, 3.0))),
                        "resume": resume,
                    }
                )
            )
            return

        if not message:
            return
        if not players:
            self.hub.set_debug("Google Manager - players not found", {"google_error": "No media_player configured"})
            return

        greeting = h.resolve_greeting_for_hub(self.hub, google_data, parent_data, language=language)
        if greeting:
            message = h.prepend_greeting(message, greeting)

        tts_service = str(
            google_data.get(
                "tts_service",
                google_data.get(
                    "service",
                    self.hub.config.get(CONF_GOOGLE_TTS_SERVICE, DEFAULT_GOOGLE_TTS_SERVICE),
                ),
            )
            or DEFAULT_GOOGLE_TTS_SERVICE
        )
        validate_tts_service(tts_service)
        h.log_debug(self.hub, _LOGGER, "Google scheduling TTS players=%s tts_service=%s", players, tts_service)

        self._schedule_task(
            self._play_tts(
                {
                    "message": message,
                    "players": players,
                    "volume": float(google_data.get("volume", self.hub.current_tts_volume())),
                    "wait_time": float(google_data.get("wait_time", self.hub.config.get(CONF_TTS_WAIT_TIME, 3.0))),
                    "language": language,
                    "tts_entity": str(google_data.get("tts_entity", google_data.get("engine_id", ""))),
                    "tts_service": tts_service,
                    "resume": resume,
                }
            )
        )

    async def _call_notify(self, service: str, message: str) -> None:
        service = service.replace("notify.", "", 1)
        await self.hass.services.async_call("notify", service, {"message": message}, blocking=False)

    async def _play_media(self, data: dict[str, Any]) -> None:
        job_id = uuid4().hex
        players = data["players"]
        resume = bool(data.get("resume", False))
        async with self.hub.acquire_players(players):
            self.hub.start_speak_job("google", job_id, players, data)
            snapshots: dict[str, MediaPlayerSnapshot] = {}
            cancelled = False
            try:
                if resume:
                    snapshots = capture_media_snapshots(self.hass, players)
                await self.hass.services.async_call(
                    "media_player",
                    "play_media",
                    {
                        "entity_id": players if len(players) > 1 else players[0],
                        "media_content_id": data["media_content_id"],
                        "media_content_type": data.get("media_content_type", "music"),
                    },
                    blocking=False,
                )
                wait_time = float(data.get("wait_time", 0.0))
                if resume and wait_time > 0:
                    await asyncio.sleep(wait_time)
            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Google Manager media playback error")
                self.hub.set_debug("Google Manager - Worker Error", {"google_error": str(err)})
            finally:
                if resume and snapshots and not cancelled:
                    await restore_media_snapshots(self.hass, self.hub, snapshots, resume=True, restore_volume=True)
                self.hub.finish_speak_job("google", job_id)

    async def _play_tts(self, data: dict[str, Any]) -> None:
        job_id = uuid4().hex
        players = data["players"]
        resume = bool(data.get("resume", False))
        async with self.hub.acquire_players(players):
            self.hub.start_speak_job("google", job_id, players, data)
            saved_volumes: dict[str, Any] = {}
            snapshots: dict[str, MediaPlayerSnapshot] = {}
            cancelled = False
            try:
                if resume:
                    snapshots = capture_media_snapshots(self.hass, players)
                for player in players:
                    state = self.hass.states.get(player)
                    if state is not None:
                        saved_volumes[player] = state.attributes.get("volume_level")
                await self.hass.services.async_call(
                    "media_player",
                    "volume_set",
                    {"entity_id": players, "volume_level": data["volume"]},
                    blocking=False,
                )

                await self._call_tts(data)

                await asyncio.sleep(h.estimate_speech_duration(data["message"], float(data["wait_time"])))
            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Google Manager error")
                self.hub.set_debug("Google Manager - Worker Error", {"google_error": str(err)})
            finally:
                if not cancelled:
                    for player, volume in saved_volumes.items():
                        if volume is not None:
                            await self.hass.services.async_call(
                                "media_player",
                                "volume_set",
                                {"entity_id": player, "volume_level": volume},
                                blocking=False,
                            )
                    if resume and snapshots:
                        await restore_media_snapshots(self.hass, self.hub, snapshots, resume=True, restore_volume=False)
                self.hub.finish_speak_job("google", job_id)

    def _split_service(self, service_name: str) -> tuple[str, str]:
        return validate_tts_service(service_name)

    async def _call_tts(self, data: dict[str, Any]) -> None:
        players = data["players"]
        language = str(data.get("language", ""))
        tts_entity = self._resolve_tts_entity(data.get("tts_service", ""), data.get("tts_entity", ""), language)
        if tts_entity:
            service_data: dict[str, Any] = {
                "media_player_entity_id": players if len(players) > 1 else players[0],
                "message": data["message"],
            }
            if language:
                service_data["language"] = language
            await self.hass.services.async_call(
                "tts",
                "speak",
                service_data,
                blocking=False,
                target={"entity_id": tts_entity},
            )
            return

        domain, service = self._split_service(str(data.get("tts_service", DEFAULT_GOOGLE_TTS_SERVICE)))
        service_data = {
            "entity_id": players if len(players) > 1 else players[0],
            "message": data["message"],
        }
        # Legacy tts.*_say services expect short language codes in many installations.
        if language:
            service_data["language"] = language[:2]
        await self.hass.services.async_call(domain, service, service_data, blocking=False)

    def _resolve_tts_entity(self, service_name: Any, explicit_entity: Any, language: str) -> str | None:
        entity_id = str(explicit_entity or "").strip()
        if entity_id and self._is_tts_entity(entity_id):
            return entity_id

        service = str(service_name or "").strip()
        if self._is_tts_entity(service):
            return service

        if service.replace("tts.", "", 1) in {"google_translate_say", "google_say"}:
            for candidate in self._google_translate_entity_candidates(language):
                if self._is_tts_entity(candidate):
                    return candidate

        return None

    def _is_tts_entity(self, entity_id: str) -> bool:
        return entity_id.startswith("tts.") and self.hass.states.get(entity_id) is not None

    def _google_translate_entity_candidates(self, language: str) -> list[str]:
        normalized = (language or "es-ES").lower().replace("_", "-")
        lang = normalized.split("-", 1)[0]
        tld = GOOGLE_TRANSLATE_TLD_BY_LANGUAGE.get(normalized)
        if tld is None and "-" in normalized:
            tld = normalized.split("-", 1)[1]
        if tld is None:
            tld = "com"

        suffix = f"{lang}_{tld.replace('.', '_').replace('-', '_')}"
        return [
            f"tts.google_{suffix}",
            f"tts.google_translate_{suffix}",
        ]
