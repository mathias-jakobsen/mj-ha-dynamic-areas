"""Central hub manager and auto-lighting state machine for Dynamic Areas."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_HOMEASSISTANT_STOP,
    STATE_OFF,
    STATE_ON,
    STATE_PLAYING,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
)
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
)
from homeassistant.util import dt as dt_util

from .const import (
    AGGREGATE_HUMIDITY,
    AGGREGATE_ILLUMINANCE,
    AGGREGATE_TEMPERATURE,
    CONF_ACCENT_LIGHTS_LABEL,
    CONF_ACTIVE_AFTER,
    CONF_ACTIVE_BEFORE,
    CONF_AREA_RULE_AREA_ID,
    CONF_AUTO_LIGHTING_ENABLED,
    CONF_AUTO_RESET_PRESENCE_HOLD,
    CONF_BLOCK_IF_ANY_LIGHT_ON,
    CONF_BRIGHT_DELAY_SECONDS,
    CONF_CLEAR_DELAY_SECONDS,
    CONF_CREATE_ROLE_LIGHT_GROUPS,
    CONF_DARKNESS_MODE,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_DARK_THRESHOLD_LOW,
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
    CONF_KEEP_ON_LABEL,
    CONF_MAIN_LIGHTS_LABEL,
    CONF_NIGHT_LIGHTS_LABEL,
    CONF_PAUSE_ENTITY,
    CONF_PAUSE_STATES,
    CONF_PRESENCE_HOLD,
    CONF_SCHEDULE_ENTITY,
    CONF_SCHEDULE_MODE,
    CONF_SCOPE_OVERRIDES,
    CONF_SLEEP_BEHAVIOR,
    CONF_SLEEP_CROSSOVER,
    CONF_SLEEP_ENTITY,
    CONF_SLEEP_STATES,
    CONF_SUN_ELEVATION_THRESHOLD,
    CONF_TEMPERATURE_AGGREGATION,
    CONF_TURN_OFF_SCOPE,
    CONF_TURN_ON_ONLY_LABEL,
    CONF_ZONE_AREA_IDS,
    CONF_ZONE_ICON,
    CONF_ZONE_NAME,
    DARKNESS_ALWAYS_DARK,
    DARKNESS_FOLLOW_SUN,
    DARKNESS_SENSOR_FALLBACK_DARK,
    DARKNESS_SENSOR_FALLBACK_SUN,
    DEFAULT_ACTIVE_AFTER,
    DEFAULT_ACTIVE_BEFORE,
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
    DEFAULT_PAUSE_STATES,
    DEFAULT_SCHEDULE_MODE,
    DEFAULT_SLEEP_BEHAVIOR,
    DEFAULT_SLEEP_CROSSOVER,
    DEFAULT_SLEEP_STATES,
    DEFAULT_SUN_ELEVATION_THRESHOLD,
    DEFAULT_TEMPERATURE_AGGREGATION,
    DEFAULT_ZONE_ICON,
    DOMAIN,
    GROUP_ROLE_ACCENT,
    GROUP_ROLE_ALL,
    GROUP_ROLE_MAIN,
    GROUP_ROLE_NIGHT,
    HOUSE_SCOPE_KEY,
    INHERITABLE_KEYS,
    INHERITABLE_NUMBER_KEYS,
    INHERITABLE_SELECT_KEYS,
    KEEP_ON_INACTIVE_STATES,
    KEEP_ON_SPEAKER_ACTIVE_STATES,
    KEEP_ON_TV_ACTIVE_STATES,
    KEEP_ON_TV_DEVICE_CLASSES,
    REGISTRY_REBUILD_DEBOUNCE_SECONDS,
    SCHEDULE_MODE_ALWAYS,
    SCHEDULE_MODE_ENTITY,
    SCHEDULE_MODE_TIME_WINDOW,
    SCOPE_AREA,
    SCOPE_ENTITY_BINDING_KEYS,
    SCOPE_FLOOR,
    SCOPE_HOUSE,
    SCOPE_ZONE,
    SIGNAL_REGISTRY_REBUILT,
    SIGNAL_SCOPE_UPDATED,
    SLEEP_BEHAVIOR_ALL_LIGHTS,
    SLEEP_BEHAVIOR_DISABLED,
    SLEEP_BEHAVIOR_NIGHT_ONLY,
    SUBENTRY_TYPE_AREA_RULE,
    SUBENTRY_TYPE_ZONE,
    TURN_OFF_ALL_LIGHTS,
    TURN_OFF_AUTOMATION_LIGHTS,
)
from .engine import (
    AggregateResult,
    InheritedValue,
    compute_numeric_aggregate,
    evaluate_dark_hysteresis,
    is_within_time_window,
    resolve_cascading_option,
)
from .registry import (
    LightGroupTargets,
    ResolvedTopology,
    ScopeDefinition,
    ZoneDefinition,
    _iter_registry_items,
    get_active_light_targets,
    make_scope_key,
    resolve_topology,
    select_role_group,
)

_LOGGER = logging.getLogger(__name__)

ACTIVE_BINARY_STATES: frozenset[str] = frozenset({STATE_ON, "open", STATE_PLAYING, "home"})
SUN_ENTITY_ID = "sun.sun"


@dataclass
class ScopeRuntimeState:
    """Live runtime state for a single House, Floor, Zone, or Area scope."""

    is_occupied: bool = False
    has_hold_occupancy: bool = False
    has_keep_on: bool = False
    is_dark: bool | None = None
    clear_timer: CALLBACK_TYPE | None = None
    bright_timer: CALLBACK_TYPE | None = None
    temperature: AggregateResult = field(
        default_factory=lambda: AggregateResult(None, None, None, 0)
    )
    humidity: AggregateResult = field(
        default_factory=lambda: AggregateResult(None, None, None, 0)
    )
    illuminance: AggregateResult = field(
        default_factory=lambda: AggregateResult(None, None, None, 0)
    )
    last_auto_action: str | None = None

    def cancel_timers(self) -> None:
        """Cancel any active clear or bright delay timers."""
        if self.clear_timer is not None:
            self.clear_timer()
            self.clear_timer = None
        if self.bright_timer is not None:
            self.bright_timer()
            self.bright_timer = None

    def state_snapshot(self) -> tuple[Any, ...]:
        """Return a comparable snapshot of recomputed runtime state."""
        return (
            self.is_occupied,
            self.has_hold_occupancy,
            self.has_keep_on,
            self.is_dark,
            self.temperature,
            self.humidity,
            self.illuminance,
        )


class DynamicAreasManager:
    """Central runtime coordinator for Dynamic Areas."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the manager for a single hub ConfigEntry."""
        self.hass = hass
        self.entry = entry
        self.hub_device_id: str | None = None
        self.topology = ResolvedTopology()
        self.runtime_states: dict[str, ScopeRuntimeState] = {}
        self._unsub_state_listener: CALLBACK_TYPE | None = None
        self._tracked_entity_ids: tuple[str, ...] = ()
        self._unsub_registry_listeners: list[CALLBACK_TYPE] = []
        self._unsub_registry_debounce: CALLBACK_TYPE | None = None
        self._unsub_ha_started: CALLBACK_TYPE | None = None
        self._unsub_ha_stop: CALLBACK_TYPE | None = None
        self._platform_sync_callbacks: list[Callable[[], None]] = []
        self._is_stopping = False
        self._internal_option_update = False
        self._is_pruning_entities = False
        self._was_sleep_active: bool = False

    @property
    def is_internal_option_update(self) -> bool:
        """Return True while options are being updated in place by live CONFIG entities."""
        return self._internal_option_update

    @property
    def options(self) -> Mapping[str, Any]:
        """Return current hub options mapping."""
        return self.entry.options

    @property
    def create_role_light_groups(self) -> bool:
        """Return whether role sub-group light entities should be created when labels match."""
        return bool(
            self.options.get(
                CONF_CREATE_ROLE_LIGHT_GROUPS, DEFAULT_CREATE_ROLE_LIGHT_GROUPS
            )
        )

    def register_platform_sync_callback(self, callback_fn: Callable[[], None]) -> None:
        """Register a platform callback to dynamically add entities when registries change."""
        self._platform_sync_callbacks.append(callback_fn)

    def get_scope(self, scope_key: str) -> ScopeDefinition | None:
        """Return the resolved ScopeDefinition for scope_key."""
        return self.topology.scopes.get(scope_key)

    def get_runtime_state(self, scope_key: str) -> ScopeRuntimeState:
        """Return or initialize the live runtime state for scope_key."""
        state = self.runtime_states.get(scope_key)
        if state is None:
            state = ScopeRuntimeState()
            self.runtime_states[scope_key] = state
        return state

    def _get_zone_definitions(self) -> list[ZoneDefinition]:
        """Read user-defined custom zones from ConfigEntry subentries."""
        zones: list[ZoneDefinition] = []
        subentries = getattr(self.entry, "subentries", None) or {}
        for subentry_id, subentry in subentries.items():
            if getattr(subentry, "subentry_type", None) != SUBENTRY_TYPE_ZONE:
                continue
            data = getattr(subentry, "data", {}) or {}
            raw_areas = data.get(CONF_ZONE_AREA_IDS, ())
            area_ids = tuple(
                str(area_id) for area_id in raw_areas if isinstance(area_id, str)
            )
            if not area_ids:
                continue
            name = str(
                data.get(CONF_ZONE_NAME) or getattr(subentry, "title", None) or subentry_id
            )
            icon = str(data.get(CONF_ZONE_ICON) or DEFAULT_ZONE_ICON)
            zones.append(
                ZoneDefinition(
                    zone_id=subentry_id,
                    name=name,
                    area_ids=area_ids,
                    icon=icon,
                )
            )
        return zones

    def _get_area_rule_subentry(self, area_id: str) -> Any | None:
        """Return the Area rule subentry matching a Home Assistant area_id, if any."""
        subentries = getattr(self.entry, "subentries", None) or {}
        for subentry in subentries.values():
            if getattr(subentry, "subentry_type", None) != SUBENTRY_TYPE_AREA_RULE:
                continue
            data = getattr(subentry, "data", {}) or {}
            if data.get(CONF_AREA_RULE_AREA_ID) == area_id:
                return subentry
        return None

    def _get_area_rule_scope_keys(self) -> set[str]:
        """Return canonical area:<id> scope keys backed by Area rule subentries."""
        keys: set[str] = set()
        subentries = getattr(self.entry, "subentries", None) or {}
        for subentry in subentries.values():
            if getattr(subentry, "subentry_type", None) != SUBENTRY_TYPE_AREA_RULE:
                continue
            data = getattr(subentry, "data", {}) or {}
            area_id = data.get(CONF_AREA_RULE_AREA_ID)
            if isinstance(area_id, str) and area_id:
                keys.add(make_scope_key(SCOPE_AREA, area_id))
        return keys

    def _get_scope_override_map(self, scope_key: str) -> Mapping[str, Any]:
        """Return merged override settings for a scope (subentry bindings take precedence)."""
        merged: dict[str, Any] = {}
        all_overrides = self.options.get(CONF_SCOPE_OVERRIDES, {})
        if isinstance(all_overrides, Mapping):
            local = all_overrides.get(scope_key)
            if isinstance(local, Mapping):
                merged.update(local)

        subentry: Any | None = None
        if scope_key.startswith(f"{SCOPE_ZONE}:"):
            zone_id = scope_key.split(":", 1)[1]
            subentries = getattr(self.entry, "subentries", None) or {}
            candidate = subentries.get(zone_id)
            if (
                candidate is not None
                and getattr(candidate, "subentry_type", None) == SUBENTRY_TYPE_ZONE
            ):
                subentry = candidate
        elif scope_key.startswith(f"{SCOPE_AREA}:"):
            area_id = scope_key.split(":", 1)[1]
            subentry = self._get_area_rule_subentry(area_id)

        if subentry is not None:
            subentry_data = getattr(subentry, "data", {}) or {}
            for key, value in subentry_data.items():
                if key in SCOPE_ENTITY_BINDING_KEYS or key not in merged:
                    merged[key] = value
        return merged

    def resolve_option(self, scope_key: str, option_key: str) -> InheritedValue:
        """Resolve a cascading configuration option along House -> Floor -> Zone/Area."""
        scope = self.get_scope(scope_key)
        parent_key = scope.parent_scope_key if scope is not None else None
        raw_overrides = self.options.get(CONF_SCOPE_OVERRIDES, {})
        overrides_map = raw_overrides if isinstance(raw_overrides, Mapping) else {}
        return resolve_cascading_option(
            scope_key,
            parent_key,
            option_key,
            house_options=self.options,
            scope_overrides=overrides_map,
        )

    def get_effective_option(self, scope_key: str, option_key: str) -> Any:
        """Return the effective value of an inheritable option for scope_key."""
        return self.resolve_option(scope_key, option_key).value

    def is_auto_lighting_enabled(self, scope_key: str) -> bool:
        """Return True if automatic lighting is enabled for scope_key."""
        override = self._get_scope_override_map(scope_key)
        return bool(override.get(CONF_AUTO_LIGHTING_ENABLED, True))

    def is_presence_hold_active(self, scope_key: str) -> bool:
        """Return True if presence hold ('keep on') is active for scope_key."""
        override = self._get_scope_override_map(scope_key)
        return bool(override.get(CONF_PRESENCE_HOLD, False))

    def is_sleep_active(self) -> bool:
        """Return True if the bound sleep_entity is currently in one of sleep_states."""
        sleep_entity = self.options.get(CONF_SLEEP_ENTITY)
        if not sleep_entity:
            return False
        state = self.hass.states.get(str(sleep_entity))
        if state is None:
            return False
        sleep_states = set(self.options.get(CONF_SLEEP_STATES, DEFAULT_SLEEP_STATES))
        return state.state in sleep_states

    def is_scope_paused(self, scope_key: str) -> bool:
        """Return True if global or local pause_entity is currently in an active pause state."""
        global_pause_entity = self.options.get(CONF_PAUSE_ENTITY)
        if global_pause_entity:
            state = self.hass.states.get(str(global_pause_entity))
            pause_states = set(self.options.get(CONF_PAUSE_STATES, DEFAULT_PAUSE_STATES))
            if state is not None and state.state in pause_states:
                return True

        local = self._get_scope_override_map(scope_key)
        local_pause_entity = local.get(CONF_PAUSE_ENTITY)
        if local_pause_entity:
            state = self.hass.states.get(str(local_pause_entity))
            local_states = set(local.get(CONF_PAUSE_STATES, DEFAULT_LOCAL_PAUSE_STATES))
            if state is not None and state.state in local_states:
                return True

        return False

    def get_scope_local_option(
        self, scope_key: str, option_key: str, default: Any = None
    ) -> Any:
        """Return a non-inherited local option value for scope_key."""
        local = self._get_scope_override_map(scope_key)
        val = local.get(option_key)
        return default if val is None else val

    def get_schedule_mode(self, scope_key: str) -> str:
        """Return effective schedule mode (with backward-compatible inference)."""
        local = self._get_scope_override_map(scope_key)
        explicit = local.get(CONF_SCHEDULE_MODE)
        if explicit in (
            SCHEDULE_MODE_ALWAYS,
            SCHEDULE_MODE_TIME_WINDOW,
            SCHEDULE_MODE_ENTITY,
        ):
            return str(explicit)
        if local.get(CONF_SCHEDULE_ENTITY):
            return SCHEDULE_MODE_ENTITY
        if local.get(CONF_ACTIVE_AFTER) or local.get(CONF_ACTIVE_BEFORE):
            return SCHEDULE_MODE_TIME_WINDOW
        return DEFAULT_SCHEDULE_MODE

    def is_within_active_schedule(self, scope_key: str, now_dt: datetime | None = None) -> bool:
        """Return True if scope's configured schedule mode allows auto turn-on."""
        mode = self.get_schedule_mode(scope_key)
        if mode == SCHEDULE_MODE_ALWAYS:
            return True

        local = self._get_scope_override_map(scope_key)
        if mode == SCHEDULE_MODE_ENTITY:
            schedule_entity = local.get(CONF_SCHEDULE_ENTITY)
            if schedule_entity:
                state = self.hass.states.get(str(schedule_entity))
                if state is not None and state.state != STATE_ON:
                    return False
            return True

        # SCHEDULE_MODE_TIME_WINDOW
        active_after = local.get(CONF_ACTIVE_AFTER) or DEFAULT_ACTIVE_AFTER
        active_before = local.get(CONF_ACTIVE_BEFORE) or DEFAULT_ACTIVE_BEFORE
        current_dt = now_dt if now_dt is not None else dt_util.now()
        return is_within_time_window(current_dt, str(active_after), str(active_before))

    def get_aggregation_method(self, scope_key: str, aggregate_type: str) -> str:
        """Return effective aggregation method for temperature, humidity, or illuminance."""
        key_map = {
            AGGREGATE_TEMPERATURE: (
                CONF_TEMPERATURE_AGGREGATION,
                DEFAULT_TEMPERATURE_AGGREGATION,
            ),
            AGGREGATE_HUMIDITY: (
                CONF_HUMIDITY_AGGREGATION,
                DEFAULT_HUMIDITY_AGGREGATION,
            ),
            AGGREGATE_ILLUMINANCE: (
                CONF_ILLUMINANCE_AGGREGATION,
                DEFAULT_ILLUMINANCE_AGGREGATION,
            ),
        }
        opt_key, default_method = key_map[aggregate_type]
        local = self._get_scope_override_map(scope_key)
        if local.get(opt_key):
            return str(local[opt_key])
        return str(self.options.get(opt_key, default_method))

    def get_turn_on_only_entities(self, scope_key: str) -> tuple[str, ...]:
        """Return resolved turn-on-only trigger entities for scope_key."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return ()
        return scope.turn_on_only_entities

    def get_keep_on_entities(self, scope_key: str) -> tuple[str, ...]:
        """Return resolved keep-on entities for scope_key."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return ()
        return scope.keep_on_entities

    async def async_set_option(
        self, scope_key: str, option_key: str, value: Any
    ) -> None:
        """Persist a live CONFIG or switch option directly in entry.options without reload."""
        new_options = dict(self.entry.options)
        if scope_key == HOUSE_SCOPE_KEY and option_key in INHERITABLE_KEYS:
            new_options[option_key] = value
        else:
            raw_overrides = new_options.get(CONF_SCOPE_OVERRIDES, {})
            overrides_copy: dict[str, dict[str, Any]] = {
                key: dict(val)
                for key, val in raw_overrides.items()
                if isinstance(val, Mapping)
            }
            scope_map = overrides_copy.setdefault(scope_key, {})
            scope_map[option_key] = value
            new_options[CONF_SCOPE_OVERRIDES] = overrides_copy

        self._internal_option_update = True
        try:
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        finally:
            self._internal_option_update = False

        # Recompute affected scope and any inheriting children
        self._recompute_after_option_change(scope_key, option_key)

    async def async_reset_scope_overrides(self, scope_key: str) -> None:
        """Clear all inheritable local overrides for scope_key so it tracks its parent live."""
        if scope_key == HOUSE_SCOPE_KEY:
            return
        new_options = dict(self.entry.options)
        raw_overrides = new_options.get(CONF_SCOPE_OVERRIDES, {})
        overrides_copy: dict[str, dict[str, Any]] = {
            key: dict(val)
            for key, val in raw_overrides.items()
            if isinstance(val, Mapping)
        }
        scope_map = overrides_copy.get(scope_key)
        if scope_map:
            for key in INHERITABLE_KEYS:
                scope_map.pop(key, None)
            if not scope_map:
                overrides_copy.pop(scope_key, None)
            new_options[CONF_SCOPE_OVERRIDES] = overrides_copy

            self._internal_option_update = True
            try:
                self.hass.config_entries.async_update_entry(
                    self.entry, options=new_options
                )
            finally:
                self._internal_option_update = False

        self._recompute_after_option_change(scope_key, None)

    def _recompute_after_option_change(
        self, changed_scope_key: str, option_key: str | None
    ) -> None:
        """Re-evaluate affected scopes and broadcast entity state updates."""
        affected_keys: list[str] = []
        for scope_key, scope in self.topology.scopes.items():
            if (
                scope_key == changed_scope_key
                or changed_scope_key == HOUSE_SCOPE_KEY
                or scope.parent_scope_key == changed_scope_key
            ):
                affected_keys.append(scope_key)

        for scope_key in affected_keys:
            self._evaluate_dark_for_scope(scope_key, trigger_automation=False)
            if option_key == CONF_PRESENCE_HOLD and not self.is_presence_hold_active(
                scope_key
            ):
                # If presence hold was just released while room is already unoccupied, turn off
                runtime = self.get_runtime_state(scope_key)
                if not runtime.is_occupied:
                    self.hass.async_create_task(
                        self._async_turn_off_scope(scope_key, reason="presence_hold_released")
                    )
            async_dispatcher_send(self.hass, f"{SIGNAL_SCOPE_UPDATED}_{scope_key}")

    def _ensure_hub_device(self) -> None:
        """Ensure the House hub device exists and cache its registry ID for via_device_id."""
        house_scope = self.get_scope(HOUSE_SCOPE_KEY)
        if house_scope is None:
            return
        device_registry = dr.async_get(self.hass)
        hub_device = device_registry.async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={(DOMAIN, f"{self.entry.entry_id}_{HOUSE_SCOPE_KEY}")},
            name=house_scope.name,
            manufacturer="Dynamic Areas",
            model="House",
            entry_type=dr.DeviceEntryType.SERVICE,
        )
        self.hub_device_id = hub_device.id

    def _cancel_registry_debounce(self) -> None:
        """Cancel any pending debounced topology rebuild timer."""
        if self._unsub_registry_debounce is not None:
            self._unsub_registry_debounce()
            self._unsub_registry_debounce = None

    @callback
    def _schedule_topology_rebuild(self) -> None:
        """Coalesce burst registry update events into a single deferred topology rebuild."""
        self._cancel_registry_debounce()
        if self._is_stopping or self.hass.is_stopping:
            return

        @callback
        def _on_registry_debounce_expired(_now: Any) -> None:
            self._unsub_registry_debounce = None
            if self._is_stopping or self.hass.is_stopping:
                return
            self.rebuild_topology(initial=False, force_notify=False)

        self._unsub_registry_debounce = async_call_later(
            self.hass,
            REGISTRY_REBUILD_DEBOUNCE_SECONDS,
            _on_registry_debounce_expired,
        )

    async def async_start(self) -> None:
        """Start topology indexing, state listeners, and lifecycle hooks."""
        self._is_stopping = False
        self._was_sleep_active = self.is_sleep_active()
        self.rebuild_topology(initial=True)
        self._ensure_hub_device()

        # Subscribe to HA registry change events (ignoring our own devices/entities)
        @callback
        def _on_registry_change(event: Event) -> None:
            if self._is_stopping or self._is_pruning_entities:
                return
            if event.event_type == er.EVENT_ENTITY_REGISTRY_UPDATED:
                entity_id = event.data.get("entity_id")
                if isinstance(entity_id, str):
                    reg_entry = er.async_get(self.hass).async_get(entity_id)
                    if reg_entry is not None and getattr(reg_entry, "platform", None) == DOMAIN:
                        return
            elif event.event_type == dr.EVENT_DEVICE_REGISTRY_UPDATED:
                device_id = event.data.get("device_id")
                if isinstance(device_id, str):
                    device = dr.async_get(self.hass).async_get(device_id)
                    if device is not None and any(
                        ident[0] == DOMAIN
                        for ident in (getattr(device, "identifiers", ()) or ())
                    ):
                        return
            self._schedule_topology_rebuild()

        for event_name in (
            ar.EVENT_AREA_REGISTRY_UPDATED,
            fr.EVENT_FLOOR_REGISTRY_UPDATED,
            dr.EVENT_DEVICE_REGISTRY_UPDATED,
            er.EVENT_ENTITY_REGISTRY_UPDATED,
        ):
            self._unsub_registry_listeners.append(
                self.hass.bus.async_listen(event_name, _on_registry_change)
            )

        @callback
        def _on_ha_started(_event: Event) -> None:
            self._unsub_ha_started = None
            if self._is_stopping:
                return
            self.rebuild_topology(initial=False)

        @callback
        def _on_ha_stop(_event: Event) -> None:
            self._unsub_ha_stop = None
            self._is_stopping = True
            self._cancel_registry_debounce()
            for runtime in self.runtime_states.values():
                runtime.cancel_timers()

        if not getattr(self.hass, "is_running", False):
            self._unsub_ha_started = self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, _on_ha_started
            )
        self._unsub_ha_stop = self.hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, _on_ha_stop
        )

    async def async_shutdown(self) -> None:
        """Unsubscribe all listeners and cancel all timers cleanly."""
        self._is_stopping = True
        self._cancel_registry_debounce()
        if self._unsub_state_listener is not None:
            self._unsub_state_listener()
            self._unsub_state_listener = None
        self._tracked_entity_ids = ()
        for unsub in self._unsub_registry_listeners:
            unsub()
        self._unsub_registry_listeners.clear()
        if self._unsub_ha_started is not None:
            unsub_started = self._unsub_ha_started
            self._unsub_ha_started = None
            unsub_started()
        if self._unsub_ha_stop is not None:
            unsub_stop = self._unsub_ha_stop
            self._unsub_ha_stop = None
            unsub_stop()
        for runtime in self.runtime_states.values():
            runtime.cancel_timers()

    def rebuild_topology(
        self, *, initial: bool = False, force_notify: bool = True
    ) -> None:
        """Rebuild House -> Floor -> Zone -> Area topology and refresh tracked listeners."""
        self._cancel_registry_debounce()
        previous_topology = self.topology
        previous_runtime_snapshots = {
            key: runtime.state_snapshot()
            for key, runtime in self.runtime_states.items()
        }

        raw_overrides = self.options.get(CONF_SCOPE_OVERRIDES, {})
        overrides_map = raw_overrides if isinstance(raw_overrides, Mapping) else {}

        scope_excluded: dict[str, frozenset[str]] = {}
        scope_extra_occ: dict[str, tuple[str, ...]] = {}

        zones = self._get_zone_definitions()
        candidate_scope_keys: set[str] = set(overrides_map.keys())
        candidate_scope_keys.update(
            make_scope_key(SCOPE_ZONE, zone.zone_id) for zone in zones
        )
        candidate_scope_keys.update(self._get_area_rule_scope_keys())

        # Resolve per-scope exclusions and extra occupancy authoritatively via subentry + legacy merge
        for scope_key in candidate_scope_keys:
            local = self._get_scope_override_map(scope_key)
            excl = local.get(CONF_EXCLUDED_ENTITIES, ())
            if excl:
                scope_excluded[scope_key] = frozenset(str(e) for e in excl if e)
            extra = local.get(CONF_EXTRA_OCCUPANCY_ENTITIES, ())
            if extra:
                scope_extra_occ[scope_key] = tuple(
                    sorted({str(e) for e in extra if e})
                )

        role_labels = {
            GROUP_ROLE_MAIN: self.options.get(CONF_MAIN_LIGHTS_LABEL) or None,
            GROUP_ROLE_ACCENT: self.options.get(CONF_ACCENT_LIGHTS_LABEL) or None,
            GROUP_ROLE_NIGHT: self.options.get(CONF_NIGHT_LIGHTS_LABEL) or None,
        }

        self.topology = resolve_topology(
            self.hass,
            zones=zones,
            excluded_floors=frozenset(self.options.get(CONF_EXCLUDED_FLOORS, ())),
            excluded_areas=frozenset(self.options.get(CONF_EXCLUDED_AREAS, ())),
            excluded_entities=frozenset(self.options.get(CONF_EXCLUDED_ENTITIES, ())),
            excluded_labels=frozenset(self.options.get(CONF_EXCLUDED_LABELS, ())),
            exclude_hidden=bool(
                self.options.get(CONF_EXCLUDE_HIDDEN, DEFAULT_EXCLUDE_HIDDEN)
            ),
            role_labels=role_labels,
            scope_excluded_entities=scope_excluded,
            scope_extra_occupancy=scope_extra_occ,
            turn_on_only_label=self.options.get(CONF_TURN_ON_ONLY_LABEL) or None,
            keep_on_label=self.options.get(CONF_KEEP_ON_LABEL) or None,
        )

        # Clean up runtime states for removed scopes
        for stale_key in list(self.runtime_states.keys()):
            if stale_key not in self.topology.scopes:
                self.runtime_states[stale_key].cancel_timers()
                self.runtime_states.pop(stale_key, None)

        self._prune_stale_entities()

        # Recompute aggregates, occupancy, and dark state for all scopes
        for scope_key in self.topology.scopes:
            self._recompute_aggregates(scope_key)
            self._recompute_occupancy_initial(scope_key)
            self._evaluate_dark_for_scope(scope_key, trigger_automation=False)

        self._resubscribe_state_listeners()

        if not initial:
            topology_changed = self.topology != previous_topology
            if force_notify or topology_changed:
                for sync_cb in self._platform_sync_callbacks:
                    sync_cb()
                async_dispatcher_send(self.hass, SIGNAL_REGISTRY_REBUILT)

            removed_scope_keys = [
                scope_key
                for scope_key in previous_topology.scopes
                if scope_key not in self.topology.scopes
            ]
            if force_notify:
                scopes_to_notify = list(self.topology.scopes.keys()) + removed_scope_keys
            else:
                scopes_to_notify = [
                    scope_key
                    for scope_key, scope in self.topology.scopes.items()
                    if previous_topology.scopes.get(scope_key) != scope
                    or previous_runtime_snapshots.get(scope_key)
                    != self.get_runtime_state(scope_key).state_snapshot()
                ] + removed_scope_keys

            for scope_key in scopes_to_notify:
                async_dispatcher_send(self.hass, f"{SIGNAL_SCOPE_UPDATED}_{scope_key}")

    def _compute_expected_unique_ids(self) -> set[str]:
        """Compute all currently valid entity unique IDs for this hub entry."""
        prefix = self.entry.entry_id
        expected: set[str] = set()
        include_roles = self.create_role_light_groups

        for scope_key, scope in self.topology.scopes.items():
            # Lights
            for role in scope.light_groups:
                if role != GROUP_ROLE_ALL and not include_roles:
                    continue
                expected.add(f"{prefix}_{scope_key}_light_{role}")

            # Aggregate sensors
            if scope.temperature_entities:
                expected.add(f"{prefix}_{scope_key}_sensor_{AGGREGATE_TEMPERATURE}")
            if scope.humidity_entities:
                expected.add(f"{prefix}_{scope_key}_sensor_{AGGREGATE_HUMIDITY}")
            if scope.illuminance_entities:
                expected.add(f"{prefix}_{scope_key}_sensor_{AGGREGATE_ILLUMINANCE}")

            # Binary sensors
            if scope.occupancy_entities or self.get_turn_on_only_entities(scope_key):
                expected.add(f"{prefix}_{scope_key}_occupied")
            if scope.is_lighting_controller or scope.illuminance_entities:
                expected.add(f"{prefix}_{scope_key}_dark")

            is_controller = scope.is_lighting_controller and bool(scope.light_groups)
            supports_config = scope.scope_type == SCOPE_HOUSE or is_controller

            if is_controller:
                expected.add(f"{prefix}_{scope_key}_auto_lighting")
                expected.add(f"{prefix}_{scope_key}_presence_hold")
                expected.add(f"{prefix}_{scope_key}_config_{CONF_BLOCK_IF_ANY_LIGHT_ON}")
                expected.add(f"{prefix}_{scope_key}_config_{CONF_SCHEDULE_MODE}")
                expected.add(f"{prefix}_{scope_key}_config_{CONF_ACTIVE_AFTER}")
                expected.add(f"{prefix}_{scope_key}_config_{CONF_ACTIVE_BEFORE}")
                if scope_key != HOUSE_SCOPE_KEY:
                    expected.add(f"{prefix}_{scope_key}_reset_to_inherited")

            if supports_config:
                for key in INHERITABLE_NUMBER_KEYS:
                    expected.add(f"{prefix}_{scope_key}_config_{key}")
                for key in INHERITABLE_SELECT_KEYS:
                    expected.add(f"{prefix}_{scope_key}_config_{key}")

        return expected

    def _prune_stale_entities(self) -> None:
        """Remove orphaned Dynamic Areas entities (for example when a Zone claims an Area)."""
        ent_reg = er.async_get(self.hass)
        if not hasattr(ent_reg, "async_remove"):
            return
        expected = self._compute_expected_unique_ids()
        to_remove: list[str] = []
        for reg_entry in _iter_registry_items(ent_reg, "entities"):
            if getattr(reg_entry, "platform", None) != DOMAIN:
                continue
            if getattr(reg_entry, "config_entry_id", None) != self.entry.entry_id:
                continue
            unique_id = getattr(reg_entry, "unique_id", None)
            if isinstance(unique_id, str) and unique_id not in expected:
                to_remove.append(reg_entry.entity_id)

        if not to_remove:
            return
        self._is_pruning_entities = True
        try:
            for entity_id in to_remove:
                ent_reg.async_remove(entity_id)
        finally:
            self._is_pruning_entities = False

    def _collect_tracked_entity_ids(self) -> list[str]:
        """Collect all entity IDs whose state changes affect any scope."""
        tracked: set[str] = {SUN_ENTITY_ID}
        if self.options.get(CONF_SLEEP_ENTITY):
            tracked.add(str(self.options[CONF_SLEEP_ENTITY]))
        if self.options.get(CONF_PAUSE_ENTITY):
            tracked.add(str(self.options[CONF_PAUSE_ENTITY]))

        for scope_key, scope in self.topology.scopes.items():
            for group in scope.light_groups.values():
                tracked.update(group.concrete_lights)
                tracked.update(group.resolved_targets)
            tracked.update(scope.occupancy_entities)
            tracked.update(scope.turn_on_only_entities)
            tracked.update(scope.keep_on_entities)
            tracked.update(scope.temperature_entities)
            tracked.update(scope.humidity_entities)
            tracked.update(scope.illuminance_entities)
            local = self._get_scope_override_map(scope_key)
            if local.get(CONF_PAUSE_ENTITY):
                tracked.add(str(local[CONF_PAUSE_ENTITY]))
            if local.get(CONF_SCHEDULE_ENTITY):
                tracked.add(str(local[CONF_SCHEDULE_ENTITY]))

        return sorted(tracked)

    def _resubscribe_state_listeners(self) -> None:
        """Replace state change listener when the set of tracked entity IDs changes."""
        tracked = self._collect_tracked_entity_ids()
        tracked_tuple = tuple(tracked)
        if self._unsub_state_listener is not None and tracked_tuple == self._tracked_entity_ids:
            return

        if self._unsub_state_listener is not None:
            self._unsub_state_listener()
            self._unsub_state_listener = None

        self._tracked_entity_ids = tracked_tuple
        if not tracked:
            return

        @callback
        def _handle_state_event(event: Event) -> None:
            if self._is_stopping:
                return
            entity_id = event.data.get("entity_id")
            if not isinstance(entity_id, str):
                return
            self._process_state_change(entity_id, event)

        self._unsub_state_listener = async_track_state_change_event(
            self.hass, tracked, _handle_state_event
        )

    def _read_numeric_values(self, entity_ids: tuple[str, ...]) -> list[float]:
        """Parse valid float states from a list of sensor entity IDs."""
        values: list[float] = []
        for entity_id in entity_ids:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
                continue
            try:
                values.append(float(state.state))
            except (TypeError, ValueError):
                continue
        return values

    def _recompute_aggregates(self, scope_key: str) -> None:
        """Recompute temperature, humidity, and illuminance aggregates for scope_key."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return
        runtime = self.get_runtime_state(scope_key)
        if scope.temperature_entities:
            runtime.temperature = compute_numeric_aggregate(
                self._read_numeric_values(scope.temperature_entities),
                self.get_aggregation_method(scope_key, AGGREGATE_TEMPERATURE),
                decimals=1,
            )
        else:
            runtime.temperature = AggregateResult(None, None, None, 0)

        if scope.humidity_entities:
            runtime.humidity = compute_numeric_aggregate(
                self._read_numeric_values(scope.humidity_entities),
                self.get_aggregation_method(scope_key, AGGREGATE_HUMIDITY),
                decimals=1,
            )
        else:
            runtime.humidity = AggregateResult(None, None, None, 0)

        if scope.illuminance_entities:
            runtime.illuminance = compute_numeric_aggregate(
                self._read_numeric_values(scope.illuminance_entities),
                self.get_aggregation_method(scope_key, AGGREGATE_ILLUMINANCE),
                decimals=0,
            )
        else:
            runtime.illuminance = AggregateResult(None, None, None, 0)

    def _is_entity_active(self, entity_id: str) -> bool:
        """Return True if an occupancy or turn-on-only entity is currently active."""
        state = self.hass.states.get(entity_id)
        return state is not None and state.state in ACTIVE_BINARY_STATES

    def _is_keep_on_entity_active(self, entity_id: str) -> bool:
        """Return True if a keep-on entity is currently active using domain-aware rules."""
        state = self.hass.states.get(entity_id)
        if state is None:
            return False
        raw_state = str(state.state or "").lower()
        if raw_state in KEEP_ON_INACTIVE_STATES:
            return False

        domain_name = entity_id.split(".", 1)[0]
        if domain_name == "media_player":
            device_class = str(state.attributes.get("device_class") or "").lower()
            if device_class in KEEP_ON_TV_DEVICE_CLASSES:
                return raw_state in KEEP_ON_TV_ACTIVE_STATES
            return raw_state in KEEP_ON_SPEAKER_ACTIVE_STATES
        if domain_name == "cover":
            return raw_state in {"open", "opening"}
        if domain_name == "vacuum":
            return raw_state in {"cleaning", "returning"}
        if domain_name == "climate":
            return True
        if domain_name == "timer":
            return raw_state == "active"
        if domain_name == "lock":
            return raw_state == "unlocked"
        if domain_name in ("person", "device_tracker"):
            return raw_state == "home"
        return raw_state == STATE_ON

    def _recompute_occupancy_initial(self, scope_key: str) -> None:
        """Evaluate initial hold occupancy and keep-on state without firing automations."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return
        runtime = self.get_runtime_state(scope_key)
        has_hold = any(self._is_entity_active(eid) for eid in scope.occupancy_entities)
        has_keep_on = any(
            self._is_keep_on_entity_active(eid) for eid in scope.keep_on_entities
        )
        runtime.has_hold_occupancy = has_hold
        runtime.has_keep_on = has_keep_on
        if has_hold:
            runtime.is_occupied = True
            if runtime.clear_timer is not None:
                runtime.clear_timer()
                runtime.clear_timer = None
        elif runtime.is_occupied and has_keep_on:
            if runtime.clear_timer is not None:
                runtime.clear_timer()
                runtime.clear_timer = None
        elif runtime.clear_timer is None:
            runtime.is_occupied = False

    def _is_sun_dark(self) -> bool:
        """Return True if sun.sun indicates darkness based on elevation threshold."""
        sun_state = self.hass.states.get(SUN_ENTITY_ID)
        if sun_state is None:
            return False
        elevation = sun_state.attributes.get("elevation")
        threshold = float(
            self.options.get(
                CONF_SUN_ELEVATION_THRESHOLD, DEFAULT_SUN_ELEVATION_THRESHOLD
            )
        )
        if elevation is not None:
            try:
                return float(elevation) <= threshold
            except (TypeError, ValueError):
                pass
        return sun_state.state == "below_horizon"

    def _evaluate_dark_for_scope(
        self, scope_key: str, *, trigger_automation: bool
    ) -> None:
        """Evaluate dark state according to darkness_mode with hysteresis and bright-delay timer."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return
        runtime = self.get_runtime_state(scope_key)
        prev_dark = runtime.is_dark
        darkness_mode = str(self.get_effective_option(scope_key, CONF_DARKNESS_MODE))

        if darkness_mode == DARKNESS_ALWAYS_DARK:
            if runtime.bright_timer is not None:
                runtime.bright_timer()
                runtime.bright_timer = None
            runtime.is_dark = True
            if trigger_automation and prev_dark is not None and prev_dark is not True:
                self._on_dark_transition(scope_key, True)
            return

        if darkness_mode == DARKNESS_FOLLOW_SUN:
            if runtime.bright_timer is not None:
                runtime.bright_timer()
                runtime.bright_timer = None
            next_dark = self._is_sun_dark()
            runtime.is_dark = next_dark
            if trigger_automation and prev_dark is not None and prev_dark != next_dark:
                self._on_dark_transition(scope_key, next_dark)
            return

        if not scope.illuminance_entities:
            if runtime.bright_timer is not None:
                runtime.bright_timer()
                runtime.bright_timer = None
            next_dark = (
                self._is_sun_dark()
                if darkness_mode == DARKNESS_SENSOR_FALLBACK_SUN
                else True
            )
            runtime.is_dark = next_dark
            if trigger_automation and prev_dark is not None and prev_dark != next_dark:
                self._on_dark_transition(scope_key, next_dark)
            return

        lux_value = (
            float(runtime.illuminance.value)
            if runtime.illuminance.value is not None
            else None
        )
        low_threshold = float(
            self.get_effective_option(scope_key, CONF_DARK_THRESHOLD_LOW)
        )
        high_threshold = float(
            self.get_effective_option(scope_key, CONF_DARK_THRESHOLD_HIGH)
        )
        next_dark, should_arm_bright = evaluate_dark_hysteresis(
            current_dark=prev_dark,
            lux_value=lux_value,
            low_threshold=low_threshold,
            high_threshold=high_threshold,
        )

        if should_arm_bright:
            bright_delay = int(
                self.get_effective_option(scope_key, CONF_BRIGHT_DELAY_SECONDS)
            )
            if bright_delay <= 0:
                if runtime.bright_timer is not None:
                    runtime.bright_timer()
                    runtime.bright_timer = None
                runtime.is_dark = False
                if trigger_automation and prev_dark is True:
                    self._on_dark_transition(scope_key, False)
            elif runtime.bright_timer is None:

                @callback
                def _on_bright_timer_expired(_now: Any, sk: str = scope_key) -> None:
                    if self._is_stopping:
                        return
                    rt = self.get_runtime_state(sk)
                    rt.bright_timer = None
                    rt.is_dark = False
                    async_dispatcher_send(self.hass, f"{SIGNAL_SCOPE_UPDATED}_{sk}")
                    self._on_dark_transition(sk, False)

                runtime.bright_timer = async_call_later(
                    self.hass, bright_delay, _on_bright_timer_expired
                )
            return

        # Cancel any pending bright timer since lux dropped below high threshold
        if runtime.bright_timer is not None:
            runtime.bright_timer()
            runtime.bright_timer = None

        runtime.is_dark = next_dark
        if trigger_automation and prev_dark is not None and prev_dark != next_dark:
            self._on_dark_transition(scope_key, next_dark)

    def _on_dark_transition(self, scope_key: str, is_now_dark: bool) -> None:
        """React to dark -> bright or bright -> dark transitions on lighting scopes."""
        scope = self.get_scope(scope_key)
        if scope is None or not scope.is_lighting_controller:
            return
        runtime = self.get_runtime_state(scope_key)
        if is_now_dark and runtime.is_occupied:
            self.hass.async_create_task(
                self._async_turn_on_scope(scope_key, reason="became_dark_while_occupied")
            )
        elif not is_now_dark and runtime.is_occupied:
            self.hass.async_create_task(
                self._async_turn_off_scope(scope_key, reason="became_bright")
            )

    def _process_state_change(self, entity_id: str, event: Event) -> None:
        """Route a tracked entity state change to affected scopes."""
        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")
        new_val = new_state.state if new_state is not None else None
        old_val = old_state.state if old_state is not None else None

        # 1. Global sleep mode crossover check
        sleep_entity = self.options.get(CONF_SLEEP_ENTITY)
        if sleep_entity and entity_id == str(sleep_entity):
            is_now_sleep = self.is_sleep_active()
            if is_now_sleep != self._was_sleep_active:
                self._was_sleep_active = is_now_sleep
                if bool(self.options.get(CONF_SLEEP_CROSSOVER, DEFAULT_SLEEP_CROSSOVER)):
                    self.hass.async_create_task(
                        self._async_handle_sleep_crossover(is_now_sleep)
                    )

        # 2. Per-scope updates
        updated_scopes: set[str] = set()
        for scope_key, scope in self.topology.scopes.items():
            did_update = False

            # Aggregates
            if (
                entity_id in scope.temperature_entities
                or entity_id in scope.humidity_entities
                or entity_id in scope.illuminance_entities
            ):
                self._recompute_aggregates(scope_key)
                did_update = True
                if entity_id in scope.illuminance_entities:
                    self._evaluate_dark_for_scope(scope_key, trigger_automation=True)

            # Sun updates for dark sensor (follow_sun or sensor_fallback_sun without lux sensor)
            if entity_id == SUN_ENTITY_ID:
                darkness_mode = str(
                    self.get_effective_option(scope_key, CONF_DARKNESS_MODE)
                )
                if darkness_mode == DARKNESS_FOLLOW_SUN or (
                    darkness_mode == DARKNESS_SENSOR_FALLBACK_SUN
                    and not scope.illuminance_entities
                ):
                    self._evaluate_dark_for_scope(scope_key, trigger_automation=True)
                    did_update = True

            # Hold occupancy sensors
            if entity_id in scope.occupancy_entities:
                self._handle_occupancy_change(scope_key)
                did_update = True

            # Turn-on-only triggers (edge transition to active)
            if (
                entity_id in scope.turn_on_only_entities
                and new_val in ACTIVE_BINARY_STATES
                and old_val not in ACTIVE_BINARY_STATES
            ):
                self._handle_turn_on_only_trigger(scope_key)
                did_update = True

            # Keep-on entities (hold active occupancy without triggering turn-on)
            if entity_id in scope.keep_on_entities:
                self._handle_keep_on_change(scope_key)
                did_update = True

            # Member light state changed (update smart group state + optional auto-reset hold)
            all_group = scope.light_groups.get(GROUP_ROLE_ALL)
            if all_group is not None and (
                entity_id in all_group.concrete_lights
                or entity_id in all_group.resolved_targets
            ):
                did_update = True
                if (
                    scope.is_lighting_controller
                    and new_val == STATE_OFF
                    and self.is_presence_hold_active(scope_key)
                    and bool(
                        self.options.get(
                            CONF_AUTO_RESET_PRESENCE_HOLD,
                            DEFAULT_AUTO_RESET_PRESENCE_HOLD,
                        )
                    )
                ):
                    if not get_active_light_targets(self.hass, all_group):
                        self.hass.async_create_task(
                            self.async_set_option(scope_key, CONF_PRESENCE_HOLD, False)
                        )

            if did_update:
                updated_scopes.add(scope_key)

        for scope_key in updated_scopes:
            async_dispatcher_send(self.hass, f"{SIGNAL_SCOPE_UPDATED}_{scope_key}")

    def _schedule_clear_timer(self, scope_key: str) -> None:
        """Arm or re-arm the clear delay timer for scope_key."""
        runtime = self.get_runtime_state(scope_key)
        if runtime.clear_timer is not None:
            runtime.clear_timer()
            runtime.clear_timer = None

        clear_delay = int(self.get_effective_option(scope_key, CONF_CLEAR_DELAY_SECONDS))
        if clear_delay <= 0:
            runtime.is_occupied = False
            scope = self.get_scope(scope_key)
            if scope is not None and scope.is_lighting_controller:
                self.hass.async_create_task(
                    self._async_turn_off_scope(scope_key, reason="vacancy_clear")
                )
            return

        @callback
        def _on_clear_expired(_now: Any, sk: str = scope_key) -> None:
            if self._is_stopping:
                return
            rt = self.get_runtime_state(sk)
            rt.clear_timer = None
            if rt.has_hold_occupancy or rt.has_keep_on:
                return
            rt.is_occupied = False
            async_dispatcher_send(self.hass, f"{SIGNAL_SCOPE_UPDATED}_{sk}")
            sc = self.get_scope(sk)
            if sc is not None and sc.is_lighting_controller:
                self.hass.async_create_task(
                    self._async_turn_off_scope(sk, reason="vacancy_clear")
                )

        runtime.clear_timer = async_call_later(
            self.hass, clear_delay, _on_clear_expired
        )

    def _handle_occupancy_change(self, scope_key: str) -> None:
        """Handle continuous occupancy sensor state updates for scope_key."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return
        runtime = self.get_runtime_state(scope_key)
        has_hold = any(self._is_entity_active(eid) for eid in scope.occupancy_entities)
        runtime.has_hold_occupancy = has_hold

        if has_hold:
            if runtime.clear_timer is not None:
                runtime.clear_timer()
                runtime.clear_timer = None
            was_occupied = runtime.is_occupied
            runtime.is_occupied = True
            if scope.is_lighting_controller and not was_occupied:
                self.hass.async_create_task(
                    self._async_turn_on_scope(scope_key, reason="occupancy_detected")
                )
        elif runtime.is_occupied and not runtime.has_keep_on:
            self._schedule_clear_timer(scope_key)

    def _handle_keep_on_change(self, scope_key: str) -> None:
        """Handle keep-on entity updates: hold an occupied scope without triggering turn-on."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return
        runtime = self.get_runtime_state(scope_key)
        has_keep_on = any(
            self._is_keep_on_entity_active(eid) for eid in scope.keep_on_entities
        )
        runtime.has_keep_on = has_keep_on

        if has_keep_on:
            if runtime.clear_timer is not None:
                runtime.clear_timer()
                runtime.clear_timer = None
        elif runtime.is_occupied and not runtime.has_hold_occupancy:
            self._schedule_clear_timer(scope_key)

    def _handle_turn_on_only_trigger(self, scope_key: str) -> None:
        """Handle a turn-on-only edge trigger (for example a door opening)."""
        scope = self.get_scope(scope_key)
        if scope is None:
            return
        runtime = self.get_runtime_state(scope_key)
        runtime.is_occupied = True
        if not runtime.has_hold_occupancy and not runtime.has_keep_on:
            self._schedule_clear_timer(scope_key)
        if scope.is_lighting_controller:
            self.hass.async_create_task(
                self._async_turn_on_scope(scope_key, reason="turn_on_only_trigger")
            )

    def _resolve_turn_on_role(self, scope_key: str, *, is_sleep: bool) -> str | None:
        """Resolve which light group role should turn on for the current mode."""
        if not is_sleep:
            return GROUP_ROLE_MAIN

        sleep_behavior = str(
            self.get_effective_option(scope_key, CONF_SLEEP_BEHAVIOR)
            or DEFAULT_SLEEP_BEHAVIOR
        )
        if sleep_behavior == SLEEP_BEHAVIOR_DISABLED:
            return None
        if sleep_behavior == SLEEP_BEHAVIOR_ALL_LIGHTS:
            return GROUP_ROLE_ALL
        # night_lights_only
        scope = self.get_scope(scope_key)
        if scope is None or GROUP_ROLE_NIGHT not in scope.light_groups:
            return None
        return GROUP_ROLE_NIGHT

    def _build_turn_on_payload(
        self, entity_ids: list[str], *, is_sleep: bool
    ) -> dict[str, Any]:
        """Build light.turn_on payload: bare by default, or optional standalone fallback."""
        payload: dict[str, Any] = {"entity_id": entity_ids}
        if bool(
            self.options.get(
                CONF_FALLBACK_LIGHTING_ENABLED, DEFAULT_FALLBACK_LIGHTING_ENABLED
            )
        ):
            if is_sleep:
                payload["brightness_pct"] = int(
                    self.options.get(
                        CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                        DEFAULT_FALLBACK_SLEEP_BRIGHTNESS_PCT,
                    )
                )
                payload["color_temp_kelvin"] = int(
                    self.options.get(
                        CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                        DEFAULT_FALLBACK_SLEEP_COLOR_TEMP_KELVIN,
                    )
                )
            else:
                payload["brightness_pct"] = int(
                    self.options.get(
                        CONF_FALLBACK_BRIGHTNESS_PCT, DEFAULT_FALLBACK_BRIGHTNESS_PCT
                    )
                )
                payload["color_temp_kelvin"] = int(
                    self.options.get(
                        CONF_FALLBACK_COLOR_TEMP_KELVIN,
                        DEFAULT_FALLBACK_COLOR_TEMP_KELVIN,
                    )
                )
        return payload

    async def _async_turn_on_scope(self, scope_key: str, *, reason: str) -> None:
        """Evaluate prerequisites and turn on the appropriate smart light targets."""
        if self._is_stopping or self.hass.is_stopping:
            return
        scope = self.get_scope(scope_key)
        if scope is None or not scope.is_lighting_controller:
            return
        if not self.is_auto_lighting_enabled(scope_key):
            return
        if self.is_scope_paused(scope_key):
            return
        if not self.is_within_active_schedule(scope_key):
            return

        runtime = self.get_runtime_state(scope_key)
        if not runtime.is_dark:
            return

        local = self._get_scope_override_map(scope_key)
        if bool(local.get(CONF_BLOCK_IF_ANY_LIGHT_ON, False)):
            all_group = scope.light_groups.get(GROUP_ROLE_ALL)
            if all_group is not None and get_active_light_targets(self.hass, all_group):
                runtime.last_auto_action = f"blocked_light_already_on ({reason})"
                return

        is_sleep = self.is_sleep_active()
        role = self._resolve_turn_on_role(scope_key, is_sleep=is_sleep)
        if role is None:
            return
        target_group = select_role_group(scope.light_groups, role)
        if target_group is None or not target_group.resolved_targets:
            return

        targets = list(target_group.resolved_targets)
        payload = self._build_turn_on_payload(targets, is_sleep=is_sleep)
        runtime.last_auto_action = f"turn_on:{role} ({reason})"
        await self.hass.services.async_call("light", "turn_on", payload, blocking=True)

    async def _async_turn_off_scope(self, scope_key: str, *, reason: str) -> None:
        """Turn off active lights in scope according to turn_off_scope policy."""
        if self._is_stopping or self.hass.is_stopping:
            return
        scope = self.get_scope(scope_key)
        if scope is None or not scope.is_lighting_controller:
            return
        if not self.is_auto_lighting_enabled(scope_key):
            return
        if self.is_presence_hold_active(scope_key):
            return
        if self.is_scope_paused(scope_key):
            return

        turn_off_scope = str(self.get_effective_option(scope_key, CONF_TURN_OFF_SCOPE))
        active_targets: list[str] = []
        seen: set[str] = set()

        if turn_off_scope == TURN_OFF_AUTOMATION_LIGHTS:
            candidate_groups: list[LightGroupTargets] = []
            main_grp = select_role_group(scope.light_groups, GROUP_ROLE_MAIN)
            if main_grp is not None:
                candidate_groups.append(main_grp)
            night_grp = scope.light_groups.get(GROUP_ROLE_NIGHT)
            if night_grp is not None:
                candidate_groups.append(night_grp)
            for grp in candidate_groups:
                for target_id in get_active_light_targets(self.hass, grp):
                    if target_id not in seen:
                        seen.add(target_id)
                        active_targets.append(target_id)
        else:
            all_grp = scope.light_groups.get(GROUP_ROLE_ALL)
            if all_grp is not None:
                active_targets = get_active_light_targets(self.hass, all_grp)

        if not active_targets:
            return

        runtime = self.get_runtime_state(scope_key)
        runtime.last_auto_action = f"turn_off:{turn_off_scope} ({reason})"
        await self.hass.services.async_call(
            "light", "turn_off", {"entity_id": active_targets}, blocking=True
        )

    async def _async_handle_sleep_crossover(self, is_now_sleep: bool) -> None:
        """Smoothly transition occupied rooms between main_lights and night_lights on sleep change."""
        if self._is_stopping or self.hass.is_stopping:
            return
        for scope_key, scope in self.topology.scopes.items():
            if not scope.is_lighting_controller:
                continue
            if not self.is_auto_lighting_enabled(scope_key):
                continue
            if self.is_presence_hold_active(scope_key) or self.is_scope_paused(scope_key):
                continue
            runtime = self.get_runtime_state(scope_key)
            if not runtime.is_occupied or not runtime.is_dark:
                continue

            all_group = scope.light_groups.get(GROUP_ROLE_ALL)
            if all_group is None or not get_active_light_targets(self.hass, all_group):
                continue

            new_role = self._resolve_turn_on_role(scope_key, is_sleep=is_now_sleep)
            old_role = self._resolve_turn_on_role(scope_key, is_sleep=not is_now_sleep)
            if new_role == old_role:
                continue

            new_group = (
                select_role_group(scope.light_groups, new_role)
                if new_role is not None
                else None
            )
            old_group = (
                select_role_group(scope.light_groups, old_role)
                if old_role is not None
                else None
            )

            new_concrete = set(new_group.concrete_lights) if new_group is not None else set()
            # 1. Turn on new target role first so room never goes dark mid-transition
            if new_group is not None and new_group.resolved_targets:
                payload = self._build_turn_on_payload(
                    list(new_group.resolved_targets), is_sleep=is_now_sleep
                )
                await self.hass.services.async_call(
                    "light", "turn_on", payload, blocking=True
                )

            # 2. Turn off active lights from the old role that are not part of the new role
            if old_group is not None:
                old_active = [
                    eid
                    for eid in get_active_light_targets(self.hass, old_group)
                    if eid not in new_concrete
                ]
                if old_active:
                    await self.hass.services.async_call(
                        "light", "turn_off", {"entity_id": old_active}, blocking=True
                    )
            runtime.last_auto_action = f"sleep_crossover:{'night' if is_now_sleep else 'day'}"

    def get_diagnostics(self) -> dict[str, Any]:
        """Return diagnostic snapshot of hub configuration, scopes, and runtime state."""
        scopes_diag: dict[str, Any] = {}
        for scope_key, scope in self.topology.scopes.items():
            runtime = self.get_runtime_state(scope_key)
            scopes_diag[scope_key] = {
                "scope_type": scope.scope_type,
                "name": scope.name,
                "parent_scope_key": scope.parent_scope_key,
                "claimed_by_zone_key": scope.claimed_by_zone_key,
                "is_lighting_controller": scope.is_lighting_controller,
                "member_area_ids": list(scope.member_area_ids),
                "light_groups": {
                    role: {
                        "resolved_targets": list(group.resolved_targets),
                        "concrete_count": len(group.concrete_lights),
                        "hardware_groups": sorted(group.hardware_groups),
                    }
                    for role, group in scope.light_groups.items()
                },
                "occupancy_entities": list(scope.occupancy_entities),
                "turn_on_only_entities": list(self.get_turn_on_only_entities(scope_key)),
                "keep_on_entities": list(self.get_keep_on_entities(scope_key)),
                "temperature_entities": list(scope.temperature_entities),
                "humidity_entities": list(scope.humidity_entities),
                "illuminance_entities": list(scope.illuminance_entities),
                "runtime": {
                    "is_occupied": runtime.is_occupied,
                    "has_hold_occupancy": runtime.has_hold_occupancy,
                    "has_keep_on": runtime.has_keep_on,
                    "is_dark": runtime.is_dark,
                    "auto_lighting_enabled": self.is_auto_lighting_enabled(scope_key),
                    "presence_hold": self.is_presence_hold_active(scope_key),
                    "last_auto_action": runtime.last_auto_action,
                },
            }
        return {
            "options": dict(self.options),
            "is_sleep_active": self.is_sleep_active(),
            "area_to_zone_key": dict(self.topology.area_to_zone_key),
            "scopes": scopes_diag,
        }
