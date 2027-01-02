"""Lightweight Home Assistant stubs for offline Dynamic Areas unit testing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import sys
import types
from typing import Any

_STUB_NOW: datetime = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def set_stub_now(value: datetime) -> None:
    """Set deterministic clock time used by dt_util.now()."""
    global _STUB_NOW
    _STUB_NOW = value


class StubServiceValidationError(Exception):
    """Stub for Home Assistant ServiceValidationError."""

    def __init__(
        self,
        message: str = "",
        *,
        translation_domain: str | None = None,
        translation_key: str | None = None,
        translation_placeholders: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message or translation_key or "validation_error")
        self.translation_domain = translation_domain
        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders or {}


@dataclass
class StubState:
    entity_id: str
    state: str
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class StubEvent:
    event_type: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class StubServiceCall:
    hass: Any
    domain: str
    service: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class StubFloorEntry:
    floor_id: str
    name: str
    level: int | None = None
    icon: str | None = None


@dataclass
class StubLabelEntry:
    label_id: str
    name: str
    icon: str | None = None


@dataclass
class StubAreaEntry:
    id: str
    name: str
    floor_id: str | None = None
    icon: str | None = None
    labels: set[str] = field(default_factory=set)


@dataclass
class StubDeviceEntry:
    id: str
    area_id: str | None = None
    parent_device_id: str | None = None
    labels: set[str] = field(default_factory=set)
    disabled_by: str | None = None
    model: str | None = None
    identifiers: set[tuple[str, str]] = field(default_factory=set)


@dataclass
class StubEntityEntry:
    entity_id: str
    area_id: str | None = None
    device_id: str | None = None
    labels: set[str] = field(default_factory=set)
    hidden_by: str | None = None
    disabled_by: str | None = None
    platform: str | None = None
    entity_category: str | None = None
    device_class: str | None = None
    original_device_class: str | None = None
    unique_id: str | None = None
    config_entry_id: str | None = None


@dataclass
class StubConfigSubentry:
    subentry_id: str
    subentry_type: str
    title: str
    data: dict[str, Any] = field(default_factory=dict)
    unique_id: str | None = None


class StubConfigEntry:
    def __init__(
        self,
        *,
        entry_id: str = "hub_entry_1",
        title: str = "Dynamic Areas",
        data: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
        subentries: dict[str, StubConfigSubentry] | None = None,
        version: int = 1,
    ) -> None:
        self.entry_id = entry_id
        self.title = title
        self.data = dict(data or {})
        self.options = dict(options or {})
        self.subentries = dict(subentries or {})
        self.version = version
        self.runtime_data: Any = None
        self._update_listeners: list[Callable[..., Any]] = []
        self._on_unload: list[Callable[[], None]] = []

    def add_update_listener(self, listener: Callable[..., Any]) -> Callable[[], None]:
        self._update_listeners.append(listener)

        def _unsub() -> None:
            if listener in self._update_listeners:
                self._update_listeners.remove(listener)

        return _unsub

    def async_on_unload(self, callback_fn: Callable[[], None]) -> None:
        self._on_unload.append(callback_fn)


class StubFloorRegistry:
    def __init__(self) -> None:
        self.floors: dict[str, StubFloorEntry] = {}

    def add(self, entry: StubFloorEntry) -> None:
        self.floors[entry.floor_id] = entry

    def async_list_floors(self) -> list[StubFloorEntry]:
        return list(self.floors.values())


class StubAreaRegistry:
    def __init__(self) -> None:
        self.areas: dict[str, StubAreaEntry] = {}

    def add(self, entry: StubAreaEntry) -> None:
        self.areas[entry.id] = entry

    def async_get_area(self, area_id: str) -> StubAreaEntry | None:
        return self.areas.get(area_id)

    def async_list_areas(self) -> list[StubAreaEntry]:
        return list(self.areas.values())


class StubLabelRegistry:
    def __init__(self) -> None:
        self.labels: dict[str, StubLabelEntry] = {}

    def add(self, entry: StubLabelEntry) -> None:
        self.labels[entry.label_id] = entry

    def async_list_labels(self) -> list[StubLabelEntry]:
        return list(self.labels.values())


class _NonMappingDeviceView:
    """Mimic HA 2026.12 _DeprecatedDeviceRegistryItemsView (iterable, not a Mapping)."""

    def __init__(self, store: dict[str, StubDeviceEntry]) -> None:
        self._store = store

    def __iter__(self) -> Any:
        return iter(self._store.values())

    def __len__(self) -> int:
        return len(self._store)


class StubDeviceRegistry:
    def __init__(self) -> None:
        self._devices: dict[str, StubDeviceEntry] = {}
        self.devices = _NonMappingDeviceView(self._devices)

    def add(self, entry: StubDeviceEntry) -> None:
        self._devices[entry.id] = entry

    def async_get(self, device_id: str) -> StubDeviceEntry | None:
        return self._devices.get(device_id)

    def async_get_or_create(
        self,
        *,
        config_entry_id: str,
        identifiers: set[tuple[str, str]] | None = None,
        name: str | None = None,
        manufacturer: str | None = None,
        model: str | None = None,
        entry_type: Any = None,
        via_device_id: str | None = None,
        **_kwargs: Any,
    ) -> StubDeviceEntry:
        ident_set = set(identifiers or ())
        for existing in self._devices.values():
            if existing.identifiers & ident_set:
                return existing
        new_id = f"device_{len(self._devices) + 1}"
        entry = StubDeviceEntry(
            id=new_id,
            model=model,
            identifiers=ident_set,
        )
        self._devices[new_id] = entry
        return entry


class StubEntityRegistry:
    def __init__(self) -> None:
        self.entities: dict[str, StubEntityEntry] = {}

    def add(self, entry: StubEntityEntry) -> None:
        self.entities[entry.entity_id] = entry

    def async_get(self, entity_id: str) -> StubEntityEntry | None:
        return self.entities.get(entity_id)

    def async_remove(self, entity_id: str) -> None:
        self.entities.pop(entity_id, None)


class StubBus:
    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable[[StubEvent], Any]]] = {}

    def async_listen(
        self, event_type: str, listener: Callable[[StubEvent], Any]
    ) -> Callable[[], None]:
        self._listeners.setdefault(event_type, []).append(listener)

        def _unsub() -> None:
            lst = self._listeners.get(event_type, [])
            if listener in lst:
                lst.remove(listener)

        return _unsub

    def async_listen_once(
        self, event_type: str, listener: Callable[[StubEvent], Any]
    ) -> Callable[[], None]:
        def _wrapper(event: StubEvent) -> Any:
            _unsub()
            return listener(event)

        _unsub = self.async_listen(event_type, _wrapper)
        return _unsub

    def async_fire(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        event = StubEvent(event_type, dict(data or {}))
        for listener in list(self._listeners.get(event_type, [])):
            listener(event)


class StubStateMachine:
    def __init__(self, bus: StubBus) -> None:
        self._states: dict[str, StubState] = {}
        self._bus = bus

    def get(self, entity_id: str) -> StubState | None:
        return self._states.get(entity_id)

    def async_all(self, domain: str | None = None) -> list[StubState]:
        if domain is None:
            return list(self._states.values())
        prefix = f"{domain}."
        return [st for eid, st in self._states.items() if eid.startswith(prefix)]

    def async_set(
        self,
        entity_id: str,
        state: str,
        attributes: dict[str, Any] | None = None,
        *,
        fire_event: bool = True,
    ) -> None:
        old_state = self._states.get(entity_id)
        new_state = StubState(entity_id, state, dict(attributes or {}))
        self._states[entity_id] = new_state
        if fire_event:
            self._bus.async_fire(
                "state_changed",
                {
                    "entity_id": entity_id,
                    "old_state": old_state,
                    "new_state": new_state,
                },
            )


class StubServices:
    def __init__(self, hass: Any) -> None:
        self._hass = hass
        self._services: dict[str, dict[str, tuple[Callable[..., Any], Any]]] = {}
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def has_service(self, domain: str, service: str) -> bool:
        return service in self._services.get(domain, {})

    def async_register(
        self,
        domain: str,
        service: str,
        handler: Callable[..., Any],
        schema: Any = None,
    ) -> None:
        self._services.setdefault(domain, {})[service] = (handler, schema)

    async def async_call(
        self,
        domain: str,
        service: str,
        service_data: dict[str, Any] | None = None,
        *,
        blocking: bool = False,
    ) -> None:
        data = dict(service_data or {})
        self.calls.append((domain, service, data))
        entry = self._services.get(domain, {}).get(service)
        if entry is not None:
            handler, schema = entry
            if schema is not None:
                data = schema(data)
            call = StubServiceCall(self._hass, domain, service, data)
            res = handler(call)
            if hasattr(res, "__await__"):
                await res


class StubConfigEntries:
    def __init__(self, hass: Any) -> None:
        self._hass = hass
        self._entries: dict[str, StubConfigEntry] = {}
        self.reloaded_entry_ids: list[str] = []

    def add(self, entry: StubConfigEntry) -> None:
        self._entries[entry.entry_id] = entry

    def async_entries(self, domain: str | None = None) -> list[StubConfigEntry]:
        return list(self._entries.values())

    def async_update_entry(
        self,
        entry: StubConfigEntry,
        *,
        data: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
        title: str | None = None,
    ) -> None:
        if data is not None:
            entry.data = dict(data)
        if options is not None:
            entry.options = dict(options)
        if title is not None:
            entry.title = title

    async def async_reload(self, entry_id: str) -> bool:
        self.reloaded_entry_ids.append(entry_id)
        return True

    async def async_forward_entry_setups(
        self, entry: StubConfigEntry, platforms: Any
    ) -> None:
        return None

    async def async_unload_platforms(
        self, entry: StubConfigEntry, platforms: Any
    ) -> bool:
        return True


class StubHomeAssistant:
    """Minimal Home Assistant runtime stub for async unit tests."""

    def __init__(self) -> None:
        self.bus = StubBus()
        self.states = StubStateMachine(self.bus)
        self.services = StubServices(self)
        self.config_entries = StubConfigEntries(self)
        self.floor_registry = StubFloorRegistry()
        self.label_registry = StubLabelRegistry()
        self.area_registry = StubAreaRegistry()
        self.device_registry = StubDeviceRegistry()
        self.entity_registry = StubEntityRegistry()
        self.is_stopping = False
        self.scheduled_callbacks: list[list[Any]] = []
        self.dispatcher_signals: dict[str, list[Callable[..., Any]]] = {}
        self.created_tasks: list[Any] = []

    def async_create_task(self, coro: Any) -> Any:
        import asyncio

        task = asyncio.create_task(coro)
        self.created_tasks.append(task)
        return task


def install_ha_stubs() -> None:
    """Install lightweight Home Assistant stub modules into sys.modules."""
    if "homeassistant.const" in sys.modules:
        return

    def _mk(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        sys.modules[name] = mod
        return mod

    ha = _mk("homeassistant")
    const = _mk("homeassistant.const")
    core = _mk("homeassistant.core")
    exceptions = _mk("homeassistant.exceptions")
    config_entries = _mk("homeassistant.config_entries")
    helpers = _mk("homeassistant.helpers")
    ar = _mk("homeassistant.helpers.area_registry")
    dr = _mk("homeassistant.helpers.device_registry")
    data_entry_flow = _mk("homeassistant.data_entry_flow")
    er = _mk("homeassistant.helpers.entity_registry")
    fr = _mk("homeassistant.helpers.floor_registry")
    lr = _mk("homeassistant.helpers.label_registry")
    cv = _mk("homeassistant.helpers.config_validation")
    dispatcher = _mk("homeassistant.helpers.dispatcher")
    entity_mod = _mk("homeassistant.helpers.entity")
    entity_platform = _mk("homeassistant.helpers.entity_platform")
    event_mod = _mk("homeassistant.helpers.event")
    selector = _mk("homeassistant.helpers.selector")
    typing_mod = _mk("homeassistant.helpers.typing")
    util = _mk("homeassistant.util")
    dt_mod = _mk("homeassistant.util.dt")
    components = _mk("homeassistant.components")
    light_mod = _mk("homeassistant.components.light")
    sensor_mod = _mk("homeassistant.components.sensor")
    binary_sensor_mod = _mk("homeassistant.components.binary_sensor")
    switch_mod = _mk("homeassistant.components.switch")
    number_mod = _mk("homeassistant.components.number")
    select_mod = _mk("homeassistant.components.select")
    time_mod = _mk("homeassistant.components.time")
    button_mod = _mk("homeassistant.components.button")

    # Also stub voluptuous if not installed in local python
    if "voluptuous" not in sys.modules:
        vol = _mk("voluptuous")

        class _Marker:
            def __init__(self, key: Any, default: Any = None, description: Any = None) -> None:
                self.schema = key
                self.default = default
                self.description = description

        class _Schema:
            def __init__(self, schema: Any) -> None:
                self.schema = schema

            def __call__(self, data: Any) -> Any:
                return data

        vol.Schema = _Schema
        vol.Optional = _Marker
        vol.Required = _Marker
        vol.All = lambda *args: args[0]
        vol.Coerce = lambda t: t
        vol.Range = lambda **kwargs: (lambda v: v)

    # homeassistant.const
    class EntityCategory:
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    class Platform:
        LIGHT = "light"
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"
        SWITCH = "switch"
        NUMBER = "number"
        SELECT = "select"
        TIME = "time"
        BUTTON = "button"

    class UnitOfTemperature:
        CELSIUS = "°C"

    class UnitOfTime:
        SECONDS = "s"

    const.EntityCategory = EntityCategory
    const.Platform = Platform
    const.UnitOfTemperature = UnitOfTemperature
    const.UnitOfTime = UnitOfTime
    const.LIGHT_LUX = "lx"
    const.PERCENTAGE = "%"
    const.STATE_ON = "on"
    const.STATE_OFF = "off"
    const.STATE_PLAYING = "playing"
    const.STATE_UNKNOWN = "unknown"
    const.STATE_UNAVAILABLE = "unavailable"
    const.EVENT_HOMEASSISTANT_STARTED = "homeassistant_started"
    const.EVENT_HOMEASSISTANT_STOP = "homeassistant_stop"

    # homeassistant.core
    core.HomeAssistant = StubHomeAssistant
    core.Event = StubEvent
    core.ServiceCall = StubServiceCall
    core.CALLBACK_TYPE = Callable[[], None]
    core.callback = lambda fn: fn

    # homeassistant.data_entry_flow
    class _Section:
        def __init__(self, schema: Any, options: dict[str, Any] | None = None) -> None:
            self.schema = schema
            self.options = options or {}

    data_entry_flow.section = _Section

    # homeassistant.exceptions
    exceptions.ServiceValidationError = StubServiceValidationError
    exceptions.HomeAssistantError = Exception

    # homeassistant.config_entries
    class _FlowBase:
        def __init__(self) -> None:
            self.hass: Any = None
            self._unique_id: str | None = None
            self._configured_ids: set[str] = set()
            self._reconfigure_entry: StubConfigEntry | None = None

        async def async_set_unique_id(self, unique_id: str) -> None:
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            if self._unique_id in self._configured_ids:
                raise _AbortFlow("already_configured")

        def _get_reconfigure_entry(self) -> StubConfigEntry:
            assert self._reconfigure_entry is not None
            return self._reconfigure_entry

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any = None,
            errors: dict[str, str] | None = None,
            description_placeholders: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
                "description_placeholders": description_placeholders or {},
            }

        def async_show_menu(
            self, *, step_id: str, menu_options: list[str]
        ) -> dict[str, Any]:
            return {"type": "menu", "step_id": step_id, "menu_options": menu_options}

        def async_create_entry(
            self,
            *,
            title: str = "",
            data: dict[str, Any] | None = None,
            options: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "create_entry",
                "title": title,
                "data": data or {},
                "options": options or {},
            }

        def async_abort(self, *, reason: str) -> dict[str, Any]:
            return {"type": "abort", "reason": reason}

        def async_update_reload_and_abort(
            self,
            entry: StubConfigEntry,
            *,
            options: dict[str, Any] | None = None,
            data: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            if options is not None:
                entry.options = dict(options)
            if data is not None:
                entry.data = dict(data)
            return {"type": "abort", "reason": "reconfigure_successful"}

    class _AbortFlow(Exception):
        def __init__(self, reason: str) -> None:
            super().__init__(reason)
            self.reason = reason

    class ConfigFlow(_FlowBase):
        def __init_subclass__(cls, **kwargs: Any) -> None:
            super().__init_subclass__()

    class OptionsFlow(_FlowBase):
        config_entry: StubConfigEntry

    class ConfigSubentryFlow(_FlowBase):
        _parent_entry: StubConfigEntry
        _reconfigure_subentry: StubConfigSubentry

        def _get_entry(self) -> StubConfigEntry:
            return self._parent_entry

        def _get_reconfigure_subentry(self) -> StubConfigSubentry:
            return self._reconfigure_subentry

        def async_update_and_abort(
            self,
            entry: StubConfigEntry,
            subentry: StubConfigSubentry,
            *,
            title: str | None = None,
            data: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            if title is not None:
                subentry.title = title
            if data is not None:
                subentry.data = dict(data)
            return {"type": "abort", "reason": "reconfigure_successful"}

    config_entries.ConfigEntry = StubConfigEntry
    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    config_entries.ConfigSubentryFlow = ConfigSubentryFlow
    config_entries.ConfigFlowResult = dict
    config_entries.SubentryFlowResult = dict
    config_entries.AbortFlow = _AbortFlow

    # Registries
    ar.EVENT_AREA_REGISTRY_UPDATED = "area_registry_updated"
    ar.async_get = lambda hass: hass.area_registry
    fr.EVENT_FLOOR_REGISTRY_UPDATED = "floor_registry_updated"
    fr.async_get = lambda hass: hass.floor_registry
    lr.EVENT_LABEL_REGISTRY_UPDATED = "label_registry_updated"
    lr.async_get = lambda hass: hass.label_registry
    dr.EVENT_DEVICE_REGISTRY_UPDATED = "device_registry_updated"
    dr.async_get = lambda hass: hass.device_registry
    dr.DeviceEntry = StubDeviceEntry

    class DeviceEntryType:
        SERVICE = "service"

    class DeviceInfo(dict):
        pass

    dr.DeviceEntryType = DeviceEntryType
    dr.DeviceInfo = DeviceInfo
    er.EVENT_ENTITY_REGISTRY_UPDATED = "entity_registry_updated"
    er.async_get = lambda hass: hass.entity_registry

    # Config validation
    cv.string = str
    cv.boolean = bool

    # Dispatcher
    def _dispatcher_connect(
        hass: StubHomeAssistant, signal: str, target: Callable[..., Any]
    ) -> Callable[[], None]:
        hass.dispatcher_signals.setdefault(signal, []).append(target)

        def _unsub() -> None:
            lst = hass.dispatcher_signals.get(signal, [])
            if target in lst:
                lst.remove(target)

        return _unsub

    def _dispatcher_send(hass: StubHomeAssistant, signal: str, *args: Any) -> None:
        for fn in list(hass.dispatcher_signals.get(signal, [])):
            fn(*args)

    dispatcher.async_dispatcher_connect = _dispatcher_connect
    dispatcher.async_dispatcher_send = _dispatcher_send

    # Events & timers
    def _track_state_change_event(
        hass: StubHomeAssistant,
        entity_ids: list[str],
        action: Callable[[StubEvent], Any],
    ) -> Callable[[], None]:
        tracked_set = set(entity_ids)

        def _handler(event: StubEvent) -> None:
            if event.data.get("entity_id") in tracked_set:
                action(event)

        return hass.bus.async_listen("state_changed", _handler)

    def _call_later(
        hass: StubHomeAssistant, delay: float, action: Callable[[Any], Any]
    ) -> Callable[[], None]:
        record: list[Any] = [delay, action, False]
        hass.scheduled_callbacks.append(record)

        def _cancel() -> None:
            record[2] = True

        return _cancel

    event_mod.async_track_state_change_event = _track_state_change_event
    event_mod.async_call_later = _call_later

    # Selectors
    class _SelectorStub:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.args = args
            self.kwargs = kwargs

    for sel_name in (
        "AreaSelector",
        "AreaSelectorConfig",
        "BooleanSelector",
        "ColorTempSelector",
        "ColorTempSelectorConfig",
        "EntitySelector",
        "EntitySelectorConfig",
        "FloorSelector",
        "FloorSelectorConfig",
        "IconSelector",
        "LabelSelector",
        "LabelSelectorConfig",
        "NumberSelector",
        "NumberSelectorConfig",
        "SelectSelector",
        "SelectSelectorConfig",
        "TextSelector",
        "TimeSelector",
    ):
        setattr(selector, sel_name, _SelectorStub)

    class ColorTempSelectorUnit:
        KELVIN = "kelvin"

    class NumberSelectorMode:
        BOX = "box"
        SLIDER = "slider"

    class SelectSelectorMode:
        DROPDOWN = "dropdown"

    selector.ColorTempSelectorUnit = ColorTempSelectorUnit
    selector.NumberSelectorMode = NumberSelectorMode
    selector.SelectSelectorMode = SelectSelectorMode
    selector.SelectOptionDict = dict

    # Entity base classes
    class Entity:
        hass: StubHomeAssistant
        _attr_unique_id: str | None = None
        _attr_translation_key: str | None = None
        _attr_device_info: Any = None

        async def async_added_to_hass(self) -> None:
            self._remove_callbacks: list[Callable[[], None]] = []

        def async_on_remove(self, fn: Callable[[], None]) -> None:
            if not hasattr(self, "_remove_callbacks"):
                self._remove_callbacks = []
            self._remove_callbacks.append(fn)

        def async_write_ha_state(self) -> None:
            return None

    entity_mod.Entity = Entity
    entity_platform.AddEntitiesCallback = Callable[[list[Any]], None]
    typing_mod.ConfigType = dict
    dt_mod.now = lambda: _STUB_NOW
    cv.config_entry_only_config_schema = lambda domain: (lambda value: value)

    # Light
    class ColorMode:
        ONOFF = "onoff"
        BRIGHTNESS = "brightness"
        COLOR_TEMP = "color_temp"
        HS = "hs"
        RGB = "rgb"

    class LightEntityStateAttribute:
        BRIGHTNESS = "brightness"
        COLOR_TEMP_KELVIN = "color_temp_kelvin"
        HS_COLOR = "hs_color"
        RGB_COLOR = "rgb_color"

    class LightEntityCapabilityAttribute:
        MIN_COLOR_TEMP_KELVIN = "min_color_temp_kelvin"
        MAX_COLOR_TEMP_KELVIN = "max_color_temp_kelvin"
        SUPPORTED_COLOR_MODES = "supported_color_modes"

    light_mod.ColorMode = ColorMode
    light_mod.LightEntity = Entity
    light_mod.LightEntityStateAttribute = LightEntityStateAttribute
    light_mod.LightEntityCapabilityAttribute = LightEntityCapabilityAttribute

    # Sensor
    class SensorDeviceClass:
        TEMPERATURE = "temperature"
        HUMIDITY = "humidity"
        ILLUMINANCE = "illuminance"

    class SensorStateClass:
        MEASUREMENT = "measurement"

    sensor_mod.SensorDeviceClass = SensorDeviceClass
    sensor_mod.SensorStateClass = SensorStateClass
    sensor_mod.SensorEntity = Entity

    # Binary sensor
    class BinarySensorDeviceClass:
        OCCUPANCY = "occupancy"

    binary_sensor_mod.BinarySensorDeviceClass = BinarySensorDeviceClass
    binary_sensor_mod.BinarySensorEntity = Entity

    # Switch / Number / Select / Button
    switch_mod.SwitchEntity = Entity

    class NumberMode:
        BOX = "box"

    number_mod.NumberEntity = Entity
    number_mod.NumberMode = NumberMode
    select_mod.SelectEntity = Entity
    time_mod.TimeEntity = Entity
    button_mod.ButtonEntity = Entity

    ha.const = const
    ha.core = core
    ha.exceptions = exceptions
    ha.config_entries = config_entries
    ha.helpers = helpers
    ha.util = util
    ha.components = components
    helpers.area_registry = ar
    helpers.device_registry = dr
    helpers.entity_registry = er
    helpers.floor_registry = fr
    helpers.label_registry = lr
    helpers.config_validation = cv
    helpers.dispatcher = dispatcher
    helpers.entity = entity_mod
    helpers.entity_platform = entity_platform
    helpers.event = event_mod
    helpers.selector = selector
    helpers.typing = typing_mod
    util.dt = dt_mod
    components.light = light_mod
    components.sensor = sensor_mod
    components.binary_sensor = binary_sensor_mod
    components.switch = switch_mod
    components.number = number_mod
    components.select = select_mod
    components.time = time_mod
    components.button = button_mod
