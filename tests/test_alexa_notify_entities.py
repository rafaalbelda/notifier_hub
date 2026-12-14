from __future__ import annotations

import asyncio
from collections import UserDict
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.notifier_hub import NotifierHub
from custom_components.notifier_hub.notification_manager import NotificationManager


def _make_hub_and_registry(
    states_map: dict[str, SimpleNamespace],
    registry_entries: dict[str, SimpleNamespace],
    *,
    has_amp_service: bool = True,
    config_overrides: dict[str, Any] | None = None,
) -> tuple[NotifierHub, SimpleNamespace, list[tuple[str, str, dict[str, Any], Any]]]:
    calls: list[tuple[str, str, dict[str, Any], Any]] = []

    async def async_call(domain: str, service: str, data: dict[str, Any], **kwargs: Any) -> None:
        calls.append((domain, service, dict(data), kwargs.get("target")))

    hass = SimpleNamespace(
        config=SimpleNamespace(language="es"),
        services=SimpleNamespace(
            async_call=async_call,
            has_service=lambda domain, svc: domain == "notify" and svc == "alexa_media" and has_amp_service,
            async_remove=lambda _d, _s: None,
            async_services=lambda: {"notify": {"alexa_media": {}} if has_amp_service else {}},
        ),
        states=SimpleNamespace(
            get=lambda entity_id: states_map.get(entity_id),
            async_all=lambda domain=None: [
                s for eid, s in states_map.items() if domain is None or eid.startswith(f"{domain}.")
            ],
        ),
    )

    registry = SimpleNamespace(
        entities=UserDict(registry_entries),
        async_get=lambda entity_id: registry_entries.get(entity_id),
    )

    data = {
        "alexa_players": [],
        "tts_wait_time": 0.0,
        "default_language": "es-ES",
        "voice_clean": True,
    }
    if config_overrides:
        data.update(config_overrides)

    entry = SimpleNamespace(entry_id="test_entry", data=data, options={})
    hub = NotifierHub(hass, entry)
    return hub, registry, calls


async def _fast_sleep(_duration: float) -> None:
    return


@pytest.mark.asyncio
async def test_amp_pure_media_player_routes_to_alexa_media(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "media_player.echo_salon": SimpleNamespace(
            entity_id="media_player.echo_salon",
            state="idle",
            attributes={"volume_level": 0.3, "friendly_name": "Echo Salon"},
        )
    }
    hub, registry, calls = _make_hub_and_registry(states_map, {}, has_amp_service=True)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.er.async_get", lambda _h: registry)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", _fast_sleep)

    await hub.alexa_manager.speak(
        {"media_player": "media_player.echo_salon", "volume": 0.5, "type": "announce"},
        {"message": "Hola AMP"},
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    assert any(
        d == "notify" and s == "alexa_media" and data["target"] == ["media_player.echo_salon"] and data["data"]["type"] == "announce"
        for d, s, data, _t in calls
    )


@pytest.mark.asyncio
async def test_alexa_devices_notify_entity_with_and_without_media_player(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "notify.salon_hablar": SimpleNamespace(entity_id="notify.salon_hablar", state="unknown", attributes={}),
        "notify.salon_anunciar": SimpleNamespace(entity_id="notify.salon_anunciar", state="unknown", attributes={}),
        "media_player.salon_echo": SimpleNamespace(
            entity_id="media_player.salon_echo",
            state="idle",
            attributes={"volume_level": 0.25},
        ),
        "notify.pasillo_hablar": SimpleNamespace(entity_id="notify.pasillo_hablar", state="unknown", attributes={}),
    }
    registry_entries = {
        "notify.salon_hablar": SimpleNamespace(
            entity_id="notify.salon_hablar",
            domain="notify",
            platform="alexa_devices",
            device_id="dev_salon",
            translation_key="speak",
            unique_id="abc_speak",
        ),
        "notify.salon_anunciar": SimpleNamespace(
            entity_id="notify.salon_anunciar",
            domain="notify",
            platform="alexa_devices",
            device_id="dev_salon",
            translation_key="announce",
            unique_id="abc_announce",
        ),
        "media_player.salon_echo": SimpleNamespace(
            entity_id="media_player.salon_echo",
            domain="media_player",
            platform="alexa_devices",
            device_id="dev_salon",
        ),
        "notify.pasillo_hablar": SimpleNamespace(
            entity_id="notify.pasillo_hablar",
            domain="notify",
            platform="alexa_devices",
            device_id="dev_pasillo",
            translation_key="speak",
            unique_id="def_speak",
        ),
    }
    hub, registry, calls = _make_hub_and_registry(states_map, registry_entries, has_amp_service=False)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.er.async_get", lambda _h: registry)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", _fast_sleep)

    # Localized notify entity + explicit type: announce -> resolves sibling notify.salon_anunciar + volume on media_player.salon_echo
    await hub.alexa_manager.speak(
        {"media_player": ["notify.salon_hablar", "notify.pasillo_hablar"], "volume": 0.6, "type": "announce"},
        {"message": "Cena lista"},
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    assert (
        "media_player",
        "volume_set",
        {"entity_id": ["media_player.salon_echo"], "volume_level": 0.6},
        None,
    ) in calls
    assert (
        "notify",
        "send_message",
        {"message": "Cena lista"},
        {"entity_id": ["notify.pasillo_hablar", "notify.salon_anunciar"]},
    ) in calls


@pytest.mark.asyncio
async def test_alexa_devices_legacy_media_player_routes_to_notify_entity_and_strips_ssml(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    states_map = {
        "media_player.salon_echo": SimpleNamespace(
            entity_id="media_player.salon_echo",
            state="idle",
            attributes={"volume_level": 0.2},
        ),
        "notify.salon_anunciar": SimpleNamespace(entity_id="notify.salon_anunciar", state="unknown", attributes={}),
    }
    registry_entries = {
        "media_player.salon_echo": SimpleNamespace(
            entity_id="media_player.salon_echo",
            domain="media_player",
            platform="alexa_devices",
            device_id="dev_salon",
        ),
        "notify.salon_anunciar": SimpleNamespace(
            entity_id="notify.salon_anunciar",
            domain="notify",
            platform="alexa_devices",
            device_id="dev_salon",
            translation_key="announce",
            unique_id="abc_announce",
        ),
    }
    hub, registry, calls = _make_hub_and_registry(states_map, registry_entries, has_amp_service=False)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.er.async_get", lambda _h: registry)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", _fast_sleep)

    await hub.alexa_manager.speak(
        {"media_player": "media_player.salon_echo", "type": "announce", "ssml": True, "voice": "Lucia"},
        {"message": "Puerta abierta"},
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    assert ("notify", "send_message", {"message": "Puerta abierta"}, {"entity_id": "notify.salon_anunciar"}) in calls
    assert not any(s == "alexa_media" for _d, s, _data, _t in calls)


@pytest.mark.asyncio
async def test_mixed_amp_and_alexa_devices_and_auto_volume_players(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "media_player.amp_echo": SimpleNamespace(
            entity_id="media_player.amp_echo",
            state="idle",
            attributes={"volume_level": 0.3},
        ),
        "media_player.official_echo": SimpleNamespace(
            entity_id="media_player.official_echo",
            state="idle",
            attributes={"volume_level": 0.4},
        ),
        "notify.official_speak": SimpleNamespace(entity_id="notify.official_speak", state="unknown", attributes={}),
    }
    registry_entries = {
        "notify.official_speak": SimpleNamespace(
            entity_id="notify.official_speak",
            domain="notify",
            platform="alexa_devices",
            device_id="dev_official",
            translation_key="speak",
            unique_id="off_speak",
        ),
        "media_player.official_echo": SimpleNamespace(
            entity_id="media_player.official_echo",
            domain="media_player",
            platform="alexa_devices",
            device_id="dev_official",
        ),
    }
    hub, registry, calls = _make_hub_and_registry(
        states_map,
        registry_entries,
        has_amp_service=True,
        config_overrides={"alexa_players": ["media_player.amp_echo", "notify.official_speak"]},
    )
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.er.async_get", lambda _h: registry)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", _fast_sleep)

    assert sorted(hub.auto_volume_players()) == ["media_player.amp_echo", "media_player.official_echo"]

    await hub.alexa_manager.speak(
        {"media_player": ["media_player.amp_echo", "notify.official_speak"], "volume": 0.55},
        {"message": "Aviso mixto"},
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    assert any(d == "notify" and s == "alexa_media" and data["target"] == ["media_player.amp_echo"] for d, s, data, _t in calls)
    assert any(d == "notify" and s == "send_message" and t == {"entity_id": "notify.official_speak"} for d, s, _data, t in calls)


@pytest.mark.asyncio
async def test_notification_manager_respects_notify_entity_title_feature(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "notify.no_title": SimpleNamespace(
            entity_id="notify.no_title",
            state="unknown",
            attributes={"supported_features": 0},
        ),
        "notify.with_title": SimpleNamespace(
            entity_id="notify.with_title",
            state="unknown",
            attributes={"supported_features": 1},
        ),
    }
    registry_entries = {
        "notify.no_title": SimpleNamespace(entity_id="notify.no_title", platform="test", device_id=None),
        "notify.with_title": SimpleNamespace(entity_id="notify.with_title", platform="test", device_id=None),
    }
    hub, registry, calls = _make_hub_and_registry(states_map, registry_entries)
    monkeypatch.setattr("custom_components.notifier_hub.notification_manager.er.async_get", lambda _h: registry)

    mgr = NotificationManager(hub.hass, hub)
    await mgr.send_notify({"title": "Alerta", "message": "Mensaje"}, ["notify.no_title", "notify.with_title"])

    assert ("notify", "send_message", {"message": "Mensaje"}, {"entity_id": "notify.no_title"}) in calls
    assert any(
        d == "notify" and s == "send_message" and "title" in data and t == {"entity_id": "notify.with_title"}
        for d, s, data, t in calls
    )
