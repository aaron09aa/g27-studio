# Third-party notices

The project code is MIT licensed. Bundled dependencies retain their upstream terms:

| Component | Pinned source | License / notices |
|---|---|---|
| CPython embedded x64 | Python.org, 3.13.12 | PSF and bundled component notices: `runtime/LICENSE.txt`, `licenses/Python-LICENSE.txt` |
| SDL2 x64 | libsdl-org/SDL, 2.32.10 | zlib: `licenses/SDL-LICENSE.txt` |
| vgamepad | PyPI source distribution, 0.2.0 | MIT: `licenses/vgamepad-LICENSE.txt` |
| ViGEmClient x64 | Distributed within the pinned vgamepad archive | MIT: `licenses/ViGEmClient-LICENSE.txt` |

Exact download URLs and SHA-256 hashes are in [dependencies.lock.json](dependencies.lock.json). `bootstrap.ps1` verifies archives before extraction and does not run `setup.py`. It excludes the obsolete driver installers shipped inside vgamepad's source distribution. The source repository contains no dependency binaries; portable packages contain only the runtime files needed by the application and their notices.

ViGEmBus and Logitech drivers/SDK are external prerequisites, not redistributed by this project. [ViGEmBus is retired](https://docs.nefarius.at/projects/ViGEm/End-of-Life/). The Python pin identifies a reproducible build dependency and is not a claim that it is the latest security release; maintainers must review upstream updates before each release.

The wheel bridge originated from the user's supplied G27/Chiaki program and has been extended with a WPF UI, configuration validation, profiles, SDL centering and proportional rumble. The UI icon is generated project artwork. Logitech, PlayStation, Xbox and Chiaki names identify compatibility; this project is independent and is not endorsed by their owners.
