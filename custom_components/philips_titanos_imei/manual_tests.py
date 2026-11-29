"""Manual tests using only the normal Ambilight light entity."""

from typing import Any

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, ServiceResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .api import TitanOSError
from .const import DOMAIN
from .coordinator import TitanOSConfigEntry

# Each choice issues at most one standard HA light action. Never run a sequence
# of experimental firmware commands; all color presets use the same path.
TEST_OPTIONS: dict[str, dict[str, Any] | bool | None] = {
    "observe": None,
    "normal_on": {},
    "normal_off": False,
    "video_standard": {"effect": "video_standard"},
    "video_sports": {"effect": "video_sports"},
    "video_cinema": {"effect": "video_natural"},
    "video_game": {"effect": "video_game"},
    "audio_music": {"effect": "audio_energy_adaptive_brightness"},
    "audio_colors": {"effect": "audio_energy_adaptive_colors"},
    "audio_vu": {"effect": "audio_vu_meter"},
    "audio_spectrum": {"effect": "audio_spectrum_analyzer"},
    "red": {"hs_color": (0, 85), "brightness": 110},
    "green": {"hs_color": (120, 85), "brightness": 110},
    "blue": {"hs_color": (240, 85), "brightness": 110},
    "cyan": {"hs_color": (185, 75), "brightness": 110},
    "purple": {"hs_color": (280, 75), "brightness": 110},
    "amber": {"hs_color": (35, 85), "brightness": 110},
    "warm_white": {"hs_color": (35, 20), "brightness": 110},
    "neutral_white": {"hs_color": (0, 0), "brightness": 110},
    "cool_white": {"hs_color": (210, 15), "brightness": 110},
    "blue_dim": {"hs_color": (240, 85), "brightness": 40},
    "blue_bright": {"hs_color": (240, 85), "brightness": 180},
    "brightness_only": {"brightness": 110},
}


async def _snapshot(
    hass: HomeAssistant, entry: TitanOSConfigEntry, entity_id: str | None
) -> dict[str, Any]:
    """Report what the integration sees, without changing the TV."""
    coordinator = entry.runtime_data
    state = hass.states.get(entity_id) if entity_id else None
    result: dict[str, Any] = {
        "entity_id": entity_id,
        "entity_state": state.state if state else None,
        "effect": state.attributes.get("effect") if state else None,
        "brightness": state.attributes.get("brightness") if state else None,
        "hs_color": state.attributes.get("hs_color") if state else None,
        "supported_effects": (
            state.attributes.get("effect_list", []) if state else []
        ),
        "coordinator_online": bool(
            coordinator.last_update_success
            and coordinator.data
            and coordinator.data.is_on
        ),
        "cast_online": False,
        "configuration": None,
    }
    try:
        result["cast_online"] = await coordinator.client.is_on()
        # This is the same ordinary read used by the coordinator and the
        # existing manual, read-only diagnostic.
        result["configuration"] = await (
            coordinator.client.get_ambilight_configuration()
        )
    except (TitanOSError, OSError):
        result["read_error"] = True
    return result


async def async_test_ambilight(
    hass: HomeAssistant, entry: TitanOSConfigEntry, option: str
) -> ServiceResponse:
    """Run one standard light action only on a confirmed online TV."""
    if option not in TEST_OPTIONS:
        return {"status": "not_started", "reason": "unknown_option"}
    return await async_command_ambilight(hass, entry, option, TEST_OPTIONS[option])


async def async_command_ambilight(
    hass: HomeAssistant,
    entry: TitanOSConfigEntry,
    option: str,
    data: dict[str, Any] | bool | None,
) -> ServiceResponse:
    """Use the normal entity and confirm a live TV before any write."""
    if entry.state is not ConfigEntryState.LOADED:
        return {"status": "not_started", "reason": "integration_not_loaded"}

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        LIGHT_DOMAIN, DOMAIN, f"{entry.unique_id}_ambilight"
    )
    before = await _snapshot(hass, entry, entity_id)
    report: ServiceResponse = {"option": option, "before": before}
    if data is None:
        return {**report, "status": "observed"}

    if not entity_id or before["entity_state"] in (
        None, STATE_UNAVAILABLE, STATE_UNKNOWN
    ):
        return {**report, "status": "not_started", "reason": "light_unavailable"}
    if (
        not before["coordinator_online"]
        or not before["cast_online"]
        or before.get("read_error")
    ):
        return {**report, "status": "not_started", "reason": "tv_not_confirmed_on"}

    if isinstance(data, dict) and (
        (effect := data.get("effect"))
        and effect not in before["supported_effects"]
    ):
        return {**report, "status": "not_started", "reason": "effect_unavailable"}

    action_data = {ATTR_ENTITY_ID: entity_id}
    if isinstance(data, dict):
        action_data.update(data)

    try:
        await hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_OFF if data is False else SERVICE_TURN_ON,
            action_data,
            blocking=True,
        )
    except HomeAssistantError:
        return {**report, "status": "stopped", "reason": "light_action_failed"}

    # A successful service call is not proof that the physical LEDs changed.
    after = await _snapshot(hass, entry, entity_id)
    if not after["cast_online"] or after.get("read_error"):
        return {
            **report,
            "status": "stopped",
            "reason": "tv_no_longer_confirmed_on",
            "after": after,
        }
    return {**report, "status": "action_completed", "after": after}
