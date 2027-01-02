"""Unit tests for Dynamic Areas pure calculation engine and registry topology resolution."""

from __future__ import annotations

from datetime import datetime
import unittest

from tests.ha_stubs import (
    StubAreaEntry,
    StubDeviceEntry,
    StubEntityEntry,
    StubFloorEntry,
    StubHomeAssistant,
    install_ha_stubs,
)

install_ha_stubs()

from custom_components.dynamic_areas.const import (  # noqa: E402
    AGGREGATION_MAX,
    AGGREGATION_MEAN,
    AGGREGATION_MEDIAN,
    AGGREGATION_MIN,
    CONF_CLEAR_DELAY_SECONDS,
    GROUP_ROLE_ACCENT,
    GROUP_ROLE_ALL,
    GROUP_ROLE_MAIN,
    GROUP_ROLE_NIGHT,
    HOUSE_SCOPE_KEY,
    SCOPE_FLOOR,
    SCOPE_HOUSE,
)
from custom_components.dynamic_areas.engine import (  # noqa: E402
    compute_numeric_aggregate,
    evaluate_dark_hysteresis,
    is_within_time_window,
    resolve_cascading_option,
)
from custom_components.dynamic_areas.registry import (  # noqa: E402
    ZoneDefinition,
    get_active_light_targets,
    resolve_topology,
)


class TestEngineAndRegistry(unittest.TestCase):
    """Verify aggregation math, hysteresis, cascading inheritance, and topology resolution."""

    def test_numeric_aggregates_median_mean_min_max(self) -> None:
        # Outlier 29.0 does not skew median of [21.2, 21.4, 29.0]
        med = compute_numeric_aggregate([21.2, 21.4, 29.0], AGGREGATION_MEDIAN, decimals=1)
        self.assertEqual(med.value, 21.4)
        self.assertEqual(med.min_value, 21.2)
        self.assertEqual(med.max_value, 29.0)
        self.assertEqual(med.source_count, 3)

        avg = compute_numeric_aggregate([20.0, 22.0], AGGREGATION_MEAN, decimals=1)
        self.assertEqual(avg.value, 21.0)

        low_lux = compute_numeric_aggregate([120.4, 450.2], AGGREGATION_MIN, decimals=0)
        self.assertEqual(low_lux.value, 120)

        high_lux = compute_numeric_aggregate([120.4, 450.7], AGGREGATION_MAX, decimals=0)
        self.assertEqual(high_lux.value, 451)

        empty = compute_numeric_aggregate([], AGGREGATION_MEDIAN, decimals=1)
        self.assertIsNone(empty.value)
        self.assertEqual(empty.source_count, 0)

    def test_cascading_inheritance_house_floor_area(self) -> None:
        house_opts = {CONF_CLEAR_DELAY_SECONDS: 240}
        overrides = {
            "floor:first_floor": {CONF_CLEAR_DELAY_SECONDS: 300},
            "area:bathroom": {CONF_CLEAR_DELAY_SECONDS: 120},
        }

        house_val = resolve_cascading_option(
            HOUSE_SCOPE_KEY, None, CONF_CLEAR_DELAY_SECONDS,
            house_options=house_opts, scope_overrides=overrides,
        )
        self.assertEqual(house_val.value, 240)
        self.assertFalse(house_val.is_inherited)

        # Area on ground_floor inherits from house
        living = resolve_cascading_option(
            "area:living_room", "floor:ground_floor", CONF_CLEAR_DELAY_SECONDS,
            house_options=house_opts, scope_overrides=overrides,
        )
        self.assertEqual(living.value, 240)
        self.assertTrue(living.is_inherited)
        self.assertEqual(living.inherited_from, SCOPE_HOUSE)

        # Area on first_floor inherits from floor override
        bedroom = resolve_cascading_option(
            "area:bedroom", "floor:first_floor", CONF_CLEAR_DELAY_SECONDS,
            house_options=house_opts, scope_overrides=overrides,
        )
        self.assertEqual(bedroom.value, 300)
        self.assertTrue(bedroom.is_inherited)
        self.assertEqual(bedroom.inherited_from, SCOPE_FLOOR)

        # Bathroom has its own local override
        bathroom = resolve_cascading_option(
            "area:bathroom", "floor:first_floor", CONF_CLEAR_DELAY_SECONDS,
            house_options=house_opts, scope_overrides=overrides,
        )
        self.assertEqual(bathroom.value, 120)
        self.assertFalse(bathroom.is_inherited)
        self.assertIsNone(bathroom.inherited_from)

    def test_dark_hysteresis_and_time_windows(self) -> None:
        # Initial evaluation below low -> dark immediately
        self.assertEqual(
            evaluate_dark_hysteresis(
                current_dark=None, lux_value=100, low_threshold=150, high_threshold=400
            ),
            (True, False),
        )
        # Mid-band holds dark without arming bright timer
        self.assertEqual(
            evaluate_dark_hysteresis(
                current_dark=True, lux_value=250, low_threshold=150, high_threshold=400
            ),
            (True, False),
        )
        # Crossing above high while dark arms bright timer
        self.assertEqual(
            evaluate_dark_hysteresis(
                current_dark=True, lux_value=450, low_threshold=150, high_threshold=400
            ),
            (True, True),
        )
        # Daytime and overnight time windows
        self.assertTrue(
            is_within_time_window(datetime(2026, 12, 29, 10, 0), "08:00:00", "18:30:00")
        )
        self.assertFalse(
            is_within_time_window(datetime(2026, 12, 29, 20, 0), "08:00:00", "18:30:00")
        )
        self.assertTrue(
            is_within_time_window(datetime(2026, 12, 29, 23, 30), "22:00:00", "06:00:00")
        )

    def test_topology_resolution_parent_devices_multicast_zones_and_filters(self) -> None:
        hass = StubHomeAssistant()
        hass.floor_registry.add(StubFloorEntry(floor_id="ground", name="Ground floor", level=0))
        hass.area_registry.add(StubAreaEntry(id="living", name="Living room", floor_id="ground"))
        hass.area_registry.add(StubAreaEntry(id="kitchen", name="Kitchen", floor_id="ground"))
        hass.area_registry.add(StubAreaEntry(id="toilet", name="Toilet", floor_id="ground"))

        # Parent -> child sub-device inheritance
        hass.device_registry.add(StubDeviceEntry(id="parent_dev", area_id="living", labels={"main_lights"}))
        hass.device_registry.add(StubDeviceEntry(id="child_dev", parent_device_id="parent_dev"))

        # Lights: child sub-device bulb, accent lamp, hidden bulb, status LED, ZHA multicast group
        hass.entity_registry.add(StubEntityEntry(entity_id="light.living_main", device_id="child_dev", platform="zha"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.living_accent", area_id="living", labels={"accent_lights"}, platform="matter"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.living_hidden", area_id="living", hidden_by="user", platform="zha"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.switch_status_led", area_id="living", platform="zwave_js"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.kitchen_spots", area_id="kitchen", labels={"main_lights"}, platform="zha"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.kitchen_spot_1", area_id="kitchen", labels={"main_lights"}, platform="zha"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.kitchen_spot_2", area_id="kitchen", labels={"main_lights"}, platform="zha"))
        hass.entity_registry.add(StubEntityEntry(entity_id="light.toilet_night", area_id="toilet", labels={"night_lights"}, platform="zha"))

        hass.states.async_set(
            "light.kitchen_spots",
            "on",
            {"group_entities": ["light.kitchen_spot_1", "light.kitchen_spot_2"]},
            fire_event=False,
        )
        hass.states.async_set("light.kitchen_spot_1", "on", {}, fire_event=False)
        hass.states.async_set("light.kitchen_spot_2", "off", {}, fire_event=False)

        # Sensors: normal + diagnostic noise (diagnostic must be ignored)
        hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_temp", area_id="living", device_class="temperature", platform="esphome"))
        hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_chip_temp", area_id="living", device_class="temperature", entity_category="diagnostic", platform="zha"))
        hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.living_motion", area_id="living", device_class="motion", platform="zha"))

        topology = resolve_topology(
            hass,
            zones=[ZoneDefinition(zone_id="open_plan", name="Open plan", area_ids=("living", "kitchen"), icon="mdi:floor-plan")],
            excluded_floors=frozenset(),
            excluded_areas=frozenset(),
            excluded_entities=frozenset(),
            excluded_labels=frozenset(),
            exclude_hidden=True,
            role_labels={
                GROUP_ROLE_MAIN: "main_lights",
                GROUP_ROLE_ACCENT: "accent_lights",
                GROUP_ROLE_NIGHT: "night_lights",
            },
            scope_excluded_entities={},
            scope_extra_occupancy={},
        )

        # Living & Kitchen are claimed by zone:open_plan; Toilet remains independent
        self.assertEqual(topology.scopes["area:living"].claimed_by_zone_key, "zone:open_plan")
        self.assertFalse(topology.scopes["area:living"].is_lighting_controller)
        self.assertTrue(topology.scopes["zone:open_plan"].is_lighting_controller)
        self.assertTrue(topology.scopes["area:toilet"].is_lighting_controller)

        # Hidden bulb and status LED excluded; parent device label inherited by light.living_main
        living_all = topology.scopes["area:living"].light_groups[GROUP_ROLE_ALL]
        self.assertEqual(set(living_all.resolved_targets), {"light.living_main", "light.living_accent"})
        self.assertEqual(topology.scopes["area:living"].light_groups[GROUP_ROLE_MAIN].resolved_targets, ("light.living_main",))
        self.assertEqual(topology.scopes["area:living"].light_groups[GROUP_ROLE_ACCENT].resolved_targets, ("light.living_accent",))
        self.assertNotIn(GROUP_ROLE_NIGHT, topology.scopes["area:living"].light_groups)

        # Kitchen hardware multicast group preserved & deduplicates spot_1/spot_2
        kitchen_all = topology.scopes["area:kitchen"].light_groups[GROUP_ROLE_ALL]
        self.assertEqual(kitchen_all.resolved_targets, ("light.kitchen_spots",))
        self.assertEqual(kitchen_all.hardware_groups, frozenset({"light.kitchen_spots"}))
        # Since only spot_1 is on, active-only resolution falls back cleanly to spot_1!
        self.assertEqual(get_active_light_targets(hass, kitchen_all), ["light.kitchen_spot_1"])

        # Diagnostic temp excluded from aggregate sources
        self.assertEqual(topology.scopes["area:living"].temperature_entities, ("sensor.living_temp",))
        self.assertEqual(topology.scopes["zone:open_plan"].occupancy_entities, ("binary_sensor.living_motion",))

    def test_turn_on_only_and_keep_on_label_scoping_and_device_filtering(self) -> None:
        hass = StubHomeAssistant()
        hass.floor_registry.add(StubFloorEntry(floor_id="ground", name="Ground floor", level=0))
        # Area carries keep_on/turn_on_only labels to prove area labels are NEVER inherited
        hass.area_registry.add(
            StubAreaEntry(
                id="living",
                name="Living room",
                floor_id="ground",
                labels={"keep_on", "turn_on_only"},
            )
        )
        hass.area_registry.add(StubAreaEntry(id="kitchen", name="Kitchen", floor_id="ground"))
        hass.area_registry.add(StubAreaEntry(id="pantry", name="Pantry", floor_id="ground"))

        # TV device labeled keep_on -> media_player should win over secondary remote/switch/sensor
        hass.device_registry.add(StubDeviceEntry(id="dev_tv", area_id="living", labels={"keep_on"}))
        hass.entity_registry.add(StubEntityEntry(entity_id="media_player.living_tv", device_id="dev_tv", platform="braviatv"))
        hass.entity_registry.add(StubEntityEntry(entity_id="remote.living_tv", device_id="dev_tv", platform="braviatv"))
        hass.entity_registry.add(StubEntityEntry(entity_id="switch.living_tv_power", device_id="dev_tv", platform="braviatv"))
        hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_tv_state", device_id="dev_tv", platform="braviatv"))

        # Unrelated entity in living (area has keep_on/turn_on_only, entity/device does NOT) -> ignored
        hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.living_unlabeled", area_id="living", device_class="door"))

        # Global unassigned zone entity carrying keep_on -> must be ignored
        hass.entity_registry.add(StubEntityEntry(entity_id="zone.supermarket", area_id=None, labels={"keep_on"}))

        # Pantry door sensor labeled turn_on_only -> strictly scoped to area:pantry
        hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.pantry_door", area_id="pantry", device_class="door", labels={"turn_on_only"}))

        # Direct entity keep_on on a switch in kitchen -> propagates into zone:open_plan only
        hass.entity_registry.add(StubEntityEntry(entity_id="switch.kitchen_coffee", area_id="kitchen", labels={"keep_on"}))

        topology = resolve_topology(
            hass,
            zones=[ZoneDefinition(zone_id="open_plan", name="Open plan", area_ids=("living", "kitchen"), icon="mdi:floor-plan")],
            excluded_floors=frozenset(),
            excluded_areas=frozenset(),
            excluded_entities=frozenset(),
            excluded_labels=frozenset(),
            exclude_hidden=True,
            role_labels={},
            scope_excluded_entities={},
            scope_extra_occupancy={},
            turn_on_only_label="turn_on_only",
            keep_on_label="keep_on",
        )

        # Living gets ONLY media_player.living_tv (no remote/switch/sensor, no area-label leak)
        self.assertEqual(topology.scopes["area:living"].keep_on_entities, ("media_player.living_tv",))
        self.assertEqual(topology.scopes["area:living"].turn_on_only_entities, ())

        # Open plan zone gets living + kitchen keep_on only (never pantry or global zone)
        self.assertEqual(
            topology.scopes["zone:open_plan"].keep_on_entities,
            ("media_player.living_tv", "switch.kitchen_coffee"),
        )
        self.assertEqual(topology.scopes["zone:open_plan"].turn_on_only_entities, ())

        # Pantry gets ONLY pantry door turn_on_only and zero keep_on
        self.assertEqual(topology.scopes["area:pantry"].turn_on_only_entities, ("binary_sensor.pantry_door",))
        self.assertEqual(topology.scopes["area:pantry"].keep_on_entities, ())


if __name__ == "__main__":
    unittest.main()
