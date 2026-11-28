"""Tests for the manual Ambilight diagnostic actions."""

from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.api import ApiError
from custom_components.philips_titanos_imei.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError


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


@pytest.mark.parametrize(("data", "brightness"), [({}, 64), ({"brightness": 255}, 255)])
@pytest.mark.usefixtures("init_integration")
async def test_standby_color(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    data: dict[str, int],
    brightness: int,
) -> None:
    """A manually requested standby test sends only the fixed color."""
    mock_client.is_on.return_value = False
    await hass.services.async_call(
        DOMAIN,
        "test_standby_color",
        {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id, **data},
        blocking=True,
    )
    mock_client.set_ambilight_color.assert_awaited_once_with(170, 255, brightness)
    mock_client.send_key.assert_not_awaited()
    mock_client.activate_menu_node.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_standby_color_refuses_active_tv(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not send experimental standby commands when the TV is on."""
    mock_client.is_on.return_value = True
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "test_standby_color",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
            blocking=True,
        )
    mock_client.set_ambilight_color.assert_not_awaited()
