"""Diagnostics support for Dynamic Areas."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import DynamicAreasConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for the Dynamic Areas hub config entry."""
    manager = entry.runtime_data
    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "version": entry.version,
        },
        "diagnostics": manager.get_diagnostics(),
    }
