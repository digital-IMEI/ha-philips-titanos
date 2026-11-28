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

from .api import ApiError, TitanOSClient, TitanOSError
from .const import DOMAIN
from .coordinator import TitanOSConfigEntry

INSPECT_AMBILIGHT = "inspect_ambilight"
TEST_STANDBY_COLOR = "test_standby_color"
TEST_STANDBY_ALTERNATIVE = "test_standby_alternative"
TEST_DURATION = 20
_ENTRY_SCHEMA = probatio.Schema(
    {probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string}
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
        probatio.Optional("method", default="cache"): probatio.In(("cache", "lounge")),
        probatio.Optional("brightness", default=255): cv.byte,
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
        "lounge": await _read(client.get_ambilight_lounge()),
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


def _snapshot_error(method: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="standby_snapshot_unavailable",
        translation_placeholders={"method": method},
    )


async def async_test_standby_alternative(
    client: TitanOSClient, method: str, brightness: int
) -> ServiceResponse:
    """Try one supported color path and restore its previous settings."""
    if await client.is_on():
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="tv_not_in_standby"
        )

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
            await sleep(TEST_DURATION)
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
    try:
        await client.set_ambilight_cached({"r": 0, "g": 0, "b": brightness})
        await client.set_ambilight_mode("manual")
        await sleep(TEST_DURATION)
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
        return await async_inspect_ambilight(entry.runtime_data.client)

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
