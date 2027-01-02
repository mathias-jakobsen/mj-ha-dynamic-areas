"""Cascading and local CONFIG select platform for Dynamic Areas."""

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
    CONF_DARKNESS_MODE,
    CONF_SCHEDULE_MODE,
    CONF_SLEEP_BEHAVIOR,
    CONF_TURN_OFF_SCOPE,
    DARKNESS_MODES,
    DEFAULT_SCHEDULE_MODE,
    SCHEDULE_MODES,
    SLEEP_BEHAVIORS,
    TURN_OFF_SCOPES,
)
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager
from .number import scope_is_lighting_controller, scope_supports_config_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True)
class ConfigSelectSpec:
    """Metadata specification for one CONFIG select entity."""

    option_key: str
    translation_key: str
    icon: str
    options: tuple[str, ...]
    is_inheritable: bool = True
    default_value: str | None = None


INHERITABLE_SELECT_SPECS: tuple[ConfigSelectSpec, ...] = (
    ConfigSelectSpec(
        option_key=CONF_DARKNESS_MODE,
        translation_key="darkness_mode",
        icon="mdi:theme-light-dark",
        options=DARKNESS_MODES,
        is_inheritable=True,
    ),
    ConfigSelectSpec(
        option_key=CONF_TURN_OFF_SCOPE,
        translation_key="turn_off_scope",
        icon="mdi:lightbulb-off-outline",
        options=TURN_OFF_SCOPES,
        is_inheritable=True,
    ),
    ConfigSelectSpec(
        option_key=CONF_SLEEP_BEHAVIOR,
        translation_key="sleep_behavior",
        icon="mdi:weather-night",
        options=SLEEP_BEHAVIORS,
        is_inheritable=True,
    ),
)

LOCAL_SELECT_SPECS: tuple[ConfigSelectSpec, ...] = (
    ConfigSelectSpec(
        option_key=CONF_SCHEDULE_MODE,
        translation_key="schedule_mode",
        icon="mdi:calendar-clock",
        options=SCHEDULE_MODES,
        is_inheritable=False,
        default_value=DEFAULT_SCHEDULE_MODE,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up cascading and local CONFIG select entities."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasConfigSelect] = []
        for scope_key in manager.topology.scopes:
            if scope_supports_config_entities(manager, scope_key):
                for spec in INHERITABLE_SELECT_SPECS:
                    pair = (scope_key, spec.option_key)
                    if pair in added_keys:
                        continue
                    added_keys.add(pair)
                    new_entities.append(
                        DynamicAreasConfigSelect(manager, scope_key, spec)
                    )
            if scope_is_lighting_controller(manager, scope_key):
                for spec in LOCAL_SELECT_SPECS:
                    pair = (scope_key, spec.option_key)
                    if pair in added_keys:
                        continue
                    added_keys.add(pair)
                    new_entities.append(
                        DynamicAreasConfigSelect(manager, scope_key, spec)
                    )
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasConfigSelect(DynamicAreasScopeEntity, SelectEntity):
    """Live-persisted CONFIG select entity (cascading or local)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        spec: ConfigSelectSpec,
    ) -> None:
        """Initialize the CONFIG select entity."""
        super().__init__(manager, scope_key, f"config_{spec.option_key}")
        self._spec = spec
        self._attr_translation_key = spec.translation_key
        self._attr_icon = spec.icon
        self._attr_options = list(spec.options)

    @property
    def current_option(self) -> str | None:
        """Return effective (inherited or local) option."""
        if self._spec.is_inheritable:
            resolved = self.manager.resolve_option(self.scope_key, self._spec.option_key)
            return str(resolved.value) if resolved.value is not None else None
        if self._spec.option_key == CONF_SCHEDULE_MODE:
            return self.manager.get_schedule_mode(self.scope_key)
        val = self.manager.get_scope_local_option(
            self.scope_key, self._spec.option_key, self._spec.default_value
        )
        return str(val) if val is not None else self._spec.default_value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose live inheritance provenance for inheritable selects."""
        if not self._spec.is_inheritable:
            return {}
        resolved = self.manager.resolve_option(self.scope_key, self._spec.option_key)
        return {
            ATTR_IS_INHERITED: resolved.is_inherited,
            ATTR_INHERITED_FROM: resolved.inherited_from,
        }

    def _compute_state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of select state and attributes."""
        return (self.available, self.current_option, self.extra_state_attributes)

    async def async_select_option(self, option: str) -> None:
        """Persist selected option directly into entry.options."""
        await self.manager.async_set_option(
            self.scope_key, self._spec.option_key, option
        )
