"""Tests for Oh Dear's sensors, buttons and switches."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_API_TOKEN,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ohdear.const import CONF_SITE_ID, DOMAIN

from .conftest import SITES


@pytest.fixture
async def entry(hass: HomeAssistant, mock_ohdear: MagicMock) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="42",
        data={CONF_API_TOKEN: "token"},
        subentries_data=[
            {
                "data": {CONF_SITE_ID: 1},
                "subentry_type": "site",
                "title": "Alpha",
                "unique_id": "1",
            }
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_check_sensors(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    uptime = hass.states.get("sensor.alpha_uptime")
    assert uptime.state == "succeeded"
    assert uptime.attributes["device_class"] == "enum"
    assert "errored-or-timed-out" in uptime.attributes["options"]
    assert hass.states.get("sensor.alpha_domain").state == "errored-or-timed-out"


async def test_site_sensors(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert hass.states.get("sensor.alpha_status").state == "succeeded"
    # The performance check is disabled, so its response time is unavailable.
    assert hass.states.get("sensor.alpha_response_time").state == STATE_UNAVAILABLE
    assert (
        hass.states.get("sensor.alpha_certificate_expiry").state
        == datetime(2026, 12, 1, tzinfo=UTC).isoformat()
    )
    assert (
        hass.states.get("sensor.alpha_domain_expiry").state
        == datetime(2027, 9, 14, 4, tzinfo=UTC).isoformat()
    )
    assert hass.states.get("sensor.alpha_uptime_30_days").state == "99.75"


async def test_response_time(
    hass: HomeAssistant, mock_ohdear: MagicMock, entry: MockConfigEntry
) -> None:
    SITES[1]["checks"][1]["enabled"] = True
    try:
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get("sensor.alpha_response_time").state == "120.5"
    finally:
        SITES[1]["checks"][1]["enabled"] = False


async def test_new_check_adds_entities(
    hass: HomeAssistant, mock_ohdear: MagicMock, entry: MockConfigEntry
) -> None:
    assert hass.states.get("sensor.alpha_dns") is None
    dns = {
        "id": 19,
        "type": "dns",
        "label": "DNS",
        "enabled": True,
        "latest_run_ended_at": None,
        "latest_run_result": "succeeded",
        "summary": "",
    }
    SITES[1]["checks"].append(dns)
    try:
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get("sensor.alpha_dns").state == "succeeded"
        assert hass.states.get("switch.alpha_dns_check").state == STATE_ON
    finally:
        SITES[1]["checks"].remove(dns)


async def test_run_check_button(
    hass: HomeAssistant,
    mock_ohdear: MagicMock,
    entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    entity_id = "button.alpha_run_uptime_check"
    # Buttons are disabled by default.
    assert entity_registry.async_get(entity_id).disabled_by is not None
    entity_registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_ohdear.checks.request_run.assert_called_once_with(11)


async def test_check_switch(
    hass: HomeAssistant, mock_ohdear: MagicMock, entry: MockConfigEntry
) -> None:
    # The performance check can't be toggled, so it has no switch.
    assert hass.states.get("switch.alpha_performance_check") is None
    assert hass.states.get("switch.alpha_uptime_check").state == STATE_ON

    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: "switch.alpha_uptime_check"},
        blocking=True,
    )
    mock_ohdear.checks.disable.assert_called_once_with(11)

    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: "switch.alpha_certificate_health_check"},
        blocking=True,
    )
    mock_ohdear.checks.enable.assert_called_once_with(13)
    assert hass.states.get("switch.alpha_certificate_health_check").state != STATE_OFF
