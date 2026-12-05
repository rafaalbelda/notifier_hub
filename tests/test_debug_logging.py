from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from custom_components.notifier_hub import helpers as h


def test_log_debug_emits_when_logger_is_debug(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("custom_components.notifier_hub.test_logger")
    hub = SimpleNamespace(config={"debug": False})

    with caplog.at_level(logging.DEBUG, logger=logger.name):
        h.log_debug(hub, logger, "Trace %s", "abc")

    assert any(r.levelno == logging.DEBUG and r.message == "Trace abc" for r in caplog.records)


def test_log_debug_emits_info_when_conf_debug_enabled(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("custom_components.notifier_hub.test_conf_debug")
    hub = SimpleNamespace(config={"debug": True})

    with caplog.at_level(logging.INFO, logger=logger.name):
        h.log_debug(hub, logger, "Trace %s", "xyz")

    assert any(r.levelno == logging.INFO and r.message == "[DEBUG] Trace xyz" for r in caplog.records)


def test_log_debug_silent_when_disabled(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("custom_components.notifier_hub.test_silent")
    hub = SimpleNamespace(config={"debug": False})

    with caplog.at_level(logging.INFO, logger=logger.name):
        h.log_debug(hub, logger, "Should not appear")

    assert caplog.records == []
