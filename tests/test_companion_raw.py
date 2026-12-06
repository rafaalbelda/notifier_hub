from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from custom_components.notifier_hub import NotifierHub, helpers as h
from custom_components.notifier_hub.notification_manager import NotificationManager


def _make_hass(notify_services: dict[str, object] | None = None) -> SimpleNamespace:
    services = SimpleNamespace(
        async_call=AsyncMock(),
        has_service=lambda domain, svc: domain == "notify" and svc in (notify_services or {}),
        async_services=lambda: {"notify": notify_services or {}},
    )
    states = SimpleNamespace(get=lambda _entity_id: None)
    return SimpleNamespace(services=services, states=states)


def _make_hub(hass: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(
        hass=hass,
        config={"personal_assistant": "Jarvis", "wrap_text": False, "debug": False},
        set_last_message=MagicMock(),
        set_debug=MagicMock(),
    )


def test_companion_command_detection() -> None:
    assert h.is_companion_command("command_volume_level") is True
    assert h.is_companion_command("  command_screen_on  ") is True
    assert h.is_companion_command("clear_notification") is True
    assert h.is_companion_command("request_location_update") is True
    assert h.is_companion_command("Hello world") is False

    assert h.is_raw_mobile_request({"message": "command_bluetooth"}) is True
    assert h.is_raw_mobile_request({"message": "Ping", "raw": True}) is True
    assert h.is_raw_mobile_request({"message": "Ping", "mobile": {"raw": True}}) is True
    assert h.is_raw_mobile_request({"message": "Ping", "raw": False}) is False


async def test_send_notify_raw_companion_command_passthrough() -> None:
    hass = _make_hass({"mobile_app_pixel": {}})
    hub = _make_hub(hass)
    mgr = NotificationManager(hass, hub)

    await mgr.send_notify(
        {
            "message": "command_volume_level",
            "title": "Ignored Title",
            "link": "https://example.com",
            "mobile": {"command": 15, "media_stream": "music_stream"},
        },
        ["mobile_app_pixel"],
    )

    hass.services.async_call.assert_awaited_once_with(
        "notify",
        "mobile_app_pixel",
        {
            "message": "command_volume_level",
            "data": {"command": 15, "media_stream": "music_stream"},
        },
        blocking=False,
    )
    hub.set_last_message.assert_not_called()


async def test_send_notify_skips_non_mobile_for_companion_command() -> None:
    hass = _make_hass({"mobile_app_pixel": {}, "telegram_bot": {}})
    hub = _make_hub(hass)
    mgr = NotificationManager(hass, hub)

    await mgr.send_notify(
        {
            "message": "command_screen_on",
            "mobile": {"command": "keep_screen_on"},
        },
        ["telegram_bot", "mobile_app_pixel"],
    )

    hass.services.async_call.assert_awaited_once_with(
        "notify",
        "mobile_app_pixel",
        {
            "message": "command_screen_on",
            "data": {"command": "keep_screen_on"},
        },
        blocking=False,
    )


async def test_send_notify_explicit_raw_flag_strips_raw_key_and_preserves_title() -> None:
    hass = _make_hass({"mobile_app_pixel": {}, "telegram_bot": {}})
    hub = _make_hub(hass)
    mgr = NotificationManager(hass, hub)

    await mgr.send_notify(
        {
            "message": "Raw   spacing",
            "title": "Custom Title",
            "mobile": {"raw": True, "ttl": 0, "priority": "high"},
        },
        ["mobile_app_pixel"],
    )

    hass.services.async_call.assert_awaited_once_with(
        "notify",
        "mobile_app_pixel",
        {
            "message": "Raw   spacing",
            "title": "Custom Title",
            "data": {"ttl": 0, "priority": "high"},
        },
        blocking=False,
    )
    hub.set_last_message.assert_called_once_with("Raw   spacing")


async def test_dispatch_skips_persistent_and_confirmation_for_companion_command() -> None:
    hass = _make_hass({"mobile_app_pixel": {}})
    hub = NotifierHub.__new__(NotifierHub)
    hub.hass = hass
    hub.config = {
        "notify_services": ["mobile_app_pixel"],
        "text_notifications": True,
        "screen_notifications": True,
        "speech_notifications": False,
        "phone_notifications": False,
        "debug": False,
    }
    hub._state_is_on = lambda _entity: False
    hub._state_value = lambda _entity, default="": default
    hub._night_dnd_active = lambda: False
    hub._check_location = lambda _loc: True
    hub._is_mobile_notify_service = lambda raw: "mobile" in raw
    hub._prepare_confirmation = MagicMock()
    hub.set_debug = MagicMock()
    hub.set_last_message = MagicMock()
    hub.notification_manager = NotificationManager(hass, hub)
    hub.notification_manager.send_persistent = AsyncMock()
    hub.phone_manager = SimpleNamespace(send_voice_call=AsyncMock())
    hub.alexa_manager = SimpleNamespace(speak=AsyncMock())
    hub.google_manager = SimpleNamespace(speak=AsyncMock())

    await hub.dispatch(
        {
            "message": "command_volume_level",
            "notify": "mobile_app_pixel",
            "confirmation": True,
            "mobile": {"command": 10},
        }
    )

    hub.notification_manager.send_persistent.assert_not_awaited()
    hub._prepare_confirmation.assert_not_called()
    hass.services.async_call.assert_awaited_once_with(
        "notify",
        "mobile_app_pixel",
        {
            "message": "command_volume_level",
            "data": {"command": 10},
        },
        blocking=False,
    )
