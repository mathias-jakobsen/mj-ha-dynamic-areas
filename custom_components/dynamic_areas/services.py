"""Service actions for Dynamic Areas."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_ENABLED,
    ATTR_SCOPE_KEY,
    CONF_AUTO_LIGHTING_ENABLED,
    CONF_PRESENCE_HOLD,
    DOMAIN,
    SERVICE_RECOMPUTE,
    SERVICE_RESET_PRESENCE_HOLD,
    SERVICE_SET_AUTO_LIGHTING,
)
from .manager import DynamicAreasManager

RESET_PRESENCE_HOLD_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_SCOPE_KEY): cv.string,
    }
)

RECOMPUTE_SCHEMA = vol.Schema({})

SET_AUTO_LIGHTING_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SCOPE_KEY): cv.string,
        vol.Required(ATTR_ENABLED): cv.boolean,
    }
)


def _get_manager(hass: HomeAssistant) -> DynamicAreasManager:
    """Return the active DynamicAreasManager or raise a translated validation error."""
    entries = hass.config_entries.async_entries(DOMAIN)
    for entry in entries:
        runtime_data = getattr(entry, "runtime_data", None)
        if isinstance(runtime_data, DynamicAreasManager):
            return runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="hub_not_loaded",
    )


def async_register_services(hass: HomeAssistant) -> None:
    """Register domain-level service actions once in async_setup."""
    if hass.services.has_service(DOMAIN, SERVICE_RECOMPUTE):
        return

    async def _handle_reset_presence_hold(call: ServiceCall) -> None:
        manager = _get_manager(hass)
        scope_key: str | None = call.data.get(ATTR_SCOPE_KEY)
        if scope_key is not None:
            if manager.get_scope(scope_key) is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="scope_not_found",
                    translation_placeholders={"scope_key": scope_key},
                )
            await manager.async_set_option(scope_key, CONF_PRESENCE_HOLD, False)
            return

        for key, scope in manager.topology.scopes.items():
            if scope.is_lighting_controller and manager.is_presence_hold_active(key):
                await manager.async_set_option(key, CONF_PRESENCE_HOLD, False)

    async def _handle_recompute(call: ServiceCall) -> None:
        manager = _get_manager(hass)
        manager.rebuild_topology(initial=False)

    async def _handle_set_auto_lighting(call: ServiceCall) -> None:
        manager = _get_manager(hass)
        scope_key: str = call.data[ATTR_SCOPE_KEY]
        enabled: bool = bool(call.data[ATTR_ENABLED])
        scope = manager.get_scope(scope_key)
        if scope is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="scope_not_found",
                translation_placeholders={"scope_key": scope_key},
            )
        await manager.async_set_option(scope_key, CONF_AUTO_LIGHTING_ENABLED, enabled)

    hass.services.async_register(
        DOMAIN,
        SERVICE_RESET_PRESENCE_HOLD,
        _handle_reset_presence_hold,
        schema=RESET_PRESENCE_HOLD_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RECOMPUTE,
        _handle_recompute,
        schema=RECOMPUTE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_AUTO_LIGHTING,
        _handle_set_auto_lighting,
        schema=SET_AUTO_LIGHTING_SCHEMA,
    )
