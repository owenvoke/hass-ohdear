"""Buttons to run Oh Dear checks."""

from __future__ import annotations

from collections.abc import Iterable

import requests
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from ohdear import Monitor, OhDearException

from .const import CHECK_TYPES, DOMAIN
from .coordinator import OhDearConfigEntry, OhDearData
from .entity import OhDearCheckEntity, async_setup_site_entities, check_types

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OhDearConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a button to run each check of each configured site."""
    async_setup_site_entities(entry, async_add_entities, _entities_for_site)


def _entities_for_site(
    data: OhDearData, site_id: int, site_label: str, monitor: Monitor
) -> Iterable[Entity]:
    types = check_types(monitor)
    for check_type in CHECK_TYPES:
        if check_type in types:
            yield OhDearRunCheckButton(data, site_id, site_label, check_type)


class OhDearRunCheckButton(OhDearCheckEntity, ButtonEntity):
    """Ask Oh Dear to run a check now."""

    # One per check would crowd each site, so they're opt-in.
    _attr_entity_registry_enabled_default = False

    def __init__(
        self, data: OhDearData, site_id: int, site_label: str, check_type: str
    ) -> None:
        """Initialise the button."""
        super().__init__(data, site_id, site_label, check_type, key=f"{check_type}_run")
        self._attr_translation_key = f"run_{check_type}"

    @property
    def available(self) -> bool:
        """Return whether the check is enabled."""
        return super().available and self._enabled_check is not None

    async def async_press(self) -> None:
        """Request a run of the check."""
        if (check := self._enabled_check) is None:
            return
        try:
            updated = await self.hass.async_add_executor_job(
                self._client.checks.request_run, check["id"]
            )
        except (OhDearException, requests.RequestException) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self._async_update_check(updated)
