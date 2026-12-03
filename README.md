# G27 Studio — Logitech G27 for Chiaki-ng / PS5 Remote Play

[![Windows build](https://github.com/aaron09aa/g27-studio/actions/workflows/build.yml/badge.svg)](https://github.com/aaron09aa/g27-studio/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Use a Logitech G27 racing wheel, pedals and shifter with Chiaki-ng on Windows.** G27 Studio maps the wheel to a virtual Xbox 360 controller and translates controller rumble into wheel vibration, with adjustable centering resistance and a graphical configuration UI.

**[Español / Guía completa](README.es.md)** · **[Download Windows x64](https://github.com/aaron09aa/g27-studio/releases)** · [Report a bug](https://github.com/aaron09aa/g27-studio/issues)

![G27 Studio graphical dashboard](docs/dashboard.png)

**1.1.1 Preview.** This is an independent community project. It requires a Windows PC running Chiaki-ng; it does not make the G27 directly compatible with a PS5 USB port. The UI is currently in Spanish. Physical compatibility varies with drivers and games.

## Features

- Live wheel, pedals and clickable controller diagram.
- Remap up to 32 physical buttons, including the shifter; detect buttons and pedal axes interactively.
- Map four right-stick directions to buttons: hold to move, release to center, diagonals supported. R3 remains separate.
- Map a button to the Chiaki touchpad click using its default T shortcut while Chiaki is in the foreground; no touch gestures.
- Adjustable spring resistance, rumble strength, weak-signal threshold, steering sensitivity, deadzone and inversion.
- SDL force engine with optional installed Logitech SDK fallback.
- Named profiles, legacy mapping import, vibration tests and local diagnostic export.
- Restore the original defaults without erasing button mappings.

## Quick start

1. Use Windows x64 with .NET Framework 4.8, a working G27 Logitech driver and [Chiaki-ng](https://github.com/chiaki-ng/chiaki-ng). Configure your Remote Play session in Chiaki separately.
2. The virtual controller requires **ViGEmBus**. It is **end of life**; read the [maintainer's guidance](https://docs.nefarius.at/projects/ViGEm/End-of-Life/) before deciding to use it. Get drivers only from the [official releases](https://github.com/nefarius/ViGEmBus/releases). G27 Studio does not install drivers.
3. Download `G27Studio-windows-x64.zip` from Releases, compare its SHA-256 with `SHA256SUMS.txt`, then extract the entire folder. Keep `G27Studio.exe`, `backend` and `runtime` together. The EXE is portable, not a single-file bundle, and is currently unsigned.
4. Connect the G27, release the pedals and open **G27Studio.exe**. In **Panel en vivo**, check wheel and pedal movement. In **Asignaciones**, import your old mapping or assign controls.
5. Select **Iniciar puente**, then use the virtual Xbox controller in Chiaki-ng with rumble enabled. Configure wheel rotation degrees in Logitech's app.
6. For touchpad click, map **Panel táctil · Clic** and leave Chiaki's Touchpad keyboard binding set to **T**. Supported foreground executable names: `chiaki.exe`, `chiaki-ng.exe`, `chiaki4deck.exe`.

Close the bridge with **Detener** before unplugging the wheel. Use one wheel at a time; automatic force-device selection is designed for a single G27.

## What the feedback means

The G27 motors provide real physical resistance and vibration, but the source signal is controller rumble. This app combines a configurable centering spring with the two rumble amplitudes received through Chiaki/ViGEm. It does **not** receive tire grip, suspension or steering-torque telemetry, and cannot reproduce a game's native wheel force-feedback model. Terrain can vibrate when the game sends rumble for it; the app cannot identify surfaces or create missing game signals.

The spring is independent of rumble, so a zero rumble signal stops vibration while retaining configured centering. The default zero threshold keeps weak signals. Native centering depends on the Logitech driver and does not guarantee the exact original feel. SDL `square`, `dirt` and `bumpy` modes currently share the sine-wave compatibility implementation.

## Defaults and your settings

| Setting | Default |
|---|---|
| Centering / strength | Spring / 16 of 20 |
| Rumble / minimum threshold | 80% / 0% |
| Rumble mode / engine | Proportional (`scaled`) / Automatic |
| Sensitivity / deadzone | 100% / 0% |
| Inverted steering / device | No / Automatic |

Settings live in `%LOCALAPPDATA%\G27Studio\settings.json`, separate from the application folder. **Restaurar valores por defecto** resets tuning only; **Restaurar mapeo** resets mappings separately. Keep a backup before changing versions. Damaged settings are preserved in `settings.recovery-*.json` before recovery. Profile names are replaced when saved with the same name.

## Troubleshooting

| Symptom | Check |
|---|---|
| No wheel detected | Logitech driver and Windows Game Controllers; reconnect and refresh. |
| Virtual controller cannot start | ViGEmBus availability; close other bridge instances. |
| Steering works but no force | Selected SDL/Logitech engine, wheel power and competing wheel software. |
| No terrain vibration | Rumble enabled in Chiaki/game, threshold at 0, live rumble counters; not all games emit the same signals. |
| Pedals reversed or wrong | Release pedals before Start; detect the gas/brake axes and recalibrate. |
| Touchpad does nothing | Chiaki in foreground, T bound to Touchpad, both apps at the same privilege level. |

Do not disable Windows protections or download replacement DLLs from unofficial sites. Read [SECURITY.md](SECURITY.md) for driver, unsigned-build and physical-effect limitations.

## Build from source

On Windows x64 with .NET Framework 4.8 and PowerShell:

```powershell
./bootstrap.ps1
./package.ps1
```

Bootstrap downloads official archives pinned by SHA-256 in [dependencies.lock.json](dependencies.lock.json), then extracts only the required files. No pip setup scripts or MSI installers run. Packaging compiles the WPF executable with Windows' .NET Framework compiler, runs the tests and creates `dist/G27Studio-windows-x64.zip` plus checksums. No npm, NuGet or Python installation is required.

For tests alone: `./runtime/python.exe ./tests/test_studio.py`. For UI compilation alone: `./build.ps1`.

### Architecture

`G27 → Windows winmm → Python worker → ViGEm Xbox controller → Chiaki-ng → Remote Play`

`Game rumble → Chiaki-ng → ViGEm callback → SDL2 / Logitech → G27 motors`

The C#/WPF UI and Python worker communicate through JSON Lines over child-process pipes. The application opens no network server and handles no PSN credentials. Runtime dependencies and user settings are excluded from Git.

See [VALIDATION.md](VALIDATION.md), [CHANGELOG.md](CHANGELOG.md), [CONTRIBUTING.md](CONTRIBUTING.md) and [third-party notices](THIRD_PARTY_NOTICES.md). Project code is [MIT licensed](LICENSE). Logitech, Sony/PlayStation, Microsoft/Xbox and Chiaki-ng are not affiliated with or endorsing this project.
