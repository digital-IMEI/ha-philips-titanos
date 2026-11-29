# Standby Ambilight research

## Current status

The Philips 55PUS8001/12 (2026, Titan OS, JointSpace 6.1.0, TPN266E chassis identifier) keeps its network API reachable with Cast offline. The normal Ambilight fix has been confirmed while the TV is on.

Hardware feedback from the experimental release indicated that some standby tests lit a static color, while others were associated with unexpected TV restarts. No reliably controllable standby lighting method or TV Simulation effect has been established. The exact cause of the restarts is unknown. Experimental standby write actions have been withdrawn in version 0.1.7; do not repeat the earlier write tests.

The TV can report Ambilight power as On while its current configuration is empty and its processed pixel values are zero. Processed pixels also returned zero while the TV was on. API replies are not a substitute for physical observation.

## Research sources

- [Philips official Titan OS Lounge Light instructions](https://tpvcrmplus.my.site.com/TPVB2B/s/article/How-to-use-the-Ambilight-function-without-turning-on-the-Philips-Linux-based-TV-and-Titan-OS-TV-1711639764874): describes using Lounge Light with the physical remote.
- [Philips 55PUS8001 series user manual](https://www.documents.philips.com/assets/20260528/4e60ec22aa664519ba99b4580096e597.pdf): describes Lounge Light settings and options.
- [Original Titan OS integration](https://github.com/ksooo/ha-philips-titanos): documents firmware-dependent Ambilight readback and Cast-based power detection.

## Safe diagnostics

The integration exposes only the original manual read-only Inspect Ambilight action. Normal Ambilight control while the TV is on remains unchanged. Remote activation of Lounge Light through the local API is not currently supported by this integration, and TV simulation is not implemented.
