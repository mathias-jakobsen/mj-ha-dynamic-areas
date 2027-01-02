"""Everyday and CONFIG switch platform for Dynamic Areas."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    CONF_AUTO_LIGHTING_ENABLED,
    CONF_BLOCK_IF_ANY_LIGHT_ON,
    CONF_PRESENCE_HOLD,
)
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager
from .number import scope_is_lighting_controller

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up auto-lighting, presence-hold, and block-when-lit switches for active lighting scopes."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasScopeEntity] = []
        for scope_key in manager.topology.scopes:
            if not scope_is_lighting_controller(manager, scope_key):
                continue
            if (scope_key, "auto_lighting") not in added_keys:
                added_keys.add((scope_key, "auto_lighting"))
                new_entities.append(DynamicAreasAutoLightingSwitch(manager, scope_key))
            if (scope_key, "presence_hold") not in added_keys:
                added_keys.add((scope_key, "presence_hold"))
                new_entities.append(DynamicAreasPresenceHoldSwitch(manager, scope_key))
            if (scope_key, CONF_BLOCK_IF_ANY_LIGHT_ON) not in added_keys:
                added_keys.add((scope_key, CONF_BLOCK_IF_ANY_LIGHT_ON))
                new_entities.append(
                    DynamicAreasBlockIfAnyLightOnSwitch(manager, scope_key)
                )
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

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

    def _compute_state_snapshot(self) -> tuple[bool, bool]:
        """Return a comparable snapshot of switch availability and state."""
        return (self.available, self.is_on)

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

    def _compute_state_snapshot(self) -> tuple[bool, bool]:
        """Return a comparable snapshot of switch availability and state."""
        return (self.available, self.is_on)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Activate presence hold."""
        await self.manager.async_set_option(self.scope_key, CONF_PRESENCE_HOLD, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Release presence hold."""
        await self.manager.async_set_option(self.scope_key, CONF_PRESENCE_HOLD, False)


class DynamicAreasBlockIfAnyLightOnSwitch(DynamicAreasScopeEntity, SwitchEntity):
    """CONFIG switch blocking automatic turn-on when any light in the scope is already on."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "block_if_any_light_on"
    _attr_icon = "mdi:lightbulb-alert-outline"

    def __init__(self, manager: DynamicAreasManager, scope_key: str) -> None:
        """Initialize the block-if-any-light-on CONFIG switch."""
        super().__init__(manager, scope_key, f"config_{CONF_BLOCK_IF_ANY_LIGHT_ON}")

    @property
    def is_on(self) -> bool:
        """Return True if automatic turn-on is blocked when any light is already on."""
        return bool(
            self.manager.get_scope_local_option(
                self.scope_key, CONF_BLOCK_IF_ANY_LIGHT_ON, False
            )
        )

    def _compute_state_snapshot(self) -> tuple[bool, bool]:
        """Return a comparable snapshot of switch availability and state."""
        return (self.available, self.is_on)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable block-if-any-light-on."""
        await self.manager.async_set_option(
            self.scope_key, CONF_BLOCK_IF_ANY_LIGHT_ON, True
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable block-if-any-light-on."""
        await self.manager.async_set_option(
            self.scope_key, CONF_BLOCK_IF_ANY_LIGHT_ON, False
        )
