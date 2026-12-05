from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.notifier_hub import NotifierHub


def _make_hub_and_hass(
    states_map: dict[str, SimpleNamespace] | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> tuple[NotifierHub, SimpleNamespace, list[tuple[str, str, dict[str, Any]]]]:
    calls: list[tuple[str, str, dict[str, Any]]] = []
    states_dict = states_map or {
        "media_player.salon": SimpleNamespace(
            entity_id="media_player.salon",
            state="idle",
            attributes={"volume_level": 0.2, "friendly_name": "Salon"},
        ),
        "media_player.cocina": SimpleNamespace(
            entity_id="media_player.cocina",
            state="idle",
            attributes={"volume_level": 0.4, "friendly_name": "Cocina"},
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
        "alexa_players": ["media_player.salon"],
        "google_players": ["media_player.cocina"],
        "tts_wait_time": 0.0,
        "default_language": "es-ES",
        "voice_clean": True,
    }
    if config_overrides:
        data.update(config_overrides)

    entry = SimpleNamespace(entry_id="test_entry", data=data, options={})
    hub = NotifierHub(hass, entry)
    return hub, hass, calls


@pytest.mark.asyncio
async def test_same_player_serializes_across_alexa_and_google(monkeypatch: pytest.MonkeyPatch) -> None:
    hub, _hass, calls = _make_hub_and_hass()
    active_on_salon = 0
    max_concurrent_on_salon = 0
    events: list[str] = []
    real_sleep = asyncio.sleep

    async def fast_restore(_saved: dict[str, float]) -> None:
        return

    monkeypatch.setattr(hub.alexa_manager, "_restore_volume", fast_restore)

    async def fake_sleep(duration: float) -> None:
        nonlocal active_on_salon, max_concurrent_on_salon
        active_on_salon += 1
        max_concurrent_on_salon = max(max_concurrent_on_salon, active_on_salon)
        events.append("start")
        await real_sleep(0.03)
        events.append("end")
        active_on_salon -= 1

    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", fake_sleep)
    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", fake_sleep)

    await hub.alexa_manager.speak({"media_player": "media_player.salon", "volume": 0.7}, {"message": "Alexa 1"})
    await hub.google_manager.speak({"media_player": "media_player.salon", "volume": 0.8}, {"message": "Google 2"})

    await asyncio.gather(*list(hub.alexa_manager._tasks), *list(hub.google_manager._tasks))

    assert max_concurrent_on_salon == 1
    assert events == ["start", "end", "start", "end"]
    # Volume on salon should be restored to 0.2 at the end (no race reading 0.7 as original)
    volume_sets = [c[2]["volume_level"] for c in calls if c[0] == "media_player" and c[1] == "volume_set"]
    assert volume_sets == [0.7, 0.8, 0.2]


@pytest.mark.asyncio
async def test_independent_players_run_in_parallel_without_head_of_line_blocking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hub, _hass, _calls = _make_hub_and_hass()
    finished: list[str] = []

    async def fast_restore(_saved: dict[str, float]) -> None:
        return

    monkeypatch.setattr(hub.alexa_manager, "_restore_volume", fast_restore)
    monkeypatch.setattr(
        "custom_components.notifier_hub.helpers.estimate_speech_duration",
        lambda msg, _wait: 0.06 if "Largo" in msg else 0.01,
    )

    orig_alexa_play = hub.alexa_manager._play_tts
    orig_google_play = hub.google_manager._play_tts

    async def tracked_alexa(data: dict[str, Any]) -> None:
        await orig_alexa_play(data)
        finished.append("salon")

    async def tracked_google(data: dict[str, Any]) -> None:
        await orig_google_play(data)
        finished.append("cocina")

    monkeypatch.setattr(hub.alexa_manager, "_play_tts", tracked_alexa)
    monkeypatch.setattr(hub.google_manager, "_play_tts", tracked_google)

    await hub.alexa_manager.speak({"media_player": "media_player.salon"}, {"message": "Largo"})
    await hub.google_manager.speak({"media_player": "media_player.cocina"}, {"message": "Corto"})

    await asyncio.gather(*list(hub.alexa_manager._tasks), *list(hub.google_manager._tasks))

    assert finished == ["cocina", "salon"]


@pytest.mark.asyncio
async def test_binary_sensor_speak_state_tracks_multiple_active_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    hub, _hass, _calls = _make_hub_and_hass()
    first_started = asyncio.Event()
    second_started = asyncio.Event()
    release_first = asyncio.Event()
    release_second = asyncio.Event()
    real_sleep = asyncio.sleep

    async def fast_restore(_saved: dict[str, float]) -> None:
        return

    async def controlled_sleep(_duration: float) -> None:
        if not first_started.is_set():
            first_started.set()
            await release_first.wait()
        else:
            second_started.set()
            await release_second.wait()

    monkeypatch.setattr(hub.alexa_manager, "_restore_volume", fast_restore)
    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", controlled_sleep)

    await hub.alexa_manager.speak({"media_player": "media_player.salon"}, {"message": "Uno"})
    await first_started.wait()
    await hub.alexa_manager.speak({"media_player": "media_player.cocina"}, {"message": "Dos"})
    await second_started.wait()

    assert hub.state["alexa_speak"] is True
    assert hub.state["alexa_attributes"]["active_jobs"] == 2
    assert hub.state["alexa_attributes"]["active_players"] == ["media_player.cocina", "media_player.salon"]

    release_first.set()
    await real_sleep(0.02)
    assert hub.state["alexa_speak"] is True
    assert hub.state["alexa_attributes"]["active_jobs"] == 1
    assert hub.state["alexa_attributes"]["active_players"] == ["media_player.cocina"]

    release_second.set()
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    assert hub.state["alexa_speak"] is False
    assert hub.state["alexa_attributes"] == {}


@pytest.mark.asyncio
async def test_google_expands_all_to_real_players_and_serializes_with_direct_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hub, _hass, _calls = _make_hub_and_hass(
        config_overrides={"google_players": ["media_player.salon", "media_player.cocina"]}
    )
    assert hub.google_manager._players("all") == ["media_player.cocina", "media_player.salon"]

    active = 0
    max_active = 0
    real_sleep = asyncio.sleep

    async def fake_sleep(_duration: float) -> None:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await real_sleep(0.02)
        active -= 1

    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", fake_sleep)

    await hub.google_manager.speak({"media_player": "all"}, {"message": "Todos"})
    await hub.google_manager.speak({"media_player": "media_player.cocina"}, {"message": "Cocina"})

    await asyncio.gather(*list(hub.google_manager._tasks))
    assert max_active == 1


@pytest.mark.asyncio
async def test_play_media_respects_player_lock_and_restores_volume(monkeypatch: pytest.MonkeyPatch) -> None:
    hub, _hass, calls = _make_hub_and_hass()
    real_sleep = asyncio.sleep

    async def fast_sleep(_duration: float) -> None:
        await real_sleep(0.01)

    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", fast_sleep)

    await hub.alexa_manager.speak(
        {"media_player": "media_player.salon", "media_content_id": "amzn_sfx_doorbell_chime_01", "volume": 0.6},
        {"message": ""},
    )
    await asyncio.gather(*list(hub.alexa_manager._tasks))

    service_names = [(c[0], c[1]) for c in calls]
    assert service_names == [
        ("media_player", "volume_set"),
        ("media_player", "play_media"),
        ("media_player", "volume_set"),
    ]
    assert calls[0][2]["volume_level"] == 0.6
    assert calls[2][2]["volume_level"] == 0.2


@pytest.mark.asyncio
async def test_ordered_locks_prevent_deadlock_on_reversed_player_lists() -> None:
    hub, _hass, _calls = _make_hub_and_hass()

    async def worker(players: list[str]) -> list[str]:
        async with hub.acquire_players(players) as locked:
            await asyncio.sleep(0.01)
            return locked

    res_a, res_b = await asyncio.gather(
        worker(["media_player.salon", "media_player.cocina"]),
        worker(["media_player.cocina", "media_player.salon"]),
    )
    assert res_a == ["media_player.cocina", "media_player.salon"]
    assert res_b == ["media_player.cocina", "media_player.salon"]


@pytest.mark.asyncio
async def test_async_stop_cancels_pending_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    hub, _hass, _calls = _make_hub_and_hass()
    started = asyncio.Event()
    real_sleep = asyncio.sleep

    async def long_sleep(_duration: float) -> None:
        started.set()
        await real_sleep(10)

    monkeypatch.setattr("custom_components.notifier_hub.alexa_manager.asyncio.sleep", long_sleep)
    monkeypatch.setattr("custom_components.notifier_hub.google_manager.asyncio.sleep", long_sleep)

    await hub.alexa_manager.speak({"media_player": "media_player.salon"}, {"message": "Hola"})
    await hub.google_manager.speak({"media_player": "media_player.cocina"}, {"message": "Hola"})
    await started.wait()

    await hub.async_unload()
    assert len(hub.alexa_manager._tasks) == 0
    assert len(hub.google_manager._tasks) == 0
    assert hub.state["alexa_speak"] is False
    assert hub.state["google_speak"] is False
