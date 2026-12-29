"""Config flow, menu-driven options flow, and zone subentry flow for Dynamic Areas."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
    label_registry as lr,
)
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    BooleanSelector,
    ColorTempSelector,
    ColorTempSelectorConfig,
    ColorTempSelectorUnit,
    EntitySelector,
    EntitySelectorConfig,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    AGGREGATION_METHODS,
    CONF_ACCENT_LIGHTS_LABEL,
    CONF_AUTO_RESET_PRESENCE_HOLD,
    CONF_CREATE_ROLE_LIGHT_GROUPS,
    CONF_EXCLUDED_AREAS,
    CONF_EXCLUDED_ENTITIES,
    CONF_EXCLUDED_FLOORS,
    CONF_EXCLUDED_LABELS,
    CONF_EXCLUDE_HIDDEN,
    CONF_EXTRA_OCCUPANCY_ENTITIES,
    CONF_FALLBACK_BRIGHTNESS_PCT,
    CONF_FALLBACK_COLOR_TEMP_KELVIN,
    CONF_FALLBACK_LIGHTING_ENABLED,
    CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT,
    CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
    CONF_HUMIDITY_AGGREGATION,
    CONF_ILLUMINANCE_AGGREGATION,
    CONF_MAIN_LIGHTS_LABEL,
    CONF_NIGHT_LIGHTS_LABEL,
    CONF_PAUSE_ENTITY,
    CONF_PAUSE_STATES,
    CONF_SCHEDULE_ENTITY,
    CONF_SCOPE_OVERRIDES,
    CONF_SLEEP_BEHAVIOR,
    CONF_SLEEP_CROSSOVER,
    CONF_SLEEP_ENTITY,
    CONF_SLEEP_STATES,
    CONF_SUN_ELEVATION_THRESHOLD,
    CONF_TEMPERATURE_AGGREGATION,
    CONF_TURN_ON_ONLY_ENTITIES,
    CONF_ZONE_AREA_IDS,
    CONF_ZONE_ICON,
    CONF_ZONE_NAME,
    DEFAULT_AUTO_RESET_PRESENCE_HOLD,
    DEFAULT_CREATE_ROLE_LIGHT_GROUPS,
    DEFAULT_EXCLUDE_HIDDEN,
    DEFAULT_FALLBACK_BRIGHTNESS_PCT,
    DEFAULT_FALLBACK_COLOR_TEMP_KELVIN,
    DEFAULT_FALLBACK_LIGHTING_ENABLED,
    DEFAULT_FALLBACK_SLEEP_BRIGHTNESS_PCT,
    DEFAULT_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
    DEFAULT_HUMIDITY_AGGREGATION,
    DEFAULT_ILLUMINANCE_AGGREGATION,
    DEFAULT_LOCAL_PAUSE_STATES,
    DEFAULT_NAME,
    DEFAULT_PAUSE_STATES,
    DEFAULT_SLEEP_BEHAVIOR,
    DEFAULT_SLEEP_CROSSOVER,
    DEFAULT_SLEEP_STATES,
    DEFAULT_SUN_ELEVATION_THRESHOLD,
    DEFAULT_TEMPERATURE_AGGREGATION,
    DEFAULT_ZONE_ICON,
    DOMAIN,
    SCOPE_AREA,
    SCOPE_ZONE,
    SLEEP_BEHAVIORS,
    SUBENTRY_TYPE_ZONE,
)
from .manager import DynamicAreasManager
from .registry import _iter_registry_items, _resolve_device_chain

CONF_TARGET_SCOPE = "target_scope"
MODE_ENTITY_DOMAINS = ["input_select", "select", "input_boolean", "binary_sensor", "switch"]
SCHEDULE_DOMAINS = ["schedule", "binary_sensor", "input_boolean"]


def _suggest_entity_states(
    hass: HomeAssistant,
    entity_id: str | None,
    current_states: list[str] | tuple[str, ...],
) -> list[str]:
    """Build dynamic select chip options from a bound entity's available states."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(val: str) -> None:
        cleaned = str(val).strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            candidates.append(cleaned)

    if entity_id:
        state = hass.states.get(entity_id)
        if state is not None:
            raw_opts = state.attributes.get("options")
            if isinstance(raw_opts, (list, tuple)):
                for opt in raw_opts:
                    _add(str(opt))
            if state.state not in ("unknown", "unavailable", ""):
                _add(state.state)
        domain = entity_id.split(".", 1)[0]
        if domain in ("input_boolean", "binary_sensor", "switch"):
            _add("on")
            _add("off")

    for existing in current_states:
        _add(str(existing))

    if not candidates:
        for fallback in ("on", "Night", "Cleaning", "Away", "Vacation"):
            _add(fallback)
    return candidates


def _normalize_optional_str(value: Any) -> str | None:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else None
    return None


def _optional_field(key: str, suggested_value: Any) -> vol.Optional:
    """Build an optional schema marker that omits suggested_value when unset."""
    if suggested_value is None or suggested_value == "":
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": suggested_value})


def _build_label_selector(
    hass: HomeAssistant,
    *,
    multiple: bool = False,
    current_values: Any = None,
) -> SelectSelector:
    """Build a reliable dropdown selector populated directly from Home Assistant's label registry."""
    label_reg = lr.async_get(hass)
    labels = sorted(
        label_reg.async_list_labels(),
        key=lambda item: str(getattr(item, "name", "") or item.label_id).casefold(),
    )
    options: list[SelectOptionDict] = []
    seen: set[str] = set()
    for label_entry in labels:
        label_id = str(label_entry.label_id)
        label_name = str(getattr(label_entry, "name", "") or label_id)
        if label_id not in seen:
            seen.add(label_id)
            options.append(SelectOptionDict(value=label_id, label=label_name))

    existing: list[str] = []
    if isinstance(current_values, str) and current_values.strip():
        existing.append(current_values.strip())
    elif isinstance(current_values, (list, tuple, set)):
        for item in current_values:
            if isinstance(item, str) and item.strip():
                existing.append(item.strip())
    for saved_id in existing:
        if saved_id not in seen:
            seen.add(saved_id)
            options.append(SelectOptionDict(value=saved_id, label=saved_id))

    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            multiple=multiple,
            custom_value=True,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _build_floor_selector(
    hass: HomeAssistant,
    *,
    current_values: list[str] | tuple[str, ...] = (),
) -> SelectSelector:
    """Build a multi-select dropdown populated directly from Home Assistant's floor registry."""
    floor_reg = fr.async_get(hass)
    floors = sorted(
        floor_reg.async_list_floors(),
        key=lambda item: (
            getattr(item, "level", None) is None,
            getattr(item, "level", 0) or 0,
            str(getattr(item, "name", "") or item.floor_id).casefold(),
        ),
    )
    options: list[SelectOptionDict] = []
    seen: set[str] = set()
    for floor_entry in floors:
        floor_id = str(floor_entry.floor_id)
        floor_name = str(getattr(floor_entry, "name", "") or floor_id)
        if floor_id not in seen:
            seen.add(floor_id)
            options.append(SelectOptionDict(value=floor_id, label=floor_name))

    for saved_id in current_values:
        if isinstance(saved_id, str) and saved_id and saved_id not in seen:
            seen.add(saved_id)
            options.append(SelectOptionDict(value=saved_id, label=saved_id))

    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            multiple=True,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _collect_scoped_entities(
    hass: HomeAssistant,
    member_area_ids: frozenset[str],
    *,
    domains: tuple[str, ...],
    include_unassigned: bool = False,
    always_include: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """Collect candidate entity IDs scoped to an area/zone (optionally plus unassigned global entities)."""
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    domain_set = set(domains)
    candidates: set[str] = set()
    registered_ids: set[str] = set()

    for reg_entry in _iter_registry_items(ent_reg, "entities"):
        entity_id: str = reg_entry.entity_id
        registered_ids.add(entity_id)
        if getattr(reg_entry, "disabled_by", None) is not None:
            continue
        if getattr(reg_entry, "platform", None) == DOMAIN:
            continue
        domain_name = entity_id.split(".", 1)[0]
        if domain_name not in domain_set:
            continue

        dev_area_id, _dev_labels, dev_disabled = _resolve_device_chain(
            getattr(reg_entry, "device_id", None), dev_reg
        )
        if dev_disabled:
            continue

        effective_area_id = getattr(reg_entry, "area_id", None) or dev_area_id
        if effective_area_id in member_area_ids:
            candidates.add(entity_id)
        elif include_unassigned and not effective_area_id:
            candidates.add(entity_id)

    # Also include state-only (YAML) entities with no registry entry when unassigned entities are allowed
    if include_unassigned:
        for domain_name in domains:
            for state in hass.states.async_all(domain_name):
                if state.entity_id not in registered_ids:
                    candidates.add(state.entity_id)

    for saved in always_include:
        if isinstance(saved, str) and saved.strip():
            candidates.add(saved.strip())

    return sorted(candidates)


def _claimed_areas_by_other_zones(
    entry: ConfigEntry, *, ignore_subentry_id: str | None = None
) -> set[str]:
    """Return HA area IDs already assigned to another Dynamic Areas custom zone."""
    claimed: set[str] = set()
    subentries = getattr(entry, "subentries", None) or {}
    for subentry_id, subentry in subentries.items():
        if subentry_id == ignore_subentry_id:
            continue
        if getattr(subentry, "subentry_type", None) != SUBENTRY_TYPE_ZONE:
            continue
        data = getattr(subentry, "data", {}) or {}
        for area_id in data.get(CONF_ZONE_AREA_IDS, ()):
            if isinstance(area_id, str):
                claimed.add(area_id)
    return claimed


class DynamicAreasConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle initial setup and reconfiguration for Dynamic Areas."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle single-step zero-config hub setup."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            options = {
                CONF_MAIN_LIGHTS_LABEL: _normalize_optional_str(
                    user_input.get(CONF_MAIN_LIGHTS_LABEL)
                ),
                CONF_ACCENT_LIGHTS_LABEL: _normalize_optional_str(
                    user_input.get(CONF_ACCENT_LIGHTS_LABEL)
                ),
                CONF_NIGHT_LIGHTS_LABEL: _normalize_optional_str(
                    user_input.get(CONF_NIGHT_LIGHTS_LABEL)
                ),
                CONF_CREATE_ROLE_LIGHT_GROUPS: bool(
                    user_input.get(
                        CONF_CREATE_ROLE_LIGHT_GROUPS, DEFAULT_CREATE_ROLE_LIGHT_GROUPS
                    )
                ),
                CONF_SLEEP_ENTITY: _normalize_optional_str(
                    user_input.get(CONF_SLEEP_ENTITY)
                ),
                CONF_PAUSE_ENTITY: _normalize_optional_str(
                    user_input.get(CONF_PAUSE_ENTITY)
                ),
                CONF_EXCLUDE_HIDDEN: bool(
                    user_input.get(CONF_EXCLUDE_HIDDEN, DEFAULT_EXCLUDE_HIDDEN)
                ),
            }
            return self.async_create_entry(
                title=DEFAULT_NAME,
                data={},
                options=options,
            )

        schema = vol.Schema(
            {
                vol.Optional(CONF_MAIN_LIGHTS_LABEL): _build_label_selector(self.hass),
                vol.Optional(CONF_ACCENT_LIGHTS_LABEL): _build_label_selector(
                    self.hass
                ),
                vol.Optional(CONF_NIGHT_LIGHTS_LABEL): _build_label_selector(self.hass),
                vol.Optional(
                    CONF_CREATE_ROLE_LIGHT_GROUPS,
                    default=DEFAULT_CREATE_ROLE_LIGHT_GROUPS,
                ): BooleanSelector(),
                vol.Optional(CONF_SLEEP_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=MODE_ENTITY_DOMAINS)
                ),
                vol.Optional(CONF_PAUSE_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=MODE_ENTITY_DOMAINS)
                ),
                vol.Optional(
                    CONF_EXCLUDE_HIDDEN, default=DEFAULT_EXCLUDE_HIDDEN
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow reconfiguring core hub exclusions and label roles without recreating entities."""
        reconfigure_entry = self._get_reconfigure_entry()
        current = reconfigure_entry.options

        if user_input is not None:
            updated_options = dict(current)
            updated_options.update(
                {
                    CONF_MAIN_LIGHTS_LABEL: _normalize_optional_str(
                        user_input.get(CONF_MAIN_LIGHTS_LABEL)
                    ),
                    CONF_ACCENT_LIGHTS_LABEL: _normalize_optional_str(
                        user_input.get(CONF_ACCENT_LIGHTS_LABEL)
                    ),
                    CONF_NIGHT_LIGHTS_LABEL: _normalize_optional_str(
                        user_input.get(CONF_NIGHT_LIGHTS_LABEL)
                    ),
                    CONF_EXCLUDED_FLOORS: list(user_input.get(CONF_EXCLUDED_FLOORS, [])),
                    CONF_EXCLUDED_AREAS: list(user_input.get(CONF_EXCLUDED_AREAS, [])),
                    CONF_EXCLUDE_HIDDEN: bool(
                        user_input.get(CONF_EXCLUDE_HIDDEN, DEFAULT_EXCLUDE_HIDDEN)
                    ),
                }
            )
            return self.async_update_reload_and_abort(
                reconfigure_entry,
                options=updated_options,
            )

        excluded_floors_cur = list(current.get(CONF_EXCLUDED_FLOORS, []))
        schema = vol.Schema(
            {
                _optional_field(
                    CONF_MAIN_LIGHTS_LABEL, current.get(CONF_MAIN_LIGHTS_LABEL)
                ): _build_label_selector(
                    self.hass, current_values=current.get(CONF_MAIN_LIGHTS_LABEL)
                ),
                _optional_field(
                    CONF_ACCENT_LIGHTS_LABEL, current.get(CONF_ACCENT_LIGHTS_LABEL)
                ): _build_label_selector(
                    self.hass, current_values=current.get(CONF_ACCENT_LIGHTS_LABEL)
                ),
                _optional_field(
                    CONF_NIGHT_LIGHTS_LABEL, current.get(CONF_NIGHT_LIGHTS_LABEL)
                ): _build_label_selector(
                    self.hass, current_values=current.get(CONF_NIGHT_LIGHTS_LABEL)
                ),
                vol.Optional(
                    CONF_EXCLUDED_FLOORS,
                    default=excluded_floors_cur,
                ): _build_floor_selector(self.hass, current_values=excluded_floors_cur),
                vol.Optional(
                    CONF_EXCLUDED_AREAS,
                    default=list(current.get(CONF_EXCLUDED_AREAS, [])),
                ): AreaSelector(AreaSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_EXCLUDE_HIDDEN,
                    default=bool(current.get(CONF_EXCLUDE_HIDDEN, DEFAULT_EXCLUDE_HIDDEN)),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the menu-driven options flow handler."""
        return DynamicAreasOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Expose Custom Zone subentries directly in the Home Assistant UI."""
        return {SUBENTRY_TYPE_ZONE: DynamicAreasZoneSubentryFlow}


class DynamicAreasOptionsFlow(OptionsFlow):
    """Menu-driven options flow for structural hub and per-scope settings."""

    def __init__(self) -> None:
        """Initialize options flow state."""
        self._selected_scope_key: str | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display the main options menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "labels_exclusions",
                "modes_sleep",
                "aggregates_fallback",
                "scope_select",
            ],
        )

    async def async_step_labels_exclusions(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure light role labels and global exclusions."""
        current = self.config_entry.options
        if user_input is not None:
            updated = dict(current)
            updated.update(
                {
                    CONF_MAIN_LIGHTS_LABEL: _normalize_optional_str(
                        user_input.get(CONF_MAIN_LIGHTS_LABEL)
                    ),
                    CONF_ACCENT_LIGHTS_LABEL: _normalize_optional_str(
                        user_input.get(CONF_ACCENT_LIGHTS_LABEL)
                    ),
                    CONF_NIGHT_LIGHTS_LABEL: _normalize_optional_str(
                        user_input.get(CONF_NIGHT_LIGHTS_LABEL)
                    ),
                    CONF_CREATE_ROLE_LIGHT_GROUPS: bool(
                        user_input.get(
                            CONF_CREATE_ROLE_LIGHT_GROUPS,
                            DEFAULT_CREATE_ROLE_LIGHT_GROUPS,
                        )
                    ),
                    CONF_EXCLUDED_FLOORS: list(user_input.get(CONF_EXCLUDED_FLOORS, [])),
                    CONF_EXCLUDED_AREAS: list(user_input.get(CONF_EXCLUDED_AREAS, [])),
                    CONF_EXCLUDED_ENTITIES: list(
                        user_input.get(CONF_EXCLUDED_ENTITIES, [])
                    ),
                    CONF_EXCLUDED_LABELS: list(user_input.get(CONF_EXCLUDED_LABELS, [])),
                    CONF_EXCLUDE_HIDDEN: bool(
                        user_input.get(CONF_EXCLUDE_HIDDEN, DEFAULT_EXCLUDE_HIDDEN)
                    ),
                }
            )
            return self.async_create_entry(data=updated)

        excluded_floors_cur = list(current.get(CONF_EXCLUDED_FLOORS, []))
        excluded_labels_cur = list(current.get(CONF_EXCLUDED_LABELS, []))
        schema = vol.Schema(
            {
                _optional_field(
                    CONF_MAIN_LIGHTS_LABEL, current.get(CONF_MAIN_LIGHTS_LABEL)
                ): _build_label_selector(
                    self.hass, current_values=current.get(CONF_MAIN_LIGHTS_LABEL)
                ),
                _optional_field(
                    CONF_ACCENT_LIGHTS_LABEL, current.get(CONF_ACCENT_LIGHTS_LABEL)
                ): _build_label_selector(
                    self.hass, current_values=current.get(CONF_ACCENT_LIGHTS_LABEL)
                ),
                _optional_field(
                    CONF_NIGHT_LIGHTS_LABEL, current.get(CONF_NIGHT_LIGHTS_LABEL)
                ): _build_label_selector(
                    self.hass, current_values=current.get(CONF_NIGHT_LIGHTS_LABEL)
                ),
                vol.Optional(
                    CONF_CREATE_ROLE_LIGHT_GROUPS,
                    default=bool(
                        current.get(
                            CONF_CREATE_ROLE_LIGHT_GROUPS,
                            DEFAULT_CREATE_ROLE_LIGHT_GROUPS,
                        )
                    ),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_EXCLUDED_FLOORS,
                    default=excluded_floors_cur,
                ): _build_floor_selector(self.hass, current_values=excluded_floors_cur),
                vol.Optional(
                    CONF_EXCLUDED_AREAS,
                    default=list(current.get(CONF_EXCLUDED_AREAS, [])),
                ): AreaSelector(AreaSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_EXCLUDED_ENTITIES,
                    default=list(current.get(CONF_EXCLUDED_ENTITIES, [])),
                ): EntitySelector(EntitySelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_EXCLUDED_LABELS,
                    default=excluded_labels_cur,
                ): _build_label_selector(
                    self.hass, multiple=True, current_values=excluded_labels_cur
                ),
                vol.Optional(
                    CONF_EXCLUDE_HIDDEN,
                    default=bool(current.get(CONF_EXCLUDE_HIDDEN, DEFAULT_EXCLUDE_HIDDEN)),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="labels_exclusions", data_schema=schema)

    async def async_step_modes_sleep(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure global sleep mode, pause entity, crossover, and presence hold behavior."""
        current = self.config_entry.options
        if user_input is not None:
            updated = dict(current)
            updated.update(
                {
                    CONF_SLEEP_ENTITY: _normalize_optional_str(
                        user_input.get(CONF_SLEEP_ENTITY)
                    ),
                    CONF_SLEEP_STATES: list(
                        user_input.get(CONF_SLEEP_STATES, DEFAULT_SLEEP_STATES)
                    ),
                    CONF_SLEEP_BEHAVIOR: str(
                        user_input.get(CONF_SLEEP_BEHAVIOR, DEFAULT_SLEEP_BEHAVIOR)
                    ),
                    CONF_SLEEP_CROSSOVER: bool(
                        user_input.get(CONF_SLEEP_CROSSOVER, DEFAULT_SLEEP_CROSSOVER)
                    ),
                    CONF_PAUSE_ENTITY: _normalize_optional_str(
                        user_input.get(CONF_PAUSE_ENTITY)
                    ),
                    CONF_PAUSE_STATES: list(
                        user_input.get(CONF_PAUSE_STATES, DEFAULT_PAUSE_STATES)
                    ),
                    CONF_AUTO_RESET_PRESENCE_HOLD: bool(
                        user_input.get(
                            CONF_AUTO_RESET_PRESENCE_HOLD,
                            DEFAULT_AUTO_RESET_PRESENCE_HOLD,
                        )
                    ),
                }
            )
            return self.async_create_entry(data=updated)

        sleep_states_cur = list(current.get(CONF_SLEEP_STATES, DEFAULT_SLEEP_STATES))
        pause_states_cur = list(current.get(CONF_PAUSE_STATES, DEFAULT_PAUSE_STATES))
        schema = vol.Schema(
            {
                _optional_field(
                    CONF_SLEEP_ENTITY, current.get(CONF_SLEEP_ENTITY)
                ): EntitySelector(EntitySelectorConfig(domain=MODE_ENTITY_DOMAINS)),
                vol.Optional(
                    CONF_SLEEP_STATES, default=sleep_states_cur
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=_suggest_entity_states(
                            self.hass, current.get(CONF_SLEEP_ENTITY), sleep_states_cur
                        ),
                        multiple=True,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_SLEEP_BEHAVIOR,
                    default=str(current.get(CONF_SLEEP_BEHAVIOR, DEFAULT_SLEEP_BEHAVIOR)),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(SLEEP_BEHAVIORS),
                        translation_key="sleep_behavior",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_SLEEP_CROSSOVER,
                    default=bool(
                        current.get(CONF_SLEEP_CROSSOVER, DEFAULT_SLEEP_CROSSOVER)
                    ),
                ): BooleanSelector(),
                _optional_field(
                    CONF_PAUSE_ENTITY, current.get(CONF_PAUSE_ENTITY)
                ): EntitySelector(EntitySelectorConfig(domain=MODE_ENTITY_DOMAINS)),
                vol.Optional(
                    CONF_PAUSE_STATES, default=pause_states_cur
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=_suggest_entity_states(
                            self.hass, current.get(CONF_PAUSE_ENTITY), pause_states_cur
                        ),
                        multiple=True,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_AUTO_RESET_PRESENCE_HOLD,
                    default=bool(
                        current.get(
                            CONF_AUTO_RESET_PRESENCE_HOLD,
                            DEFAULT_AUTO_RESET_PRESENCE_HOLD,
                        )
                    ),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="modes_sleep", data_schema=schema)

    async def async_step_aggregates_fallback(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure default sensor aggregation methods, sun elevation, and standalone fallback lighting."""
        current = self.config_entry.options
        if user_input is not None:
            updated = dict(current)
            updated.update(
                {
                    CONF_TEMPERATURE_AGGREGATION: str(
                        user_input.get(
                            CONF_TEMPERATURE_AGGREGATION, DEFAULT_TEMPERATURE_AGGREGATION
                        )
                    ),
                    CONF_HUMIDITY_AGGREGATION: str(
                        user_input.get(
                            CONF_HUMIDITY_AGGREGATION, DEFAULT_HUMIDITY_AGGREGATION
                        )
                    ),
                    CONF_ILLUMINANCE_AGGREGATION: str(
                        user_input.get(
                            CONF_ILLUMINANCE_AGGREGATION, DEFAULT_ILLUMINANCE_AGGREGATION
                        )
                    ),
                    CONF_SUN_ELEVATION_THRESHOLD: float(
                        user_input.get(
                            CONF_SUN_ELEVATION_THRESHOLD, DEFAULT_SUN_ELEVATION_THRESHOLD
                        )
                    ),
                    CONF_FALLBACK_LIGHTING_ENABLED: bool(
                        user_input.get(
                            CONF_FALLBACK_LIGHTING_ENABLED,
                            DEFAULT_FALLBACK_LIGHTING_ENABLED,
                        )
                    ),
                    CONF_FALLBACK_BRIGHTNESS_PCT: int(
                        user_input.get(
                            CONF_FALLBACK_BRIGHTNESS_PCT, DEFAULT_FALLBACK_BRIGHTNESS_PCT
                        )
                    ),
                    CONF_FALLBACK_COLOR_TEMP_KELVIN: int(
                        user_input.get(
                            CONF_FALLBACK_COLOR_TEMP_KELVIN,
                            DEFAULT_FALLBACK_COLOR_TEMP_KELVIN,
                        )
                    ),
                    CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT: int(
                        user_input.get(
                            CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                            DEFAULT_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                        )
                    ),
                    CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN: int(
                        user_input.get(
                            CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                            DEFAULT_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                        )
                    ),
                }
            )
            return self.async_create_entry(data=updated)

        agg_selector = SelectSelector(
            SelectSelectorConfig(
                options=list(AGGREGATION_METHODS),
                translation_key="aggregation_method",
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_TEMPERATURE_AGGREGATION,
                    default=str(
                        current.get(
                            CONF_TEMPERATURE_AGGREGATION, DEFAULT_TEMPERATURE_AGGREGATION
                        )
                    ),
                ): agg_selector,
                vol.Optional(
                    CONF_HUMIDITY_AGGREGATION,
                    default=str(
                        current.get(
                            CONF_HUMIDITY_AGGREGATION, DEFAULT_HUMIDITY_AGGREGATION
                        )
                    ),
                ): agg_selector,
                vol.Optional(
                    CONF_ILLUMINANCE_AGGREGATION,
                    default=str(
                        current.get(
                            CONF_ILLUMINANCE_AGGREGATION, DEFAULT_ILLUMINANCE_AGGREGATION
                        )
                    ),
                ): agg_selector,
                vol.Optional(
                    CONF_SUN_ELEVATION_THRESHOLD,
                    default=float(
                        current.get(
                            CONF_SUN_ELEVATION_THRESHOLD, DEFAULT_SUN_ELEVATION_THRESHOLD
                        )
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=-18.0,
                        max=30.0,
                        step=0.5,
                        unit_of_measurement="°",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(
                    CONF_FALLBACK_LIGHTING_ENABLED,
                    default=bool(
                        current.get(
                            CONF_FALLBACK_LIGHTING_ENABLED,
                            DEFAULT_FALLBACK_LIGHTING_ENABLED,
                        )
                    ),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_FALLBACK_BRIGHTNESS_PCT,
                    default=int(
                        current.get(
                            CONF_FALLBACK_BRIGHTNESS_PCT, DEFAULT_FALLBACK_BRIGHTNESS_PCT
                        )
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=100,
                        step=1,
                        unit_of_measurement="%",
                        mode=NumberSelectorMode.SLIDER,
                    )
                ),
                vol.Optional(
                    CONF_FALLBACK_COLOR_TEMP_KELVIN,
                    default=int(
                        current.get(
                            CONF_FALLBACK_COLOR_TEMP_KELVIN,
                            DEFAULT_FALLBACK_COLOR_TEMP_KELVIN,
                        )
                    ),
                ): ColorTempSelector(
                    ColorTempSelectorConfig(
                        unit=ColorTempSelectorUnit.KELVIN, min=1800, max=6500
                    )
                ),
                vol.Optional(
                    CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                    default=int(
                        current.get(
                            CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                            DEFAULT_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                        )
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=100,
                        step=1,
                        unit_of_measurement="%",
                        mode=NumberSelectorMode.SLIDER,
                    )
                ),
                vol.Optional(
                    CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                    default=int(
                        current.get(
                            CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                            DEFAULT_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                        )
                    ),
                ): ColorTempSelector(
                    ColorTempSelectorConfig(
                        unit=ColorTempSelectorUnit.KELVIN, min=1800, max=6500
                    )
                ),
            }
        )
        return self.async_show_form(step_id="aggregates_fallback", data_schema=schema)

    async def async_step_scope_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select a Zone or Area to configure per-scope rules."""
        manager = getattr(self.config_entry, "runtime_data", None)
        options_list: list[SelectOptionDict] = []
        if isinstance(manager, DynamicAreasManager):
            for scope_key, scope in manager.topology.scopes.items():
                if scope.scope_type in (SCOPE_ZONE, SCOPE_AREA):
                    prefix = "Zone" if scope.scope_type == SCOPE_ZONE else "Area"
                    options_list.append(
                        SelectOptionDict(value=scope_key, label=f"{prefix}: {scope.name}")
                    )

        if not options_list:
            return self.async_abort(reason="no_scopes_available")

        if user_input is not None:
            self._selected_scope_key = str(user_input[CONF_TARGET_SCOPE])
            return await self.async_step_scope_rules()

        schema = vol.Schema(
            {
                vol.Required(CONF_TARGET_SCOPE): SelectSelector(
                    SelectSelectorConfig(
                        options=options_list,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(step_id="scope_select", data_schema=schema)

    async def async_step_scope_rules(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure per-area or per-zone lighting rules, triggers, schedules, and exclusions."""
        scope_key = self._selected_scope_key
        if not scope_key:
            return await self.async_step_scope_select()

        current_options = dict(self.config_entry.options)
        raw_overrides = current_options.get(CONF_SCOPE_OVERRIDES, {})
        overrides_copy: dict[str, dict[str, Any]] = {
            key: dict(val)
            for key, val in raw_overrides.items()
            if isinstance(val, Mapping)
        }
        local = dict(overrides_copy.get(scope_key, {}))

        if user_input is not None:
            local.update(
                {
                    CONF_TURN_ON_ONLY_ENTITIES: list(
                        user_input.get(CONF_TURN_ON_ONLY_ENTITIES, [])
                    ),
                    CONF_EXTRA_OCCUPANCY_ENTITIES: list(
                        user_input.get(CONF_EXTRA_OCCUPANCY_ENTITIES, [])
                    ),
                    CONF_PAUSE_ENTITY: _normalize_optional_str(
                        user_input.get(CONF_PAUSE_ENTITY)
                    ),
                    CONF_PAUSE_STATES: list(
                        user_input.get(CONF_PAUSE_STATES, DEFAULT_LOCAL_PAUSE_STATES)
                    ),
                    CONF_SCHEDULE_ENTITY: _normalize_optional_str(
                        user_input.get(CONF_SCHEDULE_ENTITY)
                    ),
                    CONF_EXCLUDED_ENTITIES: list(
                        user_input.get(CONF_EXCLUDED_ENTITIES, [])
                    ),
                }
            )
            overrides_copy[scope_key] = local
            current_options[CONF_SCOPE_OVERRIDES] = overrides_copy
            return self.async_create_entry(data=current_options)

        local_pause_states = list(
            local.get(CONF_PAUSE_STATES, DEFAULT_LOCAL_PAUSE_STATES)
        )
        manager = getattr(self.config_entry, "runtime_data", None)
        scope = (
            manager.get_scope(scope_key)
            if isinstance(manager, DynamicAreasManager)
            else None
        )
        member_areas = frozenset(scope.member_area_ids) if scope is not None else frozenset()

        cur_turn_on_only = list(local.get(CONF_TURN_ON_ONLY_ENTITIES, []))
        cur_extra_occ = list(local.get(CONF_EXTRA_OCCUPANCY_ENTITIES, []))
        cur_pause = _normalize_optional_str(local.get(CONF_PAUSE_ENTITY))
        cur_schedule = _normalize_optional_str(local.get(CONF_SCHEDULE_ENTITY))
        cur_excluded = list(local.get(CONF_EXCLUDED_ENTITIES, []))

        turn_on_only_cfg: dict[str, Any] = {
            "domain": ["binary_sensor", "input_boolean"],
            "multiple": True,
        }
        extra_occ_cfg: dict[str, Any] = {
            "domain": ["binary_sensor", "media_player", "input_boolean"],
            "multiple": True,
        }
        pause_cfg: dict[str, Any] = {"domain": MODE_ENTITY_DOMAINS}
        schedule_cfg: dict[str, Any] = {"domain": SCHEDULE_DOMAINS}
        excluded_cfg: dict[str, Any] = {"multiple": True}

        if member_areas:
            turn_on_only_cfg["include_entities"] = _collect_scoped_entities(
                self.hass,
                member_areas,
                domains=("binary_sensor", "input_boolean"),
                include_unassigned=False,
                always_include=cur_turn_on_only,
            )
            extra_occ_cfg["include_entities"] = _collect_scoped_entities(
                self.hass,
                member_areas,
                domains=("binary_sensor", "media_player", "input_boolean"),
                include_unassigned=False,
                always_include=cur_extra_occ,
            )
            pause_cfg["include_entities"] = _collect_scoped_entities(
                self.hass,
                member_areas,
                domains=tuple(MODE_ENTITY_DOMAINS),
                include_unassigned=True,
                always_include=[cur_pause] if cur_pause else (),
            )
            schedule_cfg["include_entities"] = _collect_scoped_entities(
                self.hass,
                member_areas,
                domains=tuple(SCHEDULE_DOMAINS),
                include_unassigned=True,
                always_include=[cur_schedule] if cur_schedule else (),
            )
            excluded_cfg["include_entities"] = _collect_scoped_entities(
                self.hass,
                member_areas,
                domains=("light", "binary_sensor", "sensor"),
                include_unassigned=False,
                always_include=cur_excluded,
            )

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_TURN_ON_ONLY_ENTITIES,
                    default=cur_turn_on_only,
                ): EntitySelector(EntitySelectorConfig(**turn_on_only_cfg)),
                vol.Optional(
                    CONF_EXTRA_OCCUPANCY_ENTITIES,
                    default=cur_extra_occ,
                ): EntitySelector(EntitySelectorConfig(**extra_occ_cfg)),
                _optional_field(
                    CONF_PAUSE_ENTITY, cur_pause
                ): EntitySelector(EntitySelectorConfig(**pause_cfg)),
                vol.Optional(
                    CONF_PAUSE_STATES, default=local_pause_states
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=_suggest_entity_states(
                            self.hass, cur_pause, local_pause_states
                        ),
                        multiple=True,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                _optional_field(
                    CONF_SCHEDULE_ENTITY, cur_schedule
                ): EntitySelector(EntitySelectorConfig(**schedule_cfg)),
                vol.Optional(
                    CONF_EXCLUDED_ENTITIES,
                    default=cur_excluded,
                ): EntitySelector(EntitySelectorConfig(**excluded_cfg)),
            }
        )
        return self.async_show_form(
            step_id="scope_rules",
            data_schema=schema,
            description_placeholders={"scope_key": scope_key},
        )


class DynamicAreasZoneSubentryFlow(ConfigSubentryFlow):
    """Add or edit a custom pooled Zone combining two or more Home Assistant areas."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Create a new custom pooled Zone subentry."""
        errors: dict[str, str] = {}
        entry = self._get_entry()

        if user_input is not None:
            name = str(user_input.get(CONF_ZONE_NAME, "")).strip()
            area_ids = list(user_input.get(CONF_ZONE_AREA_IDS, []))
            icon = str(user_input.get(CONF_ZONE_ICON) or DEFAULT_ZONE_ICON)
            claimed = _claimed_areas_by_other_zones(entry)

            if not name:
                errors[CONF_ZONE_NAME] = "empty_name"
            elif len(area_ids) < 2:
                errors[CONF_ZONE_AREA_IDS] = "min_two_areas"
            elif set(area_ids) & claimed:
                errors[CONF_ZONE_AREA_IDS] = "area_already_in_zone"
            else:
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_ZONE_NAME: name,
                        CONF_ZONE_ICON: icon,
                        CONF_ZONE_AREA_IDS: area_ids,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_ZONE_NAME): TextSelector(),
                vol.Optional(CONF_ZONE_ICON, default=DEFAULT_ZONE_ICON): IconSelector(),
                vol.Required(CONF_ZONE_AREA_IDS): AreaSelector(
                    AreaSelectorConfig(multiple=True)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Reconfigure an existing custom pooled Zone subentry."""
        errors: dict[str, str] = {}
        entry = self._get_entry()
        subentry = self._get_reconfigure_subentry()
        current = subentry.data

        if user_input is not None:
            name = str(user_input.get(CONF_ZONE_NAME, "")).strip()
            area_ids = list(user_input.get(CONF_ZONE_AREA_IDS, []))
            icon = str(user_input.get(CONF_ZONE_ICON) or DEFAULT_ZONE_ICON)
            claimed = _claimed_areas_by_other_zones(
                entry, ignore_subentry_id=subentry.subentry_id
            )

            if not name:
                errors[CONF_ZONE_NAME] = "empty_name"
            elif len(area_ids) < 2:
                errors[CONF_ZONE_AREA_IDS] = "min_two_areas"
            elif set(area_ids) & claimed:
                errors[CONF_ZONE_AREA_IDS] = "area_already_in_zone"
            else:
                updated_data = dict(current)
                updated_data.update(
                    {
                        CONF_ZONE_NAME: name,
                        CONF_ZONE_ICON: icon,
                        CONF_ZONE_AREA_IDS: area_ids,
                    }
                )
                return self.async_update_and_abort(
                    entry,
                    subentry,
                    title=name,
                    data=updated_data,
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ZONE_NAME,
                    default=str(current.get(CONF_ZONE_NAME, subentry.title)),
                ): TextSelector(),
                vol.Optional(
                    CONF_ZONE_ICON,
                    default=str(current.get(CONF_ZONE_ICON, DEFAULT_ZONE_ICON)),
                ): IconSelector(),
                vol.Required(
                    CONF_ZONE_AREA_IDS,
                    default=list(current.get(CONF_ZONE_AREA_IDS, [])),
                ): AreaSelector(AreaSelectorConfig(multiple=True)),
            }
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )
