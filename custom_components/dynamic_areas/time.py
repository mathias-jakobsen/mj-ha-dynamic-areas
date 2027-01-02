"""CONFIG time window platform for Dynamic Areas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    CONF_ACTIVE_AFTER,
    CONF_ACTIVE_BEFORE,
    DEFAULT_ACTIVE_AFTER,
    DEFAULT_ACTIVE_BEFORE,
)
from .engine import parse_time_string
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager
from .number import scope_is_lighting_controller

PARALLEL_UPDATES = 0


@dataclass(frozen=True)
class ConfigTimeSpec:
    """Metadata specification for one local CONFIG time window entity."""

    option_key: str
    translation_key: str
    icon: str
    default_time_str: str


TIME_SPECS: tuple[ConfigTimeSpec, ...] = (
    ConfigTimeSpec(
        option_key=CONF_ACTIVE_AFTER,
        translation_key="active_after",
        icon="mdi:clock-start",
        default_time_str=DEFAULT_ACTIVE_AFTER,
    ),
    ConfigTimeSpec(
        option_key=CONF_ACTIVE_BEFORE,
        translation_key="active_before",
        icon="mdi:clock-end",
        default_time_str=DEFAULT_ACTIVE_BEFORE,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up local CONFIG time window entities for lighting controller scopes."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasConfigTime] = []
        for scope_key in manager.topology.scopes:
            if not scope_is_lighting_controller(manager, scope_key):
                continue
            for spec in TIME_SPECS:
                pair = (scope_key, spec.option_key)
                if pair in added_keys:
                    continue
                added_keys.add(pair)
                new_entities.append(DynamicAreasConfigTime(manager, scope_key, spec))
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasConfigTime(DynamicAreasScopeEntity, TimeEntity):
    """Live-persisted CONFIG time entity defining active schedule start or end."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        spec: ConfigTimeSpec,
    ) -> None:
        """Initialize the CONFIG time entity."""
        super().__init__(manager, scope_key, f"config_{spec.option_key}")
        self._spec = spec
        self._attr_translation_key = spec.translation_key
        self._attr_icon = spec.icon

    @property
    def native_value(self) -> time | None:
        """Return configured time or default time."""
        raw = self.manager.get_scope_local_option(
            self.scope_key, self._spec.option_key, self._spec.default_time_str
        )
        parsed = parse_time_string(str(raw) if raw is not None else None)
        if parsed is not None:
            return parsed
        return parse_time_string(self._spec.default_time_str)

    def _compute_state_snapshot(self) -> tuple[bool, time | None]:
        """Return a comparable snapshot of time availability and value."""
        return (self.available, self.native_value)

    async def async_set_value(self, value: time) -> None:
        """Persist time string directly into entry.options without reload."""
        formatted = value.strftime("%H:%M:%S")
        await self.manager.async_set_option(
            self.scope_key, self._spec.option_key, formatted
        )
