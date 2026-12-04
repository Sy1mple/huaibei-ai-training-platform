"""Inspect release integrity and archive safety without installing anything."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import tarfile

from remote_install import archive_name, validate_symlink, verified_addons

ROOT = Path(__file__).resolve().parent


def main():
    manifest = json.loads((ROOT/'release/manifest.json').read_text(encoding='utf-8'))
    addons = verified_addons(manifest, ROOT/'release/manifest.json')
    payload = ROOT/'release/platform.tar.gz'
    digest = hashlib.sha256()
    with payload.open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''):
            digest.update(block)
    assert digest.hexdigest() == manifest['sha256'], 'Payload checksum mismatch'
    names = set()
    notebooks = []
    private = {'.ssh', '.course-access', '.env', 'credentials.json', 'id_rsa', 'id_ed25519', 'authorized_keys'}
    with tarfile.open(payload, 'r|gz') as archive:
        for member in archive:
            path = archive_name(member.name)
            assert not private.intersection(path.parts), 'Private path found in archive'
            assert not member.name.startswith('ai-course/task01-app/data/')
            assert not member.name.startswith('ai-course/backend/runs/')
            assert member.uname == member.gname == ''
            assert member.uid == member.gid == 0
            if member.issym():
                validate_symlink(member)
            if member.islnk():
                archive_name(member.linkname)
            names.add(member.name)
            if len(path.parts) == 4 and path.parts[:2] == ('ai-course', '实验工作区') and path.suffix == '.ipynb':
                notebooks.append(member.name)
    for name in ['ai-course/task01-app/server.py', 'ai-course/backend/api.py', 'ai-course/backend/depth.py',
                 'ai-course/.venv/pyvenv.cfg', 'ai-course/.venv-paddle-gpu/pyvenv.cfg',
                 'ai-course/.venv/share/jupyter/kernels/paddle-gpu/kernel.json',
                 'ai-course/dabai-sdk/experiment/SDK/lib/libdiantuoSDK.so',
                 'ai-course/backend/whisper-cuda/build-gpu/bin/whisper-cli',
                 'config/ai-course.conf', 'config/ai-course-microcourses.conf',
                 'config/ai-course-training-materials.conf']:
        assert name in names, 'Missing required release file: '+name
    assert len(notebooks) == 117, 'Unexpected notebook count'
    assert any(name.startswith('frontend/') for name in names)
    assert any(name.startswith('ai-course/backend/models/') and name.endswith('.engine') for name in names)
    result = {'integrity': 'passed', 'archive_safety': 'passed', 'private_paths': 'not included',
              'entry_count': len(names), 'notebook_count': len(notebooks), 'bytes': payload.stat().st_size,
              'integrations': sorted(addons)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    (ROOT/'release-validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
