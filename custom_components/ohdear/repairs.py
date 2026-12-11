"""Repairs for Oh Dear."""

from __future__ import annotations

from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow
from homeassistant.components.repairs.issue_handler import RepairsFlowResult
from homeassistant.core import HomeAssistant


class SiteRemovedRepairFlow(ConfirmRepairFlow):
    """Remove a site that no longer exists in Oh Dear."""

    def __init__(self, entry_id: str, subentry_id: str) -> None:
        """Initialise the flow."""
        self._entry_id = entry_id
        self._subentry_id = subentry_id

    async def async_step_confirm(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Remove the site's subentry once confirmed."""
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if (
            user_input is not None
            and entry is not None
            and self._subentry_id in entry.subentries
        ):
            self.hass.config_entries.async_remove_subentry(entry, self._subentry_id)
        return await super().async_step_confirm(user_input)


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Create a flow to fix an issue."""
    assert data is not None
    return SiteRemovedRepairFlow(str(data["entry_id"]), str(data["subentry_id"]))
