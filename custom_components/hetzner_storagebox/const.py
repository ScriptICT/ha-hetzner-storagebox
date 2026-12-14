"""Constants for the Hetzner Storage Box integration."""

from __future__ import annotations

DOMAIN = "hetzner_storagebox"

API_BASE_URL = "https://api.hetzner.com/v1"

CONF_API_TOKEN = "api_token"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_THRESHOLD = "threshold"
CONF_NOTIFY = "notify"
CONF_CRITICAL_THRESHOLD = "critical_threshold"
CONF_DAYS_WARNING = "days_warning"
CONF_SNAPSHOT_THRESHOLD = "snapshot_threshold"

DEFAULT_SCAN_INTERVAL = 15  # minutes
DEFAULT_THRESHOLD = 90  # percent
DEFAULT_NOTIFY = True
DEFAULT_CRITICAL_THRESHOLD = 95  # percent
DEFAULT_DAYS_WARNING = 14  # days until full; 0 disables the alert
DEFAULT_SNAPSHOT_THRESHOLD = 50  # percent of used space taken by snapshots; 0 disables

# Growth history: one usage sample per box at most every SAMPLE_INTERVAL,
# kept for HISTORY_DAYS. Enough for 24h and 7d growth rates.
SAMPLE_INTERVAL = 3600  # seconds
HISTORY_DAYS = 8

STORAGE_VERSION = 1

# Fired when the usage warning threshold is reached (unchanged since 0.1).
EVENT_THRESHOLD_REACHED = f"{DOMAIN}_threshold_reached"
# Fired for every other alert; `kind` is one of ALERT_KINDS.
EVENT_ALERT = f"{DOMAIN}_alert"
