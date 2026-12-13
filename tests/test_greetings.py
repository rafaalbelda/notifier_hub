from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from custom_components.notifier_hub import NotifierHub, helpers as h
from custom_components.notifier_hub.const import (
    CONF_GREETING_CONTEXTUAL,
    CONF_GREETING_ENABLED,
    CONF_GREETING_POOL,
)


def _make_hub(
    config_overrides: dict[str, Any] | None = None,
    *,
    day_period_key: str = "morning",
) -> tuple[NotifierHub, list[tuple[str, str, dict[str, Any]]]]:
    calls: list[tuple[str, str, dict[str, Any]]] = []
    states_dict = {
        "media_player.echo_salon": SimpleNamespace(
            entity_id="media_player.echo_salon",
            state="idle",
            attributes={"volume_level": 0.3, "friendly_name": "Echo Salon"},
        ),
        "media_player.nest_cocina": SimpleNamespace(
            entity_id="media_player.nest_cocina",
            state="idle",
            attributes={"volume_level": 0.3, "friendly_name": "Nest Cocina"},
        ),
    }

    async def async_call(domain: str, service: str, data: dict[str, Any], **_kwargs: Any) -> None:
        calls.append((domain, service, dict(data)))

    hass = SimpleNamespace(
        config=SimpleNamespace(language="es"),
        services=SimpleNamespace(
            async_call=async_call,
            has_service=lambda _d, _s: True,
            async_remove=lambda _d, _s: None,
            async_services=lambda: {"notify": {}},
        ),
        states=SimpleNamespace(
            get=lambda entity_id: states_dict.get(entity_id),
            async_all=lambda domain=None: [
                s for eid, s in states_dict.items() if domain is None or eid.startswith(f"{domain}.")
            ],
        ),
    )

    data = {
        "alexa_players": ["media_player.echo_salon"],
        "google_players": ["media_player.nest_cocina"],
        "tts_wait_time": 0.0,
        "default_language": "es-ES",
        "voice_clean": True,
    }
    if config_overrides:
        data.update(config_overrides)

    entry = SimpleNamespace(entry_id="test_entry", data=data, options={})
    hub = NotifierHub(hass, entry)
    hub.state["day_period_key"] = day_period_key
    return hub, calls


def test_resolve_greeting_explicit_override_and_suppression() -> None:
    cfg = {CONF_GREETING_ENABLED: True, CONF_GREETING_CONTEXTUAL: True}
    assert h.resolve_greeting({"greeting": False}, {}, config=cfg) == ""
    assert h.resolve_greeting({}, {"greeting": False}, config=cfg) == ""
    assert h.resolve_greeting({"greeting": "Atención"}, {}, config=cfg) == "Atención"


def test_resolve_greeting_contextual_dict_and_day_period_mapping() -> None:
    pool = {
        "morning": ["Buenos días"],
        "afternoon": ["Buenas tardes"],
        "evening": ["Buenas noches"],
    }
    cfg = {CONF_GREETING_ENABLED: True, CONF_GREETING_CONTEXTUAL: True, CONF_GREETING_POOL: pool}
    assert h.resolve_greeting({}, {}, config=cfg, day_period_key="early_morning") == "Buenos días"
    assert h.resolve_greeting({}, {}, config=cfg, day_period_key="afternoon") == "Buenas tardes"
    assert h.resolve_greeting({}, {}, config=cfg, day_period_key="night") == "Buenas noches"
    assert h.resolve_greeting({}, {}, config=cfg, day_period_key="late_night") == "Buenas noches"


def test_resolve_greeting_avoids_consecutive_repeat() -> None:
    pool = ["Hola", "Atención"]
    cfg = {CONF_GREETING_ENABLED: True, CONF_GREETING_POOL: pool}
    assert h.resolve_greeting({}, {}, config=cfg, last_greeting="Hola") == "Atención"
    assert h.resolve_greeting({}, {}, config=cfg, last_greeting="Atención") == "Hola"


def test_prepend_greeting_preserves_ssml_speak_wrapper() -> None:
    assert h.prepend_greeting("La cena está lista.", "Buenos días") == "Buenos días. La cena está lista."
    assert (
        h.prepend_greeting("<speak><prosody rate='90%'>Hola mundo.</prosody></speak>", "Atención!")
        == "<speak>Atención! <prosody rate='90%'>Hola mundo.</prosody></speak>"
    )


@pytest.mark.asyncio
async def test_dispatch_shares_single_greeting_across_voice_channels_and_skips_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hub, calls = _make_hub(
        {CONF_GREETING_ENABLED: True, CONF_GREETING_POOL: ["Hola", "Atención", "Aviso"]},
    )

    async def fast_sleep(_duration: float) -> None:
        return

    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", fast_sleep)
    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", fast_sleep)
    monkeypatch.setattr(hub.notification_manager, "send_notify", AsyncMock())
    monkeypatch.setattr(hub.notification_manager, "send_persistent", AsyncMock())

    await hub.dispatch(
        {
            "message": "La lavadora ha terminado.",
            "notify": True,
            "alexa": True,
            "google": True,
        }
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks), *list(hub.google_manager._tasks))

    alexa_msgs = [c[2]["message"] for c in calls if c[0] == "notify" and c[1] == "alexa_media"]
    google_msgs = [c[2]["message"] for c in calls if c[0] == "tts"]

    assert len(alexa_msgs) == 1
    assert len(google_msgs) == 1
    assert alexa_msgs[0] == google_msgs[0]
    assert alexa_msgs[0].endswith("La lavadora ha terminado.")
    assert any(alexa_msgs[0].startswith(f"{g}.") for g in ("Hola", "Atención", "Aviso"))

    # Text notifications should keep the original message without greeting.
    assert hub.notification_manager.send_notify.await_args.args[0]["message"] == "La lavadora ha terminado."


@pytest.mark.asyncio
async def test_alexa_push_and_play_media_do_not_inject_greeting() -> None:
    hub, calls = _make_hub({CONF_GREETING_ENABLED: True, CONF_GREETING_POOL: ["Hola"]})

    await hub.alexa_manager.speak(
        {"media_player": "media_player.echo_salon", "push": True},
        {"message": "Revisa el horno"},
    )
    push_calls = [c for c in calls if c[0] == "notify" and c[1] == "alexa_media"]
    assert len(push_calls) == 1
    assert push_calls[0][2]["message"] == "Revisa el horno"
