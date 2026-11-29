# Standby Ambilight research

## Current status

The Philips 55PUS8001/12 (2026, Titan OS, JointSpace 6.1.0, TPN266E chassis identifier) keeps its network API reachable with Cast offline. The normal Ambilight fix has been confirmed while the TV is on.

Hardware feedback from the experimental release indicated that some standby tests lit a static color, while others were associated with unexpected TV restarts. Later hardware feedback identified the 0.1.6 cache option as having illuminated Ambilight in standby without a reported restart. The exact cause of the restarts on other options is unknown. The earlier alternatives remain withdrawn; do not repeat those tests. Version 0.1.10 includes only supervised color tests using that previously observed path. The release includes fixed and custom RGB colors and bounded four-color previews unlocked only with explicit confirmation of two visible colors. Physical color changes have not yet been verified.

The TV can report Ambilight power as On while its current configuration is empty and its processed pixel values are zero. Processed pixels also returned zero while the TV was on. API replies are not a substitute for physical observation.

The official Philips Smart TV app was later demonstrated physically controlling three separate Ambilight zones with the screen off. The app-active readout showed an expert automatic-hue configuration and nonzero reported colors. The off readout also reported nonzero colors, so those values may be stale and cannot establish physical LED power. The expert settings are distinct from the native non-expert lounge configuration. Version 0.1.11 adds a supervised test of one standard scalar field of this already-active configuration; the actual command format used by the app remains unverified. This does not establish activation from off or per-zone writes.

## Hardware observations, 2026-11-29 (integration 0.1.12)

The official Philips Smart TV app physically changes all three Ambilight sides while the television is in standby. The existing read-only `tv_command` LED resource returned the following two distinct sets immediately after app changes:

| Side | Reported pixels | First RGB average | Second RGB average |
| --- | ---: | --- | --- |
| Left | 4 | (118, 255, 0) | (255, 0, 129) |
| Top | 8 | (0, 113, 254) | (255, 254, 1) |
| Right | 4 | (255, 50, 1) | (56, 254, 0) |
| Bottom | 0 | None | None |
| Total | 16 | (93, 133, 127) | (205, 190, 33) |

This confirms that the per-side readback changes along with the official app's observed color changes, and that the reported topology is three-sided. It does **not** establish that an arbitrary color write is supported, nor that nonzero reads mean the LEDs are physically on: readback can retain an earlier color while the TV and Ambilight are off.

The cache test did not establish color control: a requested color produced white light, and the reported mode did not confirm the expected state. The active app-color scalar test likewise produced white and returned to a non-expert FOLLOW_COLOR configuration rather than applying the requested setting. These tests were stopped; do not continue or retry them when they produce an unexpected state. A response object describing the official app's settings is not necessarily a valid outgoing command.

**Next research requirement:** a documented or independently verified supported command for changing the official app's three color zones on this model in standby. No such command has yet been established. Retain the read-only diagnostics and the confirmed normal Ambilight on/off and Standard video mode; avoid further speculative firmware writes.

## Aurora investigation

A later observation showed a changing, multi-colored light effect with a dark screen and Cast online. During this scenario, the ordinary Ambilight state reported the Standard video style and zero processed LEDs; the existing Home Assistant Standard action and the ordinary Ambilight remote key did not start the observed effect. The physical remote could not restore this exact effect either. The official Philips app can start it. This is consistent with an app-managed ambient mode rather than ordinary video-following lighting, but the readback alone does not establish which application is active.

The [55PUS8001 manual, chapter 12](https://www.documents.philips.com/assets/20260528/4e60ec22aa664519ba99b4580096e597.pdf) documents Aurora as a separate ambient application and its native autostart on entering standby. It does not establish independent network activation, a selective Home Assistant trigger, or whether the display remains off during autostart. A community Homebridge project documents Aurora settings for Philips Android TVs, but does not demonstrate activation of the observed effect on this Titan OS model. No working, supported Titan OS Aurora command has been verified.

Do not publish another speculative hardware write test as a working feature. Verification requires access to the actual TV or an independently confirmed supported implementation for the same behavior.

## Research sources

- [Philips official Titan OS Lounge Light instructions](https://tpvcrmplus.my.site.com/TPVB2B/s/article/How-to-use-the-Ambilight-function-without-turning-on-the-Philips-Linux-based-TV-and-Titan-OS-TV-1711639764874): describes using Lounge Light with the physical remote.
- [Philips 55PUS8001 series user manual](https://www.documents.philips.com/assets/20260528/4e60ec22aa664519ba99b4580096e597.pdf): describes Lounge Light settings and options.
- [Original Titan OS integration](https://github.com/ksooo/ha-philips-titanos): documents firmware-dependent Ambilight readback and Cast-based power detection.

## Safe diagnostics

The original manual read-only Inspect Ambilight action and normal active-TV control remain unchanged. The limited cache test is separate from the light entity: it never reads the LED cache, never retries and never schedules background writes. See the README for the supervised procedure. A reliable automatic standby TV simulation has not been established.
