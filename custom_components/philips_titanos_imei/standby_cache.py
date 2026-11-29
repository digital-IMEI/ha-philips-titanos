"""Supervised standby cache tests through one previously observed path."""

from asyncio import sleep

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import ServiceResponse

from .api import TitanOSError
from .coordinator import TitanOSConfigEntry

type RGB = tuple[int, int, int]
type CacheSessions = dict[str, set[RGB]]

COLORS: dict[str, RGB] = {
    "red": (120, 0, 0),
    "green": (0, 120, 0),
    "blue": (0, 0, 120),
    "yellow": (120, 120, 0),
    "cyan": (0, 120, 120),
    "magenta": (120, 0, 120),
    "orange": (160, 65, 0),
    "violet": (80, 0, 120),
    "warm_white": (120, 80, 45),
    "neutral_white": (120, 120, 120),
    "cool_white": (85, 110, 140),
    "blue_low": (0, 0, 35),
    "blue_high": (0, 0, 255),
    "white_low": (30, 30, 30),
    "white_high": (180, 180, 180),
    "amber_low": (45, 20, 0),
    "gray": (70, 70, 70),
}
PREVIEWS: dict[str, tuple[RGB, ...]] = {
    "preview_mixed": (
        (85, 65, 38),
        (35, 65, 120),
        (18, 25, 55),
        (120, 100, 72),
    ),
    "preview_cinema": (
        (110, 63, 30),
        (55, 35, 24),
        (120, 90, 60),
        (55, 35, 90),
    ),
    "preview_daylight": (
        (100, 120, 145),
        (65, 120, 90),
        (150, 125, 90),
        (70, 100, 140),
    ),
    "preview_night": (
        (10, 18, 36),
        (40, 22, 15),
        (20, 35, 60),
        (35, 35, 35),
    ),
    "preview_brightness": (
        (15, 10, 5),
        (60, 40, 20),
        (120, 80, 40),
        (45, 30, 15),
    ),
    "preview_cycle": (
        (120, 0, 0),
        (0, 100, 0),
        (0, 0, 120),
        (100, 75, 35),
    ),
}
SCENE_SECONDS = 5


async def async_confirmed_standby(entry: TitanOSConfigEntry) -> bool:
    """Require coordinator standby as well as the live Cast check."""
    if entry.state is not ConfigEntryState.LOADED:
        return False
    coordinator = entry.runtime_data
    return (
        coordinator.has_ambilight
        and coordinator.last_update_success
        and coordinator.data is not None
        and not coordinator.data.is_on
        and not await coordinator.client.is_on()
    )


async def async_test_standby_cache(
    entry: TitanOSConfigEntry,
    option: str,
    sessions: CacheSessions,
    rgb: RGB,
    confirmed_colors: bool,
) -> ServiceResponse:
    """Run one supervised cache test, never retry or schedule a loop."""
    report: ServiceResponse = {"option": option, "colors_sent": 0}
    entry_id = entry.entry_id

    def stopped(reason: str) -> ServiceResponse:
        sessions.pop(entry_id, None)
        return {
            **report,
            "status": "stopped",
            "reason": reason,
            "test_session": False,
        }

    if (
        option not in COLORS
        and option not in PREVIEWS
        and option not in ("status", "restore", "custom_rgb")
    ):
        return {**report, "status": "not_started", "reason": "unknown_option"}
    if entry.state is not ConfigEntryState.LOADED:
        return {**report, "status": "not_started", "reason": "integration_not_loaded"}

    client = entry.runtime_data.client
    try:
        if not await async_confirmed_standby(entry):
            sessions.pop(entry_id, None)
            return {
                **report,
                "status": "not_started",
                "reason": "standby_not_confirmed",
            }

        before = await client.get_ambilight_mode()
        mode = before.get("current") if isinstance(before, dict) else None
        report["mode_before"] = mode
        report["cast_online"] = False
        report["test_session"] = entry_id in sessions
        report["acknowledged_colors"] = len(sessions.get(entry_id, set()))

        if option == "status":
            return {**report, "status": "observed"}

        if option == "restore":
            if entry_id not in sessions:
                return {**report, "status": "not_started", "reason": "no_test_session"}
            sessions.pop(entry_id, None)
            if mode == "internal":
                return {**report, "status": "already_internal", "test_session": False}
            if mode != "manual" or not await async_confirmed_standby(entry):
                return stopped("state_changed")
            await client.set_ambilight_manual_mode(False)
        elif option in PREVIEWS:
            # A preview is only offered after the user actually saw two
            # different colors and confirmed the already-established session.
            if (
                mode != "manual"
                or entry_id not in sessions
                or len(sessions[entry_id]) < 2
                or not confirmed_colors
            ):
                return {
                    **report,
                    "status": "not_started",
                    "reason": "two_visible_colors_required",
                }
            for color in PREVIEWS[option]:
                if not await async_confirmed_standby(entry):
                    return stopped("state_changed")
                current = await client.get_ambilight_mode()
                if not isinstance(current, dict) or current.get("current") != "manual":
                    return stopped("mode_not_confirmed")
                await client.set_ambilight_cache_color(*color)
                report["colors_sent"] += 1
                await sleep(SCENE_SECONDS)
        else:
            if mode not in ("internal", "manual"):
                return {**report, "status": "not_started", "reason": "unknown_mode"}
            if mode == "manual" and entry_id not in sessions:
                return {
                    **report,
                    "status": "not_started",
                    "reason": "manual_mode_not_started_by_test",
                }

            if not await async_confirmed_standby(entry):
                return stopped("state_changed")
            color = rgb if option == "custom_rgb" else COLORS[option]
            await client.set_ambilight_cache_color(*color)
            report["colors_sent"] = 1
            if mode == "internal":
                if not await async_confirmed_standby(entry):
                    return stopped("state_changed")
                await client.set_ambilight_manual_mode(True)
                sessions[entry_id] = set()

        if not await async_confirmed_standby(entry):
            return stopped("state_changed")
        after = await client.get_ambilight_mode()
        report["mode_after"] = after.get("current") if isinstance(after, dict) else None
        expected = "internal" if option == "restore" else "manual"
        if report["mode_after"] != expected:
            return stopped("mode_not_confirmed")
        if option in COLORS or option == "custom_rgb":
            sessions[entry_id].add(rgb if option == "custom_rgb" else COLORS[option])
        report["test_session"] = entry_id in sessions
        report["acknowledged_colors"] = len(sessions.get(entry_id, set()))
        return {**report, "status": "command_accepted"}
    except (TitanOSError, OSError):
        return stopped("command_or_read_failed")
