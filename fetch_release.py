"""Fetch immutable public runtime assets; no GitHub token is required."""
from pathlib import Path
import hashlib
import json
import urllib.request

ROOT = Path(__file__).resolve().parent
BASE = 'https://github.com/Sy1mple/huaibei-ai-training-platform/releases/download/v2026.12.04'


def checksum(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(8*1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    root = ROOT/'distributor/release'
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    assets = [{'file': 'platform.tar.gz', 'sha256': manifest['sha256']}, *manifest['integrations']]
    for asset in assets:
        target = root/asset['file']
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and checksum(target) == asset['sha256']:
            print('VERIFIED', target.name, flush=True)
            continue
        partial = target.with_name(target.name+'.part')
        url = BASE+'/'+target.name
        print('DOWNLOADING', target.name, flush=True)
        try:
            with urllib.request.urlopen(url, timeout=120) as source, partial.open('wb') as output:
                total = int(source.headers.get('Content-Length', 0))
                sent = 0
                last = -1
                while True:
                    block = source.read(4*1024*1024)
                    if not block:
                        break
                    output.write(block)
                    sent += len(block)
                    percent = sent*100//max(total, 1)
                    if total and percent//5 != last:
                        print(str(min(percent, 100))+'%', flush=True)
                        last = percent//5
            if checksum(partial) != asset['sha256']:
                raise RuntimeError('Downloaded asset failed SHA-256 verification')
            partial.replace(target)
        finally:
            if partial.exists():
                partial.unlink()
        print('VERIFIED', target.name, flush=True)
    print('Runtime assets ready. Run the distributor or install_here.py.', flush=True)


if __name__ == '__main__':
    main()
