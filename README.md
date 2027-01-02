<img src="custom_components/dynamic_areas/brand/icon.png" alt="Dynamic Areas icon" width="64" height="64">

# Dynamic Areas

[![Latest release](https://img.shields.io/github/v/release/mathias-jakobsen/mj-ha-dynamic-areas)](https://github.com/mathias-jakobsen/mj-ha-dynamic-areas/releases)
[![Validate](https://github.com/mathias-jakobsen/mj-ha-dynamic-areas/actions/workflows/validate.yaml/badge.svg)](https://github.com/mathias-jakobsen/mj-ha-dynamic-areas/actions/workflows/validate.yaml)
[![License](https://img.shields.io/github/license/mathias-jakobsen/mj-ha-dynamic-areas)](LICENSE)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mathias-jakobsen&repository=mj-ha-dynamic-areas&category=integration)

Dynamic Areas turns your Home Assistant areas, floors, and whole house into self-organizing smart zones with network-optimized light groups, aggregate climate and illuminance sensors, dark hysteresis detection, and built-in automatic lighting. Add the integration once with zero required setup, then optionally combine open-plan rooms into custom zones or fine-tune thresholds live from your dashboard.

## Features

- **Automatic House, Floor, and Area hierarchy**: Discovers all floors, areas, devices (including child sub-devices), and entities directly from Home Assistant registries under one clean hub entry.
- **Custom pooled Zones**: Combine two or more connected Home Assistant areas (such as an open-plan living room, kitchen, and entrance) via native subentries so they share occupancy, darkness evaluation, and automatic lighting while keeping individual rooms intact.
- **Smart network-optimized light groups**: Creates active-only light groups per area, zone, floor, and house that only dim, recolor, or turn off lights that are currently on, preserve hardware multicast groups (ZHA, Hue, deCONZ, Zigbee2MQTT), respect hidden/disabled entities, and optionally create role sub-groups (`main`, `accent`, `night`) only where configured labels match.
- **Aggregate sensors with drill-down metadata**: Aggregates temperature, humidity, and illuminance sensors (`median`, `mean`, `min`, `max`) while automatically filtering out diagnostic, config, hidden, and disabled noise, exposing underlying `entity_id` lists for dashboard popups.
- **Darkness detection with hysteresis**: Tracks separate low and high lux thresholds with a configurable bright turn-off delay so clouds or self-illumination never cause flicker, plus per-scope fallback (`always_dark` or `follow_sun`) for windowless rooms.
- **Built-in automatic lighting with zero-conflict Dynamic Lighting handoff**: Sends bare `light.turn_on` commands by default so Dynamic Lighting injects circadian color and brightness zero-flash without false manual overrides, with optional standalone fallback brightness/color, label-driven turn-on-only triggers (such as doors) and keep-on entities/devices (such as TVs), time windows, schedules, `block_if_any_light_on`, sleep crossover between main and night lights, and an everyday **Keep lights on** switch.
- **Cascading live configuration entities**: House defaults cascade live to floors, zones, and areas (`EntityCategory.CONFIG` entities), persisting directly into config entry options without reloads and offering a one-click reset button per scope.

## Supported devices

Dynamic Areas works with any standard Home Assistant `light`, `binary_sensor` (`motion`, `occupancy`, or custom triggers), `sensor` (`temperature`, `humidity`, `illuminance`), and mode entity (`input_select`, `select`, `input_boolean`, `binary_sensor`, `switch`, `schedule`). Hardware multicast light groups from ZHA, Philips Hue, deCONZ, and Zigbee2MQTT are recognized automatically.

## Installation

1. Click the **Open in HACS** button above (or open **HACS -> Integrations -> Custom repositories** and add `https://github.com/mathias-jakobsen/mj-ha-dynamic-areas` as category **Integration**).
2. Download **Dynamic Areas** and restart Home Assistant.
3. Open **Settings -> Devices & Services -> Add integration** and search for **Dynamic Areas**.

<details>
<summary>Manual installation</summary>

1. Download the latest release archive from [GitHub Releases](https://github.com/mathias-jakobsen/mj-ha-dynamic-areas/releases).
2. Copy `custom_components/dynamic_areas` into your Home Assistant `config/custom_components/` directory.
3. Restart Home Assistant and add **Dynamic Areas** under **Settings -> Devices & Services**.

</details>

## Configuration

Initial setup requires zero mandatory inputs: submit the setup dialog to start discovering your house, floors, and areas immediately.

- **Adding custom Zones**: Open the **Dynamic Areas** hub under **Settings -> Devices & Services** and select **Add zone** to combine two or more connected areas into a shared lighting zone and bind optional trigger, pause, schedule, or excluded entities directly on the zone subentry. Click **Reconfigure** on any zone subentry to edit its areas or entity bindings directly.
- **Adding optional Area rules**: Select **Add area rule** on the hub only for standalone areas that need custom entity bindings (such as extra occupancy sensors, a local pause or schedule entity, or per-area exclusions). Each area rule appears directly under the hub for one-click **Reconfigure** without creating duplicate devices or cluttering default areas.
- **Hub options menu**: Click **Configure** on the hub to adjust global settings:
  - **Labels and exclusions**: Map optional Home Assistant labels to `main`, `accent`, and `night` light roles, turn-on-only triggers (such as door sensors), and keep-on entities or devices (such as TVs that hold an occupied room active without turning lights on), toggle role light groups, and exclude floors, areas, entities, or labels.
  - **Sleep mode, pause, and presence hold**: Bind optional `sleep_entity` and `pause_entity` entities (for example `input_select.house_mode`), choose sleep lighting behavior, enable main-to-night crossover transitions, and auto-reset **Keep lights on** when all lights turn off.
  - **Sensor aggregates and standalone fallback lighting**: Choose default aggregation methods (`median`, `mean`, `min`, `max`), sun elevation threshold, and optional standalone turn-on brightness/color for installations without Dynamic Lighting.

## Entities

Dynamic Areas creates entities only for scopes that have matching lights or sensors, grouped cleanly under one Home Assistant device per house, floor, zone, and area.

<details>
<summary>Entity reference table</summary>

| Platform | Translation key | Category | Created on | Description |
| :--- | :--- | :--- | :--- | :--- |
| `light` | `lights` | Primary | Scopes with lights | Active-only smart light group for all visible lights in the scope |
| `light` | `main_lights`, `accent_lights`, `night_lights` | Primary | Scopes where role labels match | Optional active-only role sub-groups |
| `sensor` | `temperature`, `humidity`, `illuminance` | Primary | Scopes with `>= 1` source sensor | Outlier-safe numeric aggregates exposing underlying `entity_id` sources |
| `binary_sensor` | `occupied` | Primary | Scopes with occupancy or turn-on-only sources | Unified occupancy state including clear delay |
| `binary_sensor` | `dark` | Primary | Lighting scopes and scopes with lux sensors | Darkness state with low/high lux hysteresis or no-lux fallback |
| `switch` | `auto_lighting` | Primary | Active lighting scopes (zones and unclaimed areas) | Enables or disables automatic lighting |
| `switch` | `presence_hold` | Primary | Active lighting scopes | Everyday **Keep lights on** lock pausing automatic turn-off |
| `number` | `clear_delay`, `dark_threshold_low`, `dark_threshold_high`, `bright_delay` | `CONFIG` | House, floors, and active lighting scopes | Cascading live thresholds (`is_inherited` attribute) |
| `select` | `turn_off_scope`, `no_lux_behavior` | `CONFIG` | House, floors, and active lighting scopes | Cascading turn-off scope and no-lux fallback policy |
| `button` | `reset_to_inherited` | `CONFIG` | Floors, zones, and active lighting areas | Resets local overrides back to live parent inheritance |

</details>

## Actions and examples

### `dynamic_areas.reset_presence_hold`

Clears the **Keep lights on** (`presence_hold`) lock for a single scope or across all active areas and zones.

| Parameter | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `scope_key` | No | All scopes | Optional scope key such as `area:living_room` or `zone:abc123`. Omit to reset every active scope. |

```yaml
action: dynamic_areas.reset_presence_hold
data:
  scope_key: area:living_room
```

### `dynamic_areas.recompute`

Immediately re-scans Home Assistant floors, areas, devices, entities, and smart light groups.

| Parameter | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| *(none)* | — | — | Takes no parameters. |

```yaml
action: dynamic_areas.recompute
```

### `dynamic_areas.set_auto_lighting`

Enables or disables automatic lighting for a specific area or custom zone.

| Parameter | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `scope_key` | Yes | — | Target scope key such as `area:bathroom` or `zone:abc123`. |
| `enabled` | Yes | — | Set to `true` to enable or `false` to disable automatic lighting. |

```yaml
action: dynamic_areas.set_auto_lighting
data:
  scope_key: area:bathroom
  enabled: false
```

## Data updates

Dynamic Areas is 100 % local push (`local_push`). It subscribes directly to Home Assistant registry events (`area`, `floor`, `device`, `entity`) and state changes for tracked lights, occupancy sensors, illuminance/climate sensors, and bound mode entities. Zero external network requests or polling intervals are used.

## Known limitations

- Each Home Assistant area can belong to at most one active custom Zone at a time to avoid conflicting automatic lighting controllers.
- When using **Dynamic Lighting** alongside Dynamic Areas, keep **Enable standalone fallback brightness and color** disabled so bare `light.turn_on` calls are intercepted zero-flash without triggering manual overrides.

## Troubleshooting

- **Lights do not turn on automatically in a room**: Check that `switch.<area>_automatic_lighting` is on, `binary_sensor.<area>_dark` is `on`, no global or local pause entity is active, and the room is not blocked by `block_if_any_light_on` or an active time window.
- **A room inside a custom Zone has no auto-lighting switch**: Expected behavior — when an area belongs to a custom Zone, the Zone takes ownership of automatic lighting so the member rooms never fight each other.
- **Unexpected temperature reading in an aggregate**: Verify whether a warm utility sensor lacks `diagnostic` category and add it to the scope's excluded entities by reconfiguring its **Zone** or adding an **Area rule** subentry under **Settings -> Devices & Services -> Dynamic Areas**.
- **Need deeper inspection**: Download **Diagnostics** from the Dynamic Areas integration page under **Settings -> Devices & Services** to view resolved targets, hardware groups, and live scope state.

## Removal

1. Open **Settings -> Devices & Services -> Dynamic Areas**, open the hub menu, and click **Delete**.
2. Uninstall **Dynamic Areas** in HACS (or delete `config/custom_components/dynamic_areas/`) and restart Home Assistant.

## License

Licensed under the [MIT License](LICENSE).
