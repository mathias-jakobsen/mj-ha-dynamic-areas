# Changelog

All notable changes to Dynamic Areas are documented in this file.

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
