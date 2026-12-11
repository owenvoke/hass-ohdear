"""Switches to enable and disable Oh Dear checks."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import requests
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from ohdear import Monitor, OhDearException

from .const import DOMAIN, TOGGLEABLE_CHECK_TYPES
from .coordinator import OhDearConfigEntry, OhDearData
from .entity import OhDearCheckEntity, async_setup_site_entities, check_types

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OhDearConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a switch for each check of each configured site."""
    async_setup_site_entities(entry, async_add_entities, _entities_for_site)


def _entities_for_site(
    data: OhDearData, site_id: int, site_label: str, monitor: Monitor
) -> Iterable[Entity]:
    types = check_types(monitor)
    for check_type in TOGGLEABLE_CHECK_TYPES:
        if check_type in types:
            yield OhDearCheckSwitch(data, site_id, site_label, check_type)


class OhDearCheckSwitch(OhDearCheckEntity, SwitchEntity):
    """Whether an Oh Dear check is enabled."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, data: OhDearData, site_id: int, site_label: str, check_type: str
    ) -> None:
        """Initialise the switch."""
        super().__init__(
            data, site_id, site_label, check_type, key=f"{check_type}_enabled"
        )
        self._attr_translation_key = f"{check_type}_enabled"

    @property
    def available(self) -> bool:
        """Return whether the site still has the check."""
        return super().available and self._check is not None

    @property
    def is_on(self) -> bool | None:
        """Return whether the check is enabled."""
        if (check := self._check) is None:
            return None
        return check["enabled"]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the check."""
        await self._async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the check."""
        await self._async_set_enabled(False)

    async def _async_set_enabled(self, enabled: bool) -> None:
        if (check := self._check) is None:
            return
        checks = self._client.checks
        try:
            updated = await self.hass.async_add_executor_job(
                checks.enable if enabled else checks.disable, check["id"]
            )
        except (OhDearException, requests.RequestException) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self._async_update_check(updated)
        # Toggling uptime also toggles performance, so fetch every check.
        await self.coordinator.async_request_refresh()
