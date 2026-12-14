from datetime import datetime, timedelta, timezone
import json
import time
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.hetzner_storagebox.api import HetznerAuthError
from custom_components.hetzner_storagebox.const import DOMAIN

GIB = 2**30
API = "custom_components.hetzner_storagebox.api.HetznerStorageBoxApi.list_storage_boxes"


def box(used_gib, cap_gib=1024, snap_gib=10):
    return {
        "id": 42, "name": "backup", "status": "active", "username": "u12345",
        "server": "u12345.your-storagebox.de", "created": "2025-01-01T00:00:00Z",
        "storage_box_type": {"name": "bx11", "description": "BX11", "size": cap_gib * GIB},
        "location": {"name": "fsn1", "city": "Falkenstein", "country": "DE"},
        "access_settings": {"ssh_enabled": True, "webdav_enabled": False, "samba_enabled": False,
                            "zfs_enabled": False, "reachable_externally": True},
        "stats": {"size": used_gib * GIB, "size_data": (used_gib - snap_gib) * GIB, "size_snapshots": snap_gib * GIB},
    }


async def test_config_flow(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    with patch(API, side_effect=HetznerAuthError):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_token": "bad"})
    assert result["errors"] == {"base": "invalid_auth"}
    with patch(API, return_value=[box(100)]), patch("custom_components.hetzner_storagebox.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_token": " good "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"api_token": "good"}


async def test_sensors_and_notification(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={"api_token": "x"}, options={"threshold": 90, "notify": True})
    entry.add_to_hass(hass)
    with patch(API, return_value=[box(950)]):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    states = {s.entity_id: s for s in hass.states.async_all()}
    used = states["sensor.backup_used"]
    assert float(used.state) == 950.0 and used.attributes["unit_of_measurement"] == "GiB"
    assert abs(float(states["sensor.backup_usage"].state) - 950 / 1024 * 100) < 0.01
    assert float(states["sensor.backup_free"].state) == 74.0
    assert states["binary_sensor.backup_usage_warning"].state == "on"
    assert states["sensor.backup_growth_24h"].state == "unknown"
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "42_usage_warning")
    assert not issues.async_get_issue(DOMAIN, "42_usage_critical")  # 92.8% < 95%


async def _setup(hass, boxes, options=None):
    entry = MockConfigEntry(domain=DOMAIN, data={"api_token": "x"}, options=options or {})
    entry.add_to_hass(hass)
    with patch(API, return_value=boxes):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_new_entities(hass):
    await _setup(hass, [box(100, snap_gib=60)])
    s = hass.states
    assert float(s.get("sensor.backup_snapshot_share").state) == 60.0
    assert s.get("sensor.backup_location").state == "fsn1"
    assert s.get("sensor.backup_location").attributes["country"] == "DE"
    assert s.get("binary_sensor.backup_ssh").state == "on"
    assert s.get("binary_sensor.backup_webdav").state == "off"
    assert s.get("binary_sensor.backup_reachable_externally").state == "on"
    assert s.get("binary_sensor.backup_snapshot_share_high").state == "on"  # 60% >= 50%
    assert s.get("binary_sensor.backup_usage_critical").state == "off"
    assert s.get("button.backup_refresh") is not None
    # No growth history yet -> no forecast.
    assert s.get("sensor.backup_expected_full_date").state == "unknown"
    assert s.get("binary_sensor.backup_forecast_full_soon").state == "off"


async def test_critical_and_snapshot_issues_and_events(hass):
    events = async_capture_events(hass, f"{DOMAIN}_alert")
    legacy = async_capture_events(hass, f"{DOMAIN}_threshold_reached")
    await _setup(hass, [box(990, snap_gib=600)])
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "42_usage_warning")
    assert issues.async_get_issue(DOMAIN, "42_usage_critical").severity is ir.IssueSeverity.CRITICAL
    assert issues.async_get_issue(DOMAIN, "42_snapshots_large")
    assert {e.data["kind"] for e in events} == {"usage_critical", "snapshots_large"}
    assert len(legacy) == 1 and "kind" not in legacy[0].data  # unchanged 0.2 payload


async def test_disabled_thresholds_and_notify_off(hass):
    await _setup(hass, [box(990, snap_gib=600)],
                 {"notify": False, "snapshot_threshold": 0})
    assert not ir.async_get(hass).issues
    assert hass.states.get("binary_sensor.backup_snapshot_share_high").state == "off"


async def test_alert_clears_with_hysteresis(hass):
    entry = await _setup(hass, [box(950)])
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "42_usage_warning")
    coordinator = entry.runtime_data
    with patch(API, return_value=[box(899)]):  # 87.8%, below 90 - 1
        await coordinator.async_refresh()
    assert not issues.async_get_issue(DOMAIN, "42_usage_warning")


async def test_days_until_full_alert(hass):
    entry = await _setup(hass, [box(100)])
    coordinator = entry.runtime_data
    issues = ir.async_get(hass)

    async def refresh(used_gib):
        # Exactly 24 GiB/day growth: the sample one day ago was 24 GiB lower.
        coordinator._history["42"] = [[time.time() - 86400, (used_gib - 24) * GIB]]
        with patch(API, return_value=[box(used_gib)]):
            await coordinator.async_refresh()
        return coordinator.data[42]

    b = await refresh(124)  # (1024 - 124) / 24 = 37.5 days
    assert abs(b.days_until_full - 37.5) < 0.1
    assert b.full_date > datetime.now(timezone.utc) + timedelta(days=37)
    assert not issues.async_get_issue(DOMAIN, "42_days_until_full")

    b = await refresh(1024 - 24 * 10)  # 10 days left, limit is 14
    assert issues.async_get_issue(DOMAIN, "42_days_until_full")
    assert hass.states.get("binary_sensor.backup_forecast_full_soon").state == "on"

    await refresh(1024 - 24 * 14.5)  # inside the hysteresis band: stays raised
    assert issues.async_get_issue(DOMAIN, "42_days_until_full")

    await refresh(1024 - 24 * 20)  # clearly above the limit: cleared
    assert not issues.async_get_issue(DOMAIN, "42_days_until_full")


async def test_options_flow_validates_critical(hass):
    entry = await _setup(hass, [box(100)])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    base = {"threshold": 90, "critical_threshold": 85, "days_warning": 14,
            "snapshot_threshold": 50, "notify": True, "scan_interval": 15}
    result = await hass.config_entries.options.async_configure(result["flow_id"], base)
    assert result["errors"] == {"base": "critical_below_warning"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, "critical_threshold": 97})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_diagnostics_redacts(hass):
    from custom_components.hetzner_storagebox.diagnostics import async_get_config_entry_diagnostics
    entry = await _setup(hass, [box(100)])
    diag = await async_get_config_entry_diagnostics(hass, entry)
    dumped = json.dumps(diag)
    assert "u12345" not in dumped and '"x"' not in dumped
    assert diag["boxes"][0]["usage_percent"] is not None
