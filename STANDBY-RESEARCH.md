# Standby Ambilight research

## Confirmed observations

The Philips 55PUS8001/12 (2026, Titan OS, JointSpace 6.1.0, TPN266E chassis identifier) keeps its network API reachable with Cast offline. The normal Ambilight fix has been confirmed while the TV is on. Standby lighting and a TV Simulation effect have **not** been confirmed.

The TV can report Ambilight power as On while its current configuration is empty and its processed pixel values are zero. Processed pixels also returned zero in a diagnostic while the TV was on. API replies are not a substitute for physical observation.

The reported menu structure contains an Ambilight style parent, fixed-color and Follow App children, and a custom-color settings node. These are discovered dynamically; no model-specific numeric node ID is assumed.

## Research sources

- [Philips official Titan OS Lounge Light instructions](https://tpvcrmplus.my.site.com/TPVB2B/s/article/How-to-use-the-Ambilight-function-without-turning-on-the-Philips-Linux-based-TV-and-Titan-OS-TV-1711639764874): confirms Lounge Light in standby and physical remote activation. Newer models provide Lounge Light autostart and the Ambilight Suite.
- [Philips 55PUS8001 series user manual](https://www.documents.philips.com/assets/20260528/4e60ec22aa664519ba99b4580096e597.pdf): confirms the lounge preset can configure color, intensity, dynamic effects and duration.
- [JointSpace official v1 Ambilight API](https://jointspace.sourceforge.net/projectdata/documentation/jasonApi/1/doc/API-ambilight.html): explains manual cached RGB and expert algorithm modes. It is not documentation of current Titan OS behavior.
- [Pylips community v6 API reference](https://github.com/eslavnov/pylips/blob/master/docs/Home.md): documents power, configured style, manual RGB cache, per-side/per-pixel writes, measured and processed pixels, topology, and an older Lounge settings endpoint. The author did not confirm working Lounge writes on their device.
- [ha-philipsjs](https://github.com/danielperna84/ha-philipsjs): demonstrates Ambilight power and manual cache use, with firmware-specific quirks and a warning about reportedly unstable cache reads. Cache reads here are only explicitly requested, never polled.
- [2026 Titan OS remote integration](https://github.com/hugbig/uc-intg-philips-titanos): demonstrates the TV menu selection sequence on a different 2026 Philips model. It provides evidence for the normal Ambilight menu technique, not proof of standby support.
- [Original Titan OS integration](https://github.com/ksooo/ha-philips-titanos): describes the Cast-based power check and firmware-dependent Ambilight readback behavior.

## Diagnostic and test procedure

1. With TV and Lounge Light off, run **Inspect Ambilight**. Save the response.
2. Start Lounge Light with the physical remote while the display stays off. Run the same inspection again. Compare firmware screen/power state, configuration, modes, Lounge settings, LED values and menu selection.
3. Select each experimental method individually in **Test alternative standby Ambilight**, beginning with the cache and Lounge settings. Record physical color, whether the display stays off, any measured room illuminance, and the API response.
4. Try power and menu methods only while physically present with the remote. The reported original power or style can differ from actual physical output; a completed restoration command is not a guarantee. The menu methods require readable menu snapshots before writing.
5. Verify restoration and normal viewing Ambilight after each test. Do not run the tests automatically or in parallel.

| Method | Purpose |
| --- | --- |
| cache | Whole-strip direct RGB in manual mode |
| cache_expert | Feed RGB through internal Ambilight processing |
| cache_zones | Try separate colors for available sides |
| lounge | Change the dedicated Lounge preset color; no guaranteed Lounge start |
| power | Explicit Ambilight power on without TV power |
| power_color | Power on followed by an expert fixed-color configuration |
| menu_fixed | Fixed-color menu selection followed by direct color |
| menu_app | Follow App menu selection followed by direct color |
| menu_app_cache | Follow App menu selection with cache/manual output |

The tests send no Wake-on-LAN packet, TV power key, source selection or screen-on command. The optional cache read and all write tests are deliberate one-shot operations. Unknown menu nodes and undocumented remote keys are not blindly activated.

If the network cannot start Lounge Light in standby, a TV remote's infrared command (for example via a Broadlink IR emitter), or a separate LED strip, remains a possible alternative. Screen-off mode while the TV system is on is a separate fallback, not equivalent to standby.

A TV Simulation effect can only be considered confirmed after physical LED control has been established.
