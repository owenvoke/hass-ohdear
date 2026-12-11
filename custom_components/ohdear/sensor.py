"""Sensors for Oh Dear sites and their checks."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from ohdear import Monitor

from .const import CHECK_RESULTS, CHECK_TYPES, SITE_RESULTS
from .coordinator import (
    OhDearConfigEntry,
    OhDearData,
    OhDearDetailsCoordinator,
    OhDearUpdateCoordinator,
    SiteDetails,
)
from .entity import (
    OhDearCheckEntity,
    OhDearEntity,
    async_setup_site_entities,
    check_types,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class OhDearDetailsSensorEntityDescription(SensorEntityDescription):
    """A sensor of a site's slowly changing details."""

    # The check the site needs for this sensor to be added.
    check_type: str
    value_fn: Callable[[SiteDetails], datetime | float | None]


DETAILS_SENSORS: tuple[OhDearDetailsSensorEntityDescription, ...] = (
    OhDearDetailsSensorEntityDescription(
        key="certificate_expiry",
        translation_key="certificate_expiry",
        device_class=SensorDeviceClass.TIMESTAMP,
        check_type="certificate_health",
        value_fn=lambda details: details.certificate_expires_at,
    ),
    OhDearDetailsSensorEntityDescription(
        key="domain_expiry",
        translation_key="domain_expiry",
        device_class=SensorDeviceClass.TIMESTAMP,
        check_type="domain",
        value_fn=lambda details: details.domain_expires_at,
    ),
    OhDearDetailsSensorEntityDescription(
        key="uptime_percentage",
        translation_key="uptime_percentage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        check_type="uptime",
        value_fn=lambda details: details.uptime_percentage,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OhDearConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of each configured site."""
    async_setup_site_entities(entry, async_add_entities, _entities_for_site)


def _entities_for_site(
    data: OhDearData, site_id: int, site_label: str, monitor: Monitor
) -> Iterable[Entity]:
    types = check_types(monitor)
    yield OhDearStatusSensor(data, site_id, site_label)
    for check_type in CHECK_TYPES:
        if check_type in types:
            yield OhDearCheckSensor(data, site_id, site_label, check_type)
    if "performance" in types:
        yield OhDearResponseTimeSensor(data, site_id, site_label)
    for description in DETAILS_SENSORS:
        if description.check_type in types:
            yield OhDearDetailsSensor(data, site_id, site_label, description)


class OhDearStatusSensor(OhDearEntity[OhDearUpdateCoordinator], SensorEntity):
    """The combined result of every check on a site."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = SITE_RESULTS
    _attr_translation_key = "status"

    def __init__(self, data: OhDearData, site_id: int, site_label: str) -> None:
        """Initialise the sensor."""
        super().__init__(
            data.coordinator, data.coordinator, site_id, site_label, "status"
        )

    @property
    def native_value(self) -> str | None:
        """Return the site's combined check result."""
        if (monitor := self._monitor) is None:
            return None
        result = monitor["summarized_check_result"]
        return result if result in SITE_RESULTS else None


class OhDearCheckSensor(OhDearCheckEntity, SensorEntity):
    """The latest result of one Oh Dear check on a site."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = CHECK_RESULTS

    def __init__(
        self, data: OhDearData, site_id: int, site_label: str, check_type: str
    ) -> None:
        """Initialise the sensor."""
        # The unique ID is the check type alone, as it was before 1.0.
        super().__init__(data, site_id, site_label, check_type, key=check_type)
        self._attr_translation_key = check_type

    @property
    def available(self) -> bool:
        """Return whether the check exists and is enabled."""
        return super().available and self._enabled_check is not None

    @property
    def native_value(self) -> str | None:
        """Return the result of the check's latest run."""
        if (check := self._enabled_check) is None:
            return None
        result = check["latest_run_result"]
        return result if result in CHECK_RESULTS else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the check's summary and when it last ran."""
        if (check := self._enabled_check) is None:
            return None
        return {
            "summary": check.get("summary"),
            "latest_run_ended_at": check.get("latest_run_ended_at"),
        }


class OhDearResponseTimeSensor(OhDearCheckEntity, SensorEntity):
    """A site's average response time over the past 15 minutes."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_translation_key = "response_time"

    def __init__(self, data: OhDearData, site_id: int, site_label: str) -> None:
        """Initialise the sensor."""
        super().__init__(
            data, site_id, site_label, check_type="performance", key="response_time"
        )

    @property
    def available(self) -> bool:
        """Return whether the performance check is enabled."""
        return super().available and self._enabled_check is not None

    @property
    def native_value(self) -> float | None:
        """Return the average response time."""
        if (check := self._enabled_check) is None:
            return None
        return check.get("average_response_time_in_ms")


class OhDearDetailsSensor(OhDearEntity[OhDearDetailsCoordinator], SensorEntity):
    """A site's certificate or domain expiry, or its uptime percentage."""

    entity_description: OhDearDetailsSensorEntityDescription

    def __init__(
        self,
        data: OhDearData,
        site_id: int,
        site_label: str,
        description: OhDearDetailsSensorEntityDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(
            data.details, data.coordinator, site_id, site_label, description.key
        )
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Return whether the site's details were fetched."""
        return super().available and self._site_id in self.coordinator.data

    @property
    def native_value(self) -> datetime | float | None:
        """Return the detail."""
        if (details := self.coordinator.data.get(self._site_id)) is None:
            return None
        return self.entity_description.value_fn(details)
