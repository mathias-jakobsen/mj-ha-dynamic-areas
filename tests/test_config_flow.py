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
    DynamicAreasAreaRuleSubentryFlow,
    DynamicAreasConfigFlow,
    DynamicAreasOptionsFlow,
    DynamicAreasZoneSubentryFlow,
)
from custom_components.dynamic_areas.const import (  # noqa: E402
    CONF_AREA_RULE_AREA_ID,
    CONF_CLEAR_DELAY_SECONDS,
    CONF_EXCLUDED_AREAS,
    CONF_EXCLUDED_ENTITIES,
    CONF_EXTRA_OCCUPANCY_ENTITIES,
    CONF_FALLBACK_LIGHTING_ENABLED,
    CONF_KEEP_ON_LABEL,
    CONF_MAIN_LIGHTS_LABEL,
    CONF_PAUSE_ENTITY,
    CONF_PAUSE_STATES,
    CONF_SCOPE_OVERRIDES,
    CONF_SLEEP_ENTITY,
    CONF_TURN_ON_ONLY_LABEL,
    CONF_ZONE_AREA_IDS,
    CONF_ZONE_NAME,
    DOMAIN,
    LEGACY_CONF_TURN_ON_ONLY_ENTITIES,
    SUBENTRY_TYPE_AREA_RULE,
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
        self.hass.label_registry.add(StubLabelEntry(label_id="turn_on_only", name="Turn on only"))
        self.hass.label_registry.add(StubLabelEntry(label_id="keep_on", name="Keep on"))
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
        reconf_form = await reconf.async_step_reconfigure()
        self.assertEqual(reconf_form["type"], "form")
        self.assertEqual(reconf_form["step_id"], "reconfigure")
        result = await reconf.async_step_reconfigure(
            {
                "light_role_labels": {CONF_MAIN_LIGHTS_LABEL: "main_lights"},
                "occupancy_trigger_labels": {
                    CONF_TURN_ON_ONLY_LABEL: "turn_on_only",
                    CONF_KEEP_ON_LABEL: "keep_on",
                },
                "exclusions": {CONF_EXCLUDED_AREAS: ["entrance"]},
            }
        )
        self.assertEqual(result["type"], "abort")
        self.assertEqual(result["reason"], "reconfigure_successful")
        self.assertEqual(entry.options[CONF_TURN_ON_ONLY_LABEL], "turn_on_only")
        self.assertEqual(entry.options[CONF_KEEP_ON_LABEL], "keep_on")
        self.assertEqual(entry.options[CONF_EXCLUDED_AREAS], ["entrance"])

        opts = DynamicAreasOptionsFlow()
        opts.hass = self.hass
        opts.config_entry = entry
        menu = await opts.async_step_init()
        self.assertEqual(menu["type"], "menu")
        self.assertEqual(
            menu["menu_options"],
            ["labels_exclusions", "modes_sleep", "aggregates_fallback"],
        )
        self.assertNotIn("scope_select", menu["menu_options"])

        labels_form = await opts.async_step_labels_exclusions()
        self.assertEqual(labels_form["type"], "form")
        self.assertEqual(labels_form["step_id"], "labels_exclusions")
        labels_res = await opts.async_step_labels_exclusions(
            {
                "light_role_labels": {CONF_MAIN_LIGHTS_LABEL: "main_lights"},
                "occupancy_trigger_labels": {
                    CONF_TURN_ON_ONLY_LABEL: "turn_on_only",
                    CONF_KEEP_ON_LABEL: "keep_on",
                },
                "exclusions": {},
            }
        )
        self.assertEqual(labels_res["type"], "create_entry")
        self.assertEqual(labels_res["data"][CONF_TURN_ON_ONLY_LABEL], "turn_on_only")
        self.assertEqual(labels_res["data"][CONF_KEEP_ON_LABEL], "keep_on")

        supported_subentries = DynamicAreasConfigFlow.async_get_supported_subentry_types(entry)
        self.assertEqual(
            set(supported_subentries.keys()),
            {SUBENTRY_TYPE_ZONE, SUBENTRY_TYPE_AREA_RULE},
        )

        modes = await opts.async_step_modes_sleep({CONF_SLEEP_ENTITY: "input_select.house_mode"})
        self.assertEqual(modes["type"], "create_entry")
        self.assertEqual(modes["data"][CONF_SLEEP_ENTITY], "input_select.house_mode")

        fallback = await opts.async_step_aggregates_fallback(
            {CONF_FALLBACK_LIGHTING_ENABLED: True}
        )
        self.assertTrue(fallback["data"][CONF_FALLBACK_LIGHTING_ENABLED])

    async def test_zone_subentry_validation_and_two_step_reconfigure(self) -> None:
        existing_sub = StubConfigSubentry(
            subentry_id="zone_1",
            subentry_type=SUBENTRY_TYPE_ZONE,
            title="Open plan",
            data={CONF_ZONE_NAME: "Open plan", CONF_ZONE_AREA_IDS: ["living", "kitchen"]},
        )
        entry = StubConfigEntry(
            options={
                CONF_SCOPE_OVERRIDES: {
                    "zone:zone_1": {
                        CONF_CLEAR_DELAY_SECONDS: 300,
                        CONF_PAUSE_ENTITY: "binary_sensor.legacy_pause",
                    }
                }
            },
            subentries={"zone_1": existing_sub},
        )
        self.hass.config_entries.add(entry)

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

        # Two-step create: user -> rules
        self.hass.area_registry.add(StubAreaEntry(id="hall", name="Hall", floor_id="ground"))
        create_flow = DynamicAreasZoneSubentryFlow()
        create_flow.hass = self.hass
        create_flow._parent_entry = entry
        step2 = await create_flow.async_step_user(
            {CONF_ZONE_NAME: "Entry zone", CONF_ZONE_AREA_IDS: ["entrance", "hall"]}
        )
        self.assertEqual(step2["type"], "form")
        self.assertEqual(step2["step_id"], "rules")
        created = await create_flow.async_step_rules(
            {
                CONF_PAUSE_ENTITY: "binary_sensor.cleaning_mode",
                CONF_PAUSE_STATES: ["on"],
                CONF_EXCLUDED_ENTITIES: ["sensor.hall_utility_temp"],
            }
        )
        self.assertEqual(created["type"], "create_entry")
        self.assertEqual(created["title"], "Entry zone")
        self.assertEqual(created["data"][CONF_PAUSE_ENTITY], "binary_sensor.cleaning_mode")
        self.assertEqual(
            created["data"][CONF_EXCLUDED_ENTITIES], ["sensor.hall_utility_temp"]
        )

        # Two-step reconfigure existing zone: reconfigure -> reconfigure_rules (migrates & prunes legacy binding)
        sub_flow._reconfigure_subentry = existing_sub
        reconf_step2 = await sub_flow.async_step_reconfigure(
            {
                CONF_ZONE_NAME: "Ground open plan",
                CONF_ZONE_AREA_IDS: ["living", "kitchen", "entrance"],
            }
        )
        self.assertEqual(reconf_step2["type"], "form")
        self.assertEqual(reconf_step2["step_id"], "reconfigure_rules")
        updated = await sub_flow.async_step_reconfigure_rules(
            {
                CONF_PAUSE_ENTITY: "binary_sensor.gaming_mode",
                CONF_PAUSE_STATES: ["on"],
            }
        )
        self.assertEqual(updated["type"], "abort")
        self.assertEqual(updated["reason"], "reconfigure_successful")
        self.assertEqual(existing_sub.title, "Ground open plan")
        self.assertEqual(
            existing_sub.data[CONF_ZONE_AREA_IDS], ["living", "kitchen", "entrance"]
        )
        self.assertEqual(existing_sub.data[CONF_PAUSE_ENTITY], "binary_sensor.gaming_mode")
        # Legacy binding key pruned while live CONFIG value remains intact
        self.assertEqual(
            entry.options[CONF_SCOPE_OVERRIDES]["zone:zone_1"],
            {CONF_CLEAR_DELAY_SECONDS: 300},
        )

    async def test_area_rule_subentry_create_validation_and_reconfigure(self) -> None:
        zone_sub = StubConfigSubentry(
            subentry_id="zone_1",
            subentry_type=SUBENTRY_TYPE_ZONE,
            title="Open plan",
            data={CONF_ZONE_NAME: "Open plan", CONF_ZONE_AREA_IDS: ["living", "kitchen"]},
        )
        entry = StubConfigEntry(
            options={
                CONF_SCOPE_OVERRIDES: {
                    "area:entrance": {
                        CONF_CLEAR_DELAY_SECONDS: 120,
                        LEGACY_CONF_TURN_ON_ONLY_ENTITIES: ["binary_sensor.entrance_door"],
                    }
                }
            },
            subentries={"zone_1": zone_sub},
        )
        self.hass.config_entries.add(entry)

        flow = DynamicAreasAreaRuleSubentryFlow()
        flow.hass = self.hass
        flow._parent_entry = entry

        # Reject area claimed by a zone
        err_zone = await flow.async_step_user({CONF_AREA_RULE_AREA_ID: "living"})
        self.assertEqual(err_zone["errors"][CONF_AREA_RULE_AREA_ID], "area_already_in_zone")

        # Reject unknown area
        err_missing = await flow.async_step_user({CONF_AREA_RULE_AREA_ID: "nonexistent"})
        self.assertEqual(err_missing["errors"][CONF_AREA_RULE_AREA_ID], "area_not_found")

        # Create area rule for standalone entrance: user -> rules
        step2 = await flow.async_step_user({CONF_AREA_RULE_AREA_ID: "entrance"})
        self.assertEqual(step2["type"], "form")
        self.assertEqual(step2["step_id"], "rules")
        created = await flow.async_step_rules(
            {
                CONF_EXTRA_OCCUPANCY_ENTITIES: ["binary_sensor.entrance_presence"],
            }
        )
        self.assertEqual(created["type"], "create_entry")
        self.assertEqual(created["title"], "Entrance")
        self.assertEqual(created["data"][CONF_AREA_RULE_AREA_ID], "entrance")
        self.assertNotIn(LEGACY_CONF_TURN_ON_ONLY_ENTITIES, created["data"])
        self.assertEqual(
            created["data"][CONF_EXTRA_OCCUPANCY_ENTITIES],
            ["binary_sensor.entrance_presence"],
        )
        # Legacy binding pruned, live CONFIG clear_delay preserved
        self.assertEqual(
            entry.options[CONF_SCOPE_OVERRIDES]["area:entrance"],
            {CONF_CLEAR_DELAY_SECONDS: 120},
        )

        # Register the new subentry on entry -> now no eligible standalone areas remain
        rule_sub = StubConfigSubentry(
            subentry_id="rule_entrance",
            subentry_type=SUBENTRY_TYPE_AREA_RULE,
            title="Entrance",
            data=created["data"],
        )
        entry.subentries["rule_entrance"] = rule_sub

        flow_dup = DynamicAreasAreaRuleSubentryFlow()
        flow_dup.hass = self.hass
        flow_dup._parent_entry = entry
        abort_empty = await flow_dup.async_step_user()
        self.assertEqual(abort_empty["type"], "abort")
        self.assertEqual(abort_empty["reason"], "no_areas_available")

        # Direct 1-click reconfigure updates bindings cleanly
        flow_reconf = DynamicAreasAreaRuleSubentryFlow()
        flow_reconf.hass = self.hass
        flow_reconf._parent_entry = entry
        flow_reconf._reconfigure_subentry = rule_sub
        reconf_form = await flow_reconf.async_step_reconfigure()
        self.assertEqual(reconf_form["type"], "form")
        self.assertEqual(reconf_form["step_id"], "reconfigure")
        reconf_done = await flow_reconf.async_step_reconfigure(
            {
                CONF_PAUSE_ENTITY: "input_boolean.entrance_pause",
                CONF_PAUSE_STATES: ["on"],
            }
        )
        self.assertEqual(reconf_done["type"], "abort")
        self.assertEqual(reconf_done["reason"], "reconfigure_successful")
        self.assertNotIn(LEGACY_CONF_TURN_ON_ONLY_ENTITIES, rule_sub.data)
        self.assertEqual(rule_sub.data[CONF_PAUSE_ENTITY], "input_boolean.entrance_pause")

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
