"""Constants for the Dynamic Areas integration."""

from __future__ import annotations

import re

DOMAIN = "dynamic_areas"
DEFAULT_NAME = "Dynamic Areas"
SUBENTRY_TYPE_ZONE = "zone"
SUBENTRY_TYPE_AREA_RULE = "area_rule"

SCOPE_HOUSE = "house"
SCOPE_FLOOR = "floor"
SCOPE_ZONE = "zone"
SCOPE_AREA = "area"
HOUSE_SCOPE_KEY = "house"

GROUP_ROLE_ALL = "all"
GROUP_ROLE_MAIN = "main"
GROUP_ROLE_ACCENT = "accent"
GROUP_ROLE_NIGHT = "night"
ALL_GROUP_ROLES: tuple[str, ...] = (
    GROUP_ROLE_ALL,
    GROUP_ROLE_MAIN,
    GROUP_ROLE_ACCENT,
    GROUP_ROLE_NIGHT,
)
ROLE_SUBGROUPS: tuple[str, ...] = (
    GROUP_ROLE_MAIN,
    GROUP_ROLE_ACCENT,
    GROUP_ROLE_NIGHT,
)

# Hub options keys
CONF_EXCLUDED_FLOORS = "excluded_floors"
CONF_EXCLUDED_AREAS = "excluded_areas"
CONF_EXCLUDED_ENTITIES = "excluded_entities"
CONF_EXCLUDED_LABELS = "excluded_labels"
CONF_EXCLUDE_HIDDEN = "exclude_hidden"

CONF_MAIN_LIGHTS_LABEL = "main_lights_label"
CONF_ACCENT_LIGHTS_LABEL = "accent_lights_label"
CONF_NIGHT_LIGHTS_LABEL = "night_lights_label"
CONF_TURN_ON_ONLY_LABEL = "turn_on_only_label"
CONF_KEEP_ON_LABEL = "keep_on_label"
CONF_CREATE_ROLE_LIGHT_GROUPS = "create_role_light_groups"

CONF_SLEEP_ENTITY = "sleep_entity"
CONF_SLEEP_STATES = "sleep_states"
CONF_SLEEP_BEHAVIOR = "sleep_behavior"
CONF_SLEEP_CROSSOVER = "sleep_crossover"
CONF_PAUSE_ENTITY = "pause_entity"
CONF_PAUSE_STATES = "pause_states"

CONF_CLEAR_DELAY_SECONDS = "clear_delay_seconds"
CONF_DARKNESS_MODE = "darkness_mode"
CONF_DARK_THRESHOLD_LOW = "dark_threshold_low"
CONF_DARK_THRESHOLD_HIGH = "dark_threshold_high"
CONF_BRIGHT_DELAY_SECONDS = "bright_delay_seconds"
CONF_NO_LUX_BEHAVIOR = "no_lux_behavior"
CONF_SUN_ELEVATION_THRESHOLD = "sun_elevation_threshold"
CONF_TURN_OFF_SCOPE = "turn_off_scope"

CONF_TEMPERATURE_AGGREGATION = "temperature_aggregation"
CONF_HUMIDITY_AGGREGATION = "humidity_aggregation"
CONF_ILLUMINANCE_AGGREGATION = "illuminance_aggregation"

CONF_AUTO_RESET_PRESENCE_HOLD = "auto_reset_presence_hold"
CONF_FALLBACK_LIGHTING_ENABLED = "fallback_lighting_enabled"
CONF_FALLBACK_BRIGHTNESS_PCT = "fallback_brightness_pct"
CONF_FALLBACK_COLOR_TEMP_KELVIN = "fallback_color_temp_kelvin"
CONF_FALLBACK_SLEEP_BRIGHTNESS_PCT = "fallback_sleep_brightness_pct"
CONF_FALLBACK_SLEEP_COLOR_TEMP_KELVIN = "fallback_sleep_color_temp_kelvin"

CONF_SCOPE_OVERRIDES = "scope_overrides"

# Per-scope / Zone / Area rule configuration keys
CONF_ZONE_NAME = "name"
CONF_ZONE_ICON = "icon"
CONF_ZONE_AREA_IDS = "area_ids"
CONF_AREA_RULE_AREA_ID = "area_id"

CONF_AUTO_LIGHTING_ENABLED = "auto_lighting_enabled"
CONF_PRESENCE_HOLD = "presence_hold"
CONF_BLOCK_IF_ANY_LIGHT_ON = "block_if_any_light_on"
LEGACY_CONF_TURN_ON_ONLY_ENTITIES = "turn_on_only_entities"
CONF_EXTRA_OCCUPANCY_ENTITIES = "extra_occupancy_entities"
CONF_SCHEDULE_MODE = "schedule_mode"
CONF_SCHEDULE_ENTITY = "schedule_entity"
CONF_ACTIVE_AFTER = "active_after"
CONF_ACTIVE_BEFORE = "active_before"

SCOPE_ENTITY_BINDING_KEYS: tuple[str, ...] = (
    CONF_EXTRA_OCCUPANCY_ENTITIES,
    CONF_PAUSE_ENTITY,
    CONF_PAUSE_STATES,
    CONF_SCHEDULE_ENTITY,
    CONF_EXCLUDED_ENTITIES,
)
LEGACY_SCOPE_BINDING_KEYS: tuple[str, ...] = (
    LEGACY_CONF_TURN_ON_ONLY_ENTITIES,
)

# Enum values
AGGREGATION_MEDIAN = "median"
AGGREGATION_MEAN = "mean"
AGGREGATION_MIN = "min"
AGGREGATION_MAX = "max"
AGGREGATION_METHODS: tuple[str, ...] = (
    AGGREGATION_MEDIAN,
    AGGREGATION_MEAN,
    AGGREGATION_MIN,
    AGGREGATION_MAX,
)

DARKNESS_SENSOR_FALLBACK_DARK = "sensor_fallback_dark"
DARKNESS_SENSOR_FALLBACK_SUN = "sensor_fallback_sun"
DARKNESS_ALWAYS_DARK = "always_dark"
DARKNESS_FOLLOW_SUN = "follow_sun"
DARKNESS_MODES: tuple[str, ...] = (
    DARKNESS_SENSOR_FALLBACK_DARK,
    DARKNESS_SENSOR_FALLBACK_SUN,
    DARKNESS_ALWAYS_DARK,
    DARKNESS_FOLLOW_SUN,
)

SCHEDULE_MODE_ALWAYS = "always"
SCHEDULE_MODE_TIME_WINDOW = "time_window"
SCHEDULE_MODE_ENTITY = "schedule_entity"
SCHEDULE_MODES: tuple[str, ...] = (
    SCHEDULE_MODE_ALWAYS,
    SCHEDULE_MODE_TIME_WINDOW,
    SCHEDULE_MODE_ENTITY,
)

NO_LUX_ALWAYS_DARK = "always_dark"
NO_LUX_FOLLOW_SUN = "follow_sun"
NO_LUX_BEHAVIORS: tuple[str, ...] = (
    NO_LUX_ALWAYS_DARK,
    NO_LUX_FOLLOW_SUN,
)

TURN_OFF_ALL_LIGHTS = "all_lights"
TURN_OFF_AUTOMATION_LIGHTS = "automation_lights"
TURN_OFF_SCOPES: tuple[str, ...] = (
    TURN_OFF_ALL_LIGHTS,
    TURN_OFF_AUTOMATION_LIGHTS,
)

SLEEP_BEHAVIOR_NIGHT_ONLY = "night_lights_only"
SLEEP_BEHAVIOR_DISABLED = "disabled"
SLEEP_BEHAVIOR_ALL_LIGHTS = "all_lights"
SLEEP_BEHAVIORS: tuple[str, ...] = (
    SLEEP_BEHAVIOR_NIGHT_ONLY,
    SLEEP_BEHAVIOR_DISABLED,
    SLEEP_BEHAVIOR_ALL_LIGHTS,
)

# Inheritable per-scope config keys
INHERITABLE_NUMBER_KEYS: tuple[str, ...] = (
    CONF_CLEAR_DELAY_SECONDS,
    CONF_DARK_THRESHOLD_LOW,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_BRIGHT_DELAY_SECONDS,
)
INHERITABLE_SELECT_KEYS: tuple[str, ...] = (
    CONF_TURN_OFF_SCOPE,
    CONF_DARKNESS_MODE,
    CONF_SLEEP_BEHAVIOR,
)
INHERITABLE_KEYS: tuple[str, ...] = INHERITABLE_NUMBER_KEYS + INHERITABLE_SELECT_KEYS

# Default values
DEFAULT_EXCLUDE_HIDDEN = True
DEFAULT_CREATE_ROLE_LIGHT_GROUPS = True
DEFAULT_SLEEP_STATES: tuple[str, ...] = ("Night", "on")
DEFAULT_SLEEP_BEHAVIOR = SLEEP_BEHAVIOR_NIGHT_ONLY
DEFAULT_SLEEP_CROSSOVER = True
DEFAULT_PAUSE_STATES: tuple[str, ...] = ("Cleaning", "Away", "Vacation", "on")
DEFAULT_LOCAL_PAUSE_STATES: tuple[str, ...] = ("on", "Force on")

DEFAULT_CLEAR_DELAY_SECONDS = 180
DEFAULT_DARKNESS_MODE = DARKNESS_SENSOR_FALLBACK_DARK
DEFAULT_DARK_THRESHOLD_LOW = 150
DEFAULT_DARK_THRESHOLD_HIGH = 400
DEFAULT_BRIGHT_DELAY_SECONDS = 180
DEFAULT_NO_LUX_BEHAVIOR = NO_LUX_ALWAYS_DARK
DEFAULT_SUN_ELEVATION_THRESHOLD = 3.0
DEFAULT_TURN_OFF_SCOPE = TURN_OFF_ALL_LIGHTS
DEFAULT_SCHEDULE_MODE = SCHEDULE_MODE_ALWAYS
DEFAULT_ACTIVE_AFTER = "08:00:00"
DEFAULT_ACTIVE_BEFORE = "18:30:00"

DEFAULT_TEMPERATURE_AGGREGATION = AGGREGATION_MEDIAN
DEFAULT_HUMIDITY_AGGREGATION = AGGREGATION_MEDIAN
DEFAULT_ILLUMINANCE_AGGREGATION = AGGREGATION_MIN

DEFAULT_AUTO_RESET_PRESENCE_HOLD = True
DEFAULT_FALLBACK_LIGHTING_ENABLED = False
DEFAULT_FALLBACK_BRIGHTNESS_PCT = 80
DEFAULT_FALLBACK_COLOR_TEMP_KELVIN = 3000
DEFAULT_FALLBACK_SLEEP_BRIGHTNESS_PCT = 10
DEFAULT_FALLBACK_SLEEP_COLOR_TEMP_KELVIN = 2000
DEFAULT_ZONE_ICON = "mdi:floor-plan"

# Limits
MIN_CLEAR_DELAY_SECONDS = 0
MAX_CLEAR_DELAY_SECONDS = 7200
MIN_DARK_THRESHOLD_LUX = 0
MAX_DARK_THRESHOLD_LUX = 10000
MIN_BRIGHT_DELAY_SECONDS = 0
MAX_BRIGHT_DELAY_SECONDS = 3600

# Contract attribute names
ATTR_ENTITY_ID = "entity_id"
ATTR_IS_DYNAMIC_AREAS_GROUP = "is_dynamic_areas_group"
ATTR_GROUP_SCOPE = "group_scope"
ATTR_GROUP_ROLE = "group_role"
ATTR_SCOPE_ID = "scope_id"
ATTR_SCOPE_TYPE = "scope_type"
ATTR_ACTIVE_LIGHTS_COUNT = "active_lights_count"
ATTR_TOTAL_LIGHTS_COUNT = "total_lights_count"

ATTR_IS_DYNAMIC_AREAS_AGGREGATE = "is_dynamic_areas_aggregate"
ATTR_AGGREGATION_METHOD = "aggregation_method"
ATTR_MIN_VALUE = "min_value"
ATTR_MAX_VALUE = "max_value"
ATTR_SOURCE_COUNT = "source_count"

ATTR_IS_INHERITED = "is_inherited"
ATTR_INHERITED_FROM = "inherited_from"
ATTR_TURN_ON_ONLY_ENTITIES = "turn_on_only_entities"
ATTR_KEEP_ON_ENTITIES = "keep_on_entities"
ATTR_IS_KEEP_ON_ACTIVE = "is_keep_on_active"

# Services
SERVICE_RESET_PRESENCE_HOLD = "reset_presence_hold"
SERVICE_RECOMPUTE = "recompute"
SERVICE_SET_AUTO_LIGHTING = "set_auto_lighting"
ATTR_SCOPE_KEY = "scope_key"
ATTR_ENABLED = "enabled"

# Signal
SIGNAL_SCOPE_UPDATED = f"{DOMAIN}_scope_updated"
SIGNAL_REGISTRY_REBUILT = f"{DOMAIN}_registry_rebuilt"

# Hardware / utility light exclusion patterns
IGNORED_LIGHT_NAME_RE = re.compile(
    r"(?:_led$|_status_led$|_indicator$|_floodlight$|browser_mod|^light\.all_)",
    re.IGNORECASE,
)

# Aggregate sensor types
AGGREGATE_TEMPERATURE = "temperature"
AGGREGATE_HUMIDITY = "humidity"
AGGREGATE_ILLUMINANCE = "illuminance"
AGGREGATE_TYPES: tuple[str, ...] = (
    AGGREGATE_TEMPERATURE,
    AGGREGATE_HUMIDITY,
    AGGREGATE_ILLUMINANCE,
)

# Occupancy device classes
OCCUPANCY_DEVICE_CLASSES: frozenset[str] = frozenset({"motion", "occupancy"})

# Label-driven turn-on-only and keep-on discovery rules
TURN_ON_ONLY_DOMAINS: frozenset[str] = frozenset({"binary_sensor", "input_boolean"})
KEEP_ON_ALLOWED_DOMAINS: frozenset[str] = frozenset(
    {
        "media_player",
        "binary_sensor",
        "input_boolean",
        "switch",
        "remote",
        "light",
        "fan",
        "humidifier",
        "vacuum",
        "cover",
        "climate",
        "timer",
        "lock",
        "person",
        "device_tracker",
        "siren",
        "water_heater",
    }
)
KEEP_ON_TV_DEVICE_CLASSES: frozenset[str] = frozenset({"tv", "receiver"})
KEEP_ON_TV_ACTIVE_STATES: frozenset[str] = frozenset(
    {"on", "playing", "paused", "buffering", "idle"}
)
KEEP_ON_SPEAKER_ACTIVE_STATES: frozenset[str] = frozenset({"playing", "buffering"})
KEEP_ON_INACTIVE_STATES: frozenset[str] = frozenset(
    {"off", "standby", "unknown", "unavailable", ""}
)

# Light group classification
GROUP_KIND_HARDWARE = "hardware"
GROUP_KIND_SOFTWARE = "software"

# Parent device walk guard
MAX_PARENT_DEVICE_DEPTH = 6

# Trailing-edge debounce delay for coalescing bulk HA registry update bursts
REGISTRY_REBUILD_DEBOUNCE_SECONDS = 0.1

# Light turn-on parameter keys that represent dimming/color adjustment
LIGHT_ADJUSTMENT_KEYS: frozenset[str] = frozenset(
    {
        "brightness",
        "brightness_pct",
        "brightness_step",
        "brightness_step_pct",
        "color_temp_kelvin",
        "kelvin",
        "rgb_color",
        "rgbw_color",
        "rgbww_color",
        "hs_color",
        "xy_color",
        "color_name",
        "white",
        "effect",
    }
)
