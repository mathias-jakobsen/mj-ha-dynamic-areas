# Dynamic Areas Guidelines (Master Rulebook)

All AI interactions, Python modules, translations, workflows, tests, and documentation in this repository MUST strictly adhere to this Master Rulebook and the shared ecosystem contract in `../.agents/rules/ecosystem-contract.md`.

---

## 1. Core mandates (Mandatory across all files)

### 1.1 Casing: Sentence case everywhere
- All documentation, README text, UI labels, config flow titles, descriptions, service fields, option labels, changelog entries, and comments MUST use **Sentence case**.
- **Exceptions**: Proper nouns, brand names (`Home Assistant`, `HACS`, `Zigbee`, `ZHA`, `Matter`, `Hue`, `deCONZ`, `Zigbee2MQTT`, `Dynamic Areas`, `Dynamic Lighting`, `Kelvin`, `GitHub`), and integration display names in `manifest.json` follow standard capitalization.

### 1.2 Strict prohibition of emojis (NO EMOJIS)
- Do NOT use emojis anywhere in Python, YAML, JSON, Markdown, commit messages, release notes, or code comments. Use Material Design Icons (`mdi:`) for all UI icons.

### 1.3 100% generic and shareable (Zero personal data)
- NEVER hardcode personal entity IDs, device IDs, area names, private addresses, coordinates, or installation-specific identifiers anywhere in code, docs, tests, or `services.yaml` examples.

### 1.4 Mandatory approval before mutating audits or architectural shifts
- During reviews, audits, or design discussions, present findings and proposed changes first and execute edits only after explicit user approval.

### 1.5 Architectural soundness and anti-patch mandate
- **Zero symptom treatment**: Fix root causes cleanly (registry resolution, multicast optimization, hysteresis state machine, timer cleanup, cascading inheritance); never add ad-hoc fallback patches.
- **Semantic purity**: Every variable, helper, and condition must have one clear, unambiguous responsibility.
- **Dynamic Lighting compatibility**: Default automatic turn-on MUST remain bare `light.turn_on` (zero explicit brightness/color) unless the user explicitly enables standalone fallback lighting.

---

## 2. Home Assistant Platinum Quality Scale and brand assets

This integration targets Home Assistant **Integration Quality Scale Platinum** (`quality_scale: "platinum"` in `manifest.json` and documented in `custom_components/dynamic_areas/quality_scale.yaml`).

- **Local brand icons (mandatory)**: Maintain transparent lossless PNGs in `custom_components/dynamic_areas/brand/icon.png` (`256x256`) and `brand/icon@2x.png` (`512x512`).
- **Pure async I/O (`async-dependency`)**: Zero blocking calls on the Home Assistant event loop.
- **Strict typing (`strict-typing`)**: Every Python module MUST start with `from __future__ import annotations` and include complete type annotations including typed `ConfigEntry.runtime_data`.
- **Entity and platform discipline**: Use `_attr_has_entity_name = True`, `_attr_translation_key`, deterministic `_attr_unique_id`, `PARALLEL_UPDATES = 0`, and clean unloading (`config-entry-unloading`) for all listeners and timers.
- **Service action standards (`action-setup`, `action-exceptions`, `exception-translations`)**: Register actions in `async_setup`, validate inputs strictly, and raise translated `ServiceValidationError` / `HomeAssistantError` exceptions.
- **Full EN + DA translation parity**: Keep `strings.json`, `translations/en.json`, and `translations/da.json` 100 % aligned on every key.

---

## 3. Variable naming conventions

- Use **full, clear English words** (`snake_case` in Python, YAML, and translation keys). Cryptic abbreviations (`cnt`, `tgt`, `cfg`, `val`, `res`) are forbidden in new or refactored code.
- Prefix boolean flags with `is_`, `has_`, or `should_`.
- Suffix counts and units clearly (`_count`, `_seconds`, `_kelvin`, `_pct`, `_lux`).

---

## 4. Validation, SemVer, and HACS release workflow

- **Mandatory local validation before every commit**:
  ```bash
  python3 scripts/validate.py
  python3 -m unittest discover -s tests -v
  ```
- **Release workflow**: Maintain `CHANGELOG.md` and release via `python3 scripts/release.py` (`patch|minor|major [--beta]`, `beta`, `rc`, `stable`).
- **Multi-root development**: Always verify contract compatibility with `mj-ha-dynamic-lighting`, `mj-ha-dashboard`, and `mj-ha-config` before changing group/aggregate attribute names or service schemas.
