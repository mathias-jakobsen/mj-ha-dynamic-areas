"""Unit tests for Dynamic Areas config flow, reconfigure flow, options flow, and zone subentries."""

from __future__ import annotations

import unittest

from tests.ha_stubs import (
    StubAreaEntry,
    StubConfigEntry,
    StubConfigSubentry,
    StubFloorEntry,
    StubHomeAssistant,
    StubLabelEntry,
    install_ha_stubs,
)

install_ha_stubs()

from homeassistant.config_entries import AbortFlow  # noqa: E402

from custom_components.dynamic_areas.config_flow import (  # noqa: E402
    CONF_TARGET_SCOPE,
    DynamicAreasConfigFlow,
    DynamicAreasOptionsFlow,
    DynamicAreasZoneSubentryFlow,
)
from custom_components.dynamic_areas.const import (  # noqa: E402
    CONF_EXCLUDED_AREAS,
    CONF_FALLBACK_LIGHTING_ENABLED,
    CONF_MAIN_LIGHTS_LABEL,
    CONF_PAUSE_ENTITY,
    CONF_SCOPE_OVERRIDES,
    CONF_SLEEP_ENTITY,
    CONF_ZONE_AREA_IDS,
    CONF_ZONE_NAME,
    DOMAIN,
    SUBENTRY_TYPE_ZONE,
)
from custom_components.dynamic_areas.manager import DynamicAreasManager  # noqa: E402


class TestConfigAndSubentryFlows(unittest.IsolatedAsyncioTestCase):
    """Verify user setup, reconfigure, menu options flow, and custom zone subentry flow."""

    def setUp(self) -> None:
        self.hass = StubHomeAssistant()
        self.hass.floor_registry.add(StubFloorEntry(floor_id="ground", name="Ground floor", level=0))
        self.hass.label_registry.add(StubLabelEntry(label_id="main_lights", name="Main lights"))
        self.hass.label_registry.add(StubLabelEntry(label_id="accent_lights", name="Accent lights"))
        self.hass.label_registry.add(StubLabelEntry(label_id="night_lights", name="Night lights"))
        self.hass.area_registry.add(StubAreaEntry(id="living", name="Living room", floor_id="ground"))
        self.hass.area_registry.add(StubAreaEntry(id="kitchen", name="Kitchen", floor_id="ground"))
        self.hass.area_registry.add(StubAreaEntry(id="entrance", name="Entrance", floor_id="ground"))

    async def test_user_zero_config_and_duplicate_abort(self) -> None:
        flow = DynamicAreasConfigFlow()
        flow.hass = self.hass

        form = await flow.async_step_user()
        self.assertEqual(form["type"], "form")
        self.assertEqual(form["step_id"], "user")

        created = await flow.async_step_user({})
        self.assertEqual(created["type"], "create_entry")
        self.assertEqual(created["title"], "Dynamic Areas")

        # Duplicate entry aborts cleanly
        flow2 = DynamicAreasConfigFlow()
        flow2.hass = self.hass
        flow2._configured_ids.add(DOMAIN)
        with self.assertRaises(AbortFlow) as exc:
            await flow2.async_step_user()
        self.assertEqual(exc.exception.reason, "already_configured")

    async def test_reconfigure_and_options_flow_menu(self) -> None:
        entry = StubConfigEntry(options={CONF_MAIN_LIGHTS_LABEL: "main_lights"})
        manager = DynamicAreasManager(self.hass, entry)
        manager.rebuild_topology(initial=True)
        entry.runtime_data = manager

        reconf = DynamicAreasConfigFlow()
        reconf.hass = self.hass
        reconf._reconfigure_entry = entry
        result = await reconf.async_step_reconfigure(
            {CONF_MAIN_LIGHTS_LABEL: "main_lights", CONF_EXCLUDED_AREAS: ["entrance"]}
        )
        self.assertEqual(result["type"], "abort")
        self.assertEqual(result["reason"], "reconfigure_successful")
        self.assertEqual(entry.options[CONF_EXCLUDED_AREAS], ["entrance"])

        opts = DynamicAreasOptionsFlow()
        opts.hass = self.hass
        opts.config_entry = entry
        menu = await opts.async_step_init()
        self.assertEqual(menu["type"], "menu")
        self.assertIn("scope_select", menu["menu_options"])

        modes = await opts.async_step_modes_sleep({CONF_SLEEP_ENTITY: "input_select.house_mode"})
        self.assertEqual(modes["type"], "create_entry")
        self.assertEqual(modes["data"][CONF_SLEEP_ENTITY], "input_select.house_mode")

        fallback = await opts.async_step_aggregates_fallback(
            {CONF_FALLBACK_LIGHTING_ENABLED: True}
        )
        self.assertTrue(fallback["data"][CONF_FALLBACK_LIGHTING_ENABLED])

        # Scope entity bindings step
        scope_form = await opts.async_step_scope_select({CONF_TARGET_SCOPE: "area:living"})
        self.assertEqual(scope_form["step_id"], "scope_rules")
        saved_scope = await opts.async_step_scope_rules(
            {CONF_PAUSE_ENTITY: "binary_sensor.gaming_mode"}
        )
        self.assertEqual(
            saved_scope["data"][CONF_SCOPE_OVERRIDES]["area:living"][CONF_PAUSE_ENTITY],
            "binary_sensor.gaming_mode",
        )

    async def test_zone_subentry_validation_and_reconfigure(self) -> None:
        existing_sub = StubConfigSubentry(
            subentry_id="zone_1",
            subentry_type=SUBENTRY_TYPE_ZONE,
            title="Open plan",
            data={CONF_ZONE_NAME: "Open plan", CONF_ZONE_AREA_IDS: ["living", "kitchen"]},
        )
        entry = StubConfigEntry(subentries={"zone_1": existing_sub})

        sub_flow = DynamicAreasZoneSubentryFlow()
        sub_flow.hass = self.hass
        sub_flow._parent_entry = entry

        # Validation: <2 areas rejected
        err_min = await sub_flow.async_step_user(
            {CONF_ZONE_NAME: "Too small", CONF_ZONE_AREA_IDS: ["entrance"]}
        )
        self.assertEqual(err_min["errors"][CONF_ZONE_AREA_IDS], "min_two_areas")

        # Validation: overlapping area rejected
        err_dup = await sub_flow.async_step_user(
            {CONF_ZONE_NAME: "Conflict", CONF_ZONE_AREA_IDS: ["living", "entrance"]}
        )
        self.assertEqual(err_dup["errors"][CONF_ZONE_AREA_IDS], "area_already_in_zone")

        # Reconfigure existing zone to include entrance succeeds
        sub_flow._reconfigure_subentry = existing_sub
        updated = await sub_flow.async_step_reconfigure(
            {
                CONF_ZONE_NAME: "Ground open plan",
                CONF_ZONE_AREA_IDS: ["living", "kitchen", "entrance"],
            }
        )
        self.assertEqual(updated["type"], "abort")
        self.assertEqual(updated["reason"], "reconfigure_successful")
        self.assertEqual(existing_sub.title, "Ground open plan")
        self.assertEqual(
            existing_sub.data[CONF_ZONE_AREA_IDS], ["living", "kitchen", "entrance"]
        )

    async def test_scope_entity_pickers_filter_to_area_and_global_helpers(self) -> None:
        from custom_components.dynamic_areas.config_flow import _collect_scoped_entities
        from tests.ha_stubs import StubDeviceEntry, StubEntityEntry

        self.hass.device_registry.add(StubDeviceEntry(id="dev_living", area_id="living"))
        self.hass.device_registry.add(StubDeviceEntry(id="dev_kitchen", area_id="kitchen"))
        self.hass.entity_registry.add(
            StubEntityEntry(entity_id="binary_sensor.living_door", device_id="dev_living")
        )
        self.hass.entity_registry.add(
            StubEntityEntry(entity_id="binary_sensor.kitchen_door", device_id="dev_kitchen")
        )
        self.hass.entity_registry.add(
            StubEntityEntry(entity_id="input_select.house_mode", area_id=None)
        )
        self.hass.entity_registry.add(
            StubEntityEntry(entity_id="schedule.daytime", area_id=None)
        )

        # Strict area scoping excludes other rooms and global unassigned entities
        strict_triggers = _collect_scoped_entities(
            self.hass,
            frozenset({"living"}),
            domains=("binary_sensor", "input_boolean"),
            include_unassigned=False,
        )
        self.assertEqual(strict_triggers, ["binary_sensor.living_door"])

        # Pause/schedule scoping includes living + global unassigned helpers, excludes kitchen
        pause_candidates = _collect_scoped_entities(
            self.hass,
            frozenset({"living"}),
            domains=("binary_sensor", "input_select"),
            include_unassigned=True,
        )
        self.assertEqual(
            pause_candidates,
            ["binary_sensor.living_door", "input_select.house_mode"],
        )

        schedule_candidates = _collect_scoped_entities(
            self.hass,
            frozenset({"living"}),
            domains=("schedule", "binary_sensor"),
            include_unassigned=True,
        )
        self.assertEqual(
            schedule_candidates,
            ["binary_sensor.living_door", "schedule.daytime"],
        )


if __name__ == "__main__":
    unittest.main()
