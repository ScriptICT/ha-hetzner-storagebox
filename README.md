# Hetzner Storage Box for Home Assistant

Custom integration that fetches your Hetzner Storage Boxes via the new Hetzner API
(`GET https://api.hetzner.com/v1/storage_boxes`) and creates a device with sensors for each box.

> This is an unofficial integration, not affiliated with or endorsed by Hetzner Online GmbH.
> "Hetzner" and the Hetzner logo are trademarks of Hetzner Online GmbH.

## Entities per box

| Entity | Description |
|---|---|
| Used / Used by data / Used by snapshots | `stats.size`, `size_data`, `size_snapshots` (in GiB, unit adjustable) |
| Free, Capacity | capacity = `storage_box_type.size` |
| Usage | % of capacity |
| Growth (24h) | growth over the last ~24 hours |
| Daily growth (7d average) | average daily growth over 7 days |
| Days until full | free space / avg. growth (7d, otherwise 24h); empty if the box is not growing |
| Status | active / initializing / locked |
| Almost full (binary sensor) | `on` once usage ≥ threshold |

The growth sensors need history: the integration stores a data point every hour
(8 days, in `.storage/hetzner_storagebox.<entry_id>`). They get their first value
24 hours and 7 days after installation, respectively.

## Notifications

* When the threshold is exceeded (default 90%, adjustable via *Configure*)
  the integration creates a persistent notification in HA and fires the event
  `hetzner_storagebox_threshold_reached`. If usage drops back more than 1% below the threshold,
  the notification is dismissed.
* For a push notification on your phone:

```yaml
alias: Storage Box almost full
triggers:
  - trigger: event
    event_type: hetzner_storagebox_threshold_reached
actions:
  - action: notify.mobile_app_<your_phone>
    data:
      title: "Storage Box {{ trigger.event.data.name }} almost full"
      message: "Usage {{ trigger.event.data.usage_percent }}% (threshold {{ trigger.event.data.threshold }}%)"
```

## Installation

1. Create an API token in the Hetzner Console (project → Security → API tokens, *Read* is enough).
2. HACS → ⋮ → *Custom repositories* → `https://github.com/ScriptICT/ha-hetzner-storagebox`
   (type *Integration*) → install *Hetzner Storage Box*.
   The GitHub repo is a push mirror of
   [Gitea](https://gitea.scriptict.nl/tim/ha-hetzner-storagebox); changes go through Gitea.
3. Restart HA → Settings → Devices & services → Add integration → *Hetzner Storage Box*.

Requires Home Assistant 2025.2 or newer.

## Tests

```bash
uv run --no-project --python 3.13 --with pytest --with pytest-homeassistant-custom-component pytest -q tests
```
