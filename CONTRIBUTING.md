# Contributing

Bug reports, documentation improvements and pull requests are welcome in English or Spanish.

1. Fork the repository and create a branch.
2. On Windows x64, run `./bootstrap.ps1`, then `./package.ps1` in PowerShell.
3. Add focused regression tests for behavioral fixes. Tests must use simulated hardware and temporary settings directories; never activate a real wheel in CI.
4. Explain the observed problem, change and validation. For hardware reports, include Windows version, wheel model, driver version, Chiaki-ng version, engine and centering mode. Do not attach private settings or unreviewed logs.

Preserve existing mappings and defaults unless a change is explicitly documented. Avoid starting motors at launch, installing drivers automatically, adding telemetry, or introducing administrator requirements. Dependency updates require upstream source review, refreshed hashes/licenses and a clean build. Do not commit runtime binaries, caches, user profiles or generated packages.

Contributions are distributed under the project's MIT license; third-party components retain their own licenses.
