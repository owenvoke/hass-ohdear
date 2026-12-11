"""Base entities for Oh Dear."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from ohdear import Check, Monitor

from .const import DOMAIN
from .coordinator import (
    OhDearConfigEntry,
    OhDearData,
    OhDearUpdateCoordinator,
    configured_site_ids,
)

type SiteEntitiesFactory = Callable[[OhDearData, int, str, Monitor], Iterable[Entity]]


@callback
def async_setup_site_entities(
    entry: OhDearConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    entities_for_site: SiteEntitiesFactory,
) -> None:
    """Add each site's entities, and those of checks a site gains later."""
    data = entry.runtime_data
    added: set[str | None] = set()

    @callback
    def _async_add_new_entities() -> None:
        for site_id, subentry_id in configured_site_ids(entry).items():
            if (monitor := data.coordinator.data.get(site_id)) is None:
                continue
            title = entry.subentries[subentry_id].title
            new = [
                entity
                for entity in entities_for_site(data, site_id, title, monitor)
                if entity.unique_id not in added
            ]
            if new:
                added.update(entity.unique_id for entity in new)
                async_add_entities(new, config_subentry_id=subentry_id)

    _async_add_new_entities()
    entry.async_on_unload(data.coordinator.async_add_listener(_async_add_new_entities))


def site_device_info(site_id: int, site_label: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, str(site_id))},
        name=site_label,
        entry_type=DeviceEntryType.SERVICE,
        manufacturer="Oh Dear",
        configuration_url=f"https://ohdear.app/monitors/{site_id}/active-checks",
    )


class OhDearEntity[CoordinatorT: DataUpdateCoordinator](
    CoordinatorEntity[CoordinatorT]
):
    """An entity of one Oh Dear site."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CoordinatorT,
        monitors: OhDearUpdateCoordinator,
        site_id: int,
        site_label: str,
        key: str,
    ) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        self._monitors = monitors
        self._site_id = site_id
        self._attr_unique_id = f"{site_id}_{key}"
        self._attr_device_info = site_device_info(site_id, site_label)

    @property
    def _monitor(self) -> Monitor | None:
        return self._monitors.data.get(self._site_id)

    @property
    def available(self) -> bool:
        """Return whether the site still exists."""
        return super().available and self._monitor is not None


class OhDearCheckEntity(OhDearEntity[OhDearUpdateCoordinator]):
    """An entity of one check on an Oh Dear site."""

    def __init__(
        self,
        data: OhDearData,
        site_id: int,
        site_label: str,
        check_type: str,
        key: str,
    ) -> None:
        """Initialise the entity."""
        super().__init__(data.coordinator, data.coordinator, site_id, site_label, key)
        self._client = data.client
        self._check_type = check_type

    @property
    def _check(self) -> Check | None:
        if (monitor := self._monitor) is None:
            return None
        return next(
            (c for c in monitor["checks"] if c["type"] == self._check_type), None
        )

    @property
    def _enabled_check(self) -> Check | None:
        check = self._check
        return check if check and check["enabled"] else None

    @callback
    def _async_update_check(self, check: Check) -> None:
        """Store a check the API returned after changing it."""
        if (monitor := self._monitor) is None:
            return
        monitor["checks"] = [
            {**c, **check} if c["id"] == check["id"] else c for c in monitor["checks"]
        ]
        self.coordinator.async_update_listeners()


def check_types(monitor: Monitor) -> set[str]:
    """Return the types of the checks a site has, enabled or not."""
    return {check["type"] for check in monitor["checks"]}
