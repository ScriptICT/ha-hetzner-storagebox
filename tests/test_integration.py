from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hetzner_storagebox.api import HetznerAuthError
from custom_components.hetzner_storagebox.const import DOMAIN

GIB = 2**30
API = "custom_components.hetzner_storagebox.api.HetznerStorageBoxApi.list_storage_boxes"


def box(used_gib, cap_gib=1024):
    return {
        "id": 42, "name": "backup", "status": "active", "username": "u12345",
        "server": "u12345.your-storagebox.de", "created": "2025-01-01T00:00:00Z",
        "storage_box_type": {"name": "bx11", "description": "BX11", "size": cap_gib * GIB},
        "location": {"name": "fsn1", "city": "Falkenstein"},
        "stats": {"size": used_gib * GIB, "size_data": (used_gib - 10) * GIB, "size_snapshots": 10 * GIB},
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
    assert states["binary_sensor.backup_almost_full"].state == "on"
    assert states["sensor.backup_growth_24h"].state == "unknown"
    from homeassistant.components import persistent_notification as pn
    assert f"{DOMAIN}_42_near_full" in pn._async_get_or_create_notifications(hass)
