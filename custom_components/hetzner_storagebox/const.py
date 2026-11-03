"""Constants for the Hetzner Storage Box integration."""

from __future__ import annotations

DOMAIN = "hetzner_storagebox"

API_BASE_URL = "https://api.hetzner.com/v1"

CONF_API_TOKEN = "api_token"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_THRESHOLD = "threshold"
CONF_NOTIFY = "notify"

DEFAULT_SCAN_INTERVAL = 15  # minutes
DEFAULT_THRESHOLD = 90  # percent
DEFAULT_NOTIFY = True

# Growth history: one usage sample per box at most every SAMPLE_INTERVAL,
# kept for HISTORY_DAYS. Enough for 24h and 7d growth rates.
SAMPLE_INTERVAL = 3600  # seconds
HISTORY_DAYS = 8

STORAGE_VERSION = 1

EVENT_THRESHOLD_REACHED = f"{DOMAIN}_threshold_reached"
