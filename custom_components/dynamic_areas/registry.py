"""Registry indexing and scope topology resolution for Dynamic Areas."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
)

from .const import (
    AGGREGATE_HUMIDITY,
    AGGREGATE_ILLUMINANCE,
    AGGREGATE_TEMPERATURE,
    ALL_GROUP_ROLES,
    DOMAIN,
    GROUP_KIND_HARDWARE,
    GROUP_KIND_SOFTWARE,
    GROUP_ROLE_ACCENT,
    GROUP_ROLE_ALL,
    GROUP_ROLE_MAIN,
    GROUP_ROLE_NIGHT,
    HOUSE_SCOPE_KEY,
    IGNORED_LIGHT_NAME_RE,
    KEEP_ON_ALLOWED_DOMAINS,
    MAX_PARENT_DEVICE_DEPTH,
    OCCUPANCY_DEVICE_CLASSES,
    SCOPE_AREA,
    SCOPE_FLOOR,
    SCOPE_HOUSE,
    SCOPE_ZONE,
    TURN_ON_ONLY_DOMAINS,
)


def make_scope_key(scope_type: str, scope_id: str) -> str:
    """Return canonical scope key for house, floor, zone, or area."""
    if scope_type == SCOPE_HOUSE:
        return HOUSE_SCOPE_KEY
    return f"{scope_type}:{scope_id}"


@dataclass(frozen=True)
class ZoneDefinition:
    """User-defined custom zone combining two or more Home Assistant areas."""

    zone_id: str
    name: str
    area_ids: tuple[str, ...]
    icon: str


@dataclass(frozen=True)
class LightGroupTargets:
    """Hardware-multicast-optimized target resolution for one smart light group."""

    resolved_targets: tuple[str, ...]
    concrete_lights: tuple[str, ...]
    hardware_groups: frozenset[str]
    group_to_members: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class ScopeDefinition:
    """Resolved registry topology for a single House, Floor, Zone, or Area scope."""

    scope_key: str
    scope_type: str
    scope_id: str
    name: str
    icon: str | None
    parent_scope_key: str | None
    ha_area_id: str | None
    floor_id: str | None
    member_area_ids: tuple[str, ...]
    claimed_by_zone_key: str | None
    is_lighting_controller: bool
    light_groups: dict[str, LightGroupTargets]
    occupancy_entities: tuple[str, ...]
    temperature_entities: tuple[str, ...]
    humidity_entities: tuple[str, ...]
    illuminance_entities: tuple[str, ...]
    turn_on_only_entities: tuple[str, ...] = ()
    keep_on_entities: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResolvedTopology:
    """Complete snapshot of all resolved scopes across the Home Assistant instance."""

    scopes: dict[str, ScopeDefinition] = field(default_factory=dict)
    area_to_zone_key: dict[str, str] = field(default_factory=dict)


def _iter_registry_items(registry: Any, attr_name: str) -> list[Any]:
    """Safely iterate entries from a Home Assistant registry, view, or stub."""
    container = getattr(registry, attr_name, None)
    if isinstance(container, Mapping):
        return list(container.values())
    if isinstance(container, Iterable) and not isinstance(container, (str, bytes)):
        return list(container)
    return []


def _extract_member_light_ids(
    attrs: Mapping[str, Any], keys: tuple[str, ...]
) -> list[str]:
    """Extract ordered unique light entity IDs from state attributes."""
    members: list[str] = []
    seen: set[str] = set()
    for key in keys:
        raw = attrs.get(key)
        if isinstance(raw, str) and raw.startswith("light.") and raw not in seen:
            seen.add(raw)
            members.append(raw)
        elif isinstance(raw, (list, tuple, set)):
            for item in raw:
                if isinstance(item, str) and item.startswith("light.") and item not in seen:
                    seen.add(item)
                    members.append(item)
    return members


def classify_light_group(
    hass: HomeAssistant,
    entity_id: str,
    *,
    ent_reg: Any,
    dev_reg: Any,
) -> tuple[str | None, list[str]]:
    """Classify a light entity as hardware multicast group, software group, or single light."""
    if not entity_id.startswith("light."):
        return (None, [])

    reg_entry = ent_reg.async_get(entity_id)
    platform = getattr(reg_entry, "platform", None) if reg_entry is not None else None
    state = hass.states.get(entity_id)
    attrs: Mapping[str, Any] = state.attributes if state is not None else {}

    if platform in ("group", DOMAIN) or attrs.get("is_dynamic_areas_group"):
        members = _extract_member_light_ids(attrs, ("entity_id", "entity_ids"))
        return (GROUP_KIND_SOFTWARE, members)

    zha_members = _extract_member_light_ids(attrs, ("group_entities",))
    if zha_members:
        return (GROUP_KIND_HARDWARE, zha_members)

    if attrs.get("is_hue_group"):
        members = _extract_member_light_ids(attrs, ("entity_id", "lights", "members"))
        return (GROUP_KIND_HARDWARE, members)

    if attrs.get("is_deconz_group"):
        members = _extract_member_light_ids(attrs, ("entity_id", "lights", "members"))
        return (GROUP_KIND_HARDWARE, members)

    if platform == "mqtt" or attrs.get("is_zigbee2mqtt_group"):
        is_z2m_group = bool(attrs.get("is_zigbee2mqtt_group"))
        if not is_z2m_group and reg_entry is not None and reg_entry.device_id:
            device = dev_reg.async_get(reg_entry.device_id)
            if device is not None and str(getattr(device, "model", "")).lower() == "group":
                is_z2m_group = True
        if is_z2m_group:
            members = _extract_member_light_ids(attrs, ("entity_id", "entity_ids", "members"))
            return (GROUP_KIND_HARDWARE, members)

    return (None, [])


def _resolve_device_chain(
    device_id: str | None,
    dev_reg: Any,
) -> tuple[str | None, set[str], bool]:
    """Walk parent_device_id chains via DeviceRegistry.async_get to inherit area, labels, and disabled status."""
    area_id: str | None = None
    labels: set[str] = set()
    is_disabled = False
    visited: set[str] = set()
    current_id = device_id
    depth = 0

    while current_id and current_id not in visited and depth < MAX_PARENT_DEVICE_DEPTH:
        visited.add(current_id)
        depth += 1
        device = dev_reg.async_get(current_id)
        if device is None:
            break
        if getattr(device, "disabled_by", None) is not None:
            is_disabled = True
        if area_id is None and getattr(device, "area_id", None):
            area_id = device.area_id
        for label in getattr(device, "labels", ()) or ():
            labels.add(label)
        current_id = getattr(device, "parent_device_id", None)

    return (area_id, labels, is_disabled)


def _optimize_light_targets(
    candidate_ids: list[str],
    *,
    hardware_groups_all: Mapping[str, tuple[str, ...]],
    excluded_entities: frozenset[str],
) -> LightGroupTargets:
    """Deduplicate hardware-group children and auto-promote complete hardware multicast groups."""
    working: set[str] = {
        entity_id for entity_id in candidate_ids if entity_id not in excluded_entities
    }

    # If a selected hardware group contains an excluded member, unpack to non-excluded members
    for entity_id in list(working):
        members = hardware_groups_all.get(entity_id)
        if members and (set(members) & excluded_entities):
            working.discard(entity_id)
            for member in members:
                if member not in excluded_entities:
                    working.add(member)

    # Deduplicate child bulbs already covered by a selected hardware multicast group
    covered_children: set[str] = set()
    for entity_id in list(working):
        members = hardware_groups_all.get(entity_id)
        if members:
            covered_children.update(members)
    working -= covered_children

    # Auto-promote complete hardware groups when all members (>=2) are in working set
    for group_id, members in hardware_groups_all.items():
        if len(members) < 2 or group_id in working or group_id in excluded_entities:
            continue
        member_set = set(members)
        if member_set & excluded_entities:
            continue
        if member_set.issubset(working):
            working -= member_set
            working.add(group_id)

    resolved_targets = tuple(sorted(working))
    selected_hw_groups: set[str] = set()
    group_to_members: dict[str, tuple[str, ...]] = {}
    concrete_set: set[str] = set()

    for entity_id in resolved_targets:
        members = hardware_groups_all.get(entity_id)
        if members:
            selected_hw_groups.add(entity_id)
            group_to_members[entity_id] = members
            concrete_set.update(members)
        else:
            concrete_set.add(entity_id)

    return LightGroupTargets(
        resolved_targets=resolved_targets,
        concrete_lights=tuple(sorted(concrete_set)),
        hardware_groups=frozenset(selected_hw_groups),
        group_to_members=group_to_members,
    )


def _floor_default_icon(level: int | None) -> str:
    """Return a clean Material Design floor icon when a floor has no explicit icon."""
    if level is None:
        return "mdi:layers"
    if level < 0:
        return "mdi:home-floor-b"
    if level == 0:
        return "mdi:home-floor-g"
    if 1 <= level <= 3:
        return f"mdi:home-floor-{level}"
    return "mdi:layers"


def resolve_topology(
    hass: HomeAssistant,
    *,
    zones: list[ZoneDefinition],
    excluded_floors: frozenset[str],
    excluded_areas: frozenset[str],
    excluded_entities: frozenset[str],
    excluded_labels: frozenset[str],
    exclude_hidden: bool,
    role_labels: Mapping[str, str | None],
    scope_excluded_entities: Mapping[str, frozenset[str]],
    scope_extra_occupancy: Mapping[str, tuple[str, ...]],
    turn_on_only_label: str | None = None,
    keep_on_label: str | None = None,
) -> ResolvedTopology:
    """Resolve the complete House -> Floor -> Zone -> Area topology from HA registries."""
    floor_reg = fr.async_get(hass)
    area_reg = ar.async_get(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)

    floors = [
        floor
        for floor in floor_reg.async_list_floors()
        if floor.floor_id not in excluded_floors
    ]
    floors_by_id = {floor.floor_id: floor for floor in floors}

    areas = [
        area
        for area in area_reg.async_list_areas()
        if area.id not in excluded_areas
        and (getattr(area, "floor_id", None) not in excluded_floors)
    ]
    areas_by_id = {area.id: area for area in areas}
    area_labels_map: dict[str, set[str]] = {
        area.id: set(getattr(area, "labels", ()) or ()) for area in areas
    }

    device_chain_cache: dict[str, tuple[str | None, set[str], bool]] = {}

    def _get_device_info(device_id: str | None) -> tuple[str | None, set[str], bool]:
        if not device_id:
            return (None, set(), False)
        cached = device_chain_cache.get(device_id)
        if cached is not None:
            return cached
        info = _resolve_device_chain(device_id, dev_reg)
        device_chain_cache[device_id] = info
        return info

    # Map valid zones to claimed areas (only include non-excluded existing areas)
    valid_zones: list[ZoneDefinition] = []
    area_to_zone_key: dict[str, str] = {}
    for zone in zones:
        valid_members = tuple(
            area_id
            for area_id in zone.area_ids
            if area_id in areas_by_id and area_id not in area_to_zone_key
        )
        if not valid_members:
            continue
        zone_key = make_scope_key(SCOPE_ZONE, zone.zone_id)
        for area_id in valid_members:
            area_to_zone_key[area_id] = zone_key
        valid_zones.append(
            ZoneDefinition(
                zone_id=zone.zone_id,
                name=zone.name,
                area_ids=valid_members,
                icon=zone.icon,
            )
        )

    # Per-area raw entity buckets
    area_lights: dict[str, list[str]] = {area.id: [] for area in areas}
    area_role_lights: dict[str, dict[str, list[str]]] = {
        area.id: {role: [] for role in (GROUP_ROLE_MAIN, GROUP_ROLE_ACCENT, GROUP_ROLE_NIGHT)}
        for area in areas
    }
    area_occupancy: dict[str, list[str]] = {area.id: [] for area in areas}
    area_turn_on_only: dict[str, list[str]] = {area.id: [] for area in areas}
    area_keep_on_candidates: dict[
        str, list[tuple[str, str | None, str, bool]]
    ] = {area.id: [] for area in areas}
    area_temp: dict[str, list[str]] = {area.id: [] for area in areas}
    area_humidity: dict[str, list[str]] = {area.id: [] for area in areas}
    area_illuminance: dict[str, list[str]] = {area.id: [] for area in areas}

    hardware_groups_all: dict[str, tuple[str, ...]] = {}

    for entry in _iter_registry_items(ent_reg, "entities"):
        entity_id: str = entry.entity_id
        if entity_id in excluded_entities:
            continue
        if getattr(entry, "disabled_by", None) is not None:
            continue
        if exclude_hidden and getattr(entry, "hidden_by", None) is not None:
            continue
        platform = getattr(entry, "platform", None)
        if platform in (DOMAIN, "group", "min_max"):
            continue
        entity_category = getattr(entry, "entity_category", None)
        if entity_category in (
            EntityCategory.DIAGNOSTIC,
            EntityCategory.CONFIG,
            "diagnostic",
            "config",
        ):
            continue

        dev_area_id, dev_labels, dev_disabled = _get_device_info(
            getattr(entry, "device_id", None)
        )
        if dev_disabled:
            continue

        effective_area_id = getattr(entry, "area_id", None) or dev_area_id
        if not effective_area_id or effective_area_id not in areas_by_id:
            continue

        entry_labels = set(getattr(entry, "labels", ()) or ())
        entity_and_device_labels = entry_labels | dev_labels
        combined_labels = entity_and_device_labels | area_labels_map[effective_area_id]
        if excluded_labels and (combined_labels & excluded_labels):
            continue

        domain_name = entity_id.split(".", 1)[0]
        state = hass.states.get(entity_id)
        attrs: Mapping[str, Any] = state.attributes if state is not None else {}

        # Label-driven turn-on-only triggers (strictly entity/device labels, never area labels)
        if (
            turn_on_only_label
            and turn_on_only_label in entity_and_device_labels
            and domain_name in TURN_ON_ONLY_DOMAINS
        ):
            area_turn_on_only[effective_area_id].append(entity_id)

        # Label-driven keep-on entities/devices (strictly entity/device labels, never area labels)
        if (
            keep_on_label
            and keep_on_label in entity_and_device_labels
            and domain_name in KEEP_ON_ALLOWED_DOMAINS
        ):
            area_keep_on_candidates[effective_area_id].append(
                (
                    entity_id,
                    getattr(entry, "device_id", None),
                    domain_name,
                    keep_on_label in entry_labels,
                )
            )

        if domain_name == "light":
            if IGNORED_LIGHT_NAME_RE.search(entity_id):
                continue
            kind, members = classify_light_group(
                hass, entity_id, ent_reg=ent_reg, dev_reg=dev_reg
            )
            if kind == GROUP_KIND_SOFTWARE:
                continue
            if kind == GROUP_KIND_HARDWARE and members:
                hardware_groups_all[entity_id] = tuple(members)

            area_lights[effective_area_id].append(entity_id)
            for role_name in (GROUP_ROLE_MAIN, GROUP_ROLE_ACCENT, GROUP_ROLE_NIGHT):
                target_label = role_labels.get(role_name)
                if target_label and target_label in combined_labels:
                    area_role_lights[effective_area_id][role_name].append(entity_id)

        elif domain_name == "binary_sensor":
            device_class = (
                attrs.get("device_class")
                or getattr(entry, "device_class", None)
                or getattr(entry, "original_device_class", None)
            )
            if device_class in OCCUPANCY_DEVICE_CLASSES:
                area_occupancy[effective_area_id].append(entity_id)

        elif domain_name == "sensor":
            device_class = (
                attrs.get("device_class")
                or getattr(entry, "device_class", None)
                or getattr(entry, "original_device_class", None)
            )
            if device_class == AGGREGATE_TEMPERATURE:
                area_temp[effective_area_id].append(entity_id)
            elif device_class == AGGREGATE_HUMIDITY:
                area_humidity[effective_area_id].append(entity_id)
            elif device_class == AGGREGATE_ILLUMINANCE:
                area_illuminance[effective_area_id].append(entity_id)

    # Smart device-level filtering for keep_on: when a device carries a media_player
    # entity in the same area, prefer media_player entities over secondary switches/remotes
    # unless a secondary entity was explicitly labeled at entity level.
    area_keep_on: dict[str, list[str]] = {area.id: [] for area in areas}
    for area_id, candidates in area_keep_on_candidates.items():
        devices_with_media_player = {
            dev_id
            for _eid, dev_id, dom, _is_direct in candidates
            if dev_id and dom == "media_player"
        }
        for cand_entity_id, cand_device_id, cand_domain, is_direct_label in candidates:
            if (
                is_direct_label
                or not cand_device_id
                or cand_device_id not in devices_with_media_player
                or cand_domain == "media_player"
            ):
                area_keep_on[area_id].append(cand_entity_id)

    def _build_light_groups_for_areas(
        scope_key: str, member_area_ids: tuple[str, ...]
    ) -> dict[str, LightGroupTargets]:
        local_exclusions = excluded_entities | scope_excluded_entities.get(
            scope_key, frozenset()
        )
        all_candidates: list[str] = []
        role_candidates: dict[str, list[str]] = {
            role: [] for role in (GROUP_ROLE_MAIN, GROUP_ROLE_ACCENT, GROUP_ROLE_NIGHT)
        }
        for aid in member_area_ids:
            all_candidates.extend(area_lights.get(aid, ()))
            for role in role_candidates:
                role_candidates[role].extend(area_role_lights.get(aid, {}).get(role, ()))

        groups: dict[str, LightGroupTargets] = {}
        all_targets = _optimize_light_targets(
            all_candidates,
            hardware_groups_all=hardware_groups_all,
            excluded_entities=local_exclusions,
        )
        if all_targets.resolved_targets:
            groups[GROUP_ROLE_ALL] = all_targets

        for role in (GROUP_ROLE_MAIN, GROUP_ROLE_ACCENT, GROUP_ROLE_NIGHT):
            if not role_labels.get(role):
                continue
            role_targets = _optimize_light_targets(
                role_candidates[role],
                hardware_groups_all=hardware_groups_all,
                excluded_entities=local_exclusions,
            )
            if role_targets.resolved_targets:
                groups[role] = role_targets

        return groups

    def _collect_sensors(
        scope_key: str,
        member_area_ids: tuple[str, ...],
        source_map: Mapping[str, list[str]],
        extra_entities: tuple[str, ...] = (),
    ) -> tuple[str, ...]:
        local_exclusions = excluded_entities | scope_excluded_entities.get(
            scope_key, frozenset()
        )
        collected: set[str] = set()
        for aid in member_area_ids:
            for eid in source_map.get(aid, ()):
                if eid not in local_exclusions:
                    collected.add(eid)
        for eid in extra_entities:
            if eid and eid not in local_exclusions:
                collected.add(eid)
        return tuple(sorted(collected))

    scopes: dict[str, ScopeDefinition] = {}

    # 1. House scope
    all_area_ids = tuple(area.id for area in areas)
    scopes[HOUSE_SCOPE_KEY] = ScopeDefinition(
        scope_key=HOUSE_SCOPE_KEY,
        scope_type=SCOPE_HOUSE,
        scope_id=SCOPE_HOUSE,
        name="House",
        icon="mdi:home",
        parent_scope_key=None,
        ha_area_id=None,
        floor_id=None,
        member_area_ids=all_area_ids,
        claimed_by_zone_key=None,
        is_lighting_controller=False,
        light_groups=_build_light_groups_for_areas(HOUSE_SCOPE_KEY, all_area_ids),
        occupancy_entities=_collect_sensors(
            HOUSE_SCOPE_KEY,
            all_area_ids,
            area_occupancy,
            scope_extra_occupancy.get(HOUSE_SCOPE_KEY, ()),
        ),
        turn_on_only_entities=_collect_sensors(
            HOUSE_SCOPE_KEY, all_area_ids, area_turn_on_only
        ),
        keep_on_entities=_collect_sensors(
            HOUSE_SCOPE_KEY, all_area_ids, area_keep_on
        ),
        temperature_entities=_collect_sensors(HOUSE_SCOPE_KEY, all_area_ids, area_temp),
        humidity_entities=_collect_sensors(HOUSE_SCOPE_KEY, all_area_ids, area_humidity),
        illuminance_entities=_collect_sensors(
            HOUSE_SCOPE_KEY, all_area_ids, area_illuminance
        ),
    )

    # 2. Floor scopes
    for floor in floors:
        floor_key = make_scope_key(SCOPE_FLOOR, floor.floor_id)
        floor_areas = tuple(
            area.id for area in areas if getattr(area, "floor_id", None) == floor.floor_id
        )
        scopes[floor_key] = ScopeDefinition(
            scope_key=floor_key,
            scope_type=SCOPE_FLOOR,
            scope_id=floor.floor_id,
            name=floor.name,
            icon=getattr(floor, "icon", None) or _floor_default_icon(getattr(floor, "level", None)),
            parent_scope_key=HOUSE_SCOPE_KEY,
            ha_area_id=None,
            floor_id=floor.floor_id,
            member_area_ids=floor_areas,
            claimed_by_zone_key=None,
            is_lighting_controller=False,
            light_groups=_build_light_groups_for_areas(floor_key, floor_areas),
            occupancy_entities=_collect_sensors(
                floor_key,
                floor_areas,
                area_occupancy,
                scope_extra_occupancy.get(floor_key, ()),
            ),
            turn_on_only_entities=_collect_sensors(
                floor_key, floor_areas, area_turn_on_only
            ),
            keep_on_entities=_collect_sensors(
                floor_key, floor_areas, area_keep_on
            ),
            temperature_entities=_collect_sensors(floor_key, floor_areas, area_temp),
            humidity_entities=_collect_sensors(floor_key, floor_areas, area_humidity),
            illuminance_entities=_collect_sensors(
                floor_key, floor_areas, area_illuminance
            ),
        )

    # 3. Custom Zone scopes
    for zone in valid_zones:
        zone_key = make_scope_key(SCOPE_ZONE, zone.zone_id)
        zone_extra = list(scope_extra_occupancy.get(zone_key, ()))
        for aid in zone.area_ids:
            zone_extra.extend(
                scope_extra_occupancy.get(make_scope_key(SCOPE_AREA, aid), ())
            )
        scopes[zone_key] = ScopeDefinition(
            scope_key=zone_key,
            scope_type=SCOPE_ZONE,
            scope_id=zone.zone_id,
            name=zone.name,
            icon=zone.icon,
            parent_scope_key=HOUSE_SCOPE_KEY,
            ha_area_id=None,
            floor_id=None,
            member_area_ids=zone.area_ids,
            claimed_by_zone_key=None,
            is_lighting_controller=True,
            light_groups=_build_light_groups_for_areas(zone_key, zone.area_ids),
            occupancy_entities=_collect_sensors(
                zone_key, zone.area_ids, area_occupancy, tuple(zone_extra)
            ),
            turn_on_only_entities=_collect_sensors(
                zone_key, zone.area_ids, area_turn_on_only
            ),
            keep_on_entities=_collect_sensors(
                zone_key, zone.area_ids, area_keep_on
            ),
            temperature_entities=_collect_sensors(zone_key, zone.area_ids, area_temp),
            humidity_entities=_collect_sensors(zone_key, zone.area_ids, area_humidity),
            illuminance_entities=_collect_sensors(
                zone_key, zone.area_ids, area_illuminance
            ),
        )

    # 4. Area scopes
    for area in areas:
        area_key = make_scope_key(SCOPE_AREA, area.id)
        floor_id = getattr(area, "floor_id", None)
        parent_key = (
            make_scope_key(SCOPE_FLOOR, floor_id)
            if floor_id and floor_id in floors_by_id
            else HOUSE_SCOPE_KEY
        )
        claimed_by = area_to_zone_key.get(area.id)
        area_tuple = (area.id,)
        scopes[area_key] = ScopeDefinition(
            scope_key=area_key,
            scope_type=SCOPE_AREA,
            scope_id=area.id,
            name=area.name,
            icon=getattr(area, "icon", None) or "mdi:home-outline",
            parent_scope_key=parent_key,
            ha_area_id=area.id,
            floor_id=floor_id if floor_id in floors_by_id else None,
            member_area_ids=area_tuple,
            claimed_by_zone_key=claimed_by,
            is_lighting_controller=claimed_by is None,
            light_groups=_build_light_groups_for_areas(area_key, area_tuple),
            occupancy_entities=_collect_sensors(
                area_key,
                area_tuple,
                area_occupancy,
                scope_extra_occupancy.get(area_key, ()),
            ),
            turn_on_only_entities=_collect_sensors(
                area_key, area_tuple, area_turn_on_only
            ),
            keep_on_entities=_collect_sensors(
                area_key, area_tuple, area_keep_on
            ),
            temperature_entities=_collect_sensors(area_key, area_tuple, area_temp),
            humidity_entities=_collect_sensors(area_key, area_tuple, area_humidity),
            illuminance_entities=_collect_sensors(
                area_key, area_tuple, area_illuminance
            ),
        )

    return ResolvedTopology(scopes=scopes, area_to_zone_key=area_to_zone_key)


def get_active_light_targets(
    hass: HomeAssistant,
    group: LightGroupTargets,
) -> list[str]:
    """Return multicast-optimized light targets strictly limited to lights currently ON."""
    active_targets: list[str] = []
    for target_id in group.resolved_targets:
        if target_id in group.hardware_groups:
            members = group.group_to_members.get(target_id, ())
            on_members = [
                member_id
                for member_id in members
                if (state := hass.states.get(member_id)) is not None
                and state.state == "on"
            ]
            if members and len(on_members) == len(members):
                # All members are on -> preserve single-packet hardware multicast
                active_targets.append(target_id)
            else:
                # Only a subset is on -> address active concrete members only
                active_targets.extend(on_members)
        else:
            state = hass.states.get(target_id)
            if state is not None and state.state == "on":
                active_targets.append(target_id)
    return active_targets


def select_role_group(
    light_groups: Mapping[str, LightGroupTargets], role: str
) -> LightGroupTargets | None:
    """Return the requested role group, falling back to 'all' for main when unlabelled."""
    if role in light_groups:
        return light_groups[role]
    if role == GROUP_ROLE_MAIN:
        return light_groups.get(GROUP_ROLE_ALL)
    return None
