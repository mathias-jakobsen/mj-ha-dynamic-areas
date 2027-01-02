"""Aggregate sensor platform for Dynamic Areas (temperature, humidity, illuminance)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import LIGHT_LUX, PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    AGGREGATE_HUMIDITY,
    AGGREGATE_ILLUMINANCE,
    AGGREGATE_TEMPERATURE,
    ATTR_AGGREGATION_METHOD,
    ATTR_ENTITY_ID,
    ATTR_IS_DYNAMIC_AREAS_AGGREGATE,
    ATTR_MAX_VALUE,
    ATTR_MIN_VALUE,
    ATTR_SCOPE_ID,
    ATTR_SCOPE_TYPE,
    ATTR_SOURCE_COUNT,
)
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager

PARALLEL_UPDATES = 0


@dataclass(frozen=True)
class AggregateSensorSpec:
    """Metadata specification for one aggregate sensor type."""

    aggregate_type: str
    translation_key: str
    device_class: SensorDeviceClass
    unit: str
    icon: str
    precision: int


AGGREGATE_SPECS: tuple[AggregateSensorSpec, ...] = (
    AggregateSensorSpec(
        aggregate_type=AGGREGATE_TEMPERATURE,
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        icon="mdi:thermometer",
        precision=1,
    ),
    AggregateSensorSpec(
        aggregate_type=AGGREGATE_HUMIDITY,
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        icon="mdi:water-percent",
        precision=1,
    ),
    AggregateSensorSpec(
        aggregate_type=AGGREGATE_ILLUMINANCE,
        translation_key="illuminance",
        device_class=SensorDeviceClass.ILLUMINANCE,
        unit=LIGHT_LUX,
        icon="mdi:brightness-6",
        precision=0,
    ),
)


def _scope_has_sources(manager: DynamicAreasManager, scope_key: str, agg_type: str) -> bool:
    scope = manager.get_scope(scope_key)
    if scope is None:
        return False
    if agg_type == AGGREGATE_TEMPERATURE:
        return bool(scope.temperature_entities)
    if agg_type == AGGREGATE_HUMIDITY:
        return bool(scope.humidity_entities)
    if agg_type == AGGREGATE_ILLUMINANCE:
        return bool(scope.illuminance_entities)
    return False


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up aggregate sensor entities for scopes with at least one matching source sensor."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasAggregateSensor] = []
        for scope_key in manager.topology.scopes:
            for spec in AGGREGATE_SPECS:
                if not _scope_has_sources(manager, scope_key, spec.aggregate_type):
                    continue
                pair = (scope_key, spec.aggregate_type)
                if pair in added_keys:
                    continue
                added_keys.add(pair)
                new_entities.append(DynamicAreasAggregateSensor(manager, scope_key, spec))
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasAggregateSensor(DynamicAreasScopeEntity, SensorEntity):
    """Numeric aggregate sensor exposing underlying source entity IDs for drill-down popups."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        spec: AggregateSensorSpec,
    ) -> None:
        """Initialize the aggregate sensor."""
        super().__init__(manager, scope_key, f"sensor_{spec.aggregate_type}")
        self._spec = spec
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_icon = spec.icon
        self._attr_suggested_display_precision = spec.precision

    def _source_entities(self) -> tuple[str, ...]:
        scope = self.scope
        if scope is None:
            return ()
        if self._spec.aggregate_type == AGGREGATE_TEMPERATURE:
            return scope.temperature_entities
        if self._spec.aggregate_type == AGGREGATE_HUMIDITY:
            return scope.humidity_entities
        return scope.illuminance_entities

    def _result(self) -> Any:
        runtime = self.manager.get_runtime_state(self.scope_key)
        if self._spec.aggregate_type == AGGREGATE_TEMPERATURE:
            return runtime.temperature
        if self._spec.aggregate_type == AGGREGATE_HUMIDITY:
            return runtime.humidity
        return runtime.illuminance

    @property
    def available(self) -> bool:
        """Return True while the backing scope has at least one source sensor."""
        return bool(self._source_entities())

    @property
    def native_value(self) -> float | int | None:
        """Return the aggregated numeric measurement."""
        return self._result().value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose standardized ecosystem contract metadata for dashboard drill-down."""
        scope = self.scope
        result = self._result()
        return {
            ATTR_ENTITY_ID: list(self._source_entities()),
            ATTR_IS_DYNAMIC_AREAS_AGGREGATE: True,
            ATTR_AGGREGATION_METHOD: self.manager.get_aggregation_method(
                self.scope_key, self._spec.aggregate_type
            ),
            ATTR_MIN_VALUE: result.min_value,
            ATTR_MAX_VALUE: result.max_value,
            ATTR_SOURCE_COUNT: result.source_count,
            ATTR_SCOPE_TYPE: scope.scope_type if scope is not None else None,
            ATTR_SCOPE_ID: scope.scope_id if scope is not None else None,
        }

    def _compute_state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of aggregate sensor state and attributes."""
        return (self.available, self.native_value, self.extra_state_attributes)
