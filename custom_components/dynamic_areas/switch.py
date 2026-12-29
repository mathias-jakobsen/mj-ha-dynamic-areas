"""Everyday auto-lighting and presence-hold switch platform for Dynamic Areas."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import CONF_AUTO_LIGHTING_ENABLED, CONF_PRESENCE_HOLD
from .entity import DynamicAreasScopeEntity
from .manager import DynamicAreasManager

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up auto-lighting and presence-hold switches for active lighting scopes."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[SwitchEntity] = []
        for scope_key, scope in manager.topology.scopes.items():
            if not scope.is_lighting_controller or not scope.light_groups:
                continue
            if (scope_key, "auto_lighting") not in added_keys:
                added_keys.add((scope_key, "auto_lighting"))
                new_entities.append(DynamicAreasAutoLightingSwitch(manager, scope_key))
            if (scope_key, "presence_hold") not in added_keys:
                added_keys.add((scope_key, "presence_hold"))
                new_entities.append(DynamicAreasPresenceHoldSwitch(manager, scope_key))
        if new_entities:
            async_add_entities(new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasAutoLightingSwitch(DynamicAreasScopeEntity, SwitchEntity):
    """Primary switch enabling or disabling automatic lighting for a scope."""

    _attr_translation_key = "auto_lighting"
    _attr_icon = "mdi:lightbulb-auto"

    def __init__(self, manager: DynamicAreasManager, scope_key: str) -> None:
        """Initialize the auto-lighting switch."""
        super().__init__(manager, scope_key, "auto_lighting")

    @property
    def is_on(self) -> bool:
        """Return True if automatic lighting is enabled."""
        return self.manager.is_auto_lighting_enabled(self.scope_key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable automatic lighting."""
        await self.manager.async_set_option(
            self.scope_key, CONF_AUTO_LIGHTING_ENABLED, True
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable automatic lighting."""
        await self.manager.async_set_option(
            self.scope_key, CONF_AUTO_LIGHTING_ENABLED, False
        )


class DynamicAreasPresenceHoldSwitch(DynamicAreasScopeEntity, SwitchEntity):
    """Primary switch holding lights on and pausing automatic turn-off for a scope."""

    _attr_translation_key = "presence_hold"
    _attr_icon = "mdi:hand-back-right"

    def __init__(self, manager: DynamicAreasManager, scope_key: str) -> None:
        """Initialize the presence-hold switch."""
        super().__init__(manager, scope_key, "presence_hold")

    @property
    def is_on(self) -> bool:
        """Return True if presence hold is currently active."""
        return self.manager.is_presence_hold_active(self.scope_key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Activate presence hold."""
        await self.manager.async_set_option(self.scope_key, CONF_PRESENCE_HOLD, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Release presence hold."""
        await self.manager.async_set_option(self.scope_key, CONF_PRESENCE_HOLD, False)
