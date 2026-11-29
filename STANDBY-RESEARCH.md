# Standby Ambilight research

## Current status

The Philips 55PUS8001/12 (2026, Titan OS, JointSpace 6.1.0, TPN266E chassis identifier) keeps its network API reachable with Cast offline. The normal Ambilight fix has been confirmed while the TV is on.

Hardware feedback from the experimental release indicated that some standby tests lit a static color, while others were associated with unexpected TV restarts. Later hardware feedback identified the 0.1.6 cache option as having illuminated Ambilight in standby without a reported restart. The exact cause of the restarts on other options is unknown. The earlier alternatives remain withdrawn; do not repeat those tests. Version 0.1.10 includes only supervised color tests using that previously observed path. The release includes fixed and custom RGB colors and bounded four-color previews unlocked only with explicit confirmation of two visible colors. Physical color changes have not yet been verified.

The TV can report Ambilight power as On while its current configuration is empty and its processed pixel values are zero. Processed pixels also returned zero while the TV was on. API replies are not a substitute for physical observation.

The official Philips Smart TV app was later demonstrated physically controlling three separate Ambilight zones with the screen off. The app-active readout showed an expert automatic-hue configuration and nonzero reported colors. The off readout also reported nonzero colors, so those values may be stale and cannot establish physical LED power. The expert settings are distinct from the native non-expert lounge configuration. Version 0.1.11 adds a supervised test of one standard scalar field of this already-active configuration; the actual command format used by the app remains unverified. This does not establish activation from off or per-zone writes.

## Research sources

- [Philips official Titan OS Lounge Light instructions](https://tpvcrmplus.my.site.com/TPVB2B/s/article/How-to-use-the-Ambilight-function-without-turning-on-the-Philips-Linux-based-TV-and-Titan-OS-TV-1711639764874): describes using Lounge Light with the physical remote.
- [Philips 55PUS8001 series user manual](https://www.documents.philips.com/assets/20260528/4e60ec22aa664519ba99b4580096e597.pdf): describes Lounge Light settings and options.
- [Original Titan OS integration](https://github.com/ksooo/ha-philips-titanos): documents firmware-dependent Ambilight readback and Cast-based power detection.

## Safe diagnostics

The original manual read-only Inspect Ambilight action and normal active-TV control remain unchanged. The limited cache test is separate from the light entity: it never reads the LED cache, never retries and never schedules background writes. See the README for the supervised procedure. A reliable automatic standby TV simulation has not been established.
