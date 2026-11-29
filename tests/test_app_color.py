"""Tests of the supervised active app-color action."""

from copy import deepcopy
from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.api import TitanOSClient, TitanOSError
from custom_components.philips_titanos_imei.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceResponse

APP_CONFIG = {
    "styleName": "FOLLOW_COLOR",
    "isExpert": True,
    "colorSettings": {
        "color": {"hue": 110, "saturation": 38, "brightness": 255},
        "colorDelta": {"hue": 0, "saturation": 0, "brightness": 0},
        "speed": 25,
        "algorithm": "AUTOMATIC_HUE",
    },
}


async def _run(
    hass: HomeAssistant, entry: MockConfigEntry, option: str, value: int = 60
) -> ServiceResponse:
    return await hass.services.async_call(
        DOMAIN,
        "test_app_color",
        {
            ATTR_CONFIG_ENTRY_ID: entry.entry_id,
            "option": option,
            "value": value,
        },
        blocking=True,
        return_response=True,
    )


@pytest.fixture
def app_active(
    init_integration: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Simulate the previously observed active app style in standby."""
    coordinator = init_integration.runtime_data
    coordinator.async_set_updated_data(replace(coordinator.data, is_on=False))
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_configuration.return_value = deepcopy(APP_CONFIG)

    async def update(hue: int, saturation: int, brightness: int, speed: int) -> None:
        updated = deepcopy(APP_CONFIG)
        updated["colorSettings"]["color"] = {
            "hue": hue, "saturation": saturation, "brightness": brightness
        }
        updated["colorSettings"]["speed"] = speed
        mock_client.get_ambilight_configuration.return_value = updated

    mock_client.set_ambilight_app_color.side_effect = update


@pytest.mark.usefixtures("app_active")
async def test_status_only(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Recognize the app style without writing."""
    result = await _run(hass, config_entry, "status")
    assert result["status"] == "observed"
    assert result["app_style_recognized"]
    mock_client.set_ambilight_app_color.assert_not_awaited()


@pytest.mark.parametrize(
    ("option", "value", "expected"),
    [
        ("hue", 180, (180, 38, 255, 25)),
        ("saturation", 100, (110, 100, 255, 25)),
        ("brightness", 120, (110, 38, 120, 25)),
        ("speed", 60, (110, 38, 255, 60)),
    ],
)
@pytest.mark.usefixtures("app_active")
async def test_one_field_only(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    option: str,
    value: int,
    expected: tuple[int, ...],
) -> None:
    """Only adjust one field of the existing recognized configuration."""
    result = await _run(hass, config_entry, option, value)
    assert result["status"] == "setting_reported"
    assert result["before"] == APP_CONFIG
    assert result["app_style_recognized"]
    mock_client.set_ambilight_app_color.assert_awaited_once_with(*expected)
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()
    mock_client.set_ambilight_style.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.parametrize(
    "configuration",
    [
        None,
        {"styleName": "OFF", "isExpert": False},
        {"styleName": "FOLLOW_COLOR", "isExpert": False},
        {"styleName": "FOLLOW_COLOR", "isExpert": True, "colorSettings": {}},
        {
            **APP_CONFIG,
            "colorSettings": {**APP_CONFIG["colorSettings"], "algorithm": "MANUAL_HUE"},
        },
        {
            **APP_CONFIG,
            "colorSettings": {**APP_CONFIG["colorSettings"], "speed": 1000},
        },
        {
            **APP_CONFIG,
            "colorSettings": {
                **APP_CONFIG["colorSettings"],
                "colorDelta": {"hue": 12, "saturation": 0, "brightness": 0},
            },
        },
    ],
)
@pytest.mark.usefixtures("app_active")
async def test_refuse_unrecognized_configuration(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    configuration: dict[str, Any] | None,
) -> None:
    """Never activate a fresh style or overwrite an unknown configuration."""
    mock_client.get_ambilight_configuration.return_value = configuration
    result = await _run(hass, config_entry, "speed")
    assert result["reason"] == "app_style_required"
    mock_client.set_ambilight_app_color.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_no_active_tv_write(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """This particular test is limited to the observed standby scenario."""
    result = await _run(hass, config_entry, "speed")
    assert result["reason"] == "standby_not_confirmed"
    mock_client.set_ambilight_app_color.assert_not_awaited()


@pytest.mark.usefixtures("app_active")
async def test_no_change(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Skip a write when the requested value is already reported."""
    result = await _run(hass, config_entry, "speed", 25)
    assert result["status"] == "no_change"
    mock_client.set_ambilight_app_color.assert_not_awaited()


@pytest.mark.usefixtures("app_active")
async def test_no_retry_if_not_confirmed(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Stop after one accepted command if readback remains unchanged."""
    mock_client.set_ambilight_app_color.side_effect = None
    result = await _run(hass, config_entry, "speed")
    assert result["reason"] == "setting_not_confirmed"
    mock_client.set_ambilight_app_color.assert_awaited_once()


@pytest.mark.usefixtures("app_active")
async def test_stop_on_error(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """No retry or power/mode commands after a rejected request."""
    mock_client.set_ambilight_app_color.side_effect = TitanOSError("rejected")
    result = await _run(hass, config_entry, "speed")
    assert result["reason"] == "command_or_read_failed"
    mock_client.set_ambilight_app_color.assert_awaited_once()
    mock_client.send_key.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("app_active")
async def test_stop_when_power_state_changes(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Recheck the state before a write."""
    mock_client.is_on.side_effect = [False, True]
    result = await _run(hass, config_entry, "speed")
    assert result["reason"] == "state_changed"
    mock_client.set_ambilight_app_color.assert_not_awaited()


async def test_app_payload_matches_observed_shape() -> None:
    """Use the app-reported nested algorithm, not the older color shape."""
    client = AsyncMock()
    await TitanOSClient.set_ambilight_app_color(client, 110, 38, 255, 25)
    client._request.assert_awaited_once_with(
        "POST", "/ambilight/currentconfiguration", APP_CONFIG
    )
