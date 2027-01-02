"""Base entity classes and device metadata for Dynamic Areas."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    HOUSE_SCOPE_KEY,
    SCOPE_AREA,
    SCOPE_FLOOR,
    SCOPE_HOUSE,
    SCOPE_ZONE,
    SIGNAL_SCOPE_UPDATED,
)
from .manager import DynamicAreasManager
from .registry import ScopeDefinition


def build_scope_device_info(
    entry_id: str,
    scope: ScopeDefinition,
    *,
    hub_device_id: str | None = None,
) -> DeviceInfo:
    """Build Home Assistant DeviceInfo for a House, Floor, Zone, or Area scope."""
    model_map = {
        SCOPE_HOUSE: "House",
        SCOPE_FLOOR: "Floor",
        SCOPE_ZONE: "Zone",
        SCOPE_AREA: "Area",
    }
    device_identifier = (DOMAIN, f"{entry_id}_{scope.scope_key}")

    info_kwargs: dict[str, object] = {
        "identifiers": {device_identifier},
        "name": scope.name,
        "manufacturer": "Dynamic Areas",
        "model": model_map.get(scope.scope_type, "Area"),
        "entry_type": DeviceEntryType.SERVICE,
    }
    if scope.scope_key != HOUSE_SCOPE_KEY and hub_device_id:
        info_kwargs["via_device_id"] = hub_device_id
    return DeviceInfo(**info_kwargs)  # type: ignore[arg-type]


def add_entities_grouped_by_subentry(
    async_add_entities: AddEntitiesCallback,
    entities: Sequence[DynamicAreasScopeEntity],
) -> None:
    """Add entities grouped by config_subentry_id so Zone devices attach to their subentry."""
    if not entities:
        return
    grouped: dict[str | None, list[DynamicAreasScopeEntity]] = {}
    for entity in entities:
        scope = entity.scope
        subentry_id = (
            scope.scope_id
            if scope is not None and scope.scope_type == SCOPE_ZONE
            else None
        )
        grouped.setdefault(subentry_id, []).append(entity)

    for subentry_id, batch in grouped.items():
        if subentry_id is None:
            async_add_entities(batch)
        else:
            async_add_entities(batch, config_subentry_id=subentry_id)


_UNSET = object()


class DynamicAreasScopeEntity(Entity):
    """Base entity bound to a Dynamic Areas House, Floor, Zone, or Area scope."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        unique_suffix: str,
    ) -> None:
        """Initialize base scope entity."""
        self.manager = manager
        self.scope_key = scope_key
        self._last_state_snapshot: Any = _UNSET
        self._attr_unique_id = f"{manager.entry.entry_id}_{scope_key}_{unique_suffix}"
        scope = manager.get_scope(scope_key)
        if scope is not None:
            self._attr_device_info = build_scope_device_info(
                manager.entry.entry_id,
                scope,
                hub_device_id=manager.hub_device_id,
            )

    @property
    def scope(self) -> ScopeDefinition | None:
        """Return the current ScopeDefinition for this entity."""
        return self.manager.get_scope(self.scope_key)

    @property
    def available(self) -> bool:
        """Return True while the backing scope exists in topology."""
        return self.scope is not None

    def _compute_state_snapshot(self) -> Any:
        """Return a comparable snapshot of this entity's state and attributes."""
        return (self.available,)

    async def async_added_to_hass(self) -> None:
        """Subscribe to live updates for this scope."""
        await super().async_added_to_hass()
        self._last_state_snapshot = self._compute_state_snapshot()

        @callback
        def _handle_scope_update() -> None:
            snapshot = self._compute_state_snapshot()
            if snapshot == self._last_state_snapshot:
                return
            self._last_state_snapshot = snapshot
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_SCOPE_UPDATED}_{self.scope_key}",
                _handle_scope_update,
            )
        )
