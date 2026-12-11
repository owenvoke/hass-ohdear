"""Fixtures for Oh Dear tests."""

from __future__ import annotations

import copy
from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest

USER = {"id": 42, "name": "Owen", "email": "owen@example.com", "teams": []}


def make_site(site_id: int, label: str) -> dict:
    return {
        "id": site_id,
        "label": label,
        "url": f"https://{label.lower()}.example.com",
        "summarized_check_result": "succeeded",
        "checks": [
            {
                "id": site_id * 10 + 1,
                "type": "uptime",
                "label": "Uptime",
                "enabled": True,
                "latest_run_ended_at": "2026-10-16 10:00:00",
                "latest_run_result": "succeeded",
                "summary": "Up",
            },
            {
                "id": site_id * 10 + 2,
                "type": "performance",
                "label": "Performance",
                "enabled": False,
                "latest_run_ended_at": None,
                "latest_run_result": "pending",
                "summary": "",
                "average_response_time_in_ms": 120.5,
            },
            {
                "id": site_id * 10 + 3,
                "type": "certificate_health",
                "label": "Certificate health",
                "enabled": True,
                "latest_run_ended_at": "2026-10-16 10:00:00",
                "latest_run_result": "succeeded",
                "summary": "Valid",
            },
            {
                "id": site_id * 10 + 4,
                "type": "domain",
                "label": "Domain",
                "enabled": True,
                "latest_run_ended_at": "2026-10-16 10:00:00",
                "latest_run_result": "errored-or-timed-out",
                "summary": "",
            },
        ],
    }


SITES = {1: make_site(1, "Alpha"), 2: make_site(2, "Beta"), 3: make_site(3, "Gamma")}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom integrations in every test."""


@pytest.fixture
def mock_ohdear() -> Generator[MagicMock]:
    """Patch the Oh Dear client everywhere it is constructed."""
    client = MagicMock()
    client.me.return_value = USER
    # Copies, as the integration updates checks in place.
    client.monitors.all.side_effect = lambda: copy.deepcopy(list(SITES.values()))
    client.monitors.uptime.return_value = [
        {"datetime": "2026-10-15 00:00:00", "uptime_percentage": 100},
        {"datetime": "2026-10-16 00:00:00", "uptime_percentage": 99.5},
    ]
    client.certificate_health.show.return_value = {
        "certificate_details": {
            "issuer": "Let's Encrypt",
            "valid_from": "2026-09-01 00:00:00",
            "valid_until": "2026-12-01 00:00:00",
        },
        "certificate_checks": [],
        "certificate_chain_issuers": [],
    }
    client.domains.show.return_value = {"expires_at": "2027-09-14 04:00:00"}
    client.checks.request_run.side_effect = lambda check_id: {"id": check_id}
    client.checks.enable.side_effect = lambda check_id: {
        "id": check_id,
        "enabled": True,
    }
    client.checks.disable.side_effect = lambda check_id: {
        "id": check_id,
        "enabled": False,
    }

    with (
        patch("custom_components.ohdear.config_flow.OhDear", return_value=client),
        patch("custom_components.ohdear.OhDear", return_value=client),
    ):
        yield client
