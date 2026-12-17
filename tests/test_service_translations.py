from __future__ import annotations

import json
import re
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "notifier_hub"


def _services_and_fields() -> dict[str, list[str]]:
    """Extract service and field names from services.yaml without a YAML parser."""
    services: dict[str, list[str]] = {}
    current: str | None = None
    in_fields = False
    for line in (INTEGRATION / "services.yaml").read_text(encoding="utf-8").splitlines():
        if match := re.match(r"^([a-z_]+):$", line):
            current = match.group(1)
            services[current] = []
            in_fields = False
        elif current is not None and line == "  fields:":
            in_fields = True
        elif in_fields and (match := re.match(r"^    ([a-z_]+):$", line)):
            services[current].append(match.group(1))
    return services


def test_every_service_and_field_is_translated() -> None:
    """Actions UI strings must come from translations, not the Spanish fallback.

    Regression test for the Actions page showing Spanish for English users:
    services.yaml held Spanish name/description strings and no translation
    file had a ``services`` section, so Home Assistant had nothing localized
    to show.
    """
    expected = _services_and_fields()
    assert expected, "no services parsed from services.yaml"

    for path in sorted((INTEGRATION / "translations").glob("*.json")):
        translations = json.loads(path.read_text(encoding="utf-8"))
        services = translations.get("services")
        assert services, f"{path.name}: missing 'services' translations"
        for service, fields in expected.items():
            entry = services.get(service)
            assert entry and entry.get("name"), f"{path.name}: {service} has no name"
            for field in fields:
                field_entry = entry.get("fields", {}).get(field)
                assert field_entry and field_entry.get("name"), (
                    f"{path.name}: {service}.{field} has no translated name"
                )
