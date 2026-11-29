"""Tests for the manual Ambilight diagnostic actions."""

from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.api import ApiError
from custom_components.philips_titanos_imei.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant


@pytest.mark.usefixtures("init_integration")
async def test_inspect_standby(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Read the API while Cast is down without sending a command."""
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_power.return_value = {"power": "On"}
    mock_client.get_ambilight_mode.return_value = {"current": "lounge"}
    mock_client.get_ambilight_configuration.return_value = {"styleName": "LOUNGE"}
    mock_client.get_ambilight_processed.return_value = {
        "layer1": {"left": {"0": {"r": 0, "g": 0, "b": 64}}}
    }
    mock_client.get_menu_structure.return_value = {
        "node_id": 1,
        "context": "root",
        "data": {"nodes": [{"node_id": 5, "context": "ambilight_lounge"}]},
    }
    mock_client.get_menu_values.return_value = {5: {"value": 1}}

    response = await hass.services.async_call(
        DOMAIN,
        "inspect_ambilight",
        {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
        blocking=True,
        return_response=True,
    )

    assert response["cast_online"] is False
    assert response["configuration"]["value"] == {"styleName": "LOUNGE"}
    assert response["leds"]["value"] == {
        "pixels": 1, "lit_pixels": 1, "average_rgb": [0, 0, 64]
    }
    assert response["menu"]["value"]["lounge_node_ids"] == [5]
    assert response["lounge_menu_values"]["value"] == {"5": {"value": 1}}
    mock_client.send_key.assert_not_awaited()
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.set_ambilight_style.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_inspect_partial_api_failure(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Return a useful report when the firmware rejects a single endpoint."""
    mock_client.get_ambilight_power.side_effect = ApiError(
        "GET", "/ambilight/power", 403
    )
    mock_client.get_ambilight_mode.return_value = None

    response = await hass.services.async_call(
        DOMAIN,
        "inspect_ambilight",
        {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
        blocking=True,
        return_response=True,
    )

    assert response["power"] == {"ok": False, "error": "ApiError", "status": 403}
    assert response["configuration"]["ok"]


@pytest.mark.usefixtures("init_integration")
async def test_no_legacy_experimental_standby_write_services(hass: HomeAssistant) -> None:
    """Do not reintroduce the previous multi-method standby write commands."""
    assert hass.services.has_service(DOMAIN, "inspect_ambilight")
    assert not hass.services.has_service(DOMAIN, "test_standby_color")
    assert not hass.services.has_service(DOMAIN, "test_standby_alternative")
