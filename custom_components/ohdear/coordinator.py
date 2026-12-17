"""Data update coordinators for Oh Dear."""

from __future__ import annotations

import logging
from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import fmean

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from ohdear import (
    Monitor,
    NotFoundException,
    OhDear,
    OhDearException,
    RateLimitException,
    UnauthorizedException,
)

from .const import (
    CONF_SITE_ID,
    DEFAULT_SCAN_INTERVAL,
    DETAILS_SCAN_INTERVAL,
    DOMAIN,
    SUBENTRY_TYPE_SITE,
    UPTIME_DAYS,
)

_LOGGER = logging.getLogger(__name__)

type OhDearConfigEntry = ConfigEntry[OhDearData]


@dataclass
class OhDearData:
    """What an Oh Dear account's entry holds while it's loaded."""

    client: OhDear
    coordinator: OhDearUpdateCoordinator
    details: OhDearDetailsCoordinator


@dataclass
class SiteDetails:
    """A site's slowly changing details."""

    certificate_expires_at: datetime | None = None
    domain_expires_at: datetime | None = None
    uptime_percentage: float | None = None


def create_client(hass: HomeAssistant, api_token: str) -> OhDear:
    """Create an Oh Dear client that uses Home Assistant's shared session."""
    return OhDear(api_token, session=async_get_clientsession(hass))


def configured_site_ids(entry: ConfigEntry) -> dict[int, str]:
    """Return {site id: subentry id} for each site configured on an entry."""
    return {
        subentry.data[CONF_SITE_ID]: subentry_id
        for subentry_id, subentry in entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_TYPE_SITE
    }


def site_removed_issue_id(subentry_id: str) -> str:
    return f"site_removed_{subentry_id}"


def parse_datetime(value: str | None) -> datetime | None:
    """Parse one of the API's dates, which are in UTC."""
    if not value or (parsed := dt_util.parse_datetime(value)) is None:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class _OhDearCoordinator[T](DataUpdateCoordinator[T]):
    """Shared error handling for Oh Dear's blocking SDK."""

    config_entry: OhDearConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: OhDearConfigEntry,
        client: OhDear,
        name: str,
        update_interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=name,
            update_interval=update_interval,
        )
        self.client = client

    async def _async_call[T](self, request: Awaitable[T]) -> T:
        """Await SDK calls and map their errors to Home Assistant ones."""
        # The SDK times out each request after 10 seconds.
        try:
            return await request
        except UnauthorizedException as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except RateLimitException as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                retry_after=err.retry_after,
            ) from err
        except OhDearException as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err


class OhDearUpdateCoordinator(_OhDearCoordinator[dict[int, Monitor]]):
    """Fetch the latest check results of every site on one Oh Dear account."""

    def __init__(
        self, hass: HomeAssistant, config_entry: OhDearConfigEntry, client: OhDear
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            config_entry,
            client,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=int(
                    config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                )
            ),
        )

    async def _async_setup(self) -> None:
        """Tidy up after removed sites and set a migrated entry's unique ID."""
        self._async_delete_stale_issues()

        if self.config_entry.unique_id is not None:
            return

        user = await self._async_call(self.client.me())
        unique_id = str(user["id"])

        # Two migrated tokens can belong to the same account; leave the second
        # without a unique ID rather than clash with the first.
        if self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, unique_id):
            _LOGGER.warning(
                "Another Oh Dear entry already uses the account %s; consider "
                "moving the sites from %s onto it",
                user["email"],
                self.config_entry.title,
            )
            return

        self.hass.config_entries.async_update_entry(
            self.config_entry, unique_id=unique_id
        )

    def _async_delete_stale_issues(self) -> None:
        """Delete the issues of sites that have since been removed."""
        issue_registry = ir.async_get(self.hass)
        for (domain, issue_id), issue in list(issue_registry.issues.items()):
            if (
                domain == DOMAIN
                and issue.data
                and issue.data.get("entry_id") == self.config_entry.entry_id
                and issue.data.get("subentry_id") not in self.config_entry.subentries
            ):
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def _async_update_data(self) -> dict[int, Monitor]:
        """Fetch every monitor in one request, keeping the configured ones."""
        site_ids = configured_site_ids(self.config_entry)
        if not site_ids:
            return {}

        monitors = await self._async_call(self.client.monitors.all())
        found = {
            monitor["id"]: monitor for monitor in monitors if monitor["id"] in site_ids
        }

        for site_id, subentry_id in site_ids.items():
            issue_id = site_removed_issue_id(subentry_id)
            if site_id in found:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                continue
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=True,
                severity=ir.IssueSeverity.WARNING,
                translation_key="site_removed",
                translation_placeholders={
                    "site": self.config_entry.subentries[subentry_id].title
                },
                data={
                    "entry_id": self.config_entry.entry_id,
                    "subentry_id": subentry_id,
                },
            )

        return found


class OhDearDetailsCoordinator(_OhDearCoordinator[dict[int, SiteDetails]]):
    """Fetch each site's certificate and domain expiry and its uptime."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: OhDearConfigEntry,
        client: OhDear,
        monitors: OhDearUpdateCoordinator,
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            config_entry,
            client,
            name=f"{DOMAIN}_details",
            update_interval=DETAILS_SCAN_INTERVAL,
        )
        self.monitors = monitors

    async def _async_update_data(self) -> dict[int, SiteDetails]:
        """Fetch the details of every site that has been found."""
        enabled_checks = {
            site_id: {check["type"] for check in monitor["checks"] if check["enabled"]}
            for site_id, monitor in (self.monitors.data or {}).items()
        }
        return await self._async_call(self._async_fetch(enabled_checks))

    async def _async_fetch(
        self, enabled_checks: dict[int, set[str]]
    ) -> dict[int, SiteDetails]:
        now = dt_util.utcnow()
        details: dict[int, SiteDetails] = {}

        for site_id, checks in enabled_checks.items():
            site = details[site_id] = SiteDetails()
            if "certificate_health" in checks and (
                certificate := await self._async_fetch_detail(
                    site_id, self.client.certificate_health.show(site_id)
                )
            ):
                site.certificate_expires_at = parse_datetime(
                    certificate["certificate_details"].get("valid_until")
                )
            if "domain" in checks and (
                domain := await self._async_fetch_detail(
                    site_id, self.client.domains.show(site_id)
                )
            ):
                site.domain_expires_at = parse_datetime(domain.get("expires_at"))
            if "uptime" in checks and (
                records := await self._async_fetch_detail(
                    site_id,
                    self.client.monitors.uptime(
                        site_id, now - timedelta(days=UPTIME_DAYS), now, split="day"
                    ),
                )
            ):
                site.uptime_percentage = round(
                    fmean(r["uptime_percentage"] for r in records), 3
                )

        return details

    @staticmethod
    async def _async_fetch_detail[T](site_id: int, request: Awaitable[T]) -> T | None:
        """Fetch one detail of a site, or return None if it can't be fetched.

        Only a rejected token or rate limiting fails the whole update.
        """
        try:
            return await request
        except NotFoundException:
            # A check's result isn't there yet; its sensor goes unknown.
            _LOGGER.debug("A detail of site %s wasn't found", site_id)
        except UnauthorizedException, RateLimitException:
            raise
        except OhDearException as err:
            _LOGGER.warning("Could not fetch a detail of site %s: %s", site_id, err)
        return None
