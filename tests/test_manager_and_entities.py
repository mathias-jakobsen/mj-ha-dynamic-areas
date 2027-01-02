"""End-to-end async tests for DynamicAreasManager, smart light groups, sensors, automation, and services."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
import unittest

from tests.ha_stubs import (
    StubAreaEntry,
    StubConfigEntry,
    StubConfigSubentry,
    StubDeviceEntry,
    StubEntityEntry,
    StubFloorEntry,
    StubHomeAssistant,
    StubServiceValidationError,
    install_ha_stubs,
    set_stub_now,
)

install_ha_stubs()

from custom_components.dynamic_areas import (  # noqa: E402
    async_remove_config_entry_device,
    async_setup,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.dynamic_areas.binary_sensor import (  # noqa: E402
    DynamicAreasDarkBinarySensor,
    DynamicAreasOccupiedBinarySensor,
)
from custom_components.dynamic_areas.button import (  # noqa: E402
    DynamicAreasResetOverridesButton,
)
from custom_components.dynamic_areas.const import (  # noqa: E402
    ATTR_ENTITY_ID,
    ATTR_GROUP_ROLE,
    ATTR_GROUP_SCOPE,
    ATTR_IS_DYNAMIC_AREAS_AGGREGATE,
    ATTR_IS_DYNAMIC_AREAS_GROUP,
    ATTR_IS_INHERITED,
    ATTR_IS_KEEP_ON_ACTIVE,
    ATTR_KEEP_ON_ENTITIES,
    CONF_ACTIVE_AFTER,
    CONF_ACTIVE_BEFORE,
    CONF_AREA_RULE_AREA_ID,
    CONF_BLOCK_IF_ANY_LIGHT_ON,
    CONF_BRIGHT_DELAY_SECONDS,
    CONF_CLEAR_DELAY_SECONDS,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_DARK_THRESHOLD_LOW,
    CONF_EXCLUDED_ENTITIES,
    CONF_EXTRA_OCCUPANCY_ENTITIES,
    CONF_FALLBACK_LIGHTING_ENABLED,
    CONF_KEEP_ON_LABEL,
    CONF_MAIN_LIGHTS_LABEL,
    CONF_NIGHT_LIGHTS_LABEL,
    CONF_NO_LUX_BEHAVIOR,
    CONF_PAUSE_ENTITY,
    CONF_PAUSE_STATES,
    CONF_PRESENCE_HOLD,
    CONF_SCOPE_OVERRIDES,
    CONF_SLEEP_CROSSOVER,
    CONF_SLEEP_ENTITY,
    CONF_SLEEP_STATES,
    CONF_TURN_OFF_SCOPE,
    CONF_TURN_ON_ONLY_LABEL,
    CONF_ZONE_AREA_IDS,
    CONF_ZONE_NAME,
    DOMAIN,
    GROUP_ROLE_ALL,
    HOUSE_SCOPE_KEY,
    NO_LUX_ALWAYS_DARK,
    REGISTRY_REBUILD_DEBOUNCE_SECONDS,
    SERVICE_RECOMPUTE,
    SERVICE_RESET_PRESENCE_HOLD,
    SERVICE_SET_AUTO_LIGHTING,
    SIGNAL_REGISTRY_REBUILT,
    SIGNAL_SCOPE_UPDATED,
    SUBENTRY_TYPE_AREA_RULE,
    SUBENTRY_TYPE_ZONE,
    TURN_OFF_AUTOMATION_LIGHTS,
)
from custom_components.dynamic_areas.diagnostics import (  # noqa: E402
    async_get_config_entry_diagnostics,
)
from custom_components.dynamic_areas.light import DynamicAreasLightGroup  # noqa: E402
from custom_components.dynamic_areas.number import (  # noqa: E402
    NUMBER_SPECS,
    DynamicAreasConfigNumber,
)
from custom_components.dynamic_areas.sensor import (  # noqa: E402
    AGGREGATE_SPECS,
    DynamicAreasAggregateSensor,
)
from custom_components.dynamic_areas.switch import (  # noqa: E402
    DynamicAreasAutoLightingSwitch,
    DynamicAreasPresenceHoldSwitch,
)


class TestManagerAndEntities(unittest.IsolatedAsyncioTestCase):
    """Verify full runtime lifecycle, smart groups, aggregates, dark hysteresis, and auto lighting."""

    async def asyncSetUp(self) -> None:
        set_stub_now(datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc))
        self.hass = StubHomeAssistant()

        self.hass.floor_registry.add(StubFloorEntry(floor_id="ground", name="Ground floor", level=0))
        self.hass.area_registry.add(StubAreaEntry(id="living", name="Living room", floor_id="ground"))
        self.hass.area_registry.add(StubAreaEntry(id="pantry", name="Pantry", floor_id="ground"))
        self.hass.area_registry.add(StubAreaEntry(id="wardrobe", name="Wardrobe", floor_id="ground"))

        # Lights
        self.hass.entity_registry.add(StubEntityEntry(entity_id="light.living_main", area_id="living", labels={"main_lights"}, platform="zha"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="light.living_night", area_id="living", labels={"night_lights"}, platform="zha"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="light.living_accent", area_id="living", labels={"accent_lights"}, platform="zha"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="light.pantry_ceiling", area_id="pantry", platform="zha"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="light.wardrobe_main", area_id="wardrobe", labels={"main_lights"}, platform="zha"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="light.wardrobe_accent", area_id="wardrobe", labels={"accent_lights"}, platform="zha"))

        for eid in (
            "light.living_main",
            "light.living_night",
            "light.living_accent",
            "light.pantry_ceiling",
            "light.wardrobe_main",
            "light.wardrobe_accent",
        ):
            self.hass.states.async_set(
                eid,
                "off",
                {"supported_color_modes": ["color_temp"], "min_color_temp_kelvin": 2000, "max_color_temp_kelvin": 6500},
                fire_event=False,
            )

        # Sensors
        self.hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.living_motion", area_id="living", device_class="motion"))
        self.hass.entity_registry.add(
            StubEntityEntry(
                entity_id="binary_sensor.pantry_door",
                area_id="pantry",
                device_class="door",
                labels={"turn_on_only"},
            )
        )
        self.hass.entity_registry.add(
            StubEntityEntry(
                entity_id="media_player.living_tv",
                area_id="living",
                labels={"keep_on"},
            )
        )
        self.hass.entity_registry.add(
            StubEntityEntry(
                entity_id="media_player.living_speaker",
                area_id="living",
                labels={"keep_on"},
            )
        )
        self.hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.wardrobe_motion", area_id="wardrobe", device_class="motion"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_lux_1", area_id="living", device_class="illuminance"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_lux_2", area_id="living", device_class="illuminance"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_temp_1", area_id="living", device_class="temperature"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_temp_2", area_id="living", device_class="temperature"))

        self.hass.states.async_set("binary_sensor.living_motion", "off", fire_event=False)
        self.hass.states.async_set("binary_sensor.pantry_door", "off", fire_event=False)
        self.hass.states.async_set("media_player.living_tv", "off", {"device_class": "tv"}, fire_event=False)
        self.hass.states.async_set("media_player.living_speaker", "idle", {"device_class": "speaker"}, fire_event=False)
        self.hass.states.async_set("binary_sensor.wardrobe_motion", "off", fire_event=False)
        self.hass.states.async_set("sensor.living_lux_1", "80", fire_event=False)
        self.hass.states.async_set("sensor.living_lux_2", "120", fire_event=False)
        self.hass.states.async_set("sensor.living_temp_1", "21.0", fire_event=False)
        self.hass.states.async_set("sensor.living_temp_2", "22.0", fire_event=False)
        self.hass.states.async_set("input_select.house_mode", "Day", fire_event=False)
        self.hass.states.async_set("sun.sun", "above_horizon", {"elevation": 20.0}, fire_event=False)

        self.entry = StubConfigEntry(
            options={
                CONF_MAIN_LIGHTS_LABEL: "main_lights",
                CONF_NIGHT_LIGHTS_LABEL: "night_lights",
                CONF_TURN_ON_ONLY_LABEL: "turn_on_only",
                CONF_KEEP_ON_LABEL: "keep_on",
                CONF_SLEEP_ENTITY: "input_select.house_mode",
                CONF_SLEEP_STATES: ["Night"],
                CONF_SLEEP_CROSSOVER: True,
                CONF_CLEAR_DELAY_SECONDS: 60,
                CONF_DARK_THRESHOLD_LOW: 150,
                CONF_DARK_THRESHOLD_HIGH: 400,
                CONF_BRIGHT_DELAY_SECONDS: 120,
                CONF_NO_LUX_BEHAVIOR: NO_LUX_ALWAYS_DARK,
                CONF_FALLBACK_LIGHTING_ENABLED: False,
                CONF_SCOPE_OVERRIDES: {
                    "area:wardrobe": {
                        CONF_TURN_OFF_SCOPE: TURN_OFF_AUTOMATION_LIGHTS,
                    },
                },
            }
        )
        self.hass.config_entries.add(self.entry)
        await async_setup(self.hass, {})
        await async_setup_entry(self.hass, self.entry)
        self.manager = self.entry.runtime_data

    async def asyncTearDown(self) -> None:
        await async_unload_entry(self.hass, self.entry)

    async def test_smart_light_group_active_only_dimming_and_turn_off(self) -> None:
        group = DynamicAreasLightGroup(self.manager, HOUSE_SCOPE_KEY, GROUP_ROLE_ALL)
        group.hass = self.hass

        # Metadata contract check
        attrs = group.extra_state_attributes
        self.assertTrue(attrs[ATTR_IS_DYNAMIC_AREAS_GROUP])
        self.assertEqual(attrs[ATTR_GROUP_SCOPE], "house")
        self.assertEqual(attrs[ATTR_GROUP_ROLE], "all")
        self.assertIn("light.living_main", attrs[ATTR_ENTITY_ID])

        # Only living_main is ON
        self.hass.states.async_set(
            "light.living_main", "on", {"brightness": 200, "color_temp_kelvin": 3000}, fire_event=True
        )
        self.assertTrue(group.is_on)
        self.assertEqual(group.brightness, 200)
        self.assertEqual(group.color_temp_kelvin, 3000)

        # Dimming while group is already ON targets ONLY active light (never turns on off lights!)
        self.hass.services.calls.clear()
        await group.async_turn_on(brightness_pct=40)
        self.assertEqual(len(self.hass.services.calls), 1)
        self.assertEqual(
            self.hass.services.calls[0],
            ("light", "turn_on", {"brightness_pct": 40, "entity_id": ["light.living_main"]}),
        )

        # Turn off targets ONLY active light
        self.hass.services.calls.clear()
        await group.async_turn_off()
        self.assertEqual(
            self.hass.services.calls[0],
            ("light", "turn_off", {"entity_id": ["light.living_main"]}),
        )

    async def test_aggregate_sensors_and_dark_hysteresis_with_bright_delay(self) -> None:
        temp_spec = AGGREGATE_SPECS[0]
        lux_spec = AGGREGATE_SPECS[2]
        temp_sensor = DynamicAreasAggregateSensor(self.manager, "area:living", temp_spec)
        lux_sensor = DynamicAreasAggregateSensor(self.manager, "area:living", lux_spec)
        dark_sensor = DynamicAreasDarkBinarySensor(self.manager, "area:living")

        self.assertEqual(temp_sensor.native_value, 21.5)
        self.assertTrue(temp_sensor.extra_state_attributes[ATTR_IS_DYNAMIC_AREAS_AGGREGATE])
        self.assertEqual(
            temp_sensor.extra_state_attributes[ATTR_ENTITY_ID],
            ["sensor.living_temp_1", "sensor.living_temp_2"],
        )
        # Illuminance default is min(80, 120) = 80 <= 150 -> dark is True
        self.assertEqual(lux_sensor.native_value, 80)
        self.assertTrue(dark_sensor.is_on)

        # Lux rises to 500 (>= 400 high) -> stays dark until bright_delay (120s) expires!
        self.hass.states.async_set("sensor.living_lux_1", "500", fire_event=True)
        self.hass.states.async_set("sensor.living_lux_2", "550", fire_event=True)
        self.assertTrue(dark_sensor.is_on)
        # All 3 scopes containing living lux sensors (house, floor:ground, area:living) arm bright_delay
        bright_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 120 and not rec[2]]
        self.assertEqual(len(bright_timers), 3)

        # Fire bright timers -> dark transitions to False
        for timer_rec in bright_timers:
            timer_rec[1](None)
        await asyncio.sleep(0)
        self.assertFalse(dark_sensor.is_on)

    async def test_auto_lighting_bare_turn_on_sleep_crossover_and_turn_off_scope(self) -> None:
        # Motion in dark living room -> bare light.turn_on on main_lights (zero-conflict with Dynamic Lighting!)
        self.hass.services.calls.clear()
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)

        turn_on_calls = [c for c in self.hass.services.calls if c[0] == "light" and c[1] == "turn_on"]
        self.assertEqual(len(turn_on_calls), 1)
        self.assertEqual(turn_on_calls[0][2], {"entity_id": ["light.living_main"]})
        self.hass.states.async_set("light.living_main", "on", fire_event=True)

        # Enter Night mode while living room is occupied -> sleep crossover turns ON night_lights then OFF main_lights!
        self.hass.services.calls.clear()
        self.hass.states.async_set("input_select.house_mode", "Night", fire_event=True)
        await asyncio.sleep(0.01)

        light_calls = [c for c in self.hass.services.calls if c[0] == "light"]
        self.assertEqual(
            light_calls,
            [
                ("light", "turn_on", {"entity_id": ["light.living_night"]}),
                ("light", "turn_off", {"entity_id": ["light.living_main"]}),
            ],
        )

        # Wardrobe turn_off_scope = automation_lights: turning off leaves accent light untouched!
        self.hass.states.async_set("input_select.house_mode", "Day", fire_event=True)
        self.hass.states.async_set("light.wardrobe_main", "on", fire_event=False)
        self.hass.states.async_set("light.wardrobe_accent", "on", fire_event=False)
        self.hass.states.async_set("binary_sensor.wardrobe_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.hass.services.calls.clear()
        self.hass.scheduled_callbacks.clear()
        self.hass.states.async_set("binary_sensor.wardrobe_motion", "off", fire_event=True)
        clear_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 60 and not rec[2]]
        self.assertEqual(len(clear_timers), 1)
        clear_timers[0][1](None)
        await asyncio.sleep(0.01)

        off_calls = [c for c in self.hass.services.calls if c[0] == "light" and c[1] == "turn_off"]
        self.assertEqual(off_calls, [("light", "turn_off", {"entity_id": ["light.wardrobe_main"]})])

    async def test_turn_on_only_door_trigger_in_windowless_pantry(self) -> None:
        occ_sensor = DynamicAreasOccupiedBinarySensor(self.manager, "area:pantry")
        dark_sensor = DynamicAreasDarkBinarySensor(self.manager, "area:pantry")
        self.assertTrue(dark_sensor.is_on)  # always_dark default for windowless room

        self.hass.services.calls.clear()
        self.hass.scheduled_callbacks.clear()
        # Door opens -> turns light on and arms clear timer even while door stays open
        self.hass.states.async_set("binary_sensor.pantry_door", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertTrue(occ_sensor.is_on)
        self.assertEqual(
            self.hass.services.calls[0],
            ("light", "turn_on", {"entity_id": ["light.pantry_ceiling"]}),
        )
        self.hass.states.async_set("light.pantry_ceiling", "on", fire_event=True)

        # Clear timer expires across area:pantry, floor:ground, and house while door is STILL open
        self.hass.services.calls.clear()
        clear_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 60 and not rec[2]]
        self.assertEqual(len(clear_timers), 3)
        for timer_rec in clear_timers:
            timer_rec[1](None)
        await asyncio.sleep(0.01)
        self.assertFalse(occ_sensor.is_on)
        self.assertEqual(
            self.hass.services.calls,
            [("light", "turn_off", {"entity_id": ["light.pantry_ceiling"]})],
        )

    async def test_cascading_config_entities_reset_and_presence_hold_auto_reset(self) -> None:
        low_spec = NUMBER_SPECS[1]
        living_low = DynamicAreasConfigNumber(self.manager, "area:living", low_spec)
        reset_btn = DynamicAreasResetOverridesButton(self.manager, "area:living")
        hold_sw = DynamicAreasPresenceHoldSwitch(self.manager, "area:living")

        # Initially inherited from house (150 lx)
        self.assertEqual(living_low.native_value, 150.0)
        self.assertTrue(living_low.extra_state_attributes[ATTR_IS_INHERITED])

        # Cross-bound validation: low > high raises translated ServiceValidationError
        with self.assertRaises(StubServiceValidationError):
            await living_low.async_set_native_value(500.0)

        # Local override persists without triggering entry reload
        await living_low.async_set_native_value(200.0)
        self.assertEqual(living_low.native_value, 200.0)
        self.assertFalse(living_low.extra_state_attributes[ATTR_IS_INHERITED])
        self.assertEqual(self.hass.config_entries.reloaded_entry_ids, [])

        # Reset button restores live inheritance
        await reset_btn.async_press()
        self.assertEqual(living_low.native_value, 150.0)
        self.assertTrue(living_low.extra_state_attributes[ATTR_IS_INHERITED])

        # Presence hold auto-resets when all lights in area are turned off
        self.hass.states.async_set("light.living_main", "on", fire_event=False)
        await hold_sw.async_turn_on()
        self.assertTrue(hold_sw.is_on)
        self.hass.states.async_set("light.living_main", "off", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertFalse(hold_sw.is_on)

    async def test_services_diagnostics_and_stale_device_cleanup(self) -> None:
        await self.hass.services.async_call(
            DOMAIN, SERVICE_SET_AUTO_LIGHTING, {"scope_key": "area:living", "enabled": False}, blocking=True
        )
        auto_sw = DynamicAreasAutoLightingSwitch(self.manager, "area:living")
        self.assertFalse(auto_sw.is_on)

        await self.hass.services.async_call(DOMAIN, SERVICE_RECOMPUTE, {}, blocking=True)
        await self.hass.services.async_call(DOMAIN, SERVICE_RESET_PRESENCE_HOLD, {}, blocking=True)

        with self.assertRaises(StubServiceValidationError):
            await self.hass.services.async_call(
                DOMAIN, SERVICE_SET_AUTO_LIGHTING, {"scope_key": "area:nonexistent", "enabled": True}, blocking=True
            )

        diag = await async_get_config_entry_diagnostics(self.hass, self.entry)
        self.assertIn("area:living", diag["diagnostics"]["scopes"])

        # Active device cannot be removed; stale device can be removed
        active_dev = StubDeviceEntry(
            id="d1", identifiers={(DOMAIN, f"{self.entry.entry_id}_area:living")}
        )
        stale_dev = StubDeviceEntry(
            id="d2", identifiers={(DOMAIN, f"{self.entry.entry_id}_area:deleted_room")}
        )
        self.assertFalse(await async_remove_config_entry_device(self.hass, self.entry, active_dev))
        self.assertTrue(await async_remove_config_entry_device(self.hass, self.entry, stale_dev))

    async def test_block_if_any_light_on_time_window_and_standalone_fallback(self) -> None:
        # Configure block_if_any_light_on + time window (08:00 - 18:30) on living
        await self.manager.async_set_option("area:living", CONF_BLOCK_IF_ANY_LIGHT_ON, True)
        await self.manager.async_set_option("area:living", CONF_ACTIVE_AFTER, "08:00:00")
        await self.manager.async_set_option("area:living", CONF_ACTIVE_BEFORE, "18:30:00")

        # Accent light is already on -> motion must NOT turn on main_lights
        self.hass.states.async_set("light.living_accent", "on", fire_event=False)
        self.hass.services.calls.clear()
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertEqual([c for c in self.hass.services.calls if c[0] == "light"], [])

        # Reset occupancy and turn off accent light; move clock outside window (21:00) -> blocked
        self.hass.states.async_set("light.living_accent", "off", fire_event=False)
        self.hass.states.async_set("binary_sensor.living_motion", "off", fire_event=True)
        for rec in list(self.hass.scheduled_callbacks):
            if not rec[2]:
                rec[1](None)
        await asyncio.sleep(0.01)
        set_stub_now(datetime(2026, 12, 29, 21, 0, tzinfo=timezone.utc))
        self.hass.services.calls.clear()
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertEqual([c for c in self.hass.services.calls if c[0] == "light"], [])

        # Move clock back inside window (10:00) and enable standalone fallback lighting -> sends brightness/kelvin
        self.hass.states.async_set("binary_sensor.living_motion", "off", fire_event=True)
        for rec in list(self.hass.scheduled_callbacks):
            if not rec[2]:
                rec[1](None)
        await asyncio.sleep(0.01)
        set_stub_now(datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc))
        new_opts = dict(self.entry.options)
        new_opts[CONF_FALLBACK_LIGHTING_ENABLED] = True
        self.hass.config_entries.async_update_entry(self.entry, options=new_opts)
        self.hass.services.calls.clear()
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        turn_on_calls = [c for c in self.hass.services.calls if c[0] == "light" and c[1] == "turn_on"]
        self.assertEqual(len(turn_on_calls), 1)
        self.assertIn("brightness_pct", turn_on_calls[0][2])
        self.assertIn("color_temp_kelvin", turn_on_calls[0][2])

    async def test_new_config_entities_floor_exclusion_subentry_grouping_and_pruning(self) -> None:
        from datetime import time as dt_time

        from custom_components.dynamic_areas.const import (
            CONF_DARKNESS_MODE,
            CONF_SCHEDULE_MODE,
            CONF_SLEEP_BEHAVIOR,
            DARKNESS_ALWAYS_DARK,
            SCHEDULE_MODE_TIME_WINDOW,
            SLEEP_BEHAVIOR_DISABLED,
            SUBENTRY_TYPE_ZONE,
        )
        from custom_components.dynamic_areas.entity import add_entities_grouped_by_subentry
        from custom_components.dynamic_areas.number import (
            scope_is_lighting_controller,
            scope_supports_config_entities,
        )
        from custom_components.dynamic_areas.select import (
            INHERITABLE_SELECT_SPECS,
            LOCAL_SELECT_SPECS,
            DynamicAreasConfigSelect,
        )
        from custom_components.dynamic_areas.switch import (
            DynamicAreasBlockIfAnyLightOnSwitch,
        )
        from custom_components.dynamic_areas.time import (
            TIME_SPECS,
            DynamicAreasConfigTime,
        )
        from tests.ha_stubs import StubConfigSubentry, StubEntityEntry

        # House supports CONFIG entities; Floor does NOT; active Areas DO
        self.assertTrue(scope_supports_config_entities(self.manager, "house"))
        self.assertFalse(scope_supports_config_entities(self.manager, "floor:ground"))
        self.assertTrue(scope_supports_config_entities(self.manager, "area:living"))
        self.assertFalse(scope_is_lighting_controller(self.manager, "floor:ground"))

        # Darkness mode: always_dark overrides bright illuminance sensor
        darkness_spec = INHERITABLE_SELECT_SPECS[0]
        darkness_sel = DynamicAreasConfigSelect(self.manager, "area:living", darkness_spec)
        self.hass.states.async_set("sensor.living_lux", "900", fire_event=True)
        await darkness_sel.async_select_option(DARKNESS_ALWAYS_DARK)
        self.assertEqual(darkness_sel.current_option, DARKNESS_ALWAYS_DARK)
        self.assertTrue(self.manager.get_runtime_state("area:living").is_dark)

        # Sleep behavior cascades from House -> Area
        sleep_spec = INHERITABLE_SELECT_SPECS[2]
        house_sleep = DynamicAreasConfigSelect(self.manager, "house", sleep_spec)
        living_sleep = DynamicAreasConfigSelect(self.manager, "area:living", sleep_spec)
        await house_sleep.async_select_option(SLEEP_BEHAVIOR_DISABLED)
        self.assertEqual(living_sleep.current_option, SLEEP_BEHAVIOR_DISABLED)

        # Schedule mode + TimeEntity + BlockIfAnyLightOnSwitch live persistence
        sched_sel = DynamicAreasConfigSelect(
            self.manager, "area:living", LOCAL_SELECT_SPECS[0]
        )
        after_time = DynamicAreasConfigTime(self.manager, "area:living", TIME_SPECS[0])
        before_time = DynamicAreasConfigTime(self.manager, "area:living", TIME_SPECS[1])
        block_sw = DynamicAreasBlockIfAnyLightOnSwitch(self.manager, "area:living")

        await sched_sel.async_select_option(SCHEDULE_MODE_TIME_WINDOW)
        await after_time.async_set_value(dt_time(8, 30))
        await before_time.async_set_value(dt_time(18, 0))
        await block_sw.async_turn_on()
        self.assertEqual(after_time.native_value, dt_time(8, 30))
        self.assertEqual(before_time.native_value, dt_time(18, 0))
        self.assertTrue(block_sw.is_on)
        self.assertTrue(
            self.manager.is_within_active_schedule(
                "area:living", datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
            )
        )
        self.assertFalse(
            self.manager.is_within_active_schedule(
                "area:living", datetime(2026, 12, 29, 20, 0, tzinfo=timezone.utc)
            )
        )

        # Add a Zone claiming living + wardrobe -> verifies subentry grouping + orphan pruning
        stale_uid = f"{self.entry.entry_id}_area:living_auto_lighting"
        self.hass.entity_registry.add(
            StubEntityEntry(
                entity_id="switch.living_room_automatic_lighting",
                platform=DOMAIN,
                unique_id=stale_uid,
                config_entry_id=self.entry.entry_id,
            )
        )
        self.entry.subentries["zone_open"] = StubConfigSubentry(
            subentry_id="zone_open",
            subentry_type=SUBENTRY_TYPE_ZONE,
            title="Open plan",
            data={"name": "Open plan", "area_ids": ["living", "wardrobe"]},
        )
        self.manager.rebuild_topology(initial=False)
        # Orphaned living auto_lighting switch pruned cleanly
        self.assertIsNone(
            self.hass.entity_registry.async_get("switch.living_room_automatic_lighting")
        )

        # Zone entities pass config_subentry_id="zone_open"; hub entities pass none
        recorded_batches: list[tuple[list[Any], str | None]] = []

        def _fake_add(batch: list[Any], *, config_subentry_id: str | None = None) -> None:
            recorded_batches.append((list(batch), config_subentry_id))

        add_entities_grouped_by_subentry(
            _fake_add,
            [
                DynamicAreasBlockIfAnyLightOnSwitch(self.manager, "zone:zone_open"),
                DynamicAreasAutoLightingSwitch(self.manager, "area:pantry"),
            ],
        )
        subentry_ids = {sid for _, sid in recorded_batches}
        self.assertEqual(subentry_ids, {"zone_open", None})

    async def test_scope_device_info_uses_via_device_id_not_via_device(self) -> None:
        self.assertIsNotNone(self.manager.hub_device_id)

        house_entity = DynamicAreasOccupiedBinarySensor(self.manager, HOUSE_SCOPE_KEY)
        floor_entity = DynamicAreasOccupiedBinarySensor(self.manager, "floor:ground")
        area_entity = DynamicAreasOccupiedBinarySensor(self.manager, "area:living")

        self.assertNotIn("via_device", house_entity._attr_device_info)
        self.assertNotIn("via_device_id", house_entity._attr_device_info)

        for child_entity in (floor_entity, area_entity):
            self.assertNotIn("via_device", child_entity._attr_device_info)
            self.assertEqual(
                child_entity._attr_device_info.get("via_device_id"),
                self.manager.hub_device_id,
            )

    async def test_area_rule_and_zone_subentry_bindings_precedence(self) -> None:
        # Pantry discovers binary_sensor.pantry_door via turn_on_only label
        self.assertEqual(
            self.manager.get_turn_on_only_entities("area:pantry"),
            ("binary_sensor.pantry_door",),
        )

        # Attach an Area rule subentry for pantry adding extra occupancy, pause, and light exclusion
        self.hass.states.async_set("input_boolean.pantry_pause", "on", fire_event=False)
        self.entry.subentries["rule_pantry"] = StubConfigSubentry(
            subentry_id="rule_pantry",
            subentry_type=SUBENTRY_TYPE_AREA_RULE,
            title="Pantry",
            data={
                CONF_AREA_RULE_AREA_ID: "pantry",
                CONF_EXTRA_OCCUPANCY_ENTITIES: ["binary_sensor.pantry_door"],
                CONF_PAUSE_ENTITY: "input_boolean.pantry_pause",
                CONF_PAUSE_STATES: ["on"],
                CONF_EXCLUDED_ENTITIES: ["light.pantry_ceiling"],
            },
        )
        self.manager.rebuild_topology(initial=False)

        # Label-discovered turn-on-only remains active while subentry bindings apply cleanly
        self.assertEqual(
            self.manager.get_turn_on_only_entities("area:pantry"),
            ("binary_sensor.pantry_door",),
        )
        self.assertTrue(self.manager.is_scope_paused("area:pantry"))
        pantry_scope = self.manager.get_scope("area:pantry")
        assert pantry_scope is not None
        self.assertIn("binary_sensor.pantry_door", pantry_scope.occupancy_entities)
        self.assertEqual(pantry_scope.light_groups, {})

        # Zone subentry bindings also take precedence while keeping live CONFIG values intact
        self.hass.states.async_set("binary_sensor.zone_pause", "on", fire_event=False)
        self.entry.options[CONF_SCOPE_OVERRIDES]["zone:zone_main"] = {
            CONF_CLEAR_DELAY_SECONDS: 420,
            CONF_EXCLUDED_ENTITIES: ["light.living_accent"],
        }
        self.entry.subentries["zone_main"] = StubConfigSubentry(
            subentry_id="zone_main",
            subentry_type=SUBENTRY_TYPE_ZONE,
            title="Main zone",
            data={
                CONF_ZONE_NAME: "Main zone",
                CONF_ZONE_AREA_IDS: ["living", "wardrobe"],
                CONF_PAUSE_ENTITY: "binary_sensor.zone_pause",
                CONF_PAUSE_STATES: ["on"],
                CONF_EXCLUDED_ENTITIES: [],
            },
        )
        self.manager.rebuild_topology(initial=False)

        self.assertTrue(self.manager.is_scope_paused("zone:zone_main"))
        self.assertEqual(
            self.manager.get_effective_option("zone:zone_main", CONF_CLEAR_DELAY_SECONDS),
            420,
        )
        zone_scope = self.manager.get_scope("zone:zone_main")
        assert zone_scope is not None
        # Empty subentry excluded_entities cleared the legacy exclusion of light.living_accent
        self.assertIn(
            "light.living_accent",
            zone_scope.light_groups[GROUP_ROLE_ALL].resolved_targets,
        )

    async def test_keep_on_holds_occupancy_without_triggering_turn_on(self) -> None:
        occ_sensor = DynamicAreasOccupiedBinarySensor(self.manager, "area:living")
        self.assertEqual(
            occ_sensor.extra_state_attributes[ATTR_KEEP_ON_ENTITIES],
            ["media_player.living_speaker", "media_player.living_tv"],
        )
        self.assertFalse(occ_sensor.extra_state_attributes[ATTR_IS_KEEP_ON_ACTIVE])

        # 1. TV turns on (idle on Google TV menu) while room is VACANT -> does NOT turn on lights or mark occupied
        self.hass.services.calls.clear()
        self.hass.states.async_set("media_player.living_tv", "idle", {"device_class": "tv"}, fire_event=True)
        await asyncio.sleep(0.01)
        self.assertFalse(occ_sensor.is_on)
        self.assertTrue(occ_sensor.extra_state_attributes[ATTR_IS_KEEP_ON_ACTIVE])
        self.assertEqual(self.hass.services.calls, [])

        # 2. Person enters -> motion triggers turn-on even though TV was already on
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertTrue(occ_sensor.is_on)
        self.assertEqual(
            self.hass.services.calls,
            [("light", "turn_on", {"entity_id": ["light.living_main"]})],
        )
        self.hass.states.async_set("light.living_main", "on", fire_event=False)

        # 3. Motion clears while TV stays on (paused) -> NO clear timer armed, room stays occupied
        self.hass.services.calls.clear()
        self.hass.scheduled_callbacks.clear()
        self.hass.states.async_set("media_player.living_tv", "paused", {"device_class": "tv"}, fire_event=True)
        self.hass.states.async_set("binary_sensor.living_motion", "off", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertTrue(occ_sensor.is_on)
        clear_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 60 and not rec[2]]
        self.assertEqual(clear_timers, [])

        # 4. Speaker idle/paused does NOT count as active; TV turns off -> arms normal clear_delay (area, floor, house)
        self.hass.states.async_set("media_player.living_speaker", "paused", {"device_class": "speaker"}, fire_event=True)
        self.hass.states.async_set("media_player.living_tv", "off", {"device_class": "tv"}, fire_event=True)
        await asyncio.sleep(0.01)
        self.assertFalse(occ_sensor.extra_state_attributes[ATTR_IS_KEEP_ON_ACTIVE])
        self.assertTrue(occ_sensor.is_on)
        clear_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 60 and not rec[2]]
        self.assertEqual(len(clear_timers), 3)

        # 5. Clear timers expire -> room becomes vacant and only lighting controller turns lights off
        for timer_rec in clear_timers:
            timer_rec[1](None)
        await asyncio.sleep(0.01)
        self.assertFalse(occ_sensor.is_on)
        self.assertEqual(
            self.hass.services.calls,
            [("light", "turn_off", {"entity_id": ["light.living_main"]})],
        )

        # 6. While occupied + TV active, became_bright STILL turns lights off
        self.hass.services.calls.clear()
        self.hass.scheduled_callbacks.clear()
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.hass.states.async_set("light.living_main", "on", fire_event=False)
        self.hass.states.async_set("media_player.living_tv", "playing", {"device_class": "tv"}, fire_event=True)
        self.hass.states.async_set("binary_sensor.living_motion", "off", fire_event=True)
        await asyncio.sleep(0.01)
        self.hass.services.calls.clear()

        self.hass.states.async_set("sensor.living_lux_1", "500", fire_event=True)
        self.hass.states.async_set("sensor.living_lux_2", "500", fire_event=True)
        await asyncio.sleep(0.01)
        bright_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 120 and not rec[2]]
        self.assertEqual(len(bright_timers), 3)
        for timer_rec in bright_timers:
            timer_rec[1](None)
        await asyncio.sleep(0.01)
        self.assertEqual(
            self.hass.services.calls,
            [("light", "turn_off", {"entity_id": ["light.living_main"]})],
        )

    async def test_registry_change_burst_is_debounced_and_only_notifies_changed_scopes(
        self,
    ) -> None:
        from homeassistant.helpers import (
            dispatcher as ha_dispatcher,
            entity_registry as er,
        )

        dispatched_scopes: list[str] = []
        rebuilt_count = 0

        def _on_rebuilt() -> None:
            nonlocal rebuilt_count
            rebuilt_count += 1

        ha_dispatcher.async_dispatcher_connect(
            self.hass, SIGNAL_REGISTRY_REBUILT, _on_rebuilt
        )
        for scope_key in self.manager.topology.scopes:
            ha_dispatcher.async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_SCOPE_UPDATED}_{scope_key}",
                lambda sk=scope_key: dispatched_scopes.append(sk),
            )

        self.hass.scheduled_callbacks.clear()

        # Simulate bulk label deletion firing 50 entity_registry_updated events in one dispatch
        for idx in range(50):
            entity_id = f"sensor.bulk_unrelated_{idx}"
            self.hass.entity_registry.add(
                StubEntityEntry(entity_id=entity_id, area_id="living", platform="zha")
            )
            self.hass.bus.async_fire(
                er.EVENT_ENTITY_REGISTRY_UPDATED,
                {"action": "update", "entity_id": entity_id},
            )

        # Zero synchronous rebuilds or scope notifications during the burst
        self.assertEqual(rebuilt_count, 0)
        self.assertEqual(dispatched_scopes, [])

        # Exactly one active debounce timer (49 earlier timers were cancelled)
        debounce_timers = [
            rec
            for rec in self.hass.scheduled_callbacks
            if rec[0] == REGISTRY_REBUILD_DEBOUNCE_SECONDS
        ]
        self.assertEqual(len(debounce_timers), 50)
        active_debounce = [rec for rec in debounce_timers if not rec[2]]
        self.assertEqual(len(active_debounce), 1)

        # Firing the debounce timer with no topology change produces zero notifications
        active_debounce[0][1](None)
        self.assertEqual(rebuilt_count, 0)
        self.assertEqual(dispatched_scopes, [])

        # Now remove main_lights label on light.living_main and fire a burst
        self.hass.scheduled_callbacks.clear()
        living_main_entry = self.hass.entity_registry.async_get("light.living_main")
        assert living_main_entry is not None
        living_main_entry.labels.discard("main_lights")
        for _ in range(10):
            self.hass.bus.async_fire(
                er.EVENT_ENTITY_REGISTRY_UPDATED,
                {"action": "update", "entity_id": "light.living_main"},
            )

        active_debounce = [
            rec
            for rec in self.hass.scheduled_callbacks
            if rec[0] == REGISTRY_REBUILD_DEBOUNCE_SECONDS and not rec[2]
        ]
        self.assertEqual(len(active_debounce), 1)
        active_debounce[0][1](None)

        # Only affected scopes (house, floor:ground, area:living) were notified; untouched rooms were skipped
        self.assertEqual(rebuilt_count, 1)
        self.assertEqual(
            set(dispatched_scopes),
            {HOUSE_SCOPE_KEY, "floor:ground", "area:living"},
        )
        self.assertNotIn("area:pantry", dispatched_scopes)
        self.assertNotIn("area:wardrobe", dispatched_scopes)

    async def test_registry_debounce_cancelled_on_direct_rebuild_and_shutdown(self) -> None:
        from homeassistant.helpers import entity_registry as er

        self.hass.scheduled_callbacks.clear()
        self.hass.bus.async_fire(
            er.EVENT_ENTITY_REGISTRY_UPDATED,
            {"action": "update", "entity_id": "light.living_main"},
        )
        pending = [
            rec
            for rec in self.hass.scheduled_callbacks
            if rec[0] == REGISTRY_REBUILD_DEBOUNCE_SECONDS and not rec[2]
        ]
        self.assertEqual(len(pending), 1)

        # Explicit rebuild_topology cancels any obsolete pending debounce timer
        self.manager.rebuild_topology(initial=False)
        self.assertTrue(pending[0][2])

        # Shutdown cancels any pending debounce timer cleanly
        self.hass.scheduled_callbacks.clear()
        self.hass.bus.async_fire(
            er.EVENT_ENTITY_REGISTRY_UPDATED,
            {"action": "update", "entity_id": "light.living_main"},
        )
        pending_after = [
            rec
            for rec in self.hass.scheduled_callbacks
            if rec[0] == REGISTRY_REBUILD_DEBOUNCE_SECONDS and not rec[2]
        ]
        self.assertEqual(len(pending_after), 1)
        await self.manager.async_shutdown()
        self.assertTrue(pending_after[0][2])

    async def test_scope_entity_skips_unchanged_state_writes(self) -> None:
        write_counts: dict[str, int] = {}

        def _attach_counter(entity: Any, label: str) -> None:
            write_counts[label] = 0
            entity.hass = self.hass

            def _count_write() -> None:
                write_counts[label] += 1

            entity.async_write_ha_state = _count_write

        occ_sensor = DynamicAreasOccupiedBinarySensor(self.manager, "area:living")
        temp_sensor = DynamicAreasAggregateSensor(
            self.manager, "area:living", AGGREGATE_SPECS[0]
        )
        light_group = DynamicAreasLightGroup(self.manager, "area:living", GROUP_ROLE_ALL)
        clear_delay_num = DynamicAreasConfigNumber(
            self.manager, "area:living", NUMBER_SPECS[0]
        )

        for entity, label in (
            (occ_sensor, "occupied"),
            (temp_sensor, "temperature"),
            (light_group, "light_group"),
            (clear_delay_num, "clear_delay"),
        ):
            _attach_counter(entity, label)
            await entity.async_added_to_hass()

        # Motion changes occupancy only -> only occupied binary sensor writes state
        self.hass.states.async_set("binary_sensor.living_motion", "on", fire_event=True)
        await asyncio.sleep(0.01)
        self.assertEqual(write_counts["occupied"], 1)
        self.assertEqual(write_counts["temperature"], 0)
        self.assertEqual(write_counts["light_group"], 0)
        self.assertEqual(write_counts["clear_delay"], 0)

        # House clear_delay cascades -> only clear_delay number writes state
        await self.manager.async_set_option(
            HOUSE_SCOPE_KEY, CONF_CLEAR_DELAY_SECONDS, 90
        )
        self.assertEqual(write_counts["clear_delay"], 1)
        self.assertEqual(write_counts["occupied"], 1)
        self.assertEqual(write_counts["temperature"], 0)
        self.assertEqual(write_counts["light_group"], 0)

        # Member light turns on -> only light group writes state
        self.hass.states.async_set(
            "light.living_main", "on", {"brightness": 180}, fire_event=True
        )
        self.assertEqual(write_counts["light_group"], 1)
        self.assertEqual(write_counts["occupied"], 1)
        self.assertEqual(write_counts["temperature"], 0)
        self.assertEqual(write_counts["clear_delay"], 1)


if __name__ == "__main__":
    unittest.main()
