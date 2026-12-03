# Changelog

## 1.1.1-preview — 2026-12-02

First public preview.

- Modern WPF dashboard, graphical wheel/controller, button and pedal mapping, profiles and live diagnostics.
- Independent right-stick direction mappings for shifter/buttons and Chiaki touchpad-click shortcut.
- Adjustable centering, proportional rumble, weak-signal threshold, sensitivity and deadzone; original defaults preserved.
- Recovery copies for damaged settings; invalid profiles no longer discard valid settings and mappings. Atomic save failures preserve the original file.
- Bounded command queue and message length, broken-pipe shutdown, finite SDL force effects refreshed by the worker.
- Official, checksum-pinned dependencies; no driver installers, personal settings or inherited binary bundles in source control.
- Windows CI, packaging, checksum files, regression tests and public documentation.

Physical behavior of the updated SDL effect renewal still needs validation on a connected G27 before this preview can be called stable.
