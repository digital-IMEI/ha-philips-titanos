"""Validate parameters for the documented, bounded TV command action."""

from typing import Any


def is_byte(value: Any) -> bool:
    """Require ordinary 8-bit color/brightness values."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 255


def _in_range(value: Any, upper: float) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and 0 <= value <= upper
    )


def normal_light_parameters(
    parameters: dict[str, Any],
) -> tuple[bool, dict[str, Any] | bool | None]:
    """Accept only the standard HA light operation and known attributes."""
    operation = parameters.get("operation", "on")
    if operation in ("status", "off") and set(parameters) <= {"operation"}:
        return True, False if operation == "off" else None
    if operation != "on" or not set(parameters) <= {
        "operation", "effect", "rgb_color", "hs_color", "brightness"
    }:
        return False, None
    data = {key: value for key, value in parameters.items() if key != "operation"}
    if "effect" in data and (
        not isinstance(data["effect"], str) or not data["effect"] or len(data) != 1
    ):
        return False, None
    if "brightness" in data and not is_byte(data["brightness"]):
        return False, None
    if "rgb_color" in data:
        rgb = data["rgb_color"]
        if (
            "hs_color" in data
            or not isinstance(rgb, list | tuple)
            or len(rgb) != 3
            or not all(is_byte(channel) for channel in rgb)
        ):
            return False, None
    if "hs_color" in data:
        hs = data["hs_color"]
        if (
            not isinstance(hs, list | tuple)
            or len(hs) != 2
            or not _in_range(hs[0], 360)
            or not _in_range(hs[1], 100)
        ):
            return False, None
    return True, data
