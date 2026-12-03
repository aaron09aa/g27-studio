"""Extract only required runtime files; never execute dependency installers."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
lock = json.loads((ROOT / 'dependencies.lock.json').read_text())
for name, item in lock.items():
    archive = ROOT / '.cache' / (name + '.download')
    if hashlib.sha256(archive.read_bytes()).hexdigest() != item['sha256']:
        raise ValueError('Checksum mismatch: ' + name)
deps = ROOT / 'backend' / 'deps'
deps.mkdir(parents=True, exist_ok=True)
licenses = ROOT / 'licenses'
licenses.mkdir(exist_ok=True)
with zipfile.ZipFile(ROOT / '.cache/sdl.download') as archive:
    (deps / 'SDL2.dll').write_bytes(archive.read('SDL2.dll'))
with tarfile.open(ROOT / '.cache/vgamepad.download') as archive:
    prefix = 'vgamepad-' + lock['vgamepad']['version'] + '/'
    for member in archive.getmembers():
        if not member.isfile() or not member.name.startswith(prefix):
            continue
        relative = PurePosixPath(member.name[len(prefix):])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe archive path')
        if str(relative) == 'LICENSE':
            dest = licenses / 'vgamepad-LICENSE.txt'
        elif (relative.parts[0] == 'vgamepad' and
              (relative.suffix == '.py' or str(relative) == 'vgamepad/win/vigem/client/x64/ViGEmClient.dll') and
              'lin' not in relative.parts):
            dest = deps.joinpath(*relative.parts)
        else:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(archive.extractfile(member).read())
(licenses / 'Python-LICENSE.txt').write_bytes((ROOT / 'runtime/LICENSE.txt').read_bytes())
print('Prepared Python, SDL2 and vgamepad (x64); excluded all driver installers.')
