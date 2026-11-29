# Changelog

All notable changes to the IMEI fork are documented here.

## [0.1.12] - 2026-11-29

- Add a unified TV command action with editable, validated parameters for the existing read-only diagnostics, app-color scalar test and normal Ambilight light control.
- Add a per-side LED report using the existing read endpoint, without extra polling.
- Keep the previously established active/standby checks and refuse arbitrary endpoints or payloads.

## [0.1.11] - 2026-11-29

- Record physical confirmation of app-controlled multizone colors with the display off on the reported 2026 model.
- Add a separate supervised test of a single scalar setting in the already-active, recognized expert automatic-hue configuration.
- Require confirmed standby and the exact observed configuration; do not activate a new mode, issue power or cache writes, or retry failed requests.
- Return actual configuration before and after; acknowledge that readback and physical LED behavior may differ.

## [0.1.10] - 2026-11-29

- Add a separate supervised standby cache test using the one path that hardware feedback identified as lighting Ambilight in standby.
- Offer 17 solid color presets, custom RGB, status, restore and six bounded four-color previews. Reuse manual mode only within a test session; require two accepted color selections plus physical confirmation to start a preview.
- No cache reads, additional experimental alternatives, background loops, retries or TV power commands.
- Keep normal Ambilight behavior unchanged and distinguish API acknowledgement from physical color verification.

## [0.1.9] - 2026-11-29

- Add 23 individually selected manual Ambilight checks through the existing Home Assistant light entity: status, on/off, video and supported audio effects, fixed colors and brightness.
- Show integration state, Cast availability and reported configuration before and after each action. Refuse unsupported effects and writes when normal active TV availability is not confirmed.
- Keep the supervised simulation unchanged; do not add experimental standby writes or automatic retries.
- Document the native Lounge Light and screen-off alternatives.

## [0.1.8] - 2026-11-29

- Add a supervised TV simulation demo using four scene-like fixed Ambilight colors, five seconds apiece, only through the normal active-TV color path.
- Require a working video Ambilight style; stop on lost active state, unexpected configuration or rejected commands without retries.
- Restore the previous video style on successful completion; prevent concurrent demos for the same TV.
- Do not add experimental standby writes, automatic simulation or TV power commands.
- Add automated tests, action metadata and documentation.

## [0.1.7] - 2026-11-29

- Withdraw experimental standby write actions after reports of unexpected TV restarts during tests. Do not run the previous experimental actions.
- Restore the original read-only diagnostic probe and remove unstable experimental API helpers.
- Keep the confirmed normal TV and Ambilight on/off behavior unchanged.
- Add regression coverage ensuring experimental standby write actions are not registered.
- Document the remaining standby limitations.

## [0.1.6] - 2026-11-28

- Extend on-demand diagnostics with firmware power/screen state, LED topology, measured colors, the separate Lounge Light endpoint, relevant menu values, and an optional one-shot RGB cache read.
- Add nine manual alternative tests covering Ambilight power, direct color, manual/expert RGB cache, separate LED zones, Lounge settings, and fixed-color/Follow App menu modes.
- Allow 5–60 second test runs and configurable brightness, with best-effort restoration of the previously reported settings. No TV wake command is sent.
- Document the research sources, current limits and test matrix.
- Keep the normal TV and Ambilight entity behavior unchanged.

## [0.1.5] - 2026-11-28

- Allow the manual standby color test to use any brightness from 0 to 255; maximum brightness is 255.
- Keep the default test brightness at 64 and retain the standby guard.

## [0.1.4] - 2026-11-28

- Add an on-demand, read-only Ambilight API probe, including power, mode, current configuration, supported styles, LED summary and relevant menu metadata.
- Add a guarded, one-shot experimental color test for standby, without a Wake-on-LAN or TV power command.
- Keep the existing confirmed Ambilight on/off behavior and standby availability unchanged.
- Add service translations and tests.

## [0.1.3] - 2026-11-28

### Confirmed
- Ambilight can now be switched on and off while the TV is on, confirmed on a Philips 55PUS8001/12 (2026) with JointSpace API 6.1.0.

### Marketplace
- Add the **TV & streaming** integration category and a clear compatibility and installation guide for Home Assistant 2026.11+.
- Keep the independent integration domain `philips_titanos_imei` to avoid repository ownership conflicts.
- Align the manifest and project version, add release notes, and prepare a GitHub release workflow.
- Add a test job alongside HACS and hassfest validation.

### Known limitation
- Lounge Light / Ambilight in standby is not supported.

## [0.1.2] - 2026-11-28

- Use a separate integration domain and directory to allow installation alongside the original Titan OS integration.
- Update names, imports, tests and documentation to match the new domain.

## [0.1.1] - 2026-11-28

- Fix the Ambilight flash-then-off issue by selecting the persistent menu mode before the desired effect.
- Preserve the original API fallback for firmware with a different menu implementation.
- Add regression coverage for this command sequence.

## [0.1.0]

- Original integration by [ksooo](https://github.com/ksooo/ha-philips-titanos).
