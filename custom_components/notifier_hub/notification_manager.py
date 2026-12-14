from __future__ import annotations

from datetime import datetime
import html as html_lib
import logging
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from . import helpers as h

_LOGGER = logging.getLogger(__name__)

SUB_NOWRAP = [(r"\s+", r" "), (r" +", r" ")]
SUB_WRAP = [(r" +", r" "), (r"\s\s+", r"\n")]


class NotificationManager:
    def __init__(self, hass: HomeAssistant, hub) -> None:
        self.hass = hass
        self.hub = hub
        self.buffer = ""

    def _prepare_text(self, html: bool, message: str, title: str) -> tuple[str, str]:
        timestamp = datetime.now().strftime("%H:%M:%S")
        assistant = self.hub.config.get("personal_assistant", "Assistant")
        if html:
            prepared_title = f"<b>[{assistant} - {timestamp}] {title}</b>"
        else:
            prepared_title = f"*[{assistant} - {timestamp}] {title}*"
        substitutions = SUB_WRAP if self.hub.config.get("wrap_text", False) else SUB_NOWRAP
        return h.replace_regular(message, substitutions), prepared_title

    def _notify_entity_id(self, raw: str, service: str) -> str | None:
        entity_id = raw.strip().lower()
        if not entity_id.startswith("notify."):
            return None
        if self.hass.services.has_service("notify", service):
            return None
        if self.hass.states.get(entity_id) is not None:
            return entity_id
        return entity_id if er.async_get(self.hass).async_get(entity_id) else None

    def _notify_entity_supports_title(self, notify_entity_id: str) -> bool:
        state = self.hass.states.get(notify_entity_id)
        if state is None:
            return True
        attrs = getattr(state, "attributes", {}) or {}
        if "supported_features" not in attrs or attrs["supported_features"] is None:
            return True
        try:
            return bool(int(attrs["supported_features"]) & 1)
        except (TypeError, ValueError):
            return True

    def _is_mobile_notify_target(self, service: str, notify_entity_id: str | None = None) -> bool:
        if "mobile" in service:
            return True
        if not notify_entity_id:
            return False
        entity_entry = er.async_get(self.hass).async_get(notify_entity_id)
        return entity_entry is not None and entity_entry.platform == "mobile_app"

    def _mobile_app_service_for_entity(self, service: str, notify_entity_id: str) -> str | None:
        notify_services = self.hass.services.async_services().get("notify", {})
        candidates = [
            service,
            f"mobile_app_{service}",
        ]

        entity_registry = er.async_get(self.hass)
        entity_entry = entity_registry.async_get(notify_entity_id)
        if entity_entry is not None:
            for name in (entity_entry.name, entity_entry.original_name):
                if name:
                    candidates.append(f"mobile_app_{h.service_name(name)}")
            if entity_entry.device_id:
                device_entry = dr.async_get(self.hass).async_get(entity_entry.device_id)
                if device_entry is not None:
                    for name in (device_entry.name_by_user, device_entry.name):
                        if name:
                            candidates.append(f"mobile_app_{h.service_name(name)}")

        for candidate in candidates:
            if candidate in notify_services:
                return candidate
        return None

    def _build_mobile_payload(
        self,
        data: dict[str, Any],
        message: str,
        title: str,
        prepared_message: str,
        mobile: Any,
        actions: Any,
        image: str,
    ) -> tuple[str, str, dict[str, Any]]:
        prepared_title = f"[{self.hub.config.get('personal_assistant', 'Assistant')} - {datetime.now().strftime('%H:%M:%S')}] {title}"
        payload = dict(mobile) if isinstance(mobile, dict) else {}
        if actions:
            payload.setdefault("actions", actions)
        if h.check_bool(payload.pop("tts", False)):
            has_tts_override = "tts_text" in payload or "voice_clean" in payload
            override_dict = (
                {
                    **({"message_tts": payload["tts_text"]} if "tts_text" in payload else {}),
                    **({"voice_clean": payload.pop("voice_clean")} if "voice_clean" in payload else {}),
                }
                if has_tts_override
                else None
            )
            raw_tts = h.resolve_voice_message(
                override_dict,
                {**data, "message": f"{title} {message}".strip()},
                language=str(self.hub.config.get("default_language", "es-ES")),
                preserve_ssml=False,
                voice_clean=h.check_bool(self.hub.config.get("voice_clean", True)),
                custom_substitutions=self.hub.config.get("voice_substitutions"),
            )
            payload["tts_text"] = raw_tts
            prepared_message = "TTS"
        if image:
            payload["image"] = image.replace("config/www", "local")
        return prepared_message, prepared_title, payload

    def _build_raw_mobile_service_data(
        self,
        message: str,
        title: str,
        mobile: Any,
        target: Any,
    ) -> dict[str, Any]:
        service_data: dict[str, Any] = {"message": message}
        if title and not h.is_companion_command(message):
            service_data["title"] = title
        if isinstance(mobile, dict):
            payload = {k: v for k, v in mobile.items() if k != "raw"}
            if payload:
                service_data["data"] = payload
        if target:
            service_data["target"] = h.return_list(target) if not isinstance(target, list) else target
        return service_data

    async def send_persistent(self, data: dict[str, Any]) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        message = h.replace_regular(data.get("message", ""), SUB_WRAP if self.hub.config.get("wrap_text") else SUB_NOWRAP)
        persistent_notification_id = data.get("persistent_notification_id")
        if persistent_notification_id:
            await self.hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "notification_id": persistent_notification_id,
                    "title": data.get("title") or self.hub.config.get("personal_assistant", "Notifier Hub"),
                    "message": message,
                },
                blocking=False,
            )
            data["_persistent_notification_created"] = True
            return

        line = f"{timestamp} - {message}"
        self.buffer = f"{self.buffer}\n{line}" if len(self.buffer) < 2500 else line
        await self.hass.services.async_call(
            "persistent_notification",
            "create",
            {
                "notification_id": "notifier_hub_info_messages",
                "title": self.hub.config.get("personal_assistant", "Notifier Hub"),
                "message": self.buffer,
            },
            blocking=False,
        )

    async def send_notify(self, data: dict[str, Any], notify_services: list[str]) -> None:
        message = str(data.get("message", ""))
        title = str(data.get("title", ""))
        html = h.check_bool(data.get("html", False))
        image = str(data.get("image", ""))
        actions = data.get("actions", [])
        link = str(data.get("link", ""))
        target = data.get("target", "")
        caption = str(data.get("caption", ""))
        priority = data.get("priority", "")
        mobile = data.get("mobile", "")
        telegram = data.get("telegram", "")
        pushover = data.get("pushover", "")
        discord = data.get("discord", "")
        persistent_notification_id = data.get("persistent_notification_id")

        raw_mobile = h.is_raw_mobile_request(data)
        companion_cmd = h.is_companion_command(message)
        if not companion_cmd:
            self.hub.set_last_message(message[:245])
        h.log_debug(self.hub, _LOGGER, "Sending notify services=%s", notify_services)

        for raw in notify_services:
            service = h.service_name(raw)
            if service in ["false", "off", "no", "0"]:
                continue
            notify_entity_id = self._notify_entity_id(raw, service)
            is_mobile_notify = self._is_mobile_notify_target(service, notify_entity_id)
            if companion_cmd and not is_mobile_notify:
                h.log_debug(
                    self.hub,
                    _LOGGER,
                    "Skipping non-mobile target %s for Companion App command %s",
                    service,
                    message,
                )
                continue

            payload: dict[str, Any] = {}
            prepared_message, prepared_title = self._prepare_text(html, message, title)

            if notify_entity_id:
                if is_mobile_notify and raw_mobile:
                    raw_service_data = self._build_raw_mobile_service_data(message, title, mobile, target)
                    if "data" in raw_service_data:
                        mobile_service = self._mobile_app_service_for_entity(service, notify_entity_id)
                        if mobile_service:
                            await self.hass.services.async_call(
                                "notify",
                                mobile_service,
                                raw_service_data,
                                blocking=False,
                            )
                            continue
                        self.hub.set_debug(
                            "mobile notify data ignored",
                            {
                                "notify_entity": notify_entity_id,
                                "reason": "notify.send_message does not accept data and no notify.mobile_app_* service was found",
                            },
                        )
                    entity_data = {
                        k: v
                        for k, v in raw_service_data.items()
                        if k == "message" or (k == "title" and self._notify_entity_supports_title(notify_entity_id))
                    }
                    await self.hass.services.async_call(
                        "notify",
                        "send_message",
                        entity_data,
                        target={"entity_id": notify_entity_id},
                        blocking=False,
                    )
                    continue
                if is_mobile_notify:
                    prepared_message, prepared_title, payload = self._build_mobile_payload(
                        data, message, title, prepared_message, mobile, actions, image
                    )
                if link and prepared_message != "TTS":
                    prepared_message = f"{prepared_message} {link}".strip()
                entity_data = {"message": prepared_message}
                if prepared_title and self._notify_entity_supports_title(notify_entity_id):
                    entity_data["title"] = prepared_title
                if is_mobile_notify and payload:
                    mobile_service = self._mobile_app_service_for_entity(service, notify_entity_id)
                    if mobile_service:
                        await self.hass.services.async_call(
                            "notify",
                            mobile_service,
                            {
                                "message": prepared_message,
                                "title": prepared_title,
                                "data": payload,
                            },
                            blocking=False,
                        )
                        continue
                    self.hub.set_debug(
                        "mobile notify data ignored",
                        {
                            "notify_entity": notify_entity_id,
                            "reason": "notify.send_message does not accept data and no notify.mobile_app_* service was found",
                        },
                    )
                await self.hass.services.async_call(
                    "notify",
                    "send_message",
                    entity_data,
                    target={"entity_id": notify_entity_id},
                    blocking=False,
                )
                continue

            if service == "persistent_notification" and persistent_notification_id:
                if h.check_bool(data.get("_persistent_notification_created", False)):
                    continue
                await self.hass.services.async_call(
                    "persistent_notification",
                    "create",
                    {
                        "notification_id": persistent_notification_id,
                        "title": prepared_title.replace("*", ""),
                        "message": prepared_message,
                    },
                    blocking=False,
                )
                continue

            if "telegram" in service:
                payload = dict(telegram) if isinstance(telegram, dict) else {}
                assistant = self.hub.config.get("personal_assistant", "Assistant")
                timestamp = datetime.now().strftime("%H:%M:%S")
                parse_mode = str(payload.get("parse_mode", "")).lower()

                if parse_mode == "markdownv2":
                    def esc_v2(s: str) -> str:
                        return re.sub(r"([_\\*\[\]()~`>#+\-=|{}.!\\])", r"\\\1", s)

                    prepared_title = f"*[{esc_v2(assistant)} \\- {timestamp}] {esc_v2(title)}*" if title else f"*[{esc_v2(assistant)} \\- {timestamp}]*"
                    prepared_message = esc_v2(prepared_message)
                elif parse_mode == "markdown":
                    def esc_md(s: str) -> str:
                        return re.sub(r"([_\\*`\[])", r"\\\1", s)

                    prepared_title = f"*[{esc_md(assistant)} - {timestamp}] {esc_md(title)}*" if title else f"*[{esc_md(assistant)} - {timestamp}]*"
                    prepared_message = esc_md(prepared_message)
                else:
                    payload["parse_mode"] = "html"
                    prepared_title = f"<b>[{html_lib.escape(assistant)} - {timestamp}] {html_lib.escape(title)}</b>" if title else f"<b>[{html_lib.escape(assistant)} - {timestamp}]</b>"
                    if not html:
                        prepared_message = html_lib.escape(prepared_message)

                if link and image:
                    prepared_message = f"{prepared_message} {link}"
                if image:
                    key = "url" if image.startswith("http") else "file"
                    payload["photo"] = {key: image, "caption": caption or f"{prepared_title}\n{prepared_message}", "timeout": 90}
                    await self.hass.services.async_call("notify", service, {"message": "", "data": payload}, blocking=False)
                    continue

            elif "pushover" in service:
                prepared_title = prepared_title.replace("*", "")
                payload = dict(pushover) if isinstance(pushover, dict) else {}
                if image:
                    payload["url" if image.startswith("http") else "attachment"] = image
                if priority != "":
                    payload["priority"] = priority

            elif "discord" in service:
                payload = dict(discord) if isinstance(discord, dict) else {}
                if "embed" in payload:
                    payload.update({"title": prepared_title.replace("*", ""), "description": prepared_message})
                    if link:
                        payload["url"] = link
                    if image:
                        payload["images"] = image.replace("config/www", "local")
                    prepared_message = ""

            elif is_mobile_notify and raw_mobile:
                service_data = self._build_raw_mobile_service_data(message, title, mobile, target)
                await self.hass.services.async_call("notify", service, service_data, blocking=False)
                continue

            elif is_mobile_notify:
                prepared_message, prepared_title, payload = self._build_mobile_payload(
                    data, message, title, prepared_message, mobile, actions, image
                )

            else:
                prepared_title = f"[{self.hub.config.get('personal_assistant', 'Assistant')} - {datetime.now().strftime('%H:%M:%S')}] {title}" if title else self.hub.config.get("personal_assistant", "Assistant")
                prepared_message = message

            if link and prepared_message != "TTS":
                prepared_message = f"{prepared_message} {link}".strip()

            service_data: dict[str, Any] = {"message": prepared_message, "title": prepared_title}
            if payload:
                service_data["data"] = payload
            if target:
                service_data["target"] = h.return_list(target) if not isinstance(target, list) else target
            await self.hass.services.async_call("notify", service, service_data, blocking=False)
