# Security

Please do not post credentials, PSN tokens, personal settings, or exploitable vulnerabilities in public issues. Use GitHub's private **Report a vulnerability** option if available; otherwise request a private reporting channel without disclosing exploit details. There is no guaranteed response time. Only the newest preview is maintained.

## Trust boundaries

- The application runs locally, with no telemetry, updater, network listener, accounts or PSN authentication. Chiaki-ng handles Remote Play separately.
- The UI starts the bundled Python worker and exchanges JSON through private child-process pipes. Download/build scripts access the official dependency URLs in `dependencies.lock.json` and verify SHA-256 before extraction. No dependency setup scripts or driver installers run automatically.
- Settings and diagnostic exports are local files. Review diagnostics before sharing: they can include device names and local paths. Keep backups and `%LOCALAPPDATA%/G27Studio` private.
- Portable executables are currently **unsigned**. Checksums establish file identity, not publisher identity or proof of safety. Obtain builds from this repository and inspect the source; do not disable Windows security protections.
- ViGEmBus is a privileged third-party driver and is **end of life**. See the [maintainer's EOL guidance](https://docs.nefarius.at/projects/ViGEm/End-of-Life/), including the retired updater. This project cannot fix its vulnerabilities. Driver installation is a separate user decision; drivers are never bundled.
- The optional Logitech SDK is loaded from its installed Program Files location. The application and bundled DLLs must be stored in a folder that untrusted users cannot modify.
- Touchpad mapping sends only the T shortcut when a foreground process has a recognized Chiaki executable name. This name check is a usability restriction, not an authentication/security boundary. Use Chiaki and G27 Studio at the same privilege level; administrator execution is not normally required.

## Stability and physical effects

The bridge opens force effects only after Start or a vibration test. Stop, disconnect detection, exceptions and normal shutdown release effects and neutralize the virtual controller. SDL effects have a 1.5-second duration and are refreshed every 0.5 seconds, so a stalled worker does not intentionally leave an infinite SDL effect. This is not a hardware emergency stop: driver behavior, native autocentering and the Logitech SDK may differ. Keep the wheel clear during tests and use its physical power connection if a driver becomes unresponsive.

Automated tests use mocks and cannot certify physical torque, driver compatibility or crash recovery on every PC. See [VALIDATION.md](VALIDATION.md). No independent security audit or guarantee of vulnerability-free operation is claimed.
