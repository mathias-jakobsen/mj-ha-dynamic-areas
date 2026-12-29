"""Dynamic Areas integration for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .manager import DynamicAreasManager
from .services import async_register_services

type DynamicAreasConfigEntry = ConfigEntry[DynamicAreasManager]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: tuple[Platform, ...] = (
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.TIME,
    Platform.BUTTON,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register domain-level Dynamic Areas service actions."""
    async_register_services(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: DynamicAreasConfigEntry
) -> bool:
    """Set up Dynamic Areas from a hub config entry."""
    manager = DynamicAreasManager(hass, entry)
    entry.runtime_data = manager

    await manager.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: DynamicAreasConfigEntry
) -> None:
    """Reload entry when options or subentries change structurally in the UI."""
    manager = getattr(entry, "runtime_data", None)
    if isinstance(manager, DynamicAreasManager) and manager.is_internal_option_update:
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: DynamicAreasConfigEntry
) -> bool:
    """Unload Dynamic Areas platforms and listeners cleanly."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    manager = getattr(entry, "runtime_data", None)
    if isinstance(manager, DynamicAreasManager):
        await manager.async_shutdown()
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: DynamicAreasConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Allow users to remove stale scope devices no longer present in topology."""
    manager = getattr(config_entry, "runtime_data", None)
    if not isinstance(manager, DynamicAreasManager):
        return True
    active_identifiers = {
        (DOMAIN, f"{config_entry.entry_id}_{scope_key}")
        for scope_key in manager.topology.scopes
    }
    return not bool(device_entry.identifiers & active_identifiers)
