"""Constants for the Oh Dear integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "ohdear"

CONF_SITE_ID: Final = "site_id"
CONF_SITES: Final = "sites"

SUBENTRY_TYPE_SITE: Final = "site"

DEFAULT_SCAN_INTERVAL: Final = 5

# Certificates, domains and uptime percentages change slowly, so they're
# fetched less often than check results.
DETAILS_SCAN_INTERVAL: Final = timedelta(hours=1)

# The days the uptime percentage sensor covers.
UPTIME_DAYS: Final = 30

# Every check type Oh Dear has. `certificate_transparency` is no longer
# offered, but is kept for sites that still have it.
CHECK_TYPES: Final = (
    "uptime",
    "performance",
    "broken_links",
    "mixed_content",
    "certificate_health",
    "certificate_transparency",
    "dns",
    "dns_blocklist",
    "application_health",
    "domain",
    "cron",
    "lighthouse",
    "sitemap",
    "ports",
    "ai",
)

# The performance check follows the uptime check and can't be toggled itself.
TOGGLEABLE_CHECK_TYPES: Final = tuple(t for t in CHECK_TYPES if t != "performance")

CHECK_RESULTS: Final = [
    "succeeded",
    "warning",
    "failed",
    "pending",
    "errored-or-timed-out",
]

SITE_RESULTS: Final = ["succeeded", "warning", "failed", "pending"]

SERVICE_START_MAINTENANCE: Final = "start_maintenance"
SERVICE_STOP_MAINTENANCE: Final = "stop_maintenance"
ATTR_DURATION: Final = "duration"
ATTR_NAME: Final = "name"
