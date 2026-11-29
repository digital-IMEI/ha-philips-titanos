"""Regression tests for the one-color standby cache action."""

from dataclasses import replace
from unittest.mock import AsyncMock, call, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.api import TitanOSError
from custom_components.philips_titanos_imei.const import DOMAIN
from custom_components.philips_titanos_imei.standby_cache import COLORS, PREVIEWS
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceResponse


async def _run(
    hass: HomeAssistant, entry: MockConfigEntry, option: str, **data: object
) -> ServiceResponse:
    return await hass.services.async_call(
        DOMAIN,
        "test_standby_cache",
        {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "option": option, **data},
        blocking=True,
        return_response=True,
    )


@pytest.fixture
def standby(
    init_integration: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Simulate confirmed standby and internal Ambilight processing."""
    coordinator = init_integration.runtime_data
    coordinator.async_set_updated_data(replace(coordinator.data, is_on=False))
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_mode.return_value = {"current": "internal"}

    async def mode(enabled: bool) -> None:
        mock_client.get_ambilight_mode.return_value = {
            "current": "manual" if enabled else "internal"
        }

    mock_client.set_ambilight_manual_mode.side_effect = mode


@pytest.mark.usefixtures("init_integration", "standby")
async def test_select_colors_and_restore(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Only activate manual mode once; later choices send one color."""
    result = await _run(hass, config_entry, "red")
    assert result["status"] == "command_accepted"
    assert result["mode_before"] == "internal"
    assert result["mode_after"] == "manual"
    result = await _run(hass, config_entry, "blue")
    assert result["status"] == "command_accepted"
    assert result["mode_before"] == "manual"
    mock_client.set_ambilight_cache_color.assert_has_awaits(
        [call(120, 0, 0), call(0, 0, 120)]
    )
    assert mock_client.set_ambilight_cache_color.await_count == 2
    mock_client.set_ambilight_manual_mode.assert_awaited_once_with(True)

    result = await _run(hass, config_entry, "restore")
    assert result["status"] == "command_accepted"
    assert result["mode_after"] == "internal"
    assert mock_client.set_ambilight_manual_mode.await_args_list == [
        call(True), call(False)
    ]
    mock_client.send_key.assert_not_awaited()
    mock_client.set_ambilight_color.assert_not_awaited()


@pytest.mark.usefixtures("init_integration", "standby")
async def test_status_read_only(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Read status without any mode or color change."""
    result = await _run(hass, config_entry, "status")
    assert result["status"] == "observed"
    assert result["mode_before"] == "internal"
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_active_tv_not_changed(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not run standby writes while the TV is online."""
    result = await _run(hass, config_entry, "red")
    assert result["reason"] == "standby_not_confirmed"
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("init_integration", "standby")
async def test_requires_live_standby(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not trust only the cached power state."""
    mock_client.is_on.return_value = True
    result = await _run(hass, config_entry, "red")
    assert result["reason"] == "standby_not_confirmed"
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("init_integration", "standby")
async def test_no_unowned_manual_mode(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not overwrite a manual mode the test did not activate."""
    mock_client.get_ambilight_mode.return_value = {"current": "manual"}
    for option in ("red", "restore"):
        result = await _run(hass, config_entry, option)
        assert result["status"] == "not_started"
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.parametrize("mode", [None, {"current": "other"}])
@pytest.mark.usefixtures("init_integration", "standby")
async def test_unknown_mode(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    mode: dict[str, str] | None,
) -> None:
    """Do not write to an unrecognized state."""
    mock_client.get_ambilight_mode.return_value = mode
    result = await _run(hass, config_entry, "red")
    assert result["reason"] == "unknown_mode"
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("init_integration", "standby")
async def test_stop_on_command_failure(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """No retry or activation after the first command fails."""
    mock_client.set_ambilight_cache_color.side_effect = TitanOSError("rejected")
    result = await _run(hass, config_entry, "red")
    assert result["status"] == "stopped"
    mock_client.set_ambilight_cache_color.assert_awaited_once()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("init_integration", "standby")
async def test_stop_when_power_state_changes(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not activate manual mode when Cast comes back mid-test."""
    mock_client.is_on.side_effect = [False, False, True]
    result = await _run(hass, config_entry, "red")
    assert result["reason"] == "state_changed"
    mock_client.set_ambilight_cache_color.assert_awaited_once()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()


@pytest.mark.usefixtures("init_integration", "standby")
async def test_stop_when_manual_mode_not_confirmed(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """A command acknowledgment alone does not confirm manual mode."""
    mock_client.set_ambilight_manual_mode.side_effect = None
    result = await _run(hass, config_entry, "red")
    assert result["reason"] == "mode_not_confirmed"
    assert not result["test_session"]
    mock_client.set_ambilight_cache_color.assert_awaited_once()
    mock_client.set_ambilight_manual_mode.assert_awaited_once_with(True)


@pytest.mark.parametrize("option", list(COLORS))
@pytest.mark.usefixtures("standby")
async def test_color_preset(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    option: str,
) -> None:
    """Each preset is exactly one standard RGB color."""
    result = await _run(hass, config_entry, option)
    assert result["status"] == "command_accepted"
    mock_client.set_ambilight_cache_color.assert_awaited_once_with(*COLORS[option])


@pytest.mark.usefixtures("standby")
async def test_custom_rgb(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Custom colors use only three ordinary RGB channels."""
    result = await _run(hass, config_entry, "custom_rgb", red=7, green=99, blue=200)
    assert result["status"] == "command_accepted"
    mock_client.set_ambilight_cache_color.assert_awaited_once_with(7, 99, 200)


@pytest.mark.usefixtures("standby")
async def test_preview_requires_two_confirmed_colors(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not start a preview without two different colors and confirmation."""
    result = await _run(hass, config_entry, "preview_mixed", confirmed_colors=True)
    assert result["reason"] == "two_visible_colors_required"
    await _run(hass, config_entry, "red")
    await _run(hass, config_entry, "red")
    mock_client.set_ambilight_cache_color.reset_mock()
    result = await _run(hass, config_entry, "preview_mixed", confirmed_colors=True)
    assert result["reason"] == "two_visible_colors_required"
    mock_client.set_ambilight_cache_color.assert_not_awaited()
    await _run(hass, config_entry, "blue")
    mock_client.set_ambilight_cache_color.reset_mock()
    result = await _run(hass, config_entry, "preview_mixed")
    assert result["reason"] == "two_visible_colors_required"
    mock_client.set_ambilight_cache_color.assert_not_awaited()


@pytest.mark.parametrize("option", list(PREVIEWS))
@pytest.mark.usefixtures("standby")
async def test_finite_preview(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    option: str,
) -> None:
    """Play four selected colors in the already confirmed manual mode only."""
    await _run(hass, config_entry, "red")
    await _run(hass, config_entry, "blue")
    mock_client.set_ambilight_cache_color.reset_mock()
    mock_client.set_ambilight_manual_mode.reset_mock()
    with patch(
        "custom_components.philips_titanos_imei.standby_cache.sleep",
        new_callable=AsyncMock,
    ) as pause:
        response = await _run(hass, config_entry, option, confirmed_colors=True)

    assert response["status"] == "command_accepted"
    assert response["colors_sent"] == 4
    assert mock_client.set_ambilight_cache_color.await_args_list == [
        call(*rgb) for rgb in PREVIEWS[option]
    ]
    assert pause.await_args_list == [call(5)] * 4
    mock_client.set_ambilight_manual_mode.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("standby")
async def test_preview_stops_when_state_changes(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Stop a preview immediately without any subsequent writes or restore."""
    await _run(hass, config_entry, "red")
    await _run(hass, config_entry, "blue")
    mock_client.set_ambilight_cache_color.reset_mock()
    mock_client.set_ambilight_manual_mode.reset_mock()
    mock_client.is_on.side_effect = [False, False, True]
    with patch(
        "custom_components.philips_titanos_imei.standby_cache.sleep",
        new_callable=AsyncMock,
    ):
        response = await _run(
            hass, config_entry, "preview_mixed", confirmed_colors=True
        )
    assert response["status"] == "stopped"
    assert response["colors_sent"] == 1
    mock_client.set_ambilight_cache_color.assert_awaited_once()
    mock_client.set_ambilight_manual_mode.assert_not_awaited()
