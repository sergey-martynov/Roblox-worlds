"""Install the checksum-pinned Linux x86_64 Rojo build used by CI."""
import hashlib
from pathlib import Path
import urllib.request
import zipfile
import io
import json

ROOT = Path(__file__).resolve().parents[1]


def main():
    lock = json.loads((ROOT / 'toolchain.json').read_text())
    data = urllib.request.urlopen(lock['url'], timeout=120).read()
    if hashlib.sha256(data).hexdigest() != lock['sha256']:
        raise SystemExit('Rojo archive checksum mismatch')
    target = ROOT / '.tools' / 'rojo'
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        target.write_bytes(archive.read('rojo'))
    target.chmod(0o755)
    print('Installed Rojo ' + lock['version'])


if __name__ == '__main__':
    main()
