"""Bounded, supervised TV simulation using normal Ambilight color control."""

from asyncio import sleep
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import ServiceResponse
from homeassistant.exceptions import HomeAssistantError

from .api import TitanOSError
from .coordinator import AmbilightStyle, TitanOSConfigEntry

# A short sample of scene-like colors, with modest brightness. Same color on
# all LED zones, using only the existing fixed-color API.
SCENES = (
    (25, 90, 88),  # Warm interior
    (155, 65, 120),  # Cool daylight
    (170, 145, 48),  # Dark blue scene
    (12, 60, 100),  # Warm highlight
)
SCENE_SECONDS = 5


async def _active_configuration(entry: TitanOSConfigEntry) -> dict[str, Any] | None:
    """Require both normal TV availability and fresh API confirmation."""
    coordinator = entry.runtime_data
    if (
        entry.state is not ConfigEntryState.LOADED
        or not coordinator.has_ambilight
        or not coordinator.last_update_success
        or not coordinator.data
        or not coordinator.data.is_on
    ):
        return None
    try:
        if not await coordinator.client.is_on():
            return None
        return await coordinator.client.get_ambilight_configuration()
    except (TitanOSError, OSError):
        return None


async def async_test_tv_simulation(entry: TitanOSConfigEntry) -> ServiceResponse:
    """Play four scenes only while the normal active-TV path is confirmed.

    Do not wake the TV, send standby writes, retry failed commands, or attempt
    cleanup after loss of the confirmed active state.
    """
    coordinator = entry.runtime_data
    sent = 0

    def result(status: str, reason: str | None = None) -> ServiceResponse:
        return {
            "status": status,
            "reason": reason,
            "colors_sent": sent,
            "restored": status == "completed",
        }

    config = await _active_configuration(entry)
    if not config or config.get("styleName") != "FOLLOW_VIDEO":
        return result("not_started", "active_video_style_required")
    original = AmbilightStyle("FOLLOW_VIDEO", config.get("menuSetting", ""))
    if original not in coordinator.ambilight_styles:
        return result("not_started", "known_video_style_required")

    try:
        for index, (hue, saturation, brightness) in enumerate(SCENES):
            if index:
                config = await _active_configuration(entry)
                if not config or config.get("styleName") != "FOLLOW_COLOR":
                    return result("stopped", "active_color_style_not_confirmed")
            await coordinator.async_command(
                coordinator.client.set_ambilight_color(hue, saturation, brightness)
            )
            sent += 1
            await sleep(SCENE_SECONDS)

        config = await _active_configuration(entry)
        if not config or config.get("styleName") != "FOLLOW_COLOR":
            return result("stopped", "active_color_style_not_confirmed")
        await coordinator.async_command(
            coordinator.async_apply_ambilight_style(original)
        )
    except HomeAssistantError:
        return result("stopped", "command_failed")

    return result("completed")
