"""Tests for the bounded active-TV simulation demo."""

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.api import ApiError
from custom_components.philips_titanos_imei.const import DOMAIN
from custom_components.philips_titanos_imei.coordinator import AmbilightStyle
from custom_components.philips_titanos_imei.simulation import SCENES, SCENE_SECONDS
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceResponse

VIDEO = {"styleName": "FOLLOW_VIDEO", "menuSetting": "STANDARD"}
COLOR = {"styleName": "FOLLOW_COLOR"}


async def _run(hass: HomeAssistant, entry: MockConfigEntry) -> ServiceResponse:
    return await hass.services.async_call(
        DOMAIN,
        "test_tv_simulation",
        {ATTR_CONFIG_ENTRY_ID: entry.entry_id},
        blocking=True,
        return_response=True,
    )


@pytest.mark.usefixtures("init_integration")
async def test_simulation_completes(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Play four colors and restore the original known video style."""
    mock_client.get_ambilight_configuration.side_effect = [
        VIDEO, COLOR, COLOR, COLOR, COLOR
    ]
    with (
        patch(
            "custom_components.philips_titanos_imei.simulation.sleep",
            new_callable=AsyncMock,
        ) as delay,
        patch.object(
            config_entry.runtime_data, "async_apply_ambilight_style"
        ) as restore,
    ):
        response = await _run(hass, config_entry)

    assert response == {
        "status": "completed",
        "reason": None,
        "colors_sent": 4,
        "restored": True,
    }
    assert [
        item.args for item in mock_client.set_ambilight_color.await_args_list
    ] == list(SCENES)
    assert [item.args for item in delay.await_args_list] == [(SCENE_SECONDS,)] * 4
    restore.assert_awaited_once_with(AmbilightStyle("FOLLOW_VIDEO", "STANDARD"))
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_simulation_refuses_standby(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Never send a color or a wake command while Cast is offline."""
    mock_client.is_on.return_value = False
    response = await _run(hass, config_entry)
    assert response["status"] == "not_started"
    assert response["colors_sent"] == 0
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.parametrize("configuration", [None, COLOR])
@pytest.mark.usefixtures("init_integration")
async def test_simulation_requires_video_style(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    configuration: dict[str, str] | None,
) -> None:
    """Do not send color commands without a known active video style."""
    mock_client.get_ambilight_configuration.return_value = configuration
    response = await _run(hass, config_entry)
    assert response["status"] == "not_started"
    mock_client.set_ambilight_color.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_simulation_stops_when_tv_goes_offline(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Stop without another write or a restore when active state is lost."""
    mock_client.is_on.side_effect = [True, False]
    mock_client.get_ambilight_configuration.return_value = VIDEO
    with (
        patch(
            "custom_components.philips_titanos_imei.simulation.sleep",
            new_callable=AsyncMock,
        ),
        patch.object(
            config_entry.runtime_data, "async_apply_ambilight_style"
        ) as restore,
    ):
        response = await _run(hass, config_entry)
    assert response["status"] == "stopped"
    assert response["colors_sent"] == 1
    assert response["restored"] is False
    mock_client.set_ambilight_color.assert_awaited_once()
    restore.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_simulation_stops_on_command_error(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not retry or send a restoration write after a rejected command."""
    mock_client.get_ambilight_configuration.return_value = VIDEO
    mock_client.set_ambilight_color.side_effect = ApiError(
        "POST", "/ambilight/currentconfiguration", 500
    )
    with patch.object(
        config_entry.runtime_data, "async_apply_ambilight_style"
    ) as restore:
        response = await _run(hass, config_entry)
    assert response["status"] == "stopped"
    assert response["reason"] == "command_failed"
    mock_client.set_ambilight_color.assert_awaited_once()
    restore.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()
