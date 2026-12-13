from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant

from . import helpers as h
from .const import DEFAULT_HA_SIP_ADDON

_LOGGER = logging.getLogger(__name__)


class PhoneManager:
    def __init__(self, hass: HomeAssistant, hub) -> None:
        self.hass = hass
        self.hub = hub

    async def send_voice_call(self, data: dict[str, Any]) -> None:
        language = str(self.hub.config.get("default_language", "es-ES"))
        phone_data = data.get("phone") if isinstance(data.get("phone"), dict) else None
        message = h.resolve_voice_message(
            phone_data,
            data,
            language=language,
            preserve_ssml=False,
            voice_clean=h.check_bool(self.hub.config.get("voice_clean", True)),
            custom_substitutions=self.hub.config.get("voice_substitutions"),
        )
        if not message:
            return
        greeting = h.resolve_greeting_for_hub(self.hub, phone_data, data, language=language)
        if greeting:
            message = h.prepend_greeting(message, greeting)
        called_number = str(data.get("called_number") or self.hub.config.get("called_number", ""))
        if not called_number:
            return
        h.log_debug(self.hub, _LOGGER, "Sending voice call to=%s", called_number)
        sip_server = self.hub.config.get("sip_server_name", "fritz.box:5060")
        await self.hass.services.async_call(
            "hassio",
            "addon_stdin",
            {
                "addon": DEFAULT_HA_SIP_ADDON,
                "input": {
                    "command": "dial",
                    "number": f"sip:{called_number}@{sip_server}",
                    "menu": {
                        "message": message,
                        "language": self.hub.config.get("default_language", "es-ES"),
                        "post_action": "hangup",
                    },
                },
            },
            blocking=False,
        )
