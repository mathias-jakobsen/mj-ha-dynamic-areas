# Changelog

All notable changes to Dynamic Areas are documented in this file.

## [v1.2.0] - 2027-01-02

### Added
- **Label-driven keep-on entities and devices:** Added a hub-level **Keep-on label** option under **Labels and exclusions** (and **Reconfigure**) so labeled entities or devices (such as a TV) hold an already-occupied area or zone active without ever turning lights on by themselves, arming the normal clear delay once inactive while still allowing daylight turn-off (`became_bright`). Uses smart domain-aware active evaluation and prefers `media_player` entities when a multi-entity media device is labeled.
- **Global turn-on-only trigger label:** Added a hub-level **Turn-on-only trigger label** option that discovers labeled `binary_sensor` and `input_boolean` triggers strictly within each entity's own area and owning zone (never inheriting area-level labels).

### Changed
- **Unified label-based turn-on-only configuration:** Replaced the per-scope `turn_on_only_entities` binding field on Zone and Area rule subentries with the global **Turn-on-only trigger label** option, silently pruning legacy `turn_on_only_entities` keys on reconfigure.

### Improved
- **Sectioned Labels and exclusions form:** Split **Labels and exclusions** (and **Reconfigure**) into three native Home Assistant sections — **Light role labels**, **Occupancy and trigger labels**, and **Exclusions** — with clear English and Danish section titles and field descriptions separating non-light triggers and keep-on entities from light roles.

### Fixed
- **Debounced registry updates and deduplicated entity state writes (#1):** Added trailing-edge debouncing (`0.1 s`) to `_on_registry_change` so bulk registry mutations (such as deleting a label attached to dozens of entities) coalesce into a single deferred topology rebuild, preventing Home Assistant Core's 10,000-event endless-loop safeguard error. Also diffed changed scopes during debounced rebuilds, avoided redundant state-listener re-subscriptions, and skipped unchanged `async_write_ha_state()` writes on Dynamic Areas scope entities.
- **Home Assistant 2028.2.0 light constant deprecations:** Migrated `light.py` from deprecated `ATTR_*` imports to `LightEntityStateAttribute` and `LightEntityCapabilityAttribute` with a backwards-compatible fallback for Home Assistant 2026.3+.

## [v1.2.0-beta02] - 2027-01-02

### Improved
- **Sectioned Labels and exclusions form:** Split **Labels and exclusions** (and **Reconfigure**) into three native Home Assistant sections — **Light role labels**, **Occupancy and trigger labels**, and **Exclusions** — with clear English and Danish section titles and field descriptions separating non-light triggers and keep-on entities from light roles.

## [v1.2.0-beta01] - 2027-01-02

### Added
- **Label-driven keep-on entities and devices:** Added a hub-level **Keep-on label** option under **Labels and exclusions** (and **Reconfigure**) so labeled entities or devices (such as a TV) hold an already-occupied area or zone active without ever turning lights on by themselves, arming the normal clear delay once inactive while still allowing daylight turn-off (`became_bright`). Uses smart domain-aware active evaluation and prefers `media_player` entities when a multi-entity media device is labeled.
- **Global turn-on-only trigger label:** Added a hub-level **Turn-on-only trigger label** option that discovers labeled `binary_sensor` and `input_boolean` triggers strictly within each entity's own area and owning zone (never inheriting area-level labels).

### Changed
- **Unified label-based turn-on-only configuration:** Replaced the per-scope `turn_on_only_entities` binding field on Zone and Area rule subentries with the global **Turn-on-only trigger label** option, silently pruning legacy `turn_on_only_entities` keys on reconfigure.

### Fixed
- **Home Assistant 2028.2.0 light constant deprecations:** Migrated `light.py` from deprecated `ATTR_*` imports to `LightEntityStateAttribute` and `LightEntityCapabilityAttribute` with a backwards-compatible fallback for Home Assistant 2026.3+.

## [v1.1.0] - 2026-12-30

### Added
- **Direct entity bindings on Zone subentries:** Creating or reconfiguring a **Zone** subentry now includes a second step for scoped entity bindings (turn-on-only triggers, extra occupancy sensors, local pause entity and states, active schedule entity, and per-zone excluded entities) directly on the zone itself.
- **Optional Area rule subentries (`area_rule`):** Added a lightweight **Add area rule** subentry flow for standalone areas that need custom entity bindings, providing one-click **Reconfigure** directly from the Dynamic Areas integration page without creating duplicate devices or cluttering areas that use default behavior.

### Changed
- **Focused hub options menu:** Removed the redundant **Area and zone rules** entry from the hub **Configure** menu now that per-zone and per-area entity bindings live directly on **Zone** and **Area rule** subentries. Existing legacy `scope_overrides` bindings continue to work seamlessly at runtime and automatically pre-fill and migrate when edited through a subentry.

### Fixed
- **Clean reload teardown for startup listener:** Cleared the one-shot `homeassistant_started` listener reference once fired (and skipped registering it when Home Assistant is already running), eliminating the `Unable to remove unknown job listener` log error when reloading the integration.

## [v1.0.1] - 2026-12-30

### Fixed
- **Home Assistant 2026.12+ device registry compatibility (`via_device_id`):** Replaced the deprecated `via_device` identifier tuple in `DeviceInfo` with `via_device_id` pointing to the registered House hub device ID, eliminating the Home Assistant 2027.8.0 deprecation warning during entity setup.

## [v1.0.0] - 2026-12-29

### Added
- **Automatic House, Floor, and Area hierarchy with custom Zones:** Discovers floors, areas, devices (including child sub-devices), and entities directly from Home Assistant registries under one hub entry, plus native Zone subentries for combining connected open-plan rooms into shared lighting zones.
- **Smart network-optimized light groups:** Creates active-only light groups per scope that only dim, recolor, or turn off currently lit lights, preserves hardware multicast groups (ZHA, Philips Hue, deCONZ, Zigbee2MQTT), respects hidden and disabled entities, and optionally creates `main`, `accent`, and `night` role groups where labels match.
- **Aggregate climate and illuminance sensors:** Exposes outlier-safe temperature, humidity, and illuminance aggregates (`median`, `mean`, `min`, `max`) with underlying source entity lists, bounds, and active source counts for dashboard drill-down popups.
- **Occupancy and dark hysteresis detection:** Combines motion, occupancy, and turn-on-only door triggers with configurable clear delays and separate low/high lux thresholds, bright turn-off delays, and per-scope fallbacks (`always_dark` or `follow_sun`).
- **Built-in automatic lighting with zero-conflict Dynamic Lighting handoff:** Sends bare `light.turn_on` commands by default for zero-flash circadian handoff, with optional standalone fallback brightness and color, sleep crossover between main and night lights, turn-off scope selection, pause entities, and everyday **Keep lights on** switches.
- **Cascading live configuration entities:** Exposes live-persisted configuration entities (clear delay, dark thresholds, bright delay, darkness mode, sleep behavior, active schedule, time windows, turn-on guard, and reset buttons) inheriting cleanly from House defaults to zones and areas without reloads.
- **Home Assistant Platinum quality scale and HACS compliance:** Includes official Home Assistant integration categories, local brand icons (`256x256` and `512x512`), full English and Danish translations, downloadable diagnostics, and automated `hassfest`, HACS, and unit test validation.

### Improved
- **Focused Options Flow and scoped entity pickers:** Simplified per-scope options to entity bindings only and filtered entity pickers strictly to the selected area or zone (plus unassigned global helpers for pause and schedule entities).
- **Clean entity IDs and device topology:** Kept floor devices focused on aggregates, attached zone devices cleanly under their zone subentries, avoided duplicated area prefixes on entity IDs, and automatically pruned stale entities when topology changes.

### Fixed
- **Home Assistant 2026.12+ registry and validation compatibility:** Resolved device registry lookups, label and floor dropdown selectors, startup registry event storms, `ColorTempSelectorUnit` imports, `CONFIG_SCHEMA`, and `hassfest` translation placeholder formatting.

## [v1.0.0-beta05] - 2026-12-29

### Improved
- **Scoped entity pickers in Area and zone entity bindings:** Filtered **Excluded entities**, **Turn-on-only trigger entities**, and **Additional occupancy entities** strictly to entities belonging to the selected area or zone, and filtered **Local pause entity** and **Active schedule entity** to the selected area/zone plus unassigned global helpers (excluding unrelated rooms).

## [v1.0.0-beta04] - 2026-12-29

### Added
- **Live CONFIG entities for schedule, sleep, darkness, and turn-on guard:** Added native `TimeEntity` (`Active after`, `Active before`), `SelectEntity` (`Darkness mode`, `Sleep lighting behavior`, `Active schedule`), and `SwitchEntity` (`Block turn-on when any light is on`) configuration entities directly on lighting controllers (with `House` cascading defaults for `Darkness mode` and `Sleep lighting behavior`).

### Changed
- **Cleaner floor devices:** Removed `CONFIG` entities from `Floor` scopes so floors stay clean aggregates while `House` retains global cascading defaults (`House -> Zone/Area`).
- **Clean entity IDs in Home Assistant 2026.12+:** Removed `suggested_area` from Dynamic Areas service devices to prevent duplicated area prefixes (`light.bathroom_bathroom_lights`) and avoid double-firing native `area_id` or Assist light calls.
- **Focused Options Flow:** Simplified per-scope options to entity-binding fields only (triggers, pause entities, schedules, exclusions), since thresholds, modes, and time windows are now live `CONFIG` entities.

### Fixed
- **Zone subentry device attachment:** Passed `config_subentry_id` when registering Zone entities across all platforms so each Zone device and its entities appear directly under its Zone subentry.
- **Automatic orphan entity cleanup:** Automatically removes stale area controller and configuration entities from Home Assistant's entity registry when an area is claimed by a custom Zone or removed from topology.

## [v1.0.0-beta03] - 2026-12-29

### Fixed
- **Device registry discovery in Home Assistant 2026.12+:** Replaced deprecated `DeviceRegistry.devices` mapping iteration with direct `DeviceRegistry.async_get` lookups (and iterable-view fallback), fixing discovery of all device-linked lights, occupancy sensors, and climate/illuminance sensors across areas, floors, and custom zones.
- **Label and floor selectors in setup and options flows:** Populated label and floor dropdowns directly from Home Assistant's label and floor registries so field titles always display cleanly and saved labels never show as unknown items.
- **Startup registry event storm:** Ignored self-emitted `dynamic_areas` entity and device registry update events during startup.

### Improved
- **Config flow field descriptions:** Added clear helper descriptions for sleep mode and global pause entities in English and Danish.

## [v1.0.0-beta02] - 2026-12-29

### Fixed
- **Config flow import:** Replaced invalid `ColorTempUnit` selector import with `ColorTempSelectorUnit` from `homeassistant.helpers.selector` so the Dynamic Areas config flow loads cleanly in Home Assistant.
- **Optional selector defaults:** Omitted empty `suggested_value` entries on optional selectors in options and reconfigure forms.

## [v1.0.0-beta01] - 2026-12-29

### Added
- **Area hierarchy and custom Zones:** Automatic discovery of House, Floor, and Area scopes from Home Assistant registries under one hub entry, plus native `zone` subentries for combining open-plan areas into shared lighting zones.
- **Smart light groups:** Active-only light groups per scope that only dim, recolor, or turn off currently on lights, prefer hardware multicast groups (ZHA, Hue, deCONZ, Zigbee2MQTT), respect hidden/disabled entities, and create optional `main`, `accent`, and `night` role groups where labels match.
- **Aggregate sensors:** Outlier-safe `temperature`, `humidity`, and `illuminance` aggregate sensors exposing underlying `entity_id` source lists, aggregation method, min/max bounds, and active source counts.
- **Occupancy and dark hysteresis:** Unified `occupied` sensors (supporting turn-on-only door triggers and clear delays) and `dark` sensors with low/high lux thresholds, bright turn-off delay, and per-scope fallback (`always_dark` or `follow_sun`).
- **Automatic lighting engine:** Zero-flash bare `light.turn_on` handoff to Dynamic Lighting, optional standalone fallback brightness/color, sleep crossover between main and night lights, time windows and schedules, `block_if_any_light_on`, turn-off scope selection, pause entities, and everyday **Keep lights on** (`presence_hold`) switches with optional auto-reset.
- **Cascading configuration entities:** Live-persisted `EntityCategory.CONFIG` numbers, selects, and reset buttons inheriting along `House -> Floor -> Zone/Area` without reloading the integration.
