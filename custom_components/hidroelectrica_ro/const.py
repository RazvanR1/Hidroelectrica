"""Constants for the Hidroelectrica România integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "hidroelectrica_ro"
MANUFACTURER: Final = "Hidroelectrica"
ATTRIBUTION: Final = "Date furnizate de Hidroelectrica România (iHidro)"

# The iHidro mobile app talks to this SEW (Smart Energy Water) backend.
API_HOSTS: Final = (
    "https://hidroelectrica-svc.smartcmobile.com",
    "https://ihidro.ro",
)

CONF_ACCOUNTS: Final = "accounts"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_IMPORT_STATISTICS: Final = "import_statistics"

# Stored session (survives restarts so we do not log in on every boot).
CONF_SESSION_USER_ID: Final = "session_user_id"
CONF_SESSION_TOKEN: Final = "session_token"

DEFAULT_SCAN_INTERVAL: Final = timedelta(hours=1)
MIN_SCAN_MINUTES: Final = 15
MAX_SCAN_MINUTES: Final = 24 * 60
# Bill history, usage and index history change rarely: refresh every Nth cycle.
HEAVY_EVERY: Final = 6

REGISTER_CONSUMPTION: Final = "1.8.0"
REGISTER_PRODUCTION: Final = "1.8.0_P"

SERVICE_SUBMIT_READING: Final = "trimite_index"
SERVICE_REFRESH: Final = "actualizeaza"
ATTR_INDEX: Final = "index"
ATTR_ACCOUNT: Final = "cont"
ATTR_DRY_RUN: Final = "doar_validare"

EVENT_NEW_BILL: Final = f"{DOMAIN}_factura_noua"
EVENT_WINDOW_OPENED: Final = f"{DOMAIN}_fereastra_deschisa"
EVENT_WINDOW_CLOSED: Final = f"{DOMAIN}_fereastra_inchisa"
EVENT_READING_SUBMITTED: Final = f"{DOMAIN}_index_trimis"

MONTHS_RO: Final = (
    "Ianuarie", "Februarie", "Martie", "Aprilie", "Mai", "Iunie",
    "Iulie", "August", "Septembrie", "Octombrie", "Noiembrie", "Decembrie",
)
