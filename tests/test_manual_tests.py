"""Coverage of single, normal Ambilight test actions."""

from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.const import DOMAIN
from custom_components.philips_titanos_imei.manual_tests import TEST_OPTIONS
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceResponse


async def _run(
    hass: HomeAssistant, entry: MockConfigEntry, option: str
) -> ServiceResponse:
    return await hass.services.async_call(
        DOMAIN,
        "test_ambilight",
        {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "option": option},
        blocking=True,
        return_response=True,
    )


@pytest.mark.usefixtures("init_integration")
async def test_observe_is_read_only(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Report standby without invoking any light or power commands."""
    mock_client.is_on.return_value = False
    result = await _run(hass, config_entry, "observe")
    assert result["status"] == "observed"
    assert result["before"]["cast_online"] is False
    assert result["before"]["entity_id"] == "light.43pus8400_12_ambilight"
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.set_ambilight_style.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.parametrize(
    "option",
    [
        "red", "green", "blue", "cyan", "purple", "amber", "warm_white",
        "neutral_white", "cool_white", "blue_dim", "blue_bright",
    ],
)
@pytest.mark.usefixtures("init_integration")
async def test_color_uses_normal_entity(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    option: str,
) -> None:
    """Use one normal color command and return before/after information."""
    result = await _run(hass, config_entry, option)
    assert result["status"] == "action_completed"
    assert result["before"]["cast_online"]
    assert result["after"]["cast_online"]
    preset = TEST_OPTIONS[option]
    hue, saturation = preset["hs_color"]
    mock_client.set_ambilight_color.assert_awaited_once_with(
        round(hue / 360 * 255),
        round(saturation / 100 * 255),
        preset["brightness"],
    )
    mock_client.send_key.assert_not_awaited()


@pytest.mark.parametrize("option", ["red", "normal_on", "normal_off", "video_standard"])
@pytest.mark.usefixtures("init_integration")
async def test_no_write_while_cast_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    option: str,
) -> None:
    """Refuse even ordinary writes if the active TV is not confirmed."""
    mock_client.is_on.return_value = False
    result = await _run(hass, config_entry, option)
    assert result["status"] == "not_started"
    assert result["before"]["cast_online"] is False
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.set_ambilight_style.assert_not_awaited()
    mock_client.activate_menu_node.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_normal_off(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Invoke the existing Ambilight off action, not the TV power action."""
    result = await _run(hass, config_entry, "normal_off")
    # HA may skip an already-off entity; either way no TV power command.
    assert result["status"] == "action_completed"
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_video_standard(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Use the established video style path."""
    result = await _run(hass, config_entry, "video_standard")
    assert result["status"] == "action_completed"
    mock_client.set_ambilight_style.assert_awaited_once_with("FOLLOW_VIDEO", "STANDARD")
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_unsupported_effect(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Skip a style that the TV does not advertise."""
    result = await _run(hass, config_entry, "audio_spectrum")
    assert result["reason"] == "effect_unavailable"
    mock_client.set_ambilight_style.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_unknown_option(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """An arbitrary option must not cause a command."""
    result = await _run(hass, config_entry, "other")
    assert result["reason"] == "unknown_option"
    mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()
