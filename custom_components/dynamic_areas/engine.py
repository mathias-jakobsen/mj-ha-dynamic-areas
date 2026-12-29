"""Pure calculation helpers for aggregation, hysteresis, inheritance, and time windows."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time
from statistics import mean, median
from typing import Any

from .const import (
    AGGREGATION_MAX,
    AGGREGATION_MEAN,
    AGGREGATION_MEDIAN,
    AGGREGATION_MIN,
    CONF_BRIGHT_DELAY_SECONDS,
    CONF_CLEAR_DELAY_SECONDS,
    CONF_DARKNESS_MODE,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_DARK_THRESHOLD_LOW,
    CONF_NO_LUX_BEHAVIOR,
    CONF_SLEEP_BEHAVIOR,
    CONF_TURN_OFF_SCOPE,
    DARKNESS_SENSOR_FALLBACK_DARK,
    DARKNESS_SENSOR_FALLBACK_SUN,
    DEFAULT_BRIGHT_DELAY_SECONDS,
    DEFAULT_CLEAR_DELAY_SECONDS,
    DEFAULT_DARKNESS_MODE,
    DEFAULT_DARK_THRESHOLD_HIGH,
    DEFAULT_DARK_THRESHOLD_LOW,
    DEFAULT_NO_LUX_BEHAVIOR,
    DEFAULT_SLEEP_BEHAVIOR,
    DEFAULT_TURN_OFF_SCOPE,
    HOUSE_SCOPE_KEY,
    NO_LUX_FOLLOW_SUN,
    SCOPE_FLOOR,
    SCOPE_HOUSE,
)

HOUSE_DEFAULTS: dict[str, Any] = {
    CONF_CLEAR_DELAY_SECONDS: DEFAULT_CLEAR_DELAY_SECONDS,
    CONF_DARKNESS_MODE: DEFAULT_DARKNESS_MODE,
    CONF_DARK_THRESHOLD_LOW: DEFAULT_DARK_THRESHOLD_LOW,
    CONF_DARK_THRESHOLD_HIGH: DEFAULT_DARK_THRESHOLD_HIGH,
    CONF_BRIGHT_DELAY_SECONDS: DEFAULT_BRIGHT_DELAY_SECONDS,
    CONF_NO_LUX_BEHAVIOR: DEFAULT_NO_LUX_BEHAVIOR,
    CONF_TURN_OFF_SCOPE: DEFAULT_TURN_OFF_SCOPE,
    CONF_SLEEP_BEHAVIOR: DEFAULT_SLEEP_BEHAVIOR,
}


def migrate_legacy_darkness_mode(raw_map: Mapping[str, Any]) -> str | None:
    """Translate legacy no_lux_behavior values when darkness_mode is not explicitly set."""
    if CONF_DARKNESS_MODE in raw_map and raw_map[CONF_DARKNESS_MODE] is not None:
        return str(raw_map[CONF_DARKNESS_MODE])
    legacy = raw_map.get(CONF_NO_LUX_BEHAVIOR)
    if legacy == NO_LUX_FOLLOW_SUN:
        return DARKNESS_SENSOR_FALLBACK_SUN
    if legacy is not None:
        return DARKNESS_SENSOR_FALLBACK_DARK
    return None


@dataclass(frozen=True)
class AggregateResult:
    """Computed numeric aggregate across a set of source sensor values."""

    value: float | int | None
    min_value: float | int | None
    max_value: float | int | None
    source_count: int


@dataclass(frozen=True)
class InheritedValue:
    """Resolved cascading configuration value with inheritance provenance."""

    value: Any
    is_inherited: bool
    inherited_from: str | None


def compute_numeric_aggregate(
    values: list[float],
    method: str,
    *,
    decimals: int = 1,
) -> AggregateResult:
    """Compute median, mean, min, or max across valid numeric readings."""
    if not values:
        return AggregateResult(
            value=None, min_value=None, max_value=None, source_count=0
        )

    if method == AGGREGATION_MIN:
        raw_value = min(values)
    elif method == AGGREGATION_MAX:
        raw_value = max(values)
    elif method == AGGREGATION_MEAN:
        raw_value = mean(values)
    else:
        raw_value = median(values)

    raw_min = min(values)
    raw_max = max(values)
    if decimals == 0:
        return AggregateResult(
            value=int(round(raw_value)),
            min_value=int(round(raw_min)),
            max_value=int(round(raw_max)),
            source_count=len(values),
        )
    return AggregateResult(
        value=round(float(raw_value), decimals),
        min_value=round(float(raw_min), decimals),
        max_value=round(float(raw_max), decimals),
        source_count=len(values),
    )


def resolve_cascading_option(
    scope_key: str,
    parent_scope_key: str | None,
    option_key: str,
    *,
    house_options: Mapping[str, Any],
    scope_overrides: Mapping[str, Mapping[str, Any]],
) -> InheritedValue:
    """Resolve an inheritable setting along House -> Floor -> Zone/Area."""
    default_value = HOUSE_DEFAULTS.get(option_key)
    if option_key == CONF_DARKNESS_MODE:
        house_value = migrate_legacy_darkness_mode(house_options) or default_value
    else:
        house_value = house_options.get(option_key, default_value)

    if scope_key == HOUSE_SCOPE_KEY:
        return InheritedValue(
            value=house_value,
            is_inherited=False,
            inherited_from=None,
        )

    local_map = scope_overrides.get(scope_key, {})
    local_val = (
        migrate_legacy_darkness_mode(local_map)
        if option_key == CONF_DARKNESS_MODE
        else local_map.get(option_key)
    )
    if local_val is not None:
        return InheritedValue(
            value=local_val,
            is_inherited=False,
            inherited_from=None,
        )

    if parent_scope_key and parent_scope_key != HOUSE_SCOPE_KEY:
        parent_map = scope_overrides.get(parent_scope_key, {})
        parent_val = (
            migrate_legacy_darkness_mode(parent_map)
            if option_key == CONF_DARKNESS_MODE
            else parent_map.get(option_key)
        )
        if parent_val is not None:
            return InheritedValue(
                value=parent_val,
                is_inherited=True,
                inherited_from=SCOPE_FLOOR,
            )

    return InheritedValue(
        value=house_value,
        is_inherited=True,
        inherited_from=SCOPE_HOUSE,
    )


def parse_time_string(raw: str | None) -> time | None:
    """Parse HH:MM or HH:MM:SS into a time object."""
    if not raw or not isinstance(raw, str):
        return None
    parts = raw.strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        second = int(parts[2]) if len(parts) == 3 else 0
        return time(hour=hour, minute=minute, second=second)
    except ValueError:
        return None


def is_within_time_window(
    now_dt: datetime,
    active_after: str | None,
    active_before: str | None,
) -> bool:
    """Return True if now_dt falls inside the optional [active_after, active_before) window."""
    start = parse_time_string(active_after)
    end = parse_time_string(active_before)
    if start is None and end is None:
        return True

    current = now_dt.time().replace(tzinfo=None)
    if start is not None and end is not None:
        if start <= end:
            return start <= current < end
        # Overnight window (e.g. 22:00 -> 06:00)
        return current >= start or current < end
    if start is not None:
        return current >= start
    assert end is not None
    return current < end


def evaluate_dark_hysteresis(
    *,
    current_dark: bool | None,
    lux_value: float | None,
    low_threshold: float,
    high_threshold: float,
) -> tuple[bool, bool]:
    """Evaluate dark hysteresis state.

    Returns (next_dark, should_arm_bright_delay):
    - If lux <= low: immediately dark (True, False).
    - If lux >= high:
      - If initial evaluation (current_dark is None): immediately bright (False, False).
      - If currently dark: stay dark and arm bright_delay timer (True, True).
      - If already bright: stay bright (False, False).
    - Between low and high: hold previous state (or False on initial read), cancel bright timer.
    """
    effective_high = max(high_threshold, low_threshold)
    if lux_value is None:
        return (bool(current_dark) if current_dark is not None else False, False)

    if lux_value <= low_threshold:
        return (True, False)

    if lux_value >= effective_high:
        if current_dark is None or not current_dark:
            return (False, False)
        return (True, True)

    if current_dark is None:
        return (False, False)
    return (current_dark, False)
