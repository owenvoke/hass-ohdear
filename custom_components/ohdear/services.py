"""Actions for Oh Dear."""

from __future__ import annotations

from datetime import timedelta

import requests
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from ohdear import OhDearException

from .const import (
    ATTR_DURATION,
    ATTR_NAME,
    DOMAIN,
    SERVICE_START_MAINTENANCE,
    SERVICE_STOP_MAINTENANCE,
)
from .coordinator import OhDearConfigEntry

STOP_MAINTENANCE_SCHEMA = vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string})

START_MAINTENANCE_SCHEMA = STOP_MAINTENANCE_SCHEMA.extend(
    {
        vol.Optional(ATTR_DURATION): vol.All(
            cv.time_period, vol.Range(min=timedelta(seconds=5))
        ),
        vol.Optional(ATTR_NAME): cv.string,
    }
)


def _get_site(hass: HomeAssistant, device_id: str) -> tuple[OhDearConfigEntry, int]:
    """Return the loaded entry and the site ID of an Oh Dear site's device."""
    device = dr.async_get(hass).async_get(device_id)
    if device is not None:
        site_id = next(
            (int(ident) for domain, ident in device.identifiers if domain == DOMAIN),
            None,
        )
        for entry_id in device.config_entries:
            entry: OhDearConfigEntry | None = hass.config_entries.async_get_entry(
                entry_id
            )
            if entry is None or entry.domain != DOMAIN or site_id is None:
                continue
            if entry.state is not ConfigEntryState.LOADED:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="entry_not_loaded"
                )
            return entry, site_id

    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="invalid_device",
        translation_placeholders={"device_id": device_id},
    )


async def _async_start_maintenance(call: ServiceCall) -> None:
    entry, site_id = _get_site(call.hass, call.data[ATTR_DEVICE_ID])
    duration: timedelta | None = call.data.get(ATTR_DURATION)
    try:
        await call.hass.async_add_executor_job(
            lambda: entry.runtime_data.client.monitors.start_maintenance(
                site_id,
                stop_maintenance_after_seconds=(
                    int(duration.total_seconds()) if duration else None
                ),
                name=call.data.get(ATTR_NAME),
            )
        )
    except (OhDearException, requests.RequestException) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="action_failed",
            translation_placeholders={"error": str(err)},
        ) from err


async def _async_stop_maintenance(call: ServiceCall) -> None:
    entry, site_id = _get_site(call.hass, call.data[ATTR_DEVICE_ID])
    try:
        await call.hass.async_add_executor_job(
            entry.runtime_data.client.monitors.stop_maintenance, site_id
        )
    except (OhDearException, requests.RequestException) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="action_failed",
            translation_placeholders={"error": str(err)},
        ) from err


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_MAINTENANCE,
        _async_start_maintenance,
        schema=START_MAINTENANCE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_STOP_MAINTENANCE,
        _async_stop_maintenance,
        schema=STOP_MAINTENANCE_SCHEMA,
    )
