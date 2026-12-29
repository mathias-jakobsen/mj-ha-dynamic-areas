"""Cascading CONFIG select platform for Dynamic Areas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    ATTR_INHERITED_FROM,
    ATTR_IS_INHERITED,
    CONF_NO_LUX_BEHAVIOR,
    CONF_TURN_OFF_SCOPE,
    NO_LUX_BEHAVIORS,
    TURN_OFF_SCOPES,
)
from .entity import DynamicAreasScopeEntity
from .manager import DynamicAreasManager
from .number import scope_supports_config_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True)
class ConfigSelectSpec:
    """Metadata specification for one cascading CONFIG select entity."""

    option_key: str
    translation_key: str
    icon: str
    options: tuple[str, ...]


SELECT_SPECS: tuple[ConfigSelectSpec, ...] = (
    ConfigSelectSpec(
        option_key=CONF_TURN_OFF_SCOPE,
        translation_key="turn_off_scope",
        icon="mdi:lightbulb-off-outline",
        options=TURN_OFF_SCOPES,
    ),
    ConfigSelectSpec(
        option_key=CONF_NO_LUX_BEHAVIOR,
        translation_key="no_lux_behavior",
        icon="mdi:theme-light-dark",
        options=NO_LUX_BEHAVIORS,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up cascading CONFIG select entities."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasConfigSelect] = []
        for scope_key in manager.topology.scopes:
            if not scope_supports_config_entities(manager, scope_key):
                continue
            for spec in SELECT_SPECS:
                pair = (scope_key, spec.option_key)
                if pair in added_keys:
                    continue
                added_keys.add(pair)
                new_entities.append(DynamicAreasConfigSelect(manager, scope_key, spec))
        if new_entities:
            async_add_entities(new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasConfigSelect(DynamicAreasScopeEntity, SelectEntity):
    """Live-persisted cascading CONFIG select entity with inheritance metadata."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        spec: ConfigSelectSpec,
    ) -> None:
        """Initialize the cascading CONFIG select entity."""
        super().__init__(manager, scope_key, f"config_{spec.option_key}")
        self._spec = spec
        self._attr_translation_key = spec.translation_key
        self._attr_icon = spec.icon
        self._attr_options = list(spec.options)

    @property
    def current_option(self) -> str | None:
        """Return effective (inherited or locally overridden) option."""
        resolved = self.manager.resolve_option(self.scope_key, self._spec.option_key)
        return str(resolved.value) if resolved.value is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose live inheritance provenance."""
        resolved = self.manager.resolve_option(self.scope_key, self._spec.option_key)
        return {
            ATTR_IS_INHERITED: resolved.is_inherited,
            ATTR_INHERITED_FROM: resolved.inherited_from,
        }

    async def async_select_option(self, option: str) -> None:
        """Persist selected option directly into entry.options."""
        await self.manager.async_set_option(
            self.scope_key, self._spec.option_key, option
        )
