# Philips Titan OS TV (IMEI) for Home Assistant

![Philips Titan OS TV (IMEI)](custom_components/philips_titanos_imei/brand/icon.png)

**Local Philips Titan OS television control with a persistent Ambilight on/off fix, confirmed on the Philips 55PUS8001/12 (2026).**

This maintained fork of [ksooo/ha-philips-titanos](https://github.com/ksooo/ha-philips-titanos) fixes the issue where Ambilight briefly flashes and then switches off again. It selects the TV's persistent Ambilight menu mode before applying a style, with the original API path retained as a fallback.

| | |
| --- | --- |
| Current version | **0.1.12** |
| Home Assistant | 2026.11 or newer |
| Integration domain | `philips_titanos_imei` |
| Connection | Local JointSpace API v6 |
| Changelog | [Release history](CHANGELOG.md) |

**Ambilight in standby (Lounge Light) is not supported by the normal light entity yet.** Experimental standby write actions are withdrawn in 0.1.7 after a user reported unexpected TV restarts. The confirmed Ambilight on/off fix while the TV is on is unchanged.

Controls Philips TVs running Titan OS over their local JointSpace API, version
6. It is written for these TVs rather than adapted from the Android TV models
the built-in `philips_js` integration serves, because their firmware behaves
differently: most of what it reports is not what the TV is doing, see
[MAINTENANCE.md](MAINTENANCE.md).

## Compatibility

| Model | Status |
| --- | --- |
| Philips 55PUS8001/12 (2026), API 6.1.0 | Ambilight on/off fix confirmed on physical hardware |
| Philips 43PUS8400/12 | Original upstream reference model; fork not independently retested |
| Other Titan OS / Linux-based Philips TVs | Compatibility varies by model and firmware; not verified |

The original TV control functionality is retained. This is a community-maintained integration; it is not an official Philips or Home Assistant integration.

## Requirements

* Home Assistant 2026.11 or newer (built-in Marketplace)
* The TV in the same network as Home Assistant, switched on for pairing
* Chromecast built-in left enabled on the TV. Its port is the only reliable
  sign of whether the TV is on.

No Python packages besides Home Assistant's own are needed.

## Installation

### Home Assistant Marketplace

<!-- ha-marketplace:exclude-start -->
[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=digital-IMEI&repository=ha-philips-titanos&category=integration)
<!-- ha-marketplace:exclude-end -->

1. Open **Settings → Marketplace**.
2. Open the menu and add the custom repository `https://github.com/digital-IMEI/ha-philips-titanos` with type **Integration**.
3. Install **Philips Titan OS TV (IMEI)**; restart Home Assistant if prompted.
4. Add the integration under **Settings → Devices & services** and pair the TV with the PIN shown on its screen.

The fork has its own domain and installation directory, so it does not overwrite the original integration or conflict with its Marketplace repository. Existing upstream configuration entries are not migrated. Disable the original integration during testing to avoid concurrent polling. The new integration will have its own entities.

If Marketplace still displays the old domain from version 0.1.1, remove the uninstalled custom repository and add it again to refresh the repository metadata.

### Manual installation

Copy `custom_components/philips_titanos_imei` into your Home Assistant configuration's `custom_components` directory and restart Home Assistant.

## Setup

The TV announces itself via zeroconf and shows up under *Settings ->
Devices & services* as discovered. To add it by hand, choose *Add integration
-> Philips Titan OS TV (IMEI)* and enter its IP address.

1. Switch the TV on.
2. Confirm the discovered TV, or enter its address.
3. The TV shows a PIN for 30 seconds. Enter it.

If the TV is in standby, the dialog says so and offers to try again. A wrong
or expired PIN makes the TV show a new one.

During pairing the integration also reads the MAC address of the network
interface that has Wake-on-LAN enabled; it is needed to switch the TV on.

When the TV gets a new IP address, discovery updates it. *Reconfigure* on the
integration entry changes it by hand. If the TV forgets the pairing, for
instance after a factory reset, Home Assistant asks to pair again.

## Media player

The TV appears as a media player of type TV. It reads as playing while live
TV runs, otherwise as on or off. The state is polled every 10 seconds.

| Feature | How |
| --- | --- |
| On | Wake-on-LAN; offered only if pairing found a MAC address |
| Off | the remote's Standby key, not sent while the TV is off |
| Volume up / down | the remote's volume keys |
| Mute | the remote's mute key; the state is read from the TV |
| Source | *Home* and *Live TV* can be chosen; *HDMI* is shown but cannot be selected |
| Channels | listed in the media browser, also playable by name or ID |
| Stop, next / previous | in live TV only: back to the home screen, channel up / down |

On and off take effect on the TV at once, but the TV confirms them only up to
30 seconds later. Until then the media player shows the requested state.

Now and then the TV wakes up by itself and stays on with the screen dark. It
then looks the same as a TV that is on, so the media player reads as on.

*Live TV* tunes to the channel last chosen through Home Assistant, or to the
first one. In an automation a channel is played like this:

```yaml
action: media_player.play_media
target:
  entity_id: media_player.43pus8400_12
data:
  media_content_type: channel
  media_content_id: Euronews Deutsch
```

The TV does not report the volume or the current channel, so the media
player shows neither; it does not even know the channel it tuned to once the
remote was used. Inputs and apps cannot be switched through the API. A
device on an HDMI input with HDMI-CEC switches the TV to that input when it
wakes up, so waking it, for instance through its own integration, selects
the input.

## Remote

The remote entity switches the TV on and off like the media player and sends
keys of the TV's remote with `remote.send_command`, by their JointSpace
names:

```yaml
action: remote.send_command
target:
  entity_id: remote.43pus8400_12
data:
  command: [Home, CursorDown, Confirm]
  delay_secs: 0.5
```

Keys known to the API include `Standby`, `Home`, `Back`, `Source`,
`Options`, `Info`, `Find`, `CursorUp`, `CursorDown`, `CursorLeft`,
`CursorRight`, `Confirm`, `VolumeUp`, `VolumeDown`, `Mute`,
`ChannelStepUp`, `ChannelStepDown`, `Digit0` to `Digit9`, `Dot`,
`PlayPause`, `Pause`, `Stop`, `Rewind`, `FastForward`, `Record`, `Next`,
`Previous`, `RedColour`, `GreenColour`, `YellowColour`, `BlueColour`,
`WatchTV`, `Teletext`, `Subtitle`, `Viewmode`, `Adjust` and `Online`. Only
`Standby`, `Home`, `Back`, `Source`, `VolumeUp`, `VolumeDown`, `Mute`,
`ChannelStepUp` and `ChannelStepDown` are tested.
Holding a key is not supported.

## Ambilight

The fork fixes persistent Ambilight activation on the confirmed 2026 model: turning the Home Assistant light on selects the TV's main Ambilight mode before setting its video or audio effect.

A simple on/off automation can use `light.turn_on` or `light.turn_off` with your Ambilight entity. To explicitly restore the standard video-following style:

```yaml
action: light.turn_on
target:
  entity_id: light.tv_ambilight
data:
  effect: video_standard
```

Replace the example entity ID with the one in your Home Assistant instance.

Ambilight is a light with color, brightness and the TV's styles as effects:
`video_*` follow the picture, `audio_*` the sound. Choosing a color or a
brightness switches to a fixed color. While a style runs, the light reports
neither color nor brightness. It is unavailable while the TV is off.

The light shows what the TV reports, including changes made with its remote.
Colors are read from the LEDs, as the TV reports none; they may differ
slightly from the color picked.

The video styles are the ones in the TV's menu: Standard, Sports, Cinema and
Game. The TV reports its "AI" style as Cinema. The audio styles are those the
TV lists; its menu offers only one of them, as "Music".

Switching off and the styles the TV's settings menu knows - the four video
styles, Music and the audio styles Party and Rhythm (`random_pixel_flash`) -
go through that menu, so the TV keeps them across standby. The other audio
styles and colors cannot be set in the menu; after standby the TV returns to
whatever its menu says.

Woken through Wake-on-LAN, which is how Home Assistant switches it on, the TV
leaves Ambilight off whatever its menu says. When Home Assistant switched the
TV on and Ambilight is off while the menu is set to a style, the integration
applies that style.

## Standby diagnostics

**Update to 0.1.12 or newer and do not use the experimental standby write actions from versions 0.1.4–0.1.6.** Some experimental tests reportedly lit a static color, while others were associated with unexpected TV restarts. Their reliability and the actual cause of the restarts have not been established.

The **Inspect Ambilight** action in **Developer tools → Actions** remains available. It is a manual, read-only diagnostic of the paired TV's reported power, mode, configuration, styles, LEDs and relevant menu metadata. It does not issue standby write commands or start background polling. API reports do not reliably establish whether the LEDs or display are physically on.

The normal Ambilight entity remains unavailable with the TV in standby. There is a separately supervised cache color test below; no automatic standby TV simulation is enabled. See [Standby research](STANDBY-RESEARCH.md) for the current status.

## Supervised standby cache tests

Hardware feedback identified the original 0.1.6 `cache` option as having lit Ambilight in standby. This release includes that limited, manually selected solid-color path only, without the earlier cache read, expert modes or other alternative write methods. Reliable color changes still need hardware validation.

With the TV in standby, open **Developer tools → Actions → Philips Titan OS TV (IMEI): Test standby cache (supervised)** (`philips_titanos_imei.test_standby_cache`). The selector contains 26 options: status, 17 fixed RGB presets at different brightnesses, custom RGB, six short simulation previews and restore. Start with **Status only**, then one fixed color. Confirm the actual LEDs and TV state before selecting another color. The test only changes the mode from internal to manual on initial activation; later selections in the session send only the selected color. The selected color remains until changed or normal mode is restored.

The **Custom RGB** choice accepts three standard 0–255 color values. For a simulation preview, first physically verify two different selected colors without any restart. Then explicitly enable **Two different colors visibly confirmed** and select a preview: mixed scenes, warm cinema, daylight, dark scenes, brightness changes or color changes. Each preview sends only four colors, five seconds apart, through the same established cache path. It stops on a lost standby state, unexpected mode or command failure and does not repeat or restore automatically.

When finished, select **Restore normal mode**. This restores internal processing for a session entered through the test, not a saved LED frame. If the TV stops responding, the mode is unexpected or Home Assistant is restarted, stop testing and use the normal physical TV controls to restore Ambilight. Do not run unattended. API acknowledgement is not proof of physical color.

## Supervised active app color test

On a physical 2026 55PUS8001/12, the official Philips Smart TV app successfully controlled the three Ambilight sides with the display off. The read-only configuration then reported an expert automatic-hue style, while the mode and power endpoints did not distinguish the actual light state. The reported automatic-hue setting structure differed from the older fixed-color command.

To test that specific already-active style, open **Developer tools → Actions → Philips Titan OS TV (IMEI): Test active app color** (`philips_titanos_imei.test_app_color`). First activate the colors using the official app while the TV is in standby. Select **Status only**. If `app_style_recognized` is true, choose a single setting (speed, hue, saturation or brightness) and a new value. The test preserves the other three values and submits one setting only. It never enables Ambilight from off or changes the power, menu or mode. No retries, cache writes or automatic sequences are performed. A recognized readback is not physical confirmation, and the format of the official app's actual outgoing command has not been established.

Visually verify the result before any further action. Stop if it fails, the TV restarts, or the state is unexpected. Restore the desired color using the official app. The normal integration remains unchanged; starting a TV simulation from standby is not yet established.

## Manual Ambilight tests

In **Developer tools → Actions**, choose **Philips Titan OS TV (IMEI): Test Ambilight (manual)** (`philips_titanos_imei.test_ambilight`). Select the TV and one of the 23 options. Start with **Status only**, then **Video: Standard**, then a single color. Observe the LEDs physically. The response contains the HA entity status, Cast connection and the API-reported configuration before and after the action.

The selector covers normal on/off, video and supported audio styles, fixed colors, and different brightness levels. Color presets are variations of the same standard light action, not different experimental API routes. Unsupported effects are skipped. Writes require the normal active-TV state and no automatic sequence or standby write is performed. Restore **Video: Standard** when finished.

To investigate standby, use the official TV menu or physical remote to start Lounge Light and select its dynamic effects; then run **Status only** or **Inspect Ambilight**. The 55PUS8001 [user manual](https://www.documents.philips.com/assets/20260528/4e60ec22aa664519ba99b4580096e597.pdf) also documents Lounge Light autostart and the separate screen-off setting. These are native TV functions, not confirmed API features. The screen-off setting may leave the TV online even though the display is dark.

## TV simulation (supervised test)

In **Developer tools → Actions**, choose **Philips Titan OS TV (IMEI): Test TV simulation** (`philips_titanos_imei.test_tv_simulation`) and select the TV. First switch the TV on and enable a working video Ambilight style such as Standard.

The manual demo sends four scene-like fixed colors at modest brightness, each displayed for five seconds, then restores the original video style if the TV still confirms the expected active state. Completion means the API accepted the commands; check the actual LEDs visually.

The demo refuses to start in standby, stops rather than retrying on a command error or loss of the expected active state, and never sends a TV power command. If it stops early, restore Ambilight using normal controls. Do not use it unattended until verified on your TV. Whether your TV can remain online with the screen manually off depends on its firmware; actual standby operation remains unsupported.

## TV command action

Use `philips_titanos_imei.tv_command` in **Developer tools → Actions** for individually selected commands with editable YAML parameters, without installing updates for different values.

| Command | Parameters |
| --- | --- |
| `inspect` | None; full read-only Ambilight report |
| `read` | `resource: configuration`, `mode`, `power`, `styles`, `leds` or `menu` |
| `app_color` | `setting: status`, or one of `hue`, `saturation`, `brightness`, `speed` with `value: 0–255`; only the recognized, already-active app style in standby |
| `ambilight` | `operation: status`, `off` or `on`; optional normal light `effect`, `rgb_color`, `hs_color` or `brightness` with on; writes require confirmed active TV |

For example, select the paired TV in the UI and enter **app_color** as the command:

```yaml
setting: speed
value: 60
```

The read-only `leds` resource reports both aggregate and individual side summaries; they may contain stale or zero values even when the physical LEDs are lit. The action accepts only defined commands and validated parameters. It never forwards arbitrary URLs, HTTP methods, undocumented endpoint paths or request bodies to the TV. This is intentionally not a raw API console; some earlier experimental methods were associated with unexpected restarts.

## Development

Tests and formatting run with [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run pytest
uv run ruff format
uv run ruff check
```

The repository includes HACS/Marketplace validation, hassfest, and an automated test workflow. GitHub Actions must be enabled for these checks on a fork.

### Releases

Versions use semantic versioning. Keep `manifest.json`, `pyproject.toml`, and the corresponding entry in `CHANGELOG.md` aligned. The **Publish release** workflow creates a GitHub Release with a tag matching the manifest version, so the Marketplace can show the version and release notes rather than a commit hash.

## License

Apache 2.0, see [LICENSE](LICENSE). Original integration and artwork by [ksooo](https://github.com/ksooo/ha-philips-titanos); this fork retains the upstream license and credits.
