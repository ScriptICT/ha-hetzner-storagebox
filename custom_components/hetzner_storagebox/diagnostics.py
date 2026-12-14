"""Diagnostics download (secrets and account identifiers redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_TOKEN
from .coordinator import HetznerStorageBoxConfigEntry

TO_REDACT = {CONF_API_TOKEN, "username", "server", "labels", "name"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HetznerStorageBoxConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "entry": {"data": async_redact_data(dict(entry.data), TO_REDACT), "options": dict(entry.options)},
        "last_update_success": coordinator.last_update_success,
        "history_samples": {k: len(v) for k, v in coordinator._history.items()},
        "boxes": [
            {
                "raw": async_redact_data(box.raw, TO_REDACT),
                "usage_percent": box.usage_percent,
                "snapshot_percent": box.snapshot_percent,
                "growth_24h": box.growth_24h,
                "growth_7d": box.growth_7d,
                "days_until_full": box.days_until_full,
            }
            for box in (coordinator.data or {}).values()
        ],
    }
