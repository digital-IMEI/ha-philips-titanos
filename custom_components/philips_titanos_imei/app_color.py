"""One-shot test of an already-active expert color style from the Philips app."""

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import ServiceResponse

from .api import TitanOSError
from .coordinator import TitanOSConfigEntry
from .standby_cache import async_confirmed_standby

FIELDS = ("hue", "saturation", "brightness", "speed")
CHANNELS = ("hue", "saturation", "brightness")


def _byte(value: Any) -> bool:
    """Recognize a standard color channel, not an arbitrary API value."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 255


def _read_app_settings(config: Any) -> dict[str, int] | None:
    """Recognize only the active configuration observed on the physical TV."""
    if (
        not isinstance(config, dict)
        or set(config) != {"styleName", "isExpert", "colorSettings"}
        or config.get("styleName") != "FOLLOW_COLOR"
        or config.get("isExpert") is not True
    ):
        return None
    settings = config["colorSettings"]
    if (
        not isinstance(settings, dict)
        or set(settings) != {"color", "colorDelta", "speed", "algorithm"}
        or settings.get("algorithm") != "AUTOMATIC_HUE"
        or settings.get("colorDelta") != dict.fromkeys(CHANNELS, 0)
        or not _byte(settings.get("speed"))
    ):
        return None
    color = settings["color"]
    if (
        not isinstance(color, dict)
        or set(color) != set(CHANNELS)
        or not all(_byte(color[key]) for key in CHANNELS)
    ):
        return None
    return {**color, "speed": settings["speed"]}


async def async_test_app_color(
    entry: TitanOSConfigEntry, option: str, value: int
) -> ServiceResponse:
    """Adjust a single known field without activating or switching Ambilight."""
    report: ServiceResponse = {"option": option}
    if option not in (*FIELDS, "status") or not _byte(value):
        return {**report, "status": "not_started", "reason": "invalid_option"}
    if entry.state is not ConfigEntryState.LOADED:
        return {**report, "status": "not_started", "reason": "integration_not_loaded"}

    client = entry.runtime_data.client
    try:
        if not await async_confirmed_standby(entry):
            return {
                **report,
                "status": "not_started",
                "reason": "standby_not_confirmed",
            }
        report["cast_online"] = False
        before = await client.get_ambilight_configuration()
        report["before"] = before
        original = _read_app_settings(before)
        report["app_style_recognized"] = original is not None
        if option == "status":
            return {**report, "status": "observed"}
        if original is None:
            return {**report, "status": "not_started", "reason": "app_style_required"}
        report["requested_value"] = value
        if original[option] == value:
            return {**report, "status": "no_change"}
        if not await async_confirmed_standby(entry):
            return {**report, "status": "stopped", "reason": "state_changed"}

        # Each manual action changes just one standard field of the recognized
        # active configuration. No power, mode, menu, or cache write is used.
        wanted = {**original, option: value}
        await client.set_ambilight_app_color(
            wanted["hue"],
            wanted["saturation"],
            wanted["brightness"],
            wanted["speed"],
        )
        if not await async_confirmed_standby(entry):
            return {**report, "status": "stopped", "reason": "state_changed"}
        after = await client.get_ambilight_configuration()
        report["after"] = after
        actual = _read_app_settings(after)
        if actual is None or actual != wanted:
            return {
                **report,
                "status": "stopped",
                "reason": "setting_not_confirmed",
            }
        return {**report, "status": "setting_reported"}
    except (TitanOSError, OSError):
        return {**report, "status": "stopped", "reason": "command_or_read_failed"}
