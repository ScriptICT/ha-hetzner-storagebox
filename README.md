# Hetzner Storage Box for Home Assistant

Custom integration that fetches your Hetzner Storage Boxes via the new Hetzner API
(`GET https://api.hetzner.com/v1/storage_boxes`) and creates a device with sensors for each box.

> This is an unofficial integration, not affiliated with or endorsed by Hetzner Online GmbH.
> "Hetzner" and the Hetzner logo are trademarks of Hetzner Online GmbH.

## Entities per box

| Entity | Description |
|---|---|
| Used / Used by data / Used by snapshots | `stats.size`, `size_data`, `size_snapshots` (GiB by default; change the unit per entity in the HA UI) |
| Free, Capacity | capacity = `storage_box_type.size` |
| Usage | % of capacity |
| Snapshot share | % of the used space taken by snapshots |
| Growth (24h) | growth over the last ~24 hours |
| Daily growth (7d average) | average daily growth over 7 days |
| Days until full | free space / avg. growth (7d, otherwise 24h); empty if the box is not growing |
| Expected full date | timestamp sensor: now + days until full, handy for dashboards and calendars |
| Location | location code; attributes: city, country, coordinates, network zone |
| Status | active / initializing / locked |
| Usage warning, Usage critical, Forecast: full soon, Snapshot share high (binary sensors) | `on` when the matching alert below applies. Usage = % of capacity; the forecast looks at the growth rate, not at current usage |
| SSH, WebDAV, Samba, ZFS, Reachable externally (binary sensors, diagnostic) | access settings of the box; alert on unexpected changes |
| Refresh (button, diagnostic) | fetch new data right now instead of waiting for the interval |

The *Used* sensor also carries attributes: type, location, server, username and creation date.

The growth sensors need history: the integration stores a data point every hour
(8 days, in `.storage/hetzner_storagebox.<entry_id>`). They get their first value
24 hours and 7 days after installation, respectively.

## Alerts

Four independent alerts per box, all configurable via *Configure* (the binary sensors always follow the
thresholds, even when issue creation is switched off):

| Alert | Default | Raised when |
|---|---|---|
| Usage warning | 90% | usage ≥ warning threshold |
| Usage critical | 95% | usage ≥ critical threshold (must be higher than the warning threshold) |
| Forecast: full soon | 14 days | days until full ≤ limit (0 = off) |
| Snapshot share high | 50% | snapshots take ≥ this share of the used space (0 = off) |

* Each alert shows up in **Settings → System → Repairs** and disappears by itself once the box is
  back below the threshold (with 1 % / 1 day of hysteresis). Turn this off with *Create Repairs issues for alerts*.
* Each alert also fires an event, regardless of that setting:
  * `hetzner_storagebox_threshold_reached` for *Usage warning* (payload unchanged since 0.1).
  * `hetzner_storagebox_alert` for the other three, with a `kind` field
    (`usage_critical`, `days_until_full` or `snapshots_large`).
* For a push notification on your phone:

```yaml
alias: Storage Box alert
triggers:
  - trigger: event
    event_type: hetzner_storagebox_alert
actions:
  - action: notify.mobile_app_<your_phone>
    data:
      title: "Storage Box {{ trigger.event.data.name }}: {{ trigger.event.data.kind }}"
      message: >
        Usage {{ trigger.event.data.usage_percent }}%,
        snapshots {{ trigger.event.data.snapshot_percent }}%,
        full in {{ trigger.event.data.days_until_full }} days
```

> **Upgrading from 0.2:** the "almost full" alert is now a Repairs issue instead of a persistent notification.
> The event and the binary sensor are unchanged.

## Dashboard example

```yaml
type: entities
title: Storage Box
entities:
  - sensor.backup_usage
  - sensor.backup_free
  - sensor.backup_snapshot_share
  - sensor.backup_days_until_full
  - sensor.backup_expected_full_date
  - binary_sensor.backup_usage_warning
  - binary_sensor.backup_forecast_full_soon
  - button.backup_refresh
```

Entity ids depend on the name of your box (`backup` here).

## Diagnostics

*Download diagnostics* on the integration page gives a JSON dump for bug reports. The API token,
username, server name and labels are redacted.

## Installation

1. Create an API token in the Hetzner Console (project → Security → API tokens, *Read* is enough).
2. Install through HACS: search for **Hetzner Storage Box** and download it, or use this link:
   [![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ScriptICT&repository=ha-hetzner-storagebox&category=integration)
3. Restart HA → Settings → Devices & services → Add integration → *Hetzner Storage Box*.

<details>
<summary>Fallback: add it as a custom repository</summary>

If you can't find it in HACS, go to HACS → ⋮ → *Custom repositories* →
`https://github.com/ScriptICT/ha-hetzner-storagebox` (type *Integration*) and install it from there.

</details>

The GitHub repo is a push mirror of
[Gitea](https://gitea.scriptict.nl/tim/ha-hetzner-storagebox); changes go through Gitea.

Translations: English, Dutch, German, French, Spanish.

Requires Home Assistant 2025.2 or newer.

## Tests

```bash
uv run --no-project --python 3.13 --with pytest --with pytest-homeassistant-custom-component pytest -q tests
```
