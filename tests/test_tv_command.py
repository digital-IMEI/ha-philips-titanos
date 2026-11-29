"""Tests for the validated TV command router."""

from copy import deepcopy
from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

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
    hass: HomeAssistant,
    entry: MockConfigEntry,
    command: str,
    parameters: dict[str, Any] | None = None,
) -> ServiceResponse:
    data: dict[str, Any] = {
        ATTR_CONFIG_ENTRY_ID: entry.entry_id,
        "command": command,
    }
    if parameters is not None:
        data["parameters"] = parameters
    return await hass.services.async_call(
        DOMAIN, "tv_command", data, blocking=True, return_response=True
    )


@pytest.mark.usefixtures("init_integration")
async def test_inspect_default_parameters(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Omit parameters for a read-only full report."""
    mock_client.get_ambilight_power.return_value = {"power": "On"}
    mock_client.get_ambilight_mode.return_value = {"current": "internal"}
    result = await _run(hass, config_entry, "inspect")
    assert result["status"] == "observed"
    assert result["result"]["cast_online"]
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_read_configuration(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Read precisely one known resource without using a raw path."""
    mock_client.get_ambilight_configuration.return_value = APP_CONFIG
    result = await _run(
        hass, config_entry, "read", {"resource": "configuration"}
    )
    assert result["status"] == "observed"
    assert result["result"]["value"] == APP_CONFIG
    mock_client.set_ambilight_app_color.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_led_zone_summary(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Return three side summaries using the existing LED read."""
    mock_client.get_ambilight_processed.return_value = {
        "layer1": {
            "top": {"0": {"r": 0, "g": 0, "b": 200}},
            "left": {"0": {"r": 0, "g": 100, "b": 100}},
            "right": {"0": {"r": 100, "g": 100, "b": 0}},
        }
    }
    result = await _run(hass, config_entry, "read", {"resource": "leds"})
    value = result["result"]["value"]
    assert value["total"]["pixels"] == 3
    assert value["zones"]["top"]["average_rgb"] == [0, 0, 200]
    assert value["zones"]["left"]["average_rgb"] == [0, 100, 100]
    assert value["zones"]["right"]["average_rgb"] == [100, 100, 0]


@pytest.mark.usefixtures("init_integration")
async def test_app_color_command(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Use the already-active app path with a user-selected scalar."""
    coordinator = config_entry.runtime_data
    coordinator.async_set_updated_data(replace(coordinator.data, is_on=False))
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_configuration.return_value = deepcopy(APP_CONFIG)

    async def update(hue: int, saturation: int, brightness: int, speed: int) -> None:
        updated = deepcopy(APP_CONFIG)
        updated["colorSettings"]["speed"] = speed
        mock_client.get_ambilight_configuration.return_value = updated

    mock_client.set_ambilight_app_color.side_effect = update
    result = await _run(
        hass, config_entry, "app_color", {"setting": "speed", "value": 80}
    )
    assert result["status"] == "setting_reported"
    mock_client.set_ambilight_app_color.assert_awaited_once_with(110, 38, 255, 80)


@pytest.mark.usefixtures("init_integration")
async def test_normal_color_command(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Use the existing active-TV light entity with an arbitrary valid color."""
    result = await _run(
        hass,
        config_entry,
        "ambilight",
        {"operation": "on", "hs_color": [240, 100], "brightness": 80},
    )
    assert result["status"] == "action_completed"
    mock_client.set_ambilight_color.assert_awaited_once_with(170, 255, 80)


@pytest.mark.usefixtures("init_integration")
async def test_normal_rgb_command(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Home Assistant translates standard RGB input into the normal HS path."""
    result = await _run(
        hass,
        config_entry,
        "ambilight",
        {"operation": "on", "rgb_color": [255, 0, 0], "brightness": 110},
    )
    assert result["status"] == "action_completed"
    mock_client.set_ambilight_color.assert_awaited_once_with(0, 255, 110)


@pytest.mark.usefixtures("init_integration")
async def test_normal_command_refuses_standby(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """The router cannot bypass normal active-TV availability checks."""
    mock_client.is_on.return_value = False
    result = await _run(
        hass, config_entry, "ambilight", {"operation": "on", "brightness": 80}
    )
    assert result["status"] == "not_started"
    mock_client.set_ambilight_color.assert_not_awaited()


@pytest.mark.parametrize(
    ("command", "parameters", "reason"),
    [
        ("other", {}, "unknown_command"),
        ("read", {"resource": "cached"}, "unknown_resource"),
        ("read", {"resource": "lounge"}, "unknown_resource"),
        ("read", {"resource": "configuration", "extra": 1}, "invalid_parameters"),
        ("inspect", {"extra": 1}, "invalid_parameters"),
        ("app_color", {"setting": "speed"}, "invalid_parameters"),
        ("app_color", {"setting": "speed", "value": 999}, "invalid_parameters"),
        ("app_color", {"setting": "other", "value": 12}, "invalid_parameters"),
        ("app_color", {"setting": "hue", "value": True}, "invalid_parameters"),
        ("ambilight", {"operation": "off", "brightness": 80}, "invalid_parameters"),
        ("ambilight", {"rgb_color": [1, 2]}, "invalid_parameters"),
        (
            "ambilight",
            {"effect": "video_standard", "brightness": 80},
            "invalid_parameters",
        ),
        ("ambilight", {"other": 1}, "invalid_parameters"),
    ],
)
@pytest.mark.usefixtures("init_integration")
async def test_invalid_command_or_parameters(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    command: str,
    parameters: dict[str, Any],
    reason: str,
) -> None:
    """Refuse unknown commands and unexpected parameter shapes before writes."""
    result = await _run(hass, config_entry, command, parameters)
    assert result["reason"] == reason
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.set_ambilight_app_color.assert_not_awaited()
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()
