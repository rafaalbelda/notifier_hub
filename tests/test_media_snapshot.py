from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.notifier_hub import NotifierHub
from custom_components.notifier_hub.const import CONF_RESUME_MEDIA
from custom_components.notifier_hub.media_snapshot import is_reproducible_media_id, should_resume_media


def _make_hub(
    states_map: dict[str, SimpleNamespace],
    config_overrides: dict[str, Any] | None = None,
    *,
    raise_on_play_media_restore: bool = False,
) -> tuple[NotifierHub, list[tuple[str, str, dict[str, Any]]]]:
    calls: list[tuple[str, str, dict[str, Any]]] = []

    async def async_call(domain: str, service: str, data: dict[str, Any], **_kwargs: Any) -> None:
        if raise_on_play_media_restore and domain == "media_player" and service == "play_media" and len(calls) >= 2:
            raise RuntimeError("Cast session expired")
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
            get=lambda entity_id: states_map.get(entity_id),
            async_all=lambda domain=None: [
                s for eid, s in states_map.items() if domain is None or eid.startswith(f"{domain}.")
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
    return NotifierHub(hass, entry), calls


def test_should_resume_media_precedence() -> None:
    assert should_resume_media({"resume": True}, {"resume": False}, {CONF_RESUME_MEDIA: False}) is True
    assert should_resume_media({"resume": False}, {"resume": True}, {CONF_RESUME_MEDIA: True}) is False
    assert should_resume_media({}, {"resume": True}, {CONF_RESUME_MEDIA: False}) is True
    assert should_resume_media(None, {}, {CONF_RESUME_MEDIA: True}) is True
    assert should_resume_media(None, None, {}) is False


def test_is_reproducible_media_id() -> None:
    assert is_reproducible_media_id("https://radio.example.com/stream.mp3") is True
    assert is_reproducible_media_id("media-source://media_source/local/song.mp3") is True
    assert is_reproducible_media_id("/local/sounds/chime.mp3") is True
    assert is_reproducible_media_id("Song Title Only") is False
    assert is_reproducible_media_id("") is False
    assert is_reproducible_media_id(None) is False


@pytest.mark.asyncio
async def test_google_tts_resumes_reproducible_playing_media(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "media_player.nest_cocina": SimpleNamespace(
            entity_id="media_player.nest_cocina",
            state="playing",
            attributes={
                "volume_level": 0.25,
                "media_content_id": "https://radio.example.com/live.mp3",
                "media_content_type": "music",
                "media_position": 42.0,
                "media_duration": 300.0,
                "source": "Radio",
                "shuffle": True,
                "repeat": "all",
                "supported_features": 2 | 2048 | 32768 | 262144,
            },
        )
    }
    hub, calls = _make_hub(states_map)

    async def fast_sleep(_duration: float) -> None:
        return

    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", fast_sleep)

    await hub.google_manager.speak(
        {"media_player": "media_player.nest_cocina", "volume": 0.6, "resume": True},
        {"message": "Dinner is ready"},
    )
    await asyncio.gather(*list(hub.google_manager._tasks))

    # Change source attribute check wouldn't re-trigger if identical, so check play_media & seek & modes.
    assert ("media_player", "volume_set", {"entity_id": ["media_player.nest_cocina"], "volume_level": 0.6}) in calls
    assert ("media_player", "volume_set", {"entity_id": "media_player.nest_cocina", "volume_level": 0.25}) in calls
    assert (
        "media_player",
        "play_media",
        {
            "entity_id": "media_player.nest_cocina",
            "media_content_id": "https://radio.example.com/live.mp3",
            "media_content_type": "music",
        },
    ) in calls
    assert ("media_player", "media_seek", {"entity_id": "media_player.nest_cocina", "seek_position": 42.0}) in calls
    assert ("media_player", "shuffle_set", {"entity_id": "media_player.nest_cocina", "shuffle": True}) in calls
    assert ("media_player", "repeat_set", {"entity_id": "media_player.nest_cocina", "repeat": "all"}) in calls


@pytest.mark.asyncio
async def test_google_tts_skips_resume_when_player_was_idle(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "media_player.nest_cocina": SimpleNamespace(
            entity_id="media_player.nest_cocina",
            state="idle",
            attributes={
                "volume_level": 0.3,
                "media_content_id": "https://radio.example.com/live.mp3",
            },
        )
    }
    hub, calls = _make_hub(states_map, {CONF_RESUME_MEDIA: True})

    async def fast_sleep(_duration: float) -> None:
        return

    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", fast_sleep)

    await hub.google_manager.speak(
        {"media_player": "media_player.nest_cocina", "volume": 0.5},
        {"message": "Hello"},
    )
    await asyncio.gather(*list(hub.google_manager._tasks))

    assert not any(svc == "play_media" for _dom, svc, _data in calls)
    assert ("media_player", "volume_set", {"entity_id": "media_player.nest_cocina", "volume_level": 0.3}) in calls


@pytest.mark.asyncio
async def test_alexa_skips_non_reproducible_media_and_finishes_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "media_player.echo_salon": SimpleNamespace(
            entity_id="media_player.echo_salon",
            state="playing",
            attributes={
                "volume_level": 0.35,
                "media_content_id": "Track Name Only",
                "app_name": "Spotify",
            },
        )
    }
    hub, calls = _make_hub(states_map, {CONF_RESUME_MEDIA: True})

    async def fast_sleep(_duration: float) -> None:
        return

    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", fast_sleep)

    await hub.alexa_manager.speak(
        {"media_player": "media_player.echo_salon", "volume": 0.5},
        {"message": "Doorbell"},
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    assert not any(svc == "play_media" for _dom, svc, _data in calls)
    assert ("media_player", "volume_set", {"entity_id": "media_player.echo_salon", "volume_level": 0.35}) in calls
    assert hub.state["alexa_speak"] is False


@pytest.mark.asyncio
async def test_restore_error_does_not_break_worker_or_leave_job_active(monkeypatch: pytest.MonkeyPatch) -> None:
    states_map = {
        "media_player.nest_cocina": SimpleNamespace(
            entity_id="media_player.nest_cocina",
            state="playing",
            attributes={
                "volume_level": 0.2,
                "media_content_id": "https://radio.example.com/live.mp3",
                "media_content_type": "music",
            },
        )
    }
    hub, _calls = _make_hub(states_map, raise_on_play_media_restore=True)

    async def fast_sleep(_duration: float) -> None:
        return

    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", fast_sleep)

    await hub.google_manager.speak(
        {"media_player": "media_player.nest_cocina", "volume": 0.5, "resume": True},
        {"message": "Test"},
    )
    await asyncio.gather(*list(hub.google_manager._tasks))

    assert hub.state["google_speak"] is False
