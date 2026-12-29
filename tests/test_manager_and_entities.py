"""End-to-end async tests for DynamicAreasManager, smart light groups, sensors, automation, and services."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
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
    CONF_ACTIVE_AFTER,
    CONF_ACTIVE_BEFORE,
    CONF_BLOCK_IF_ANY_LIGHT_ON,
    CONF_BRIGHT_DELAY_SECONDS,
    CONF_CLEAR_DELAY_SECONDS,
    CONF_DARK_THRESHOLD_HIGH,
    CONF_DARK_THRESHOLD_LOW,
    CONF_FALLBACK_LIGHTING_ENABLED,
    CONF_MAIN_LIGHTS_LABEL,
    CONF_NIGHT_LIGHTS_LABEL,
    CONF_NO_LUX_BEHAVIOR,
    CONF_PAUSE_ENTITY,
    CONF_PRESENCE_HOLD,
    CONF_SCOPE_OVERRIDES,
    CONF_SLEEP_CROSSOVER,
    CONF_SLEEP_ENTITY,
    CONF_SLEEP_STATES,
    CONF_TURN_OFF_SCOPE,
    CONF_TURN_ON_ONLY_ENTITIES,
    CONF_ZONE_AREA_IDS,
    CONF_ZONE_NAME,
    DOMAIN,
    GROUP_ROLE_ALL,
    HOUSE_SCOPE_KEY,
    NO_LUX_ALWAYS_DARK,
    SERVICE_RECOMPUTE,
    SERVICE_RESET_PRESENCE_HOLD,
    SERVICE_SET_AUTO_LIGHTING,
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
        self.hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.pantry_door", area_id="pantry", device_class="door"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="binary_sensor.wardrobe_motion", area_id="wardrobe", device_class="motion"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_lux_1", area_id="living", device_class="illuminance"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_lux_2", area_id="living", device_class="illuminance"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_temp_1", area_id="living", device_class="temperature"))
        self.hass.entity_registry.add(StubEntityEntry(entity_id="sensor.living_temp_2", area_id="living", device_class="temperature"))

        self.hass.states.async_set("binary_sensor.living_motion", "off", fire_event=False)
        self.hass.states.async_set("binary_sensor.pantry_door", "off", fire_event=False)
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
                    "area:pantry": {
                        CONF_TURN_ON_ONLY_ENTITIES: ["binary_sensor.pantry_door"],
                    },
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

        # Clear timer expires while door is STILL open -> turns light off cleanly
        self.hass.services.calls.clear()
        clear_timers = [rec for rec in self.hass.scheduled_callbacks if rec[0] == 60 and not rec[2]]
        self.assertEqual(len(clear_timers), 1)
        clear_timers[0][1](None)
        await asyncio.sleep(0.01)
        self.assertFalse(occ_sensor.is_on)
        self.assertEqual(
            self.hass.services.calls[0],
            ("light", "turn_off", {"entity_id": ["light.pantry_ceiling"]}),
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


if __name__ == "__main__":
    unittest.main()
