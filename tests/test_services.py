"""Tests for the manual Ambilight diagnostic actions."""

from unittest.mock import AsyncMock, call, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_titanos_imei.api import ApiError
from custom_components.philips_titanos_imei.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError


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


@pytest.mark.usefixtures("init_integration")
async def test_alternative_cache_restores(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """A one-shot cache test restores both the prior mode and original colors."""
    mock_client.is_on.return_value = False
    old_cache = {"layer1": {"left": {"0": {"r": 1, "g": 2, "b": 3}}}}
    mock_client.get_ambilight_cached.return_value = old_cache
    mock_client.get_ambilight_mode.side_effect = [
        {"current": "internal"}, {"current": "manual"}
    ]
    with patch(
        "custom_components.philips_titanos_imei.services.sleep",
        new_callable=AsyncMock,
    ):
        response = await hass.services.async_call(
            DOMAIN,
            "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id, "method": "cache"},
            blocking=True,
            return_response=True,
        )
    assert response["restore_commands_completed"]
    assert response["during_mode"]["value"] == {"current": "manual"}
    assert mock_client.set_ambilight_cached.await_args_list == [
        call({"r": 0, "g": 0, "b": 255}), call(old_cache)
    ]
    assert mock_client.set_ambilight_mode.await_args_list == [
        call("manual"), call("internal")
    ]
    mock_client.send_key.assert_not_awaited()
    mock_client.activate_menu_node.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_alternative_lounge_restores(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Change only the Lounge Light color, then restore it."""
    mock_client.is_on.return_value = False
    original = {"hue": 10, "saturation": 20, "brightness": 30}
    blue = {"hue": 170, "saturation": 255, "brightness": 255}
    mock_client.get_ambilight_lounge.side_effect = [
        {"color": original, "mode": "Default"}, {"color": blue, "mode": "Default"}
    ]
    with patch(
        "custom_components.philips_titanos_imei.services.sleep",
        new_callable=AsyncMock,
    ):
        response = await hass.services.async_call(
            DOMAIN,
            "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id, "method": "lounge"},
            blocking=True,
            return_response=True,
        )
    assert response["restore_command_completed"]
    assert response["during"]["value"]["color"] == blue
    assert mock_client.set_ambilight_lounge_color.await_args_list == [
        call(blue), call(original)
    ]
    mock_client.set_ambilight_mode.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_alternative_requires_readable_snapshot(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not change the device when restoration would be impossible."""
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_mode.return_value = {"current": "internal"}
    mock_client.get_ambilight_cached.return_value = None
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
            blocking=True,
        )
    mock_client.set_ambilight_cached.assert_not_awaited()
    mock_client.set_ambilight_mode.assert_not_awaited()


@pytest.mark.parametrize(
    ("method", "mode"),
    [("cache_expert", "expert"), ("cache_zones", "manual")],
)
@pytest.mark.usefixtures("init_integration")
async def test_cache_variants(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock,
    method: str, mode: str,
) -> None:
    """Exercise the expert algorithm and side-specific RGB commands."""
    mock_client.is_on.return_value = False
    cache = {"layer1": {"left": {"0": {"r": 0, "g": 0, "b": 0}},
                        "right": {"0": {"r": 0, "g": 0, "b": 0}}}}
    mock_client.get_ambilight_cached.return_value = cache
    mock_client.get_ambilight_mode.side_effect = [
        {"current": "internal"}, {"current": mode}
    ]
    with patch("custom_components.philips_titanos_imei.services.sleep", new_callable=AsyncMock) as sleep:
        await hass.services.async_call(
            DOMAIN, "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id, "method": method,
             "duration": 10, "brightness": 200}, blocking=True,
        )
    sleep.assert_awaited_once_with(10)
    mock_client.set_ambilight_mode.assert_any_await(mode)
    mock_client.set_ambilight_mode.assert_awaited_with("internal")
    mock_client.set_ambilight_cached.assert_awaited_with(cache)
    first = mock_client.set_ambilight_cached.await_args_list[0].args[0]
    if method == "cache_zones":
        assert first["layer1"]["left"] == {"r": 0, "g": 0, "b": 200}
        assert first["layer1"]["right"] == {"r": 200, "g": 66, "b": 0}
    else:
        assert first == {"r": 0, "g": 0, "b": 200}


@pytest.mark.parametrize("method", ["power", "power_color"])
@pytest.mark.usefixtures("init_integration")
async def test_power_alternatives(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock,
    method: str,
) -> None:
    """Ambilight power is not TV power; restore the reported state."""
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_power.return_value = {"power": "Off"}
    mock_client.get_ambilight_configuration.return_value = None
    mock_client.get_ambilight_mode.return_value = {"current": "internal"}
    with patch("custom_components.philips_titanos_imei.services.sleep", new_callable=AsyncMock):
        await hass.services.async_call(
            DOMAIN, "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id, "method": method},
            blocking=True,
        )
    assert mock_client.set_ambilight_power.await_args_list == [call("On"), call("Off")]
    if method == "power_color":
        mock_client.set_ambilight_color.assert_awaited_once_with(170, 255, 255)
        mock_client.restore_ambilight_configuration.assert_awaited_once_with(None)
        mock_client.set_ambilight_mode.assert_awaited_once_with("internal")
    else:
        mock_client.set_ambilight_color.assert_not_awaited()
    mock_client.send_key.assert_not_awaited()


@pytest.mark.parametrize("method", ["menu_fixed", "menu_app", "menu_app_cache"])
@pytest.mark.usefixtures("init_integration")
async def test_menu_alternatives_restore(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock,
    method: str,
) -> None:
    """Resolve actual IDs and restore the previously selected menu mode."""
    mock_client.is_on.return_value = False
    mock_client.get_ambilight_power.return_value = {"power": "On"}
    mock_client.get_ambilight_mode.return_value = {"current": "internal"}
    mock_client.get_ambilight_configuration.return_value = None
    old_cache = {"r": 0, "g": 0, "b": 0}
    mock_client.get_ambilight_cached.return_value = old_cache
    mock_client.get_menu_structure.return_value = {
        "node_id": 1000, "context": "ambilight_style",
        "string_id": "MAIN_AMBILIGHT_STYLE", "data": {"nodes": [
            {"node_id": 1010, "context": "ambilight_off"},
            {"node_id": 1040, "context": "ambilight_lounge_light",
             "string_id": "MAIN_FOLLOW_COLOUR", "data": {"enums": [
                {"enum_id": 1045, "string_id": "MAIN_AMBILIGHT_FIXED_COLOUR"}
             ]}},
            {"node_id": 1060, "context": "ambilight_follow_app",
             "string_id": "MAIN_FOLLOW_APP"},
        ]}
    }
    mock_client.get_menu_values.return_value = {
        1000: {"activenode_id": 1010},
        1040: {"selected_item": 1045},
    }
    with patch("custom_components.philips_titanos_imei.services.sleep", new_callable=AsyncMock):
        await hass.services.async_call(
            DOMAIN, "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id, "method": method},
            blocking=True,
        )
    target = 1040 if method == "menu_fixed" else 1060
    mock_client.update_ambilight_menu_node.assert_any_await(
        1000, "MAIN_AMBILIGHT_STYLE", {"activenode_id": target}
    )
    mock_client.update_ambilight_menu_node.assert_awaited_with(
        1000, "MAIN_AMBILIGHT_STYLE", {"activenode_id": 1010}
    )
    mock_client.set_ambilight_power.assert_awaited_with("On")
    if method == "menu_app_cache":
        mock_client.set_ambilight_cached.assert_awaited_with(old_cache)
        mock_client.set_ambilight_color.assert_not_awaited()
    else:
        mock_client.set_ambilight_color.assert_awaited_once_with(170, 255, 255)
    mock_client.send_key.assert_not_awaited()


@pytest.mark.usefixtures("init_integration")
async def test_cache_restore_after_failed_write(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """The original cache and mode are restored if the test write fails."""
    mock_client.is_on.return_value = False
    old_cache = {"r": 1, "g": 2, "b": 3}
    mock_client.get_ambilight_cached.return_value = old_cache
    mock_client.get_ambilight_mode.return_value = {"current": "internal"}
    mock_client.set_ambilight_mode.side_effect = [
        ApiError("POST", "/ambilight/mode", 403), None
    ]
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "test_standby_alternative",
            {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}, blocking=True,
        )
    mock_client.set_ambilight_cached.assert_awaited_with(old_cache)
    mock_client.set_ambilight_mode.assert_awaited_with("internal")


@pytest.mark.usefixtures("init_integration")
async def test_inspect_cache_is_opt_in(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """Do not read the potentially fragile cache unless requested."""
    mock_client.get_ambilight_cached.return_value = {"r": 0, "g": 0, "b": 0}
    mock_client.get_ambilight_power.return_value = None
    mock_client.get_ambilight_mode.return_value = None
    data = {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}
    await hass.services.async_call(
        DOMAIN, "inspect_ambilight", data, blocking=True, return_response=True
    )
    mock_client.get_ambilight_cached.assert_not_awaited()
    response = await hass.services.async_call(
        DOMAIN, "inspect_ambilight", {**data, "include_cache": True},
        blocking=True, return_response=True,
    )
    mock_client.get_ambilight_cached.assert_awaited_once()
    assert response["cached"]["ok"]
