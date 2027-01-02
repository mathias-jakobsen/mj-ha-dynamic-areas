"""Occupancy and darkness binary sensor platform for Dynamic Areas."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    ATTR_ENTITY_ID,
    ATTR_IS_KEEP_ON_ACTIVE,
    ATTR_KEEP_ON_ENTITIES,
    ATTR_SCOPE_ID,
    ATTR_SCOPE_TYPE,
    ATTR_TURN_ON_ONLY_ENTITIES,
    CONF_DARKNESS_MODE,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_DARK_THRESHOLD_LOW,
)
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up occupancy and dark binary sensors for scopes."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasScopeEntity] = []
        for scope_key, scope in manager.topology.scopes.items():
            # Occupied sensor for any scope with occupancy sources or turn-on-only triggers
            has_occ_sources = bool(scope.occupancy_entities) or bool(
                manager.get_turn_on_only_entities(scope_key)
            )
            if has_occ_sources and (scope_key, "occupied") not in added_keys:
                added_keys.add((scope_key, "occupied"))
                new_entities.append(DynamicAreasOccupiedBinarySensor(manager, scope_key))

            # Dark sensor for any lighting controller scope or scope with illuminance sensors
            if (
                scope.is_lighting_controller or bool(scope.illuminance_entities)
            ) and (scope_key, "dark") not in added_keys:
                added_keys.add((scope_key, "dark"))
                new_entities.append(DynamicAreasDarkBinarySensor(manager, scope_key))

        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasOccupiedBinarySensor(DynamicAreasScopeEntity, BinarySensorEntity):
    """Binary sensor indicating active occupancy (including clear delay)."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_translation_key = "occupied"

    def __init__(self, manager: DynamicAreasManager, scope_key: str) -> None:
        """Initialize the occupancy binary sensor."""
        super().__init__(manager, scope_key, "occupied")

    @property
    def is_on(self) -> bool:
        """Return True while the scope is occupied or within its clear delay."""
        return self.manager.get_runtime_state(self.scope_key).is_occupied

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return contributing occupancy sources and scope metadata."""
        scope = self.scope
        runtime = self.manager.get_runtime_state(self.scope_key)
        return {
            ATTR_ENTITY_ID: list(scope.occupancy_entities) if scope is not None else [],
            ATTR_TURN_ON_ONLY_ENTITIES: list(
                self.manager.get_turn_on_only_entities(self.scope_key)
            ),
            ATTR_KEEP_ON_ENTITIES: list(
                self.manager.get_keep_on_entities(self.scope_key)
            ),
            "has_hold_occupancy": runtime.has_hold_occupancy,
            ATTR_IS_KEEP_ON_ACTIVE: runtime.has_keep_on,
            ATTR_SCOPE_TYPE: scope.scope_type if scope is not None else None,
            ATTR_SCOPE_ID: scope.scope_id if scope is not None else None,
        }

    def _compute_state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of occupancy sensor state and attributes."""
        return (self.available, self.is_on, self.extra_state_attributes)


class DynamicAreasDarkBinarySensor(DynamicAreasScopeEntity, BinarySensorEntity):
    """Binary sensor indicating darkness with low/high illuminance hysteresis."""

    _attr_translation_key = "dark"
    _attr_icon = "mdi:brightness-4"

    def __init__(self, manager: DynamicAreasManager, scope_key: str) -> None:
        """Initialize the dark binary sensor."""
        super().__init__(manager, scope_key, "dark")

    @property
    def is_on(self) -> bool:
        """Return True when the scope is evaluated as dark."""
        return bool(self.manager.get_runtime_state(self.scope_key).is_dark)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return active illuminance sources, thresholds, and fallback policy."""
        scope = self.scope
        runtime = self.manager.get_runtime_state(self.scope_key)
        return {
            ATTR_ENTITY_ID: list(scope.illuminance_entities) if scope is not None else [],
            "current_illuminance": runtime.illuminance.value,
            CONF_DARK_THRESHOLD_LOW: self.manager.get_effective_option(
                self.scope_key, CONF_DARK_THRESHOLD_LOW
            ),
            CONF_DARK_THRESHOLD_HIGH: self.manager.get_effective_option(
                self.scope_key, CONF_DARK_THRESHOLD_HIGH
            ),
            CONF_DARKNESS_MODE: self.manager.get_effective_option(
                self.scope_key, CONF_DARKNESS_MODE
            ),
            ATTR_SCOPE_TYPE: scope.scope_type if scope is not None else None,
            ATTR_SCOPE_ID: scope.scope_id if scope is not None else None,
        }

    def _compute_state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of dark sensor state and attributes."""
        return (self.available, self.is_on, self.extra_state_attributes)
