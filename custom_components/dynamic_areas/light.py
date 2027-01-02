"""Smart network-optimized light group platform for Dynamic Areas."""

from __future__ import annotations

from statistics import mean
from typing import Any

try:
    from homeassistant.components.light import (
        ColorMode,
        LightEntity,
        LightEntityCapabilityAttribute,
        LightEntityStateAttribute,
    )

    _STATE_BRIGHTNESS = LightEntityStateAttribute.BRIGHTNESS
    _STATE_COLOR_TEMP_KELVIN = LightEntityStateAttribute.COLOR_TEMP_KELVIN
    _STATE_HS_COLOR = LightEntityStateAttribute.HS_COLOR
    _STATE_RGB_COLOR = LightEntityStateAttribute.RGB_COLOR
    _CAP_MIN_COLOR_TEMP_KELVIN = LightEntityCapabilityAttribute.MIN_COLOR_TEMP_KELVIN
    _CAP_MAX_COLOR_TEMP_KELVIN = LightEntityCapabilityAttribute.MAX_COLOR_TEMP_KELVIN
    _CAP_SUPPORTED_COLOR_MODES = LightEntityCapabilityAttribute.SUPPORTED_COLOR_MODES
except ImportError:
    from homeassistant.components.light import ColorMode, LightEntity

    _STATE_BRIGHTNESS = "brightness"
    _STATE_COLOR_TEMP_KELVIN = "color_temp_kelvin"
    _STATE_HS_COLOR = "hs_color"
    _STATE_RGB_COLOR = "rgb_color"
    _CAP_MIN_COLOR_TEMP_KELVIN = "min_color_temp_kelvin"
    _CAP_MAX_COLOR_TEMP_KELVIN = "max_color_temp_kelvin"
    _CAP_SUPPORTED_COLOR_MODES = "supported_color_modes"
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicAreasConfigEntry
from .const import (
    ATTR_ACTIVE_LIGHTS_COUNT,
    ATTR_ENTITY_ID,
    ATTR_GROUP_ROLE,
    ATTR_GROUP_SCOPE,
    ATTR_IS_DYNAMIC_AREAS_GROUP,
    ATTR_SCOPE_ID,
    ATTR_TOTAL_LIGHTS_COUNT,
    GROUP_ROLE_ACCENT,
    GROUP_ROLE_ALL,
    GROUP_ROLE_MAIN,
    GROUP_ROLE_NIGHT,
    LIGHT_ADJUSTMENT_KEYS,
)
from .entity import DynamicAreasScopeEntity, add_entities_grouped_by_subentry
from .manager import DynamicAreasManager
from .registry import LightGroupTargets, get_active_light_targets

PARALLEL_UPDATES = 0

ROLE_TRANSLATION_KEYS: dict[str, str] = {
    GROUP_ROLE_ALL: "lights",
    GROUP_ROLE_MAIN: "main_lights",
    GROUP_ROLE_ACCENT: "accent_lights",
    GROUP_ROLE_NIGHT: "night_lights",
}

ROLE_ICONS: dict[str, str] = {
    GROUP_ROLE_ALL: "mdi:lightbulb-group",
    GROUP_ROLE_MAIN: "mdi:ceiling-light-multiple",
    GROUP_ROLE_ACCENT: "mdi:lamp",
    GROUP_ROLE_NIGHT: "mdi:weather-night",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicAreasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up smart light group entities for all scopes containing lights."""
    manager = entry.runtime_data
    added_keys: set[tuple[str, str]] = set()

    @callback
    def _sync_entities() -> None:
        new_entities: list[DynamicAreasLightGroup] = []
        include_roles = manager.create_role_light_groups
        for scope_key, scope in manager.topology.scopes.items():
            for role in scope.light_groups:
                if role != GROUP_ROLE_ALL and not include_roles:
                    continue
                pair = (scope_key, role)
                if pair in added_keys:
                    continue
                added_keys.add(pair)
                new_entities.append(DynamicAreasLightGroup(manager, scope_key, role))
        add_entities_grouped_by_subentry(async_add_entities, new_entities)

    _sync_entities()
    manager.register_platform_sync_callback(_sync_entities)


class DynamicAreasLightGroup(DynamicAreasScopeEntity, LightEntity):
    """Smart light group that optimizes commands to active lights and multicast groups."""

    def __init__(
        self,
        manager: DynamicAreasManager,
        scope_key: str,
        role: str,
    ) -> None:
        """Initialize the smart light group entity."""
        super().__init__(manager, scope_key, f"light_{role}")
        self._role = role
        self._attr_translation_key = ROLE_TRANSLATION_KEYS.get(role, "lights")
        self._attr_icon = ROLE_ICONS.get(role, "mdi:lightbulb-group")

    @property
    def _group_targets(self) -> LightGroupTargets | None:
        scope = self.scope
        if scope is None:
            return None
        return scope.light_groups.get(self._role)

    def _active_member_states(self) -> list[Any]:
        group = self._group_targets
        if group is None:
            return []
        states = []
        for entity_id in group.concrete_lights:
            state = self.hass.states.get(entity_id)
            if state is not None and state.state == STATE_ON:
                states.append(state)
        return states

    def _all_member_states(self) -> list[Any]:
        group = self._group_targets
        if group is None:
            return []
        states = []
        for entity_id in group.concrete_lights:
            state = self.hass.states.get(entity_id)
            if state is not None:
                states.append(state)
        return states

    @property
    def available(self) -> bool:
        """Return True when the scope and at least one target light exist."""
        group = self._group_targets
        return group is not None and bool(group.resolved_targets)

    @property
    def is_on(self) -> bool:
        """Return True if any concrete member light in the group is currently on."""
        return bool(self._active_member_states())

    @property
    def brightness(self) -> int | None:
        """Return mean brightness of currently on dimmable member lights."""
        values = [
            int(st.attributes[_STATE_BRIGHTNESS])
            for st in self._active_member_states()
            if isinstance(st.attributes.get(_STATE_BRIGHTNESS), (int, float))
        ]
        if not values:
            return None
        return int(round(mean(values)))

    @property
    def color_temp_kelvin(self) -> int | None:
        """Return mean color temperature (Kelvin) of currently on member lights."""
        values = [
            int(st.attributes[_STATE_COLOR_TEMP_KELVIN])
            for st in self._active_member_states()
            if isinstance(st.attributes.get(_STATE_COLOR_TEMP_KELVIN), (int, float))
        ]
        if not values:
            return None
        return int(round(mean(values)))

    @property
    def min_color_temp_kelvin(self) -> int:
        """Return minimum Kelvin across group members."""
        mins = [
            int(st.attributes[_CAP_MIN_COLOR_TEMP_KELVIN])
            for st in self._all_member_states()
            if isinstance(st.attributes.get(_CAP_MIN_COLOR_TEMP_KELVIN), (int, float))
        ]
        return min(mins) if mins else 2000

    @property
    def max_color_temp_kelvin(self) -> int:
        """Return maximum Kelvin across group members."""
        maxs = [
            int(st.attributes[_CAP_MAX_COLOR_TEMP_KELVIN])
            for st in self._all_member_states()
            if isinstance(st.attributes.get(_CAP_MAX_COLOR_TEMP_KELVIN), (int, float))
        ]
        return max(maxs) if maxs else 6500

    @property
    def hs_color(self) -> tuple[float, float] | None:
        """Return average HS color of currently on color-capable member lights."""
        hs_list = [
            st.attributes[_STATE_HS_COLOR]
            for st in self._active_member_states()
            if isinstance(st.attributes.get(_STATE_HS_COLOR), (list, tuple))
            and len(st.attributes[_STATE_HS_COLOR]) == 2
        ]
        if not hs_list:
            return None
        return (
            round(mean(float(pair[0]) for pair in hs_list), 1),
            round(mean(float(pair[1]) for pair in hs_list), 1),
        )

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Return average RGB color of currently on RGB member lights."""
        rgb_list = [
            st.attributes[_STATE_RGB_COLOR]
            for st in self._active_member_states()
            if isinstance(st.attributes.get(_STATE_RGB_COLOR), (list, tuple))
            and len(st.attributes[_STATE_RGB_COLOR]) == 3
        ]
        if not rgb_list:
            return None
        return (
            int(round(mean(int(rgb[0]) for rgb in rgb_list))),
            int(round(mean(int(rgb[1]) for rgb in rgb_list))),
            int(round(mean(int(rgb[2]) for rgb in rgb_list))),
        )

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        """Return combined supported color modes across member lights."""
        modes: set[ColorMode] = set()
        for state in self._all_member_states():
            raw_modes = state.attributes.get(_CAP_SUPPORTED_COLOR_MODES) or ()
            for mode in raw_modes:
                if mode in (ColorMode.RGB, "rgb"):
                    modes.add(ColorMode.RGB)
                elif mode in (ColorMode.HS, "hs"):
                    modes.add(ColorMode.HS)
                elif mode in (ColorMode.COLOR_TEMP, "color_temp"):
                    modes.add(ColorMode.COLOR_TEMP)
                elif mode in (ColorMode.BRIGHTNESS, "brightness"):
                    modes.add(ColorMode.BRIGHTNESS)
        if not modes:
            return {ColorMode.ONOFF}
        if len(modes) > 1:
            modes.discard(ColorMode.BRIGHTNESS)
            modes.discard(ColorMode.ONOFF)
        return modes

    @property
    def color_mode(self) -> ColorMode:
        """Return the current active color mode of the group."""
        modes = self.supported_color_modes
        if self.color_temp_kelvin is not None and ColorMode.COLOR_TEMP in modes:
            return ColorMode.COLOR_TEMP
        if self.rgb_color is not None and ColorMode.RGB in modes:
            return ColorMode.RGB
        if self.hs_color is not None and ColorMode.HS in modes:
            return ColorMode.HS
        if self.brightness is not None and ColorMode.BRIGHTNESS in modes:
            return ColorMode.BRIGHTNESS
        return next(iter(modes))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose standardized ecosystem contract metadata for Dynamic Lighting and dashboard."""
        scope = self.scope
        group = self._group_targets
        active_count = len(self._active_member_states())
        return {
            ATTR_ENTITY_ID: list(group.resolved_targets) if group is not None else [],
            ATTR_IS_DYNAMIC_AREAS_GROUP: True,
            ATTR_GROUP_SCOPE: scope.scope_type if scope is not None else None,
            ATTR_GROUP_ROLE: self._role,
            ATTR_SCOPE_ID: scope.scope_id if scope is not None else None,
            ATTR_ACTIVE_LIGHTS_COUNT: active_count,
            ATTR_TOTAL_LIGHTS_COUNT: len(group.concrete_lights) if group is not None else 0,
        }

    def _compute_state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of light group state and attributes."""
        return (
            self.available,
            self.is_on,
            self.brightness,
            self.color_temp_kelvin,
            self.min_color_temp_kelvin,
            self.max_color_temp_kelvin,
            self.hs_color,
            self.rgb_color,
            self.supported_color_modes,
            self.color_mode,
            self.extra_state_attributes,
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on group lights, adjusting only active lights when already on."""
        group = self._group_targets
        if group is None or not group.resolved_targets:
            return

        has_adjustment = any(key in LIGHT_ADJUSTMENT_KEYS for key in kwargs)
        if self.is_on and has_adjustment:
            targets = get_active_light_targets(self.hass, group)
        else:
            targets = list(group.resolved_targets)

        if not targets:
            return

        payload = dict(kwargs)
        payload["entity_id"] = targets
        await self.hass.services.async_call("light", "turn_on", payload, blocking=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off strictly currently active lights in the group."""
        group = self._group_targets
        if group is None or not group.resolved_targets:
            return

        targets = get_active_light_targets(self.hass, group)
        if not targets:
            return

        payload = dict(kwargs)
        payload["entity_id"] = targets
        await self.hass.services.async_call("light", "turn_off", payload, blocking=True)
