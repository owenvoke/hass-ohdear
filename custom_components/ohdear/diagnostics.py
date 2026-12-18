"""Diagnostics for Oh Dear."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant

from .coordinator import OhDearConfigEntry

TO_REDACT = {CONF_API_TOKEN, "ping_url", "settings", "title", "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OhDearConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for an Oh Dear account."""
    data = entry.runtime_data
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "monitors": async_redact_data(data.coordinator.data, TO_REDACT),
        "details": {
            site_id: asdict(details)
            for site_id, details in (data.details.data or {}).items()
        },
    }
