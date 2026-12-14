from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Coroutine, Mapping
from dataclasses import dataclass
from typing import Any, Literal
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import helpers as h
from .media_snapshot import MediaPlayerSnapshot, capture_media_snapshots, restore_media_snapshots, should_resume_media

_LOGGER = logging.getLogger(__name__)

ALEXA_SERVICE = "alexa_media"
SUPPORTED_LANGUAGES = {
    "it-IT", "en-US", "en-CA", "en-AU", "en-GB", "en-IN", "fr-CA", "fr-FR",
    "de-DE", "hi-IN", "ja-JP", "pt-BR", "es-US", "es-ES", "es-MX",
}
VOICE_NAMES = {
    "Carla", "Giorgio", "Bianca", "Ivy", "Joanna", "Joey", "Justin", "Kendra",
    "Kimberly", "Matthew", "Salli", "Nicole", "Russell", "Amy", "Brian", "Emma",
    "Aditi", "Raveena", "Chantal", "Celine", "Lea", "Mathieu", "Hans", "Marlene",
    "Vicki", "Mizuki", "Takumi", "Vitoria", "Camila", "Ricardo", "Penelope",
    "Lupe", "Miguel", "Conchita", "Enrique", "Lucia", "Mia",
}
SPEECHCON_IT = ("ciao", "bravo", "auguri", "buongiorno", "buonasera", "buonanotte", "wow", "evviva")


@dataclass(slots=True)
class AlexaTarget:
    """Resolved Alexa playback target supporting AMP and entity-based notify.* backends."""

    backend: Literal["alexa_media", "notify_entity"]
    target_id: str
    notify_entity_id: str | None = None
    volume_entity_id: str | None = None


class AlexaManager:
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

    def _entity_exists(self, entity_id: str) -> bool:
        if self.hass.states.get(entity_id) is not None:
            return True
        return er.async_get(self.hass).async_get(entity_id) is not None

    def _registry_entries(self) -> list[Any]:
        registry = er.async_get(self.hass)
        entities = getattr(registry, "entities", None)
        if isinstance(entities, Mapping) or hasattr(entities, "values"):
            return list(entities.values())
        return []

    def _device_entries(self, device_id: str | None) -> list[Any]:
        if not device_id:
            return []
        return [entry for entry in self._registry_entries() if getattr(entry, "device_id", None) == device_id]

    def _find_sibling_notify_entity(self, device_id: str | None, mode: str) -> str | None:
        desired = "announce" if mode == "announce" else "speak"
        siblings = [
            entry
            for entry in self._device_entries(device_id)
            if getattr(entry, "domain", None) == "notify" or str(getattr(entry, "entity_id", "")).startswith("notify.")
        ]
        if not siblings:
            return None
        for entry in siblings:
            tkey = str(getattr(entry, "translation_key", "") or "").lower()
            uid = str(getattr(entry, "unique_id", "") or "").lower()
            if tkey == desired or desired in uid:
                return entry.entity_id
        for entry in siblings:
            if str(getattr(entry, "entity_id", "")).lower().endswith(f"_{desired}"):
                return entry.entity_id
        return siblings[0].entity_id

    def _find_sibling_media_player(self, device_id: str | None) -> str | None:
        for entry in self._device_entries(device_id):
            entity_id = getattr(entry, "entity_id", "")
            if (getattr(entry, "domain", None) == "media_player" or str(entity_id).startswith("media_player.")) and self.hass.states.get(entity_id) is not None:
                return entity_id
        return None

    def _resolve_alexa_targets(
        self,
        players: list[str],
        *,
        mode: str = "tts",
        explicit_type: bool = False,
    ) -> list[AlexaTarget]:
        registry = er.async_get(self.hass)
        has_amp_service = self.hass.services.has_service("notify", ALEXA_SERVICE)
        targets: list[AlexaTarget] = []
        for entity_id in players:
            entry = registry.async_get(entity_id)
            device_id = getattr(entry, "device_id", None) if entry is not None else None
            platform = str(getattr(entry, "platform", "") or "").lower() if entry is not None else ""

            if entity_id.startswith("notify."):
                notify_entity_id = entity_id
                if explicit_type and platform == "alexa_devices" and device_id:
                    notify_entity_id = self._find_sibling_notify_entity(device_id, mode) or entity_id
                volume_entity_id = self._find_sibling_media_player(device_id)
                targets.append(
                    AlexaTarget(
                        backend="notify_entity",
                        target_id=entity_id,
                        notify_entity_id=notify_entity_id,
                        volume_entity_id=volume_entity_id,
                    )
                )
                continue

            sibling_notify = self._find_sibling_notify_entity(device_id, mode) if device_id else None
            if (platform == "alexa_devices" or (not has_amp_service and sibling_notify)) and sibling_notify:
                targets.append(
                    AlexaTarget(
                        backend="notify_entity",
                        target_id=entity_id,
                        notify_entity_id=sibling_notify,
                        volume_entity_id=entity_id if self.hass.states.get(entity_id) is not None else None,
                    )
                )
            else:
                targets.append(
                    AlexaTarget(
                        backend="alexa_media",
                        target_id=entity_id,
                        volume_entity_id=entity_id,
                    )
                )
        return targets

    def _friendly_name_map(self) -> dict[str, str]:
        return {
            (state.attributes.get("friendly_name") or "").lower(): state.entity_id
            for state in self.hass.states.async_all()
            if state.attributes.get("friendly_name")
        }

    def _auto_alexa_players(self) -> list[str]:
        players = [s.entity_id for s in self.hass.states.async_all("media_player") if "alexa" in s.entity_id.lower()]
        if players:
            return players
        seen_devices: set[str] = set()
        notify_players: list[str] = []
        for entry in self._registry_entries():
            if getattr(entry, "platform", None) != "alexa_devices":
                continue
            if getattr(entry, "domain", None) != "notify" and not str(getattr(entry, "entity_id", "")).startswith("notify."):
                continue
            device_id = getattr(entry, "device_id", None)
            if device_id and device_id in seen_devices:
                continue
            if device_id:
                preferred = self._find_sibling_notify_entity(device_id, "tts")
                if preferred:
                    notify_players.append(preferred)
                    seen_devices.add(device_id)
                    continue
            notify_players.append(entry.entity_id)
        return sorted(set(notify_players))

    def _alexa_players_from_notify_services(self) -> list[str]:
        # La API pública de HA no lista servicios aquí de forma estable en todas las versiones.
        # Se usa la lista configurada y, si está vacía, todos los media_player con integración Alexa conocidos por nombre.
        configured = h.return_list(self.hub.config.get("alexa_players", []))
        if configured:
            resolved = self._resolve_players(configured, fallback=False)
            if resolved:
                return resolved
        return self._auto_alexa_players()

    def _resolve_players(self, raw_players: Any, fallback: bool = True) -> list[str]:
        players = h.return_list(raw_players)
        if not players or players == ["all"]:
            return self._alexa_players_from_notify_services() if fallback else self._auto_alexa_players()
        name2entity = self._friendly_name_map()
        resolved: list[str] = []
        for player in players:
            p = player.lower()
            if p == "test":
                resolved.extend(self._alexa_players_from_notify_services())
            elif p.startswith("group.") and self._entity_exists(p):
                resolved.extend(h.return_list(self.hass.states.get(p).attributes.get("entity_id", [])))
            elif p.startswith("sensor.") and self._entity_exists(p):
                resolved.extend(h.return_list(self.hass.states.get(p).state))
            elif (p.startswith("media_player.") or p.startswith("notify.")) and self._entity_exists(p):
                resolved.append(p)
            elif p in name2entity:
                resolved.append(name2entity[p])
        if not resolved and fallback:
            resolved = self._alexa_players_from_notify_services()
        return sorted(set(resolved))

    @staticmethod
    def _in_between(minv: float, value: float, maxv: float) -> float:
        return sorted([minv, value, maxv])[1]

    def _language_tags(self, text: str, lang: str) -> str:
        return f"<lang xml:lang='{lang}'>{text}</lang>" if lang in SUPPORTED_LANGUAGES else text

    def _voice_tags(self, text: str, voice: str) -> str:
        return f"<voice name='{voice}'>{text}</voice>" if voice in VOICE_NAMES else text

    def _prosody_tags(self, text: str, rate: float, pitch: float, volume: float) -> str:
        if rate == 100.0 and pitch == 0.0 and volume == 0.0:
            return text
        r = f"{self._in_between(20, rate, 200)}%"
        p = f"{self._in_between(-33.3, pitch, 50):+g}%"
        v = f"{self._in_between(-50, volume, 4.08):+g}dB"
        return f"<prosody rate='{r}' pitch='{p}' volume='{v}'> {text} </prosody>"

    def _speechcon_tags(self, text: str) -> str:
        regex = re.compile(r"\b" + r"\b|\b".join(map(re.escape, sorted(SPEECHCON_IT, key=len, reverse=True))), re.I)
        return regex.sub(lambda m: f"<say-as interpret-as='interjection'>{m.group()}</say-as>", text)

    def _build_ssml(self, msg: str, data: dict[str, Any]) -> str:
        if not h.check_bool(data.get("ssml", False)) or "<speak>" in msg:
            return msg
        voice = str(data.get("voice", "Alexa")).capitalize()
        if voice == "Alexa" and not h.check_bool(data.get("whisper", False)):
            msg = self._speechcon_tags(msg)
        msg = self._language_tags(msg, str(data.get("language", self.hub.config.get("default_language", "es-ES"))))
        if voice != "Alexa":
            msg = self._voice_tags(msg, voice)
        if audio := data.get("audio"):
            msg = (audio if "<audio src=" in str(audio) else f"<audio src='{audio}'/>") + msg
        msg = self._prosody_tags(msg, float(data.get("rate", 100.0)), float(data.get("pitch", 0.0)), float(data.get("ssml_volume", 0.0)))
        if h.check_bool(data.get("whisper", False)):
            msg = f"<amazon:effect name='whispered'>{msg}</amazon:effect>"
        if data.get("type", "tts") == "tts" and "</" in msg:
            msg = f"<speak>{msg}</speak>"
        return msg

    async def speak(self, alexa: Any, base_data: dict[str, Any]) -> None:
        if alexa is True or str(alexa).lower() in {"true", "on", "yes", "1"}:
            alexa = {}
        if not isinstance(alexa, dict):
            return
        default_volume = float(self.hub.current_tts_volume())
        volume = float(alexa.get("volume", default_volume))
        auto_volumes = h.check_bool(alexa.get("auto_volumes", False))
        if volume == 0.0 and not auto_volumes:
            self.hub.set_debug("Alexa volume muted", {})
            return
        language = str(alexa.get("language", self.hub.config.get("default_language", "es-ES")))
        message = h.resolve_voice_message(
            alexa,
            base_data,
            language=language,
            preserve_ssml=h.check_bool(alexa.get("ssml", False)),
            voice_clean=h.check_bool(self.hub.config.get("voice_clean", True)),
            custom_substitutions=self.hub.config.get("voice_substitutions"),
        )
        media_player = self._resolve_players(alexa.get("media_player", self.hub.config.get("alexa_players", [])))
        if not media_player:
            self.hub.set_debug("Alexa media_player not found", {"alexa_error": "Configure alexa_players"})
            return

        raw_type = str(alexa.get("type", "")).lower()
        explicit_type = bool(raw_type)
        mode = "announce" if raw_type == "announce" else "tts"
        targets = self._resolve_alexa_targets(media_player, mode=mode, explicit_type=explicit_type)

        if h.check_bool(alexa.get("push", False)) or raw_type in {"push", "dropin", "dropin_notification"}:
            amp_targets = [t.target_id for t in targets if t.backend == "alexa_media"]
            skipped_entities = [t.target_id for t in targets if t.backend != "alexa_media"]
            if skipped_entities:
                self.hub.set_debug(
                    "Alexa notify_entity option unsupported",
                    {"skipped_targets": skipped_entities, "reason": "push/dropin is only supported by notify.alexa_media"},
                )
            if amp_targets:
                await self.hass.services.async_call(
                    "notify",
                    ALEXA_SERVICE,
                    {
                        "target": amp_targets[0],
                        "title": str(alexa.get("title", base_data.get("title", ""))),
                        "message": h.remove_tags(message),
                        "data": {"type": "push" if h.check_bool(alexa.get("push", False)) else alexa.get("type")},
                    },
                    blocking=False,
                )
            return

        resume = should_resume_media(alexa, base_data, self.hub.config)

        if media_content_id := alexa.get("media_content_id"):
            volume_players = sorted({t.volume_entity_id for t in targets if t.volume_entity_id})
            if not volume_players:
                self.hub.set_debug(
                    "Alexa notify_entity option unsupported",
                    {"targets": media_player, "reason": "media_content_id requires an associated media_player entity"},
                )
                return
            h.log_debug(self.hub, _LOGGER, "Alexa scheduling play_media=%s players=%s volume=%s", media_content_id, volume_players, volume)
            self._schedule_task(
                self._play_media(
                    {
                        **alexa,
                        "media_content_id": media_content_id,
                        "media_player": volume_players,
                        "volume": volume,
                        "default_volume": default_volume,
                        "resume": resume,
                    }
                )
            )
            return

        if message:
            greeting = h.resolve_greeting_for_hub(self.hub, alexa, base_data, language=language)
            if greeting:
                message = h.prepend_greeting(message, greeting)
            h.log_debug(self.hub, _LOGGER, "Alexa scheduling TTS players=%s volume=%s type=%s", media_player, volume, alexa.get("type", "tts"))
            self._schedule_task(
                self._play_tts(
                    {
                        **alexa,
                        "message": message,
                        "media_player": media_player,
                        "targets": targets,
                        "volume": volume,
                        "default_volume": default_volume,
                        "resume": resume,
                    }
                )
            )

    async def _save_and_set_volume(
        self, players: list[str], volume: float, default_volume: float
    ) -> dict[str, float]:
        saved_volumes: dict[str, float] = {}
        for player in players:
            state = self.hass.states.get(player)
            old = state.attributes.get("volume_level") if state else None
            if old != volume:
                saved_volumes[player] = default_volume if old is None else float(old)
        if players:
            await self.hass.services.async_call(
                "media_player",
                "volume_set",
                {"entity_id": players, "volume_level": volume},
                blocking=True,
            )
        return saved_volumes

    async def _restore_volume(self, saved_volumes: dict[str, float]) -> None:
        for player, volume in saved_volumes.items():
            await self.hass.services.async_call(
                "media_player",
                "volume_set",
                {"entity_id": player, "volume_level": volume},
                blocking=False,
            )
            await asyncio.sleep(1)

    async def _play_media(self, data: dict[str, Any]) -> None:
        job_id = uuid4().hex
        players = data["media_player"]
        volume = float(data["volume"])
        default_volume = float(data["default_volume"])
        resume = bool(data.get("resume", False))
        async with self.hub.acquire_players(players):
            self.hub.start_speak_job("alexa", job_id, players, data)
            saved_volumes: dict[str, float] = {}
            snapshots: dict[str, MediaPlayerSnapshot] = {}
            cancelled = False
            try:
                if resume:
                    snapshots = capture_media_snapshots(self.hass, players)
                saved_volumes = await self._save_and_set_volume(players, volume, default_volume)
                await self.hass.services.async_call(
                    "media_player",
                    "play_media",
                    {
                        "entity_id": players,
                        "media_content_id": data["media_content_id"],
                        "media_content_type": data.get("media_content_type"),
                        "extra": {"timer": data.get("extra", 0)},
                    },
                    blocking=False,
                )
                wait_time = float(data.get("wait_time", self.hub.config.get("tts_wait_time", 3.0)))
                if wait_time > 0:
                    await asyncio.sleep(wait_time)
                self.hub.set_debug("OK", {})
            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Alexa Manager media playback error")
                self.hub.set_debug("Alexa Manager - Worker Error", {"alexa_error": str(err)})
            finally:
                if saved_volumes and not cancelled:
                    await self._restore_volume(saved_volumes)
                if resume and snapshots and not cancelled:
                    await restore_media_snapshots(self.hass, self.hub, snapshots, resume=True, restore_volume=False)
                self.hub.finish_speak_job("alexa", job_id)

    async def _play_tts(self, data: dict[str, Any]) -> None:
        job_id = uuid4().hex
        players = data["media_player"]
        targets: list[AlexaTarget] = data.get("targets") or self._resolve_alexa_targets(players)
        volume_players = sorted({t.volume_entity_id for t in targets if t.volume_entity_id})
        lock_entities = sorted({t.volume_entity_id or t.notify_entity_id or t.target_id for t in targets})
        amp_players = [t.target_id for t in targets if t.backend == "alexa_media"]
        notify_entities = [t.notify_entity_id for t in targets if t.backend == "notify_entity" and t.notify_entity_id]
        volume = float(data["volume"])
        resume = bool(data.get("resume", False))
        async with self.hub.acquire_players(lock_entities):
            self.hub.start_speak_job("alexa", job_id, lock_entities, data)
            saved_volumes: dict[str, float] = {}
            snapshots: dict[str, MediaPlayerSnapshot] = {}
            cancelled = False
            try:
                if h.check_bool(data.get("auto_volumes", False)):
                    if volume_players:
                        await self.hass.services.async_call(
                            "media_player",
                            "volume_set",
                            {"entity_id": volume_players, "volume_level": volume},
                            blocking=False,
                        )
                    return
                if resume and volume_players:
                    snapshots = capture_media_snapshots(self.hass, volume_players)
                if volume_players:
                    saved_volumes = await self._save_and_set_volume(volume_players, volume, float(data["default_volume"]))
                raw_msg = str(data.get("message", ""))
                duration_msg = raw_msg
                if amp_players:
                    ssml_msg = self._build_ssml(raw_msg, data).strip()
                    duration_msg = ssml_msg
                    data_type = str(data.get("type", "tts")).lower().replace("dropin", "dropin_notification")
                    alexa_data = {"type": data_type, "method": data.get("method", "all")} if data_type == "announce" else {"type": "tts"}
                    await self.hass.services.async_call(
                        "notify",
                        str(data.get("notifier", ALEXA_SERVICE)),
                        {"message": ssml_msg, "target": amp_players, "data": alexa_data},
                        blocking=False,
                    )
                if notify_entities:
                    if saved_volumes:
                        # Ensure cloud-based volume_set settles on the Echo before triggering notify.send_message.
                        await asyncio.sleep(0.5)
                    plain_msg = h.remove_tags(raw_msg).strip() if h.check_bool(data.get("ssml", False)) else raw_msg.strip()
                    if not amp_players:
                        duration_msg = plain_msg
                    await self.hass.services.async_call(
                        "notify",
                        "send_message",
                        {"message": plain_msg},
                        target={"entity_id": notify_entities if len(notify_entities) > 1 else notify_entities[0]},
                        blocking=False,
                    )
                await asyncio.sleep(
                    h.estimate_speech_duration(
                        duration_msg,
                        float(data.get("wait_time", self.hub.config.get("tts_wait_time", 3.0))),
                    )
                )
                self.hub.set_debug("OK", {})
            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Alexa Manager error")
                self.hub.set_debug("Alexa Manager - Worker Error", {"alexa_error": str(err)})
            finally:
                if saved_volumes and not cancelled:
                    await self._restore_volume(saved_volumes)
                if resume and snapshots and not cancelled:
                    await restore_media_snapshots(self.hass, self.hub, snapshots, resume=True, restore_volume=False)
                self.hub.finish_speak_job("alexa", job_id)
