# Validation — 1.1.1 Preview

## Automated checks

25 Windows tests cover default values/range validation, steering clamping and deadzone, mapping/profile persistence, legacy import, button capture, disconnect cleanup, small/zero rumble, force-engine fallback, subprocess JSON protocol, right-stick diagonals/opposites/release, touchpad foreground gating, damaged-settings backup, invalid-profile isolation, failed atomic saves, canonical button identifiers and SDL effect renewal without vibration.

Tests use fake devices and temporary data directories. The subprocess test starts monitoring only; it never starts motors or creates a virtual controller. The WPF UI is compiled with the .NET Framework compiler. Packaging rejects settings, backups, driver installers, logs and key files. Dependency archives are verified against pinned SHA-256 hashes before extraction. CI runs the same build and tests on Windows.

## Review scope

Reviewed application source, local IPC, settings recovery, dependency provenance, package contents and publication exclusions. No secrets or personal settings are intentionally included. This is a focused code review, not an independent penetration test, binary malware certification or guarantee of security.

## Physical validation still required

The owner reported working wheel movement, centering, collision and terrain rumble on the prior build. That report does not certify this updated preview. Before a stable release, manually verify:

- Fresh installation and driver detection on Windows x64.
- Steering endpoints and independent gas/brake axes.
- Every mapped shifter/button, right-stick release, diagonals and touchpad focus changes.
- Centering at 0/16/20, rumble at 0/low/80, zero-signal behavior and 1.5-second vibration tests.
- Continuous SDL centering/vibration after introducing the finite-effect refresh; no periodic jolts.
- Stop, close, USB disconnect/reconnect and worker/UI crash with a clear wheel.
- Logitech fallback and native centering separately; SDL's expiry does not guarantee SDK/native effect expiry.
- A real Chiaki-ng session, multiple games and a long run.

No native PS5 wheel compatibility, exact factory torque, full game-physics force feedback or support for all Logitech models is claimed.
