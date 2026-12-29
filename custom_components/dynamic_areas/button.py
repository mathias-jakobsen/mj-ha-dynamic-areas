"""CONFIG reset button platform for Dynamic Areas."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import HOUSE_SCOPE_KEY
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager
from .number import scope_is_lighting_controller

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up reset-to-inherited CONFIG buttons for Zone and Area lighting controllers."""
    manager = entry.runtime_data
    added_keys: set[str] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasResetOverridesButton] = []
        for scope_key in manager.topology.scopes:
            if scope_key == HOUSE_SCOPE_KEY or scope_key in added_keys:
                continue
            if not scope_is_lighting_controller(manager, scope_key):
                continue
            added_keys.add(scope_key)
            new_entities.append(DynamicAreasResetOverridesButton(manager, scope_key))
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasResetOverridesButton(DynamicAreasScopeEntity, ButtonEntity):
    """Button clearing local CONFIG overrides so a scope inherits parent defaults again."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "reset_to_inherited"
    _attr_icon = "mdi:restore"

    def __init__(self, manager: DynamicAreasManager, scope_key: str) -> None:
        """Initialize the reset button."""
        super().__init__(manager, scope_key, "reset_to_inherited")

    async def async_press(self) -> None:
        """Reset all inheritable local overrides for this scope."""
        await self.manager.async_reset_scope_overrides(self.scope_key)
