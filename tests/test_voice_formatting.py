from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.notifier_hub import helpers as h
from custom_components.notifier_hub.alexa_manager import AlexaManager
from custom_components.notifier_hub.google_manager import GoogleManager
from custom_components.notifier_hub.notification_manager import NotificationManager
from custom_components.notifier_hub.phone_manager import PhoneManager


def test_clean_voice_text_markdown_and_urls() -> None:
    msg = "**Alerta** ⚠️: La puerta está abierta. Ver [cámara](https://example.com/cam) o https://ha.local/dashboard"
    assert h.clean_voice_text(msg, language="es-ES") == "Alerta : La puerta está abierta. Ver cámara o"


def test_clean_voice_text_html_and_emojis() -> None:
    msg = "<b>Aviso</b> ✅: Temperatura exterior -5.5°C & humedad 80% ☀️"
    assert h.clean_voice_text(msg, language="es-ES") == "Aviso : Temperatura exterior -5.5°C y humedad 80%"


def test_clean_voice_text_english_ampersand() -> None:
    assert h.clean_voice_text("Lights & Heating are ON", language="en-US") == "Lights and Heating are ON"


def test_clean_voice_text_prefixes_and_timestamps() -> None:
    msg = "[Jarvis - 18:20:35] [ALERT] 18:20 - Reinicio completado"
    assert h.clean_voice_text(msg, language="es-ES") == "Reinicio completado"


def test_clean_voice_text_preserve_ssml() -> None:
    msg = "<speak>Hola <break time='500ms'/> <b>mundo</b> 🚀</speak>"
    assert (
        h.clean_voice_text(msg, language="es-ES", preserve_ssml=True)
        == "<speak>Hola <break time='500ms'/> mundo </speak>"
    )


def test_clean_voice_text_custom_substitutions() -> None:
    assert (
        h.clean_voice_text(
            "Consumo actual: 3.5 kW",
            language="es-ES",
            custom_substitutions={"kW": "kilovatios"},
        )
        == "Consumo actual: 3.5 kilovatios"
    )


def test_resolve_voice_message_precedence() -> None:
    base = {"message": "**Texto** https://a.b", "message_tts": "Voz base"}
    assert h.resolve_voice_message({"message_tts": "Solo **Alexa**", "message": "Alt"}, base) == "Solo Alexa"
    assert h.resolve_voice_message({"message": "Canal *voz*"}, base) == "Canal voz"
    assert h.resolve_voice_message({}, base) == "Voz base"
    assert h.resolve_voice_message({"voice_clean": False}, {"message": "**Raw** 🚀"}) == "**Raw** 🚀"


def _make_fake_hass() -> SimpleNamespace:
    services = SimpleNamespace(
        async_call=AsyncMock(),
        has_service=lambda domain, service: True,
        async_services=lambda: {"notify": {"mobile_app_pixel": object()}},
    )
    states = SimpleNamespace(
        get=lambda entity_id: SimpleNamespace(entity_id=entity_id, state="idle", attributes={})
        if str(entity_id).startswith("media_player.")
        else None,
        async_all=lambda domain=None: [],
    )
    loop = SimpleNamespace(create_task=lambda coro: coro.close())
    return SimpleNamespace(services=services, states=states, loop=loop)


def _make_fake_hub(config: dict | None = None) -> SimpleNamespace:
    cfg = {
        "personal_assistant": "Jarvis",
        "default_language": "es-ES",
        "tts_wait_time": 3.0,
        "voice_clean": True,
        "alexa_players": ["media_player.salon"],
        "google_players": ["media_player.cocina"],
        "called_number": "123456789",
        "sip_server_name": "fritz.box:5060",
    }
    if config:
        cfg.update(config)
    return SimpleNamespace(
        config=cfg,
        current_tts_volume=lambda: 0.3,
        set_debug=lambda *args, **kwargs: None,
        set_last_message=lambda *args, **kwargs: None,
    )


@pytest.mark.asyncio
async def test_phone_manager_cleans_voice_message() -> None:
    hass = _make_fake_hass()
    hub = _make_fake_hub()
    phone = PhoneManager(hass, hub)

    await phone.send_voice_call({"message": "**Alerta** ⚠️: Puerta abierta https://ha.local"})

    hass.services.async_call.assert_awaited_once()
    call_args = hass.services.async_call.call_args[0]
    assert call_args[0] == "hassio"
    assert call_args[1] == "addon_stdin"
    assert call_args[2]["input"]["menu"]["message"] == "Alerta : Puerta abierta"


@pytest.mark.asyncio
async def test_notification_manager_keeps_rich_text_and_cleans_mobile_tts() -> None:
    hass = _make_fake_hass()
    hub = _make_fake_hub()
    nm = NotificationManager(hass, hub)

    await nm.send_notify(
        {
            "title": "Aviso",
            "message": "**Puerta** ⚠️ abierta https://ha.local",
            "mobile": {"tts": True},
        },
        ["mobile_app_pixel"],
    )

    hass.services.async_call.assert_awaited_once()
    call_args = hass.services.async_call.call_args[0]
    assert call_args[0] == "notify"
    assert call_args[1] == "mobile_app_pixel"
    payload = call_args[2]["data"]
    assert payload["tts_text"] == "Aviso Puerta abierta"


@pytest.mark.asyncio
async def test_notification_manager_mobile_entity_tts(monkeypatch: pytest.MonkeyPatch) -> None:
    hass = _make_fake_hass()
    hass.services = SimpleNamespace(
        async_call=AsyncMock(),
        has_service=lambda domain, service: service == "mobile_app_pixel_7",
        async_services=lambda: {"notify": {"mobile_app_pixel_7": object()}},
    )
    hass.states = SimpleNamespace(
        get=lambda entity_id: SimpleNamespace(entity_id=entity_id, state="unknown", attributes={})
        if entity_id == "notify.pixel_7"
        else None,
        async_all=lambda domain=None: [],
    )
    monkeypatch.setattr(
        "custom_components.notifier_hub.notification_manager.er.async_get",
        lambda _hass: SimpleNamespace(
            async_get=lambda entity_id: SimpleNamespace(
                entity_id=entity_id,
                platform="mobile_app",
                name="pixel_7",
                original_name="pixel_7",
                device_id=None,
            )
            if entity_id == "notify.pixel_7"
            else None
        ),
    )

    hub = _make_fake_hub()
    nm = NotificationManager(hass, hub)

    await nm.send_notify(
        {
            "title": "Alarma",
            "message": "**Movimiento** 🚨 detectado en https://ha.local",
            "mobile": {"tts": True},
        },
        ["notify.pixel_7"],
    )

    hass.services.async_call.assert_awaited_once()
    call_args = hass.services.async_call.call_args[0]
    assert call_args[0] == "notify"
    assert call_args[1] == "mobile_app_pixel_7"
    assert call_args[2]["message"] == "TTS"
    assert call_args[2]["data"]["tts_text"] == "Alarma Movimiento detectado en"


@pytest.mark.asyncio
async def test_alexa_and_google_managers_queue_clean_message(monkeypatch: pytest.MonkeyPatch) -> None:
    hass = _make_fake_hass()
    hub = _make_fake_hub()

    alexa = AlexaManager(hass, hub)
    alexa_payloads: list[dict] = []
    monkeypatch.setattr(alexa, "_play_tts", AsyncMock(side_effect=lambda data: alexa_payloads.append(data)))
    await alexa.speak(True, {"message": "**Hola** 🚀 [enlace](https://example.com)"})
    await asyncio.gather(*list(alexa._tasks))
    assert len(alexa_payloads) == 1
    assert alexa_payloads[0]["message"] == "Hola enlace"

    google = GoogleManager(hass, hub)
    google_payloads: list[dict] = []
    monkeypatch.setattr(google, "_play_tts", AsyncMock(side_effect=lambda data: google_payloads.append(data)))
    await google.speak(True, {"message": "<b>Hola</b> ✅ & adiós"})
    await asyncio.gather(*list(google._tasks))
    assert len(google_payloads) == 1
    assert google_payloads[0]["message"] == "Hola y adiós"
