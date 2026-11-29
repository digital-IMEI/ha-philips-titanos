"""Manual Ambilight diagnostics; never run background polling in standby."""

from collections.abc import Awaitable, Callable
from typing import Any

import probatio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.helpers import config_validation as cv, service

from .api import ApiError, TitanOSClient, TitanOSError
from .app_color import FIELDS, async_test_app_color
from .command_parameters import is_byte, normal_light_parameters
from .const import DOMAIN
from .coordinator import TitanOSConfigEntry
from .manual_tests import async_command_ambilight, async_test_ambilight
from .simulation import async_test_tv_simulation
from .standby_cache import CacheSessions, async_test_standby_cache

INSPECT_AMBILIGHT = "inspect_ambilight"
TEST_TV_SIMULATION = "test_tv_simulation"
TEST_AMBILIGHT = "test_ambilight"
TEST_STANDBY_CACHE = "test_standby_cache"
TEST_APP_COLOR = "test_app_color"
TV_COMMAND = "tv_command"
_ENTRY_SCHEMA = probatio.Schema(
    {probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string}
)
_TEST_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required("option"): cv.string,
    }
)
_CACHE_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required("option"): cv.string,
        probatio.Optional("red", default=120): cv.byte,
        probatio.Optional("green", default=80): cv.byte,
        probatio.Optional("blue", default=45): cv.byte,
        probatio.Optional("confirmed_colors", default=False): cv.boolean,
    }
)

_APP_COLOR_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required("option"): cv.string,
        probatio.Optional("value", default=60): cv.byte,
    }
)

_COMMAND_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required("command"): cv.string,
        probatio.Optional("parameters", default=dict): dict,
    }
)


def _identity(value: Any) -> Any:
    return value


async def _read(
    operation: Awaitable[Any], summarize: Callable[[Any], Any] = _identity
) -> dict[str, Any]:
    """Report whether one endpoint was readable without stopping other probes."""
    try:
        value = summarize(await operation)
    except ApiError as err:
        return {"ok": False, "error": "ApiError", "status": err.status}
    except (TitanOSError, TypeError, ValueError, KeyError, AttributeError) as err:
        return {"ok": False, "error": type(err).__name__}
    return {"ok": True, "value": value}


def _led_summary(pixels: dict[str, Any]) -> dict[str, Any]:
    """Summarize the reported LEDs without returning a large frame."""
    colors: list[tuple[int, int, int]] = []
    for layer in pixels.values():
        if not isinstance(layer, dict):
            continue
        for side in layer.values():
            if not isinstance(side, dict):
                continue
            for pixel in side.values():
                if isinstance(pixel, dict) and all(
                    isinstance(pixel.get(channel), int) for channel in ("r", "g", "b")
                ):
                    colors.append((pixel["r"], pixel["g"], pixel["b"]))
    return {
        "pixels": len(colors),
        "lit_pixels": sum(any(color) for color in colors),
        "average_rgb": (
            [round(sum(color[i] for color in colors) / len(colors)) for i in range(3)]
            if colors
            else None
        ),
    }


def _menu_summary(root: dict[str, Any]) -> dict[str, Any]:
    """Return only Ambilight-related menu metadata, not the full TV settings."""
    nodes: list[dict[str, Any]] = []
    lounge_ids: list[int] = []

    def visit(node: dict[str, Any], in_lounge: bool = False) -> None:
        if not isinstance(node, dict):
            return
        context = str(node.get("context") or "")
        string_id = str(node.get("string_id") or "")
        label = f"{context} {string_id}".lower()
        lounge = in_lounge or any(
            word in label for word in ("lounge", "relax", "ambisuite", "ambi_suite")
        )
        relevant = lounge or "ambilight" in label or "ambisuite" in label
        data = node.get("data") or {}
        node_id = node.get("node_id", node.get("Nodeid"))
        if relevant and len(nodes) < 80:
            summary = {
                "node_id": node_id,
                "context": context,
                "string_id": string_id,
            }
            enums = [
                {"enum_id": item.get("enum_id"), "string_id": item.get("string_id")}
                for item in (data.get("enums") or [])
                if isinstance(item, dict)
            ]
            if enums:
                summary["enums"] = enums
            nodes.append(summary)
            if lounge and isinstance(node_id, int) and len(lounge_ids) < 16:
                lounge_ids.append(node_id)
        for child in data.get("nodes") or []:
            visit(child, lounge)

    visit(root)
    return {"nodes": nodes, "lounge_node_ids": lounge_ids}


async def async_inspect_ambilight(client: TitanOSClient) -> ServiceResponse:
    """Inspect the configured TV on demand, including while in standby."""
    # Cast is the existing power indicator; it is not proof of screen state.
    cast_online = await client.is_on()
    report: dict[str, Any] = {
        "cast_online": cast_online,
        "power": await _read(client.get_ambilight_power()),
        "mode": await _read(client.get_ambilight_mode()),
        "configuration": await _read(client.get_ambilight_configuration()),
        "supported_styles": await _read(client.get_ambilight_styles()),
        "leds": await _read(client.get_ambilight_processed(), _led_summary),
        "menu": await _read(client.get_menu_structure(), _menu_summary),
    }
    menu = report["menu"]
    if menu["ok"] and (node_ids := menu["value"]["lounge_node_ids"]):
        report["lounge_menu_values"] = await _read(
            client.get_menu_values(node_ids),
            lambda values: {str(key): value for key, value in values.items()},
        )
    return report


def _zone_summary(pixels: dict[str, Any]) -> dict[str, Any]:
    """Summarize each ordinary LED side without extra API requests."""
    sides: dict[str, dict[str, Any]] = {}
    for layer_id, layer in pixels.items():
        if not isinstance(layer, dict):
            continue
        for side in ("left", "top", "right", "bottom"):
            if isinstance(layer.get(side), dict):
                sides.setdefault(side, {})[layer_id] = {side: layer[side]}
    return {
        "total": _led_summary(pixels),
        "zones": {side: _led_summary(data) for side, data in sides.items()},
    }


async def async_tv_command(
    hass: HomeAssistant,
    entry: TitanOSConfigEntry,
    command: str,
    parameters: dict[str, Any],
) -> ServiceResponse:
    """Dispatch an explicit known command; never accept a raw path or payload."""
    if entry.state is not ConfigEntryState.LOADED:
        return {"status": "not_started", "reason": "integration_not_loaded"}
    client = entry.runtime_data.client
    invalid = {"status": "not_started", "reason": "invalid_parameters"}

    if command == "inspect":
        if parameters:
            return invalid
        return {
            "command": command,
            "status": "observed",
            "result": await async_inspect_ambilight(client),
        }
    if command == "read":
        resource = parameters.get("resource")
        if set(parameters) != {"resource"} or not isinstance(resource, str):
            return invalid
        readers = {
            "configuration": (client.get_ambilight_configuration, _identity),
            "mode": (client.get_ambilight_mode, _identity),
            "power": (client.get_ambilight_power, _identity),
            "styles": (client.get_ambilight_styles, _identity),
            "leds": (client.get_ambilight_processed, _zone_summary),
            "menu": (client.get_menu_structure, _menu_summary),
        }
        if resource not in readers:
            return {"status": "not_started", "reason": "unknown_resource"}
        read, summarize = readers[resource]
        result = await _read(read(), summarize)
        return {
            "command": command,
            "resource": resource,
            "status": "observed" if result["ok"] else "read_failed",
            "result": result,
        }
    if command == "app_color":
        setting = parameters.get("setting")
        if not isinstance(setting, str) or setting not in (*FIELDS, "status"):
            return invalid
        if setting == "status" and set(parameters) == {"setting"}:
            value = 0
        elif (
            set(parameters) == {"setting", "value"}
            and is_byte(parameters["value"])
        ):
            value = parameters["value"]
        else:
            return invalid
        return {
            "command": command,
            **(await async_test_app_color(entry, setting, value)),
        }
    if command == "ambilight":
        valid, data = normal_light_parameters(parameters)
        if not valid:
            return invalid
        return {
            "command": command,
            **(await async_command_ambilight(hass, entry, command, data)),
        }
    return {"status": "not_started", "reason": "unknown_command"}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register manually requested diagnostics and the active-TV demo."""
    running: set[str] = set()
    cache_sessions: CacheSessions = {}

    async def inspect_ambilight(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        return await async_inspect_ambilight(entry.runtime_data.client)

    async def test_tv_simulation(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in running:
            return {
                "status": "not_started",
                "reason": "already_running",
                "colors_sent": 0,
                "restored": False,
            }
        running.add(entry.entry_id)
        try:
            return await async_test_tv_simulation(entry)
        finally:
            running.discard(entry.entry_id)

    async def test_ambilight(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in running:
            return {"status": "not_started", "reason": "already_running"}
        running.add(entry.entry_id)
        try:
            return await async_test_ambilight(hass, entry, call.data["option"])
        finally:
            running.discard(entry.entry_id)

    async def test_standby_cache(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in running:
            return {"status": "not_started", "reason": "already_running"}
        running.add(entry.entry_id)
        try:
            return await async_test_standby_cache(
                entry,
                call.data["option"],
                cache_sessions,
                (call.data["red"], call.data["green"], call.data["blue"]),
                call.data["confirmed_colors"],
            )
        finally:
            running.discard(entry.entry_id)

    async def test_app_color(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in running:
            return {"status": "not_started", "reason": "already_running"}
        running.add(entry.entry_id)
        try:
            return await async_test_app_color(
                entry, call.data["option"], call.data["value"]
            )
        finally:
            running.discard(entry.entry_id)

    async def tv_command(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in running:
            return {"status": "not_started", "reason": "already_running"}
        running.add(entry.entry_id)
        try:
            return await async_tv_command(
                hass, entry, call.data["command"], call.data["parameters"]
            )
        finally:
            running.discard(entry.entry_id)

    hass.services.async_register(
        DOMAIN,
        INSPECT_AMBILIGHT,
        inspect_ambilight,
        schema=_ENTRY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        TEST_TV_SIMULATION,
        test_tv_simulation,
        schema=_ENTRY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        TEST_AMBILIGHT,
        test_ambilight,
        schema=_TEST_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        TEST_STANDBY_CACHE,
        test_standby_cache,
        schema=_CACHE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        TEST_APP_COLOR,
        test_app_color,
        schema=_APP_COLOR_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        TV_COMMAND,
        tv_command,
        schema=_COMMAND_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
