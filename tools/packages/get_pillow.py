"""Put Pillow (image resizing, needed to pack the card pictures) into Fastball's packages Python.

Fastball's packages\\python is python.org's embeddable Python with no pip or site-packages, but its own folder is on
the import path. This takes the official Pillow wheel for this Python from PyPI and unpacks its PIL folder there."""
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

TARGET = Path(sys.executable).resolve().parent


def main():
    try:
        import PIL  # noqa: F401
        print(f'Pillow already present ({PIL.__version__})')
        return 0
    except ImportError:
        pass
    tag = f'cp{sys.version_info.major}{sys.version_info.minor}'
    with urlopen(Request('https://pypi.org/pypi/pillow/json', headers={'User-Agent': 'fastball-dd'}), timeout=60) as r:
        info = json.load(r)
    wheels = [u for u in info['urls'] if u['filename'].endswith(f'-{tag}-{tag}-win_amd64.whl')]
    if not wheels:
        print(f'No Pillow {info["info"]["version"]} wheel for {tag} win_amd64 on PyPI', file=sys.stderr)
        return 1
    wheel = wheels[0]
    print(f'downloading {wheel["filename"]} ({wheel["size"]} bytes)')
    with urlopen(Request(wheel['url'], headers={'User-Agent': 'fastball-dd'}), timeout=300) as r:
        data = r.read()
    import hashlib
    if hashlib.sha256(data).hexdigest() != wheel['digests']['sha256']:
        print('Pillow download checksum mismatch', file=sys.stderr)
        return 1
    with zipfile.ZipFile(BytesIO(data)) as z:
        members = [m for m in z.namelist() if m.startswith('PIL/')]
        z.extractall(TARGET, members)
    print(f'Pillow {info["info"]["version"]} unpacked into {TARGET}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
