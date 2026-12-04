from __future__ import annotations

import datetime
import sys
import types
from typing import Any

import voluptuous as vol


def _ensure_homeassistant_stubs() -> None:
    """Provide minimal Home Assistant module stubs when HA is not installed locally."""
    try:
        import homeassistant.core  # noqa: F401
        return
    except ImportError:
        pass

    def _pkg(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        mod.__path__ = []
        return mod

    ha_mod = _pkg("homeassistant")
    config_entries_mod = types.ModuleType("homeassistant.config_entries")
    const_mod = types.ModuleType("homeassistant.const")
    core_mod = types.ModuleType("homeassistant.core")
    exceptions_mod = types.ModuleType("homeassistant.exceptions")
    helpers_mod = _pkg("homeassistant.helpers")
    cv_mod = types.ModuleType("homeassistant.helpers.config_validation")
    dr_mod = types.ModuleType("homeassistant.helpers.device_registry")
    er_mod = types.ModuleType("homeassistant.helpers.entity_registry")
    event_mod = types.ModuleType("homeassistant.helpers.event")
    service_mod = types.ModuleType("homeassistant.helpers.service")
    typing_mod = types.ModuleType("homeassistant.helpers.typing")
    util_mod = _pkg("homeassistant.util")
    dt_mod = types.ModuleType("homeassistant.util.dt")

    class HomeAssistant:  # pragma: no cover - stub
        pass

    class ServiceCall:  # pragma: no cover - stub
        pass

    class ConfigEntry:  # pragma: no cover - stub
        pass

    class ServiceValidationError(Exception):
        pass

    class Platform:
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"
        SWITCH = "switch"
        NUMBER = "number"
        TIME = "time"
        BUTTON = "button"
        TEXT = "text"

    def _ensure_list(value: Any) -> list[Any]:
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]

    def _boolean(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if str(value).lower() in {"true", "on", "yes", "1"}:
            return True
        if str(value).lower() in {"false", "off", "no", "0"}:
            return False
        raise vol.Invalid(f"Invalid boolean value: {value}")

    cv_mod.string = str
    cv_mod.boolean = _boolean
    cv_mod.ensure_list = _ensure_list
    cv_mod.entity_id = str
    cv_mod.positive_int = int
    cv_mod.config_entry_only_config_schema = lambda _domain: vol.Schema({}, extra=vol.ALLOW_EXTRA)

    const_mod.CONF_NAME = "name"
    const_mod.Platform = Platform

    config_entries_mod.ConfigEntry = ConfigEntry
    core_mod.HomeAssistant = HomeAssistant
    core_mod.ServiceCall = ServiceCall
    exceptions_mod.ServiceValidationError = ServiceValidationError

    dr_mod.async_get = lambda _hass: types.SimpleNamespace(async_get=lambda _id: None)
    er_mod.async_get = lambda _hass: types.SimpleNamespace(async_get=lambda _id: None)
    event_mod.async_call_later = lambda *args, **kwargs: (lambda: None)
    event_mod.async_track_state_change_event = lambda *args, **kwargs: (lambda: None)
    event_mod.async_track_time_interval = lambda *args, **kwargs: (lambda: None)
    service_mod.async_register_admin_service = lambda *args, **kwargs: None
    typing_mod.ConfigType = dict[str, Any]
    dt_mod.now = datetime.datetime.now

    helpers_mod.config_validation = cv_mod
    helpers_mod.device_registry = dr_mod
    helpers_mod.entity_registry = er_mod
    helpers_mod.event = event_mod
    helpers_mod.service = service_mod
    helpers_mod.typing = typing_mod
    util_mod.dt = dt_mod

    modules = {
        "homeassistant": ha_mod,
        "homeassistant.config_entries": config_entries_mod,
        "homeassistant.const": const_mod,
        "homeassistant.core": core_mod,
        "homeassistant.exceptions": exceptions_mod,
        "homeassistant.helpers": helpers_mod,
        "homeassistant.helpers.config_validation": cv_mod,
        "homeassistant.helpers.device_registry": dr_mod,
        "homeassistant.helpers.entity_registry": er_mod,
        "homeassistant.helpers.event": event_mod,
        "homeassistant.helpers.service": service_mod,
        "homeassistant.helpers.typing": typing_mod,
        "homeassistant.util": util_mod,
        "homeassistant.util.dt": dt_mod,
    }
    for name, mod in modules.items():
        sys.modules.setdefault(name, mod)


_ensure_homeassistant_stubs()
