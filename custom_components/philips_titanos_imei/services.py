"""Manual Ambilight diagnostics; never run background polling in standby."""

from asyncio import sleep
from collections.abc import Awaitable, Callable
from typing import Any

import probatio

from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, service

from .api import ApiError, TitanOSClient, TitanOSError, find_menu_node
from .const import DOMAIN
from .coordinator import TitanOSConfigEntry

INSPECT_AMBILIGHT = "inspect_ambilight"
TEST_STANDBY_COLOR = "test_standby_color"
TEST_STANDBY_ALTERNATIVE = "test_standby_alternative"
TEST_DURATION = 20
METHODS = (
    "cache", "cache_expert", "cache_zones", "lounge",
    "power", "power_color", "menu_fixed", "menu_app", "menu_app_cache",
)
_ENTRY_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Optional("include_cache", default=False): cv.boolean,
    }
)
_COLOR_TEST_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Optional("brightness", default=64): cv.byte,
    }
)


_ALTERNATIVE_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Optional("method", default="cache"): probatio.In(METHODS),
        probatio.Optional("brightness", default=255): cv.byte,
        probatio.Optional("duration", default=TEST_DURATION): probatio.All(
            probatio.Coerce(int), probatio.Range(min=5, max=60)
        ),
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


async def async_inspect_ambilight(
    client: TitanOSClient, include_cache: bool = False
) -> ServiceResponse:
    """Inspect the configured TV on demand, including while in standby."""
    # Cast is the existing power indicator; it is not proof of screen state.
    cast_online = await client.is_on()
    report: dict[str, Any] = {
        "cast_online": cast_online,
        "reported_tv_power": await _read(client.get_reported_powerstate()),
        "reported_screen": await _read(client.get_reported_screenstate()),
        "activity": await _read(client.get_current_activity()),
        "power": await _read(client.get_ambilight_power()),
        "mode": await _read(client.get_ambilight_mode()),
        "configuration": await _read(client.get_ambilight_configuration()),
        "lounge": await _read(client.get_ambilight_lounge()),
        "supported_styles": await _read(client.get_ambilight_styles()),
        "leds": await _read(client.get_ambilight_processed(), _led_summary),
        "measured": await _read(client.get_ambilight_measured(), _led_summary),
        "topology": await _read(client.get_ambilight_topology()),
        "menu": await _read(client.get_menu_structure(), _menu_summary),
    }
    menu = report["menu"]
    if menu["ok"]:
        lounge_ids = menu["value"]["lounge_node_ids"]
        relevant = {
            "ambilight_style", "ambilight_lounge_light",
            "ambilight_follow_video", "ambilight_follow_app",
            "ambilight_off", "ambilight_brightness", "ambilight_saturation",
            "ambilight_tv_switch_off",
        }
        node_ids = list(dict.fromkeys([
            node["node_id"]
            for node in menu["value"]["nodes"]
            if node["context"] in relevant and isinstance(node["node_id"], int)
        ] + lounge_ids))[:20]
        if node_ids:
            report["ambilight_menu_values"] = await _read(
                client.get_menu_values(node_ids),
                lambda values: {str(key): value for key, value in values.items()},
            )
            values = report["ambilight_menu_values"]
            if lounge_ids:
                report["lounge_menu_values"] = (
                    {"ok": True, "value": {
                        str(i): values["value"][str(i)] for i in lounge_ids
                        if str(i) in values["value"]
                    }} if values["ok"] else values
                )
    if include_cache:
        report["cached"] = await _read(client.get_ambilight_cached())
    return report


def _snapshot_error(method: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="standby_snapshot_unavailable",
        translation_placeholders={"method": method},
    )


def _zone_pattern(cache: dict[str, Any], brightness: int) -> dict[str, Any]:
    """Use only sides present in the TV's reported cache."""
    zone_colors = {
        "left": {"r": 0, "g": 0, "b": brightness},
        "top": {"r": brightness, "g": brightness, "b": brightness},
        "right": {"r": brightness, "g": brightness // 3, "b": 0},
        "bottom": {"r": 0, "g": brightness, "b": 0},
    }
    result = {}
    for layer_id, layer in cache.items():
        if isinstance(layer, dict):
            sides = {side: color for side, color in zone_colors.items() if layer.get(side)}
            if sides:
                result[layer_id] = sides
    return result


async def _restore_all(operations: list[Callable[[], Awaitable[None]]]) -> None:
    """Attempt all restoration commands even if one fails."""
    error: Exception | None = None
    for operation in operations:
        try:
            await operation()
        except (TitanOSError, OSError) as err:
            error = error or err
    if error is not None:
        raise error


async def _reported_light_power(client: TitanOSClient, method: str) -> str:
    value = await client.get_ambilight_power()
    power = value.get("power") if isinstance(value, dict) else None
    if not isinstance(power, str) or power.lower() not in ("on", "off"):
        raise _snapshot_error(method)
    return "On" if power.lower() == "on" else "Off"


async def _test_power(
    client: TitanOSClient, method: str, brightness: int, duration: int
) -> ServiceResponse:
    old_power = await _reported_light_power(client, method)
    original = None
    mode = None
    if method == "power_color":
        original = await client.get_ambilight_configuration()
        if original is not None and (
            not isinstance(original, dict) or "styleName" not in original
        ):
            raise _snapshot_error(method)
        mode = await client.get_ambilight_mode()
        if not isinstance(mode, dict) or mode.get("current") not in (
            "internal", "manual", "expert"
        ):
            raise _snapshot_error(method)
    try:
        await client.set_ambilight_power("On")
        if method == "power_color":
            await client.set_ambilight_color(170, 255, brightness)
        await sleep(duration)
        report = {
            "method": method,
            "power": await _read(client.get_ambilight_power()),
            "configuration": await _read(client.get_ambilight_configuration()),
            "leds": await _read(client.get_ambilight_processed(), _led_summary),
        }
    finally:
        restore = []
        if method == "power_color":
            restore.extend([
                lambda: client.restore_ambilight_configuration(original),
                lambda: client.set_ambilight_mode(mode["current"]),
            ])
        restore.append(lambda: client.set_ambilight_power(old_power))
        await _restore_all(restore)
    return {**report, "restore_commands_completed": True}


async def _test_menu(
    client: TitanOSClient, method: str, brightness: int, duration: int
) -> ServiceResponse:
    menu = await client.get_menu_structure()
    parent = find_menu_node(menu, "ambilight_style", "MAIN_AMBILIGHT_STYLE")
    target = (
        find_menu_node(menu, "ambilight_lounge_light", "MAIN_FOLLOW_COLOUR")
        if method == "menu_fixed"
        else find_menu_node(menu, "ambilight_follow_app", "MAIN_FOLLOW_APP")
    )
    if not parent or not target:
        raise _snapshot_error(method)
    parent_id, target_id = parent.get("node_id"), target.get("node_id")
    if not isinstance(parent_id, int) or not isinstance(target_id, int):
        raise _snapshot_error(method)
    values = await client.get_menu_values([parent_id, target_id])
    old_active = values.get(parent_id, {}).get("activenode_id")
    child_ids = {
        node.get("node_id")
        for node in (parent.get("data") or {}).get("nodes", [])
    }
    if not isinstance(old_active, int) or old_active not in child_ids:
        raise _snapshot_error(method)
    old_item = values.get(target_id, {}).get("selected_item")
    item = None
    if method == "menu_fixed":
        for option in (target.get("data") or {}).get("enums", []):
            if str(option.get("string_id") or "").endswith("AMBILIGHT_FIXED_COLOUR"):
                item = option.get("enum_id")
                break
        if not isinstance(item, int) or not isinstance(old_item, int):
            raise _snapshot_error(method)
    old_power = await _reported_light_power(client, method)
    original = await client.get_ambilight_configuration()
    if original is not None and (
        not isinstance(original, dict) or "styleName" not in original
    ):
        raise _snapshot_error(method)
    mode = await client.get_ambilight_mode()
    if not isinstance(mode, dict) or mode.get("current") not in (
        "internal", "manual", "expert"
    ):
        raise _snapshot_error(method)
    old_cache = None
    if method == "menu_app_cache":
        old_cache = await client.get_ambilight_cached()
        if not isinstance(old_cache, dict) or not old_cache:
            raise _snapshot_error(method)
    parent_string = str(parent.get("string_id") or "MAIN_AMBILIGHT_STYLE")
    target_string = str(target.get("string_id") or (
        "MAIN_FOLLOW_COLOUR" if method == "menu_fixed" else "MAIN_FOLLOW_APP"
    ))
    try:
        await client.set_ambilight_power("On")
        await client.update_ambilight_menu_node(
            parent_id, parent_string, {"activenode_id": target_id}
        )
        if item is not None:
            await client.update_ambilight_menu_node(
                target_id, target_string, {"selected_item": item}
            )
        if method == "menu_app_cache":
            await client.set_ambilight_cached({"r": 0, "g": 0, "b": brightness})
            await client.set_ambilight_mode("manual")
        else:
            await client.set_ambilight_color(170, 255, brightness)
        await sleep(duration)
        report = {
            "method": method,
            "during_menu": await _read(
                client.get_menu_values([parent_id, target_id]),
                lambda values: {str(key): value for key, value in values.items()},
            ),
            "configuration": await _read(client.get_ambilight_configuration()),
            "leds": await _read(client.get_ambilight_processed(), _led_summary),
        }
    finally:
        restore = []
        if item is not None:
            restore.append(lambda: client.update_ambilight_menu_node(
                target_id, target_string, {"selected_item": old_item}
            ))
        if old_cache is not None:
            restore.append(lambda: client.set_ambilight_cached(old_cache))
        restore.extend([
            lambda: client.update_ambilight_menu_node(
                parent_id, parent_string, {"activenode_id": old_active}
            ),
            lambda: client.restore_ambilight_configuration(original),
            lambda: client.set_ambilight_mode(mode["current"]),
            lambda: client.set_ambilight_power(old_power),
        ])
        await _restore_all(restore)
    return {
        **report,
        "restore_commands_completed": True,
        "restored_menu": await _read(
            client.get_menu_values([parent_id]),
            lambda values: {str(key): value for key, value in values.items()},
        ),
    }


async def async_test_standby_alternative(
    client: TitanOSClient, method: str, brightness: int, duration: int = TEST_DURATION
) -> ServiceResponse:
    """Try one supported color path and restore its previous settings."""
    if await client.is_on():
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="tv_not_in_standby"
        )

    if method in ("power", "power_color"):
        return await _test_power(client, method, brightness, duration)
    if method in ("menu_fixed", "menu_app", "menu_app_cache"):
        return await _test_menu(client, method, brightness, duration)

    if method == "lounge":
        before = await client.get_ambilight_lounge()
        original = before.get("color") if isinstance(before, dict) else None
        if not isinstance(original, dict) or any(
            not isinstance(original.get(key), int)
            for key in ("hue", "saturation", "brightness")
        ):
            raise _snapshot_error(method)
        original_color = {
            key: original[key] for key in ("hue", "saturation", "brightness")
        }
        try:
            await client.set_ambilight_lounge_color(
                {"hue": 170, "saturation": 255, "brightness": brightness}
            )
            await sleep(duration)
            during = await _read(client.get_ambilight_lounge())
            leds = await _read(client.get_ambilight_processed(), _led_summary)
        finally:
            await client.set_ambilight_lounge_color(original_color)
        return {
            "method": method,
            "before": before,
            "during": during,
            "leds": leds,
            "restore_command_completed": True,
        }

    # Read the cache only for this manual test. Do not poll it in standby.
    before_mode = await client.get_ambilight_mode()
    previous_mode = before_mode.get("current") if isinstance(before_mode, dict) else None
    if previous_mode not in ("internal", "manual", "expert"):
        raise _snapshot_error(method)
    before_cache = await client.get_ambilight_cached()
    if not isinstance(before_cache, dict) or not before_cache:
        raise _snapshot_error(method)
    payload = {"r": 0, "g": 0, "b": brightness}
    if method == "cache_zones":
        payload = _zone_pattern(before_cache, brightness)
        if not payload:
            raise _snapshot_error(method)
    try:
        await client.set_ambilight_cached(payload)
        await client.set_ambilight_mode("expert" if method == "cache_expert" else "manual")
        await sleep(duration)
        mode = await _read(client.get_ambilight_mode())
        leds = await _read(client.get_ambilight_processed(), _led_summary)
    finally:
        # Restore the original mode and cache even if the test was cancelled.
        try:
            await client.set_ambilight_cached(before_cache)
        finally:
            await client.set_ambilight_mode(previous_mode)
    return {
        "method": method,
        "before_mode": before_mode,
        "during_mode": mode,
        "leds": leds,
        "restore_commands_completed": True,
    }


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register manually triggered diagnostic actions."""
    active_tests: set[str] = set()

    async def inspect_ambilight(call: ServiceCall) -> ServiceResponse:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        response = await async_inspect_ambilight(
            entry.runtime_data.client, call.data["include_cache"]
        )
        response["ambilight_features"] = (
            entry.runtime_data.system.featuring.get("jsonfeatures", {}).get("ambilight")
        )
        return response

    async def test_standby_color(call: ServiceCall) -> None:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in active_tests:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="standby_test_running"
            )
        coordinator = entry.runtime_data
        if await coordinator.client.is_on():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="tv_not_in_standby"
            )
        # One adjustable-brightness blue color via the existing authenticated API.
        # No Wake-on-LAN, remote power key, or persistent menu write.
        await coordinator.async_command(
            coordinator.client.set_ambilight_color(170, 255, call.data["brightness"])
        )

    async def test_standby_alternative(call: ServiceCall) -> ServiceResponse | None:
        entry: TitanOSConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        if entry.entry_id in active_tests:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="standby_test_running"
            )
        active_tests.add(entry.entry_id)
        try:
            response = await async_test_standby_alternative(
                entry.runtime_data.client,
                call.data["method"],
                call.data["brightness"],
                call.data["duration"],
            )
        except (TitanOSError, OSError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        finally:
            active_tests.discard(entry.entry_id)
        return response if call.return_response else None

    hass.services.async_register(
        DOMAIN,
        INSPECT_AMBILIGHT,
        inspect_ambilight,
        schema=_ENTRY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        TEST_STANDBY_COLOR,
        test_standby_color,
        schema=_COLOR_TEST_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        TEST_STANDBY_ALTERNATIVE,
        test_standby_alternative,
        schema=_ALTERNATIVE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
