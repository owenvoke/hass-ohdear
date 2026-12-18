"""Tests for Oh Dear's actions, repairs and diagnostics."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from ohdear import OhDearException, RateLimitException
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.ohdear.const import CONF_SITE_ID, DOMAIN

from .conftest import SITES


def _entry(*site_ids: int) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Oh Dear (user@example.com)",
        unique_id="42",
        data={CONF_API_TOKEN: "secret-token"},
        subentries_data=[
            {
                "data": {CONF_SITE_ID: site_id},
                "subentry_type": "site",
                "title": f"Site {site_id}",
                "unique_id": str(site_id),
            }
            for site_id in site_ids
        ],
    )


@pytest.fixture
async def entry(hass: HomeAssistant, mock_ohdear: MagicMock) -> MockConfigEntry:
    entry = _entry(1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _device_id(hass: HomeAssistant, entry: MockConfigEntry, site_id: int) -> str:
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, str(site_id)), entry.entry_id
    )
    assert device is not None
    return device.id


async def test_start_and_stop_maintenance(
    hass: HomeAssistant, mock_ohdear: MagicMock, entry: MockConfigEntry
) -> None:
    device_id = _device_id(hass, entry, 1)

    await hass.services.async_call(
        DOMAIN,
        "start_maintenance",
        {"device_id": device_id, "duration": {"minutes": 30}, "name": "Deploy"},
        blocking=True,
    )
    mock_ohdear.monitors.start_maintenance.assert_called_once_with(
        1, stop_maintenance_after_seconds=1800, name="Deploy"
    )

    await hass.services.async_call(
        DOMAIN, "stop_maintenance", {"device_id": device_id}, blocking=True
    )
    mock_ohdear.monitors.stop_maintenance.assert_called_once_with(1)


async def test_maintenance_errors(
    hass: HomeAssistant, mock_ohdear: MagicMock, entry: MockConfigEntry
) -> None:
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "stop_maintenance", {"device_id": "unknown"}, blocking=True
        )

    mock_ohdear.monitors.stop_maintenance.side_effect = OhDearException("Nope")
    with pytest.raises(HomeAssistantError, match="Nope"):
        await hass.services.async_call(
            DOMAIN,
            "stop_maintenance",
            {"device_id": _device_id(hass, entry, 1)},
            blocking=True,
        )


async def test_removed_site_repair(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_ohdear: MagicMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A site deleted in Oh Dear raises an issue that removes its subentry."""
    assert await async_setup_component(hass, "repairs", {})
    entry = _entry(1, 4)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    subentry_id = next(
        s.subentry_id for s in entry.subentries.values() if s.unique_id == "4"
    )
    issue_id = f"site_removed_{subentry_id}"
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is not None

    client = await hass_client()
    resp = await client.post(
        "/api/repairs/issues/fix", json={"handler": DOMAIN, "issue_id": issue_id}
    )
    flow_id = (await resp.json())["flow_id"]
    resp = await client.post(f"/api/repairs/issues/fix/{flow_id}", json={})
    assert (await resp.json())["type"] == "create_entry"
    await hass.async_block_till_done()

    assert subentry_id not in entry.subentries
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None


async def test_rate_limit_retries_later(
    hass: HomeAssistant, mock_ohdear: MagicMock, entry: MockConfigEntry
) -> None:
    coordinator = entry.runtime_data.coordinator
    mock_ohdear.monitors.all.side_effect = RateLimitException("Slow down", 120)
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert hass.states.get("sensor.site_1_uptime").state == "unavailable"


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    entry: MockConfigEntry,
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert diagnostics["entry"]["data"] == {CONF_API_TOKEN: "**REDACTED**"}
    assert diagnostics["entry"]["title"] == "**REDACTED**"
    assert diagnostics["entry"]["unique_id"] == "**REDACTED**"
    assert diagnostics["monitors"]["1"]["label"] == SITES[1]["label"]
    assert diagnostics["details"]["1"]["uptime_percentage"] == 99.75


async def test_details_error_only_affects_its_site(
    hass: HomeAssistant, mock_ohdear: MagicMock
) -> None:
    mock_ohdear.domains.show.side_effect = OhDearException("Server error")
    entry = _entry(1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.site_1_domain_expiry").state == "unknown"
    # The site's other details are still fetched.
    assert hass.states.get("sensor.site_1_certificate_expiry").state != "unknown"
    assert hass.states.get("sensor.site_1_uptime_30_days").state == "99.75"
