"""Cascading CONFIG number platform for Dynamic Areas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, LIGHT_LUX, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    ATTR_INHERITED_FROM,
    ATTR_IS_INHERITED,
    CONF_BRIGHT_DELAY_SECONDS,
    CONF_CLEAR_DELAY_SECONDS,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_DARK_THRESHOLD_LOW,
    DOMAIN,
    MAX_BRIGHT_DELAY_SECONDS,
    MAX_CLEAR_DELAY_SECONDS,
    MAX_DARK_THRESHOLD_LUX,
    MIN_BRIGHT_DELAY_SECONDS,
    MIN_CLEAR_DELAY_SECONDS,
    MIN_DARK_THRESHOLD_LUX,
    SCOPE_HOUSE,
)
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager

PARALLEL_UPDATES = 0


@dataclass(frozen=True)
class ConfigNumberSpec:
    """Metadata specification for one cascading CONFIG number entity."""

    option_key: str
    translation_key: str
    icon: str
    min_value: float
    max_value: float
    step: float
    unit: str


NUMBER_SPECS: tuple[ConfigNumberSpec, ...] = (
    ConfigNumberSpec(
        option_key=CONF_CLEAR_DELAY_SECONDS,
        translation_key="clear_delay",
        icon="mdi:timer-outline",
        min_value=MIN_CLEAR_DELAY_SECONDS,
        max_value=MAX_CLEAR_DELAY_SECONDS,
        step=10,
        unit=UnitOfTime.SECONDS,
    ),
    ConfigNumberSpec(
        option_key=CONF_DARK_THRESHOLD_LOW,
        translation_key="dark_threshold_low",
        icon="mdi:brightness-5",
        min_value=MIN_DARK_THRESHOLD_LUX,
        max_value=MAX_DARK_THRESHOLD_LUX,
        step=10,
        unit=LIGHT_LUX,
    ),
    ConfigNumberSpec(
        option_key=CONF_DARK_THRESHOLD_HIGH,
        translation_key="dark_threshold_high",
        icon="mdi:brightness-7",
        min_value=MIN_DARK_THRESHOLD_LUX,
        max_value=MAX_DARK_THRESHOLD_LUX,
        step=10,
        unit=LIGHT_LUX,
    ),
    ConfigNumberSpec(
        option_key=CONF_BRIGHT_DELAY_SECONDS,
        translation_key="bright_delay",
        icon="mdi:weather-sunny-alert",
        min_value=MIN_BRIGHT_DELAY_SECONDS,
        max_value=MAX_BRIGHT_DELAY_SECONDS,
        step=10,
        unit=UnitOfTime.SECONDS,
    ),
)


def scope_is_lighting_controller(manager: DynamicAreasManager, scope_key: str) -> bool:
    """Return True if a scope actively controls automatic lighting (Zone or unclaimed Area with lights)."""
    scope = manager.get_scope(scope_key)
    if scope is None:
        return False
    return scope.is_lighting_controller and bool(scope.light_groups)


def scope_supports_config_entities(manager: DynamicAreasManager, scope_key: str) -> bool:
    """Return True if a scope should expose cascading CONFIG threshold entities (House + controllers, never Floors)."""
    scope = manager.get_scope(scope_key)
    if scope is None:
        return False
    if scope.scope_type == SCOPE_HOUSE:
        return True
    return scope_is_lighting_controller(manager, scope_key)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up cascading CONFIG number entities for House, Zones, and active Areas."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasConfigNumber] = []
        for scope_key in manager.topology.scopes:
            if not scope_supports_config_entities(manager, scope_key):
                continue
            for spec in NUMBER_SPECS:
                pair = (scope_key, spec.option_key)
                if pair in added_keys:
                    continue
                added_keys.add(pair)
                new_entities.append(DynamicAreasConfigNumber(manager, scope_key, spec))
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasConfigNumber(DynamicAreasScopeEntity, NumberEntity):
    """Live-persisted cascading CONFIG number entity with inheritance metadata."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        spec: ConfigNumberSpec,
    ) -> None:
        """Initialize the cascading CONFIG number entity."""
        super().__init__(manager, scope_key, f"config_{spec.option_key}")
        self._spec = spec
        self._attr_translation_key = spec.translation_key
        self._attr_icon = spec.icon
        self._attr_native_min_value = spec.min_value
        self._attr_native_max_value = spec.max_value
        self._attr_native_step = spec.step
        self._attr_native_unit_of_measurement = spec.unit

    @property
    def native_value(self) -> float | None:
        """Return effective (inherited or locally overridden) numeric value."""
        resolved = self.manager.resolve_option(self.scope_key, self._spec.option_key)
        return float(resolved.value) if resolved.value is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose live inheritance provenance."""
        resolved = self.manager.resolve_option(self.scope_key, self._spec.option_key)
        return {
            ATTR_IS_INHERITED: resolved.is_inherited,
            ATTR_INHERITED_FROM: resolved.inherited_from,
        }

    def _compute_state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of number state and attributes."""
        return (self.available, self.native_value, self.extra_state_attributes)

    async def async_set_native_value(self, value: float) -> None:
        """Validate cross-bounds and persist value directly into entry.options."""
        int_value = int(round(float(value)))
        if self._spec.option_key == CONF_DARK_THRESHOLD_LOW:
            current_high = int(
                self.manager.get_effective_option(
                    self.scope_key, CONF_DARK_THRESHOLD_HIGH
                )
            )
            if int_value > current_high:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_dark_thresholds",
                    translation_placeholders={
                        "low": str(int_value),
                        "high": str(current_high),
                    },
                )
        elif self._spec.option_key == CONF_DARK_THRESHOLD_HIGH:
            current_low = int(
                self.manager.get_effective_option(
                    self.scope_key, CONF_DARK_THRESHOLD_LOW
                )
            )
            if int_value < current_low:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_dark_thresholds",
                    translation_placeholders={
                        "low": str(current_low),
                        "high": str(int_value),
                    },
                )

        await self.manager.async_set_option(
            self.scope_key, self._spec.option_key, int_value
        )
