"""Board-side transactional installer. No connection credentials are accepted or saved."""
from pathlib import Path, PurePosixPath
import argparse
import ctypes.util
import hashlib
import json
import os
import platform
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import uuid

OLD_ROOT = '/home/nvidia/ai-course'
ADDONS = {'sdk': 'diantuo-sdk-modified-jetson-arm64.sh',
          'command_display': 'diantuo-command-display.run'}
NEEDED = {'nginx': 'nginx', 'arecord': 'alsa-utils',
          'lsusb': 'usbutils', 'ip': 'iproute2', 'espeak-ng': 'espeak-ng'}


def output(event, **fields):
    try:
        print(json.dumps({'event': event, **fields}, ensure_ascii=False), flush=True)
    except (BrokenPipeError, OSError):
        # A lost controller connection must not interrupt a switch/rollback.
        pass


def read_os():
    result = {}
    for line in Path('/etc/os-release').read_text().splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            result[k] = v.strip('"')
    return result


def preflight():
    import pwd
    os_info = read_os()
    l4t = Path('/etc/nv_tegra_release')
    driver = l4t.read_text().splitlines()[0] if l4t.exists() else ''
    try:
        version = subprocess.check_output(
            ['/usr/bin/python3', '-c', "import sys;sys.path.append('/usr/lib/python3.10/dist-packages');import tensorrt;print(tensorrt.__version__)"],
            stderr=subprocess.DEVNULL, timeout=15, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        version = ''
    errors = []
    try:
        pwd.getpwnam('nvidia')
    except KeyError:
        errors.append('系统包装检查需要目标板保留 nvidia 普通账号')
    if platform.machine() not in ('aarch64', 'arm64'):
        errors.append('需要 aarch64 Jetson 开发板')
    if os_info.get('VERSION_ID') != '22.04':
        errors.append('需要 Ubuntu 22.04')
    if sys.version_info[:2] != (3, 10):
        errors.append('需要系统 Python 3.10')
    if not driver.startswith('# R36 '):
        errors.append('需要 JetPack/L4T R36 系列')
    if version != '10.3.0':
        errors.append('需要与发布包匹配的 TensorRT 10.3.0')
    missing = {pkg for cmd, pkg in NEEDED.items()
               if not shutil.which(cmd) and not (cmd == 'espeak-ng' and shutil.which('espeak'))}
    return {'compatible': not errors, 'errors': errors,
            'missing_packages': sorted(missing),
            'free_bytes': shutil.disk_usage('/home').free,
            'architecture': platform.machine(), 'tensorrt': version}


def verify_environment(lock_path):
    """Require the same board/GPU baseline instead of silently accepting drift."""
    lock = json.loads(Path(lock_path).read_text(encoding='utf-8-sig'))
    model = Path('/proc/device-tree/model').read_text().strip('\x00\n')
    if model != lock['board_model']:
        raise RuntimeError('目标开发板型号与基准机不一致，不能保证 TensorRT 引擎一致性')
    critical = lock['critical_system_packages']
    rows = subprocess.check_output(['dpkg-query', '-W', '-f=${Package}\t${Version}\n', *critical], text=True)
    actual = dict(row.split('\t', 1) for row in rows.splitlines())
    mismatched = [name for name, version in critical.items() if actual.get(name) != version]
    if mismatched:
        raise RuntimeError('底层环境版本与发布基准不一致：'+', '.join(mismatched))


def archive_name(name):
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or not p.parts or '\\' in name or '\x00' in name:
        raise ValueError('发布包包含不安全路径')
    if p.parts[0] not in ('ai-course', 'frontend', 'config'):
        raise ValueError('发布包包含未知目录')
    return p


def validate_symlink(member):
    link = PurePosixPath(member.linkname)
    if link.is_absolute():
        if member.linkname not in ('/usr/bin/python3', '/usr/bin/python3.10') and not member.linkname.startswith(OLD_ROOT+'/'):
            raise ValueError('发布包含未授权的绝对符号链接')
    else:
        # Validate lexically: a valid python -> python3 -> /usr/bin/python3
        # chain must not be rejected after the second link is created.
        archive_name(posixpath.normpath(str(PurePosixPath(member.name).parent/link)))


def extract_release(payload, destination):
    """Create symlinks last, so extraction cannot write through a link."""
    with tarfile.open(payload, 'r:gz') as archive:
        members = archive.getmembers()
        for m in members:
            archive_name(m.name)
            if not (m.isfile() or m.isdir() or m.issym() or m.islnk()):
                raise ValueError('发布包包含设备或特殊文件')
        for m in members:
            target = destination.joinpath(*archive_name(m.name).parts)
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(m) as source, target.open('wb') as stream:
                    shutil.copyfileobj(source, stream, 1024*1024)
                target.chmod(m.mode & 0o777 & ~0o022 or 0o600)
        hard = [m for m in members if m.islnk()]
        for _ in range(len(hard)+1):
            pending = []
            for m in hard:
                source = destination.joinpath(*archive_name(m.linkname).parts)
                if not source.exists():
                    pending.append(m)
                    continue
                if source.is_symlink():
                    raise ValueError('无效硬链接')
                target = destination.joinpath(*archive_name(m.name).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.link(source, target)
            hard = pending
            if not hard:
                break
        if hard:
            raise ValueError('无法解析发布包硬链接')
        for m in members:
            if not m.issym():
                continue
            validate_symlink(m)
            target = destination.joinpath(*archive_name(m.name).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(m.linkname)


def relocate(app, final):
    old = OLD_ROOT.encode()
    new = str(final).encode()
    text_suffixes = {'.py', '.json', '.ipynb', '.html', '.js', '.css', '.sh', '.cfg', '.conf', '.xml', '.pth', '.txt'}
    for folder, dirs, files in os.walk(app, followlinks=False):
        for name in dirs+files:
            p = Path(folder)/name
            if p.is_symlink():
                value = os.readlink(p)
                if value.startswith(OLD_ROOT+'/'):
                    p.unlink()
                    p.symlink_to(str(final)+value[len(OLD_ROOT):])
        for name in files:
            p = Path(folder)/name
            if p.is_symlink() or p.stat().st_size > 24*1024*1024:
                continue
            if p.suffix not in text_suffixes and p.parent.name != 'bin':
                continue
            data = p.read_bytes()
            if b'\x00' not in data and old in data:
                p.write_bytes(data.replace(old, new))


def set_owner(tree, uid, gid):
    for folder, dirs, files in os.walk(tree, followlinks=False):
        os.chown(folder, uid, gid)
        os.chmod(folder, 0o755)
        for name in dirs+files:
            os.chown(Path(folder)/name, uid, gid, follow_symlinks=False)


def unit_text(kind, app, uid, groups):
    command = (f'{app}/.venv/bin/python {app}/task01-app/server.py --host 127.0.0.1 --port 8778 --lab-port-base 8921'
               if kind == 'portal' else f'{app}/.venv/bin/python {app}/backend/api.py')
    work = app if kind == 'portal' else app/'backend'
    return (f'[Unit]\nDescription=Diantuo AI course {kind}\nAfter=network.target\n'
            f'[Service]\nType=simple\nUser={uid}\nSupplementaryGroups={" ".join(groups)}\n'
            f'Environment="LD_LIBRARY_PATH={library_path(app)}"\n'
            f'WorkingDirectory={work}\nExecStart={command}\nRestart=on-failure\nRestartSec=3\n'
            'KillMode=control-group\n[Install]\nWantedBy=multi-user.target\n')


def library_path(app):
    return ':'.join(str(app/p) for p in [
        'backend/whisper-cuda/build-gpu/bin',
        'backend/whisper-cuda/build/src', 'backend/whisper-cuda/build/ggml/src',
        'backend/whisper-cuda/build/ggml/src/ggml-cuda',
        'dabai-sdk/experiment/SDK/lib'])+':/usr/local/cuda/lib64:/usr/lib/aarch64-linux-gnu'


def runtime_check(app, identity, groups):
    import grp
    env = {**os.environ, 'HOME': identity.pw_dir, 'LD_LIBRARY_PATH': library_path(app)}
    gids = sorted({identity.pw_gid, *(grp.getgrnam(g).gr_gid for g in groups)})
    def as_user():
        os.setgroups(gids)
        os.setgid(identity.pw_gid)
        os.setuid(identity.pw_uid)
    snippets = [
        (app/'.venv/bin/python', "import sys,ctypes,nbformat,cv2,numpy;sys.path.insert(0,'"+str(app/"backend")+"');import depth,engine;ctypes.CDLL(depth.LIB);r=engine.image('"+str(app/'backend/lena.jpg')+"','classification');assert r['top5'];print('PYTHON_CAMERA_SDK_AND_TENSORRT_OK')"),
        (app/'.venv-paddle-gpu/bin/python', "import paddle;paddle.set_device('gpu:0');x=paddle.to_tensor([1.,2.])+1;assert 'gpu:0' in str(x.place);print('PADDLE_GPU_OK')")]
    for executable, code in snippets:
        r = subprocess.run([str(executable), '-c', code], env=env, cwd=app,
                           preexec_fn=as_user, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=90)
        if r.returncode:
            raise RuntimeError('运行环境或 GPU 检查失败：'+r.stdout[-1800:])
    whisper = app/'backend/whisper-cuda/build-gpu/bin/whisper-cli'
    if not whisper.is_file():
        raise RuntimeError('语音识别运行程序缺失')
    links = subprocess.run(['ldd', str(whisper)], env=env, capture_output=True, text=True, timeout=15)
    if links.returncode or 'not found' in links.stdout:
        raise RuntimeError('语音识别运行库缺失')
    output('runtime_ok')


def health_check():
    for i in range(50):
        try:
            body = json.load(urllib.request.urlopen('http://127.0.0.1:8780/api/v2/health', timeout=3))
            if body.get('status') == 'ok':
                break
        except Exception:
            pass
        time.sleep(.4)
    else:
        raise RuntimeError('平台后端健康检查未通过')
    for address in ['http://127.0.0.1:8777/courses', 'http://127.0.0.1:8777/api/v2/health']:
        with urllib.request.urlopen(address, timeout=15) as response:
            if response.status != 200:
                raise RuntimeError('平台入口检查失败')


def install(args):
    import grp
    import pwd
    if os.geteuid() != 0:
        raise RuntimeError('安装需要 sudo 权限')
    check = preflight()
    if not check['compatible']:
        raise RuntimeError('；'.join(check['errors']))
    manifest = json.loads(Path(args.manifest).read_text())
    environment = manifest.get('environment_lock')
    if environment:
        lock_path = Path(args.manifest).parent/'environment-lock.json'
        if hashlib.sha256(lock_path.read_bytes()).hexdigest() != environment['sha256']:
            raise RuntimeError('环境锁定文件校验失败')
        verify_environment(lock_path)
        output('environment_pinned')
    addons = verified_addons(manifest, args.manifest)
    h = hashlib.sha256()
    with Path(args.payload).open('rb') as stream:
        for chunk in iter(lambda: stream.read(8*1024*1024), b''):
            h.update(chunk)
    if h.hexdigest() != manifest['sha256']:
        raise RuntimeError('上传文件校验失败')
    if check['free_bytes'] < 12*1024**3:
        raise RuntimeError('目标磁盘剩余空间不足 12 GiB')
    if check['missing_packages']:
        if not args.install_prerequisites:
            raise RuntimeError('缺少系统组件，请允许安装系统依赖后重试')
        output('system_packages')
        env = {**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'}
        subprocess.run(['apt-get', '-o', 'Acquire::Retries=1', '-o', 'Acquire::http::Timeout=30', 'update'], check=True, env=env, timeout=300)
        subprocess.run(['apt-get', '-y', '-o', 'Dpkg::Options::=--force-confold', 'install',
                        *check['missing_packages']], check=True, env=env, timeout=600)
    uid = int(os.environ.get('SUDO_UID', os.getuid()))
    identity = pwd.getpwuid(uid) if uid else pwd.getpwnam('nvidia')
    if identity.pw_uid == 0 or not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_$-]*', identity.pw_name):
        raise RuntimeError('未找到可用的普通运行账号')
    home = Path(identity.pw_dir)
    final = home/'ai-course'
    stamp = time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]
    staging = home/('.diantuo-staging-'+stamp)
    staging.mkdir(mode=0o700)
    output('extracting')
    extract_release(Path(args.payload), staging)
    app = staging/'ai-course'
    integrate_sdk(app, addons['sdk'])
    relocate(app, final)
    set_owner(app, identity.pw_uid, identity.pw_gid)
    groups = [g for g in ['audio', 'video', 'dialout', 'render'] if _group_exists(g)]
    configurations = {
        Path('/etc/systemd/system/ai-course.service'): unit_text('portal', final, identity.pw_uid, groups).encode(),
        Path('/etc/systemd/system/ai-course-backend.service'): unit_text('backend', final, identity.pw_uid, groups).encode(),
    }
    for name in ['ai-course.conf', 'ai-course-microcourses.conf', 'ai-course-training-materials.conf']:
        path = Path('/etc/nginx/conf.d' if name == 'ai-course.conf' else '/etc/nginx/snippets')/name
        configurations[path] = (staging/'config'/name).read_bytes()
    admin = Path('/opt/diantuo/platform-deploy')
    admin.mkdir(parents=True, exist_ok=True)
    admin.chmod(0o700)
    backup = admin/'backups'/stamp
    backup.mkdir(parents=True, mode=0o700)
    existed = {}
    for p in configurations:
        existed[p] = p.exists()
        if p.exists():
            q = backup/str(p).lstrip('/')
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, q)
    active = {unit: subprocess.run(['systemctl', 'is-active', '--quiet', unit]).returncode == 0
              for unit in ['ai-course.service', 'ai-course-backend.service']}
    previous = home/('ai-course.before-'+stamp)
    web = Path('/var/www/ai-course')
    old_web = Path('/var/www/ai-course.before-'+stamp)
    switched = web_switched = False
    try:
        output('switching')
        subprocess.run(['systemctl', 'stop', 'ai-course.service', 'ai-course-backend.service'], check=False)
        if final.exists() or final.is_symlink():
            final.rename(previous)
        app.rename(final)
        switched = True
        if web.exists() or web.is_symlink():
            web.rename(old_web)
        web.parent.mkdir(parents=True, exist_ok=True)
        (staging/'frontend').rename(web)
        web_switched = True
        for folder, dirs, files in os.walk(web):
            os.chmod(folder, 0o755)
            for name in files:
                p = Path(folder)/name
                if not p.is_symlink():
                    p.chmod(0o644)
        for path, data in configurations.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o644)
        subprocess.run(['nginx', '-t'], check=True)
        runtime_check(final, identity, groups)
        integrate_display(addons['command_display'])
        subprocess.run(['systemctl', 'daemon-reload'], check=True)
        subprocess.run(['systemctl', 'enable', '--now', 'ai-course-backend.service', 'ai-course.service', 'nginx.service'], check=True)
        subprocess.run(['systemctl', 'reload', 'nginx.service'], check=True)
        health_check()
    except BaseException:
        output('rolling_back')
        subprocess.run(['systemctl', 'stop', 'ai-course.service', 'ai-course-backend.service'], check=False)
        if switched and (final.exists() or final.is_symlink()):
            failed = home/('ai-course.failed-'+stamp)
            final.rename(failed)
            if not failed.is_symlink():
                failed.chmod(0o700)
        if previous.exists() or previous.is_symlink():
            previous.rename(final)
        if web_switched and web.exists():
            web.rename(Path('/var/www/ai-course.failed-'+stamp))
        if old_web.exists() or old_web.is_symlink():
            old_web.rename(web)
        for path in configurations:
            q = backup/str(path).lstrip('/')
            if existed[path]:
                shutil.copy2(q, path)
            elif path.exists():
                path.unlink()
        subprocess.run(['systemctl', 'daemon-reload'], check=False)
        for unit, was_active in active.items():
            if was_active:
                subprocess.run(['systemctl', 'start', unit], check=False)
        subprocess.run(['systemctl', 'reload', 'nginx.service'], check=False)
        raise
    if previous.exists() and not previous.is_symlink():
        os.chown(previous, 0, 0)
        previous.chmod(0o700)
    if old_web.exists() and not old_web.is_symlink():
        old_web.chmod(0o700)
    (admin/'last-release.json').write_text(json.dumps({'release': manifest['release'], 'verified': True, 'port': 8777,
                                                     'integrations': ['sdk', 'command_display']}))
    (admin/'last-release.json').chmod(0o600)
    for p in backup.rglob('*'):
        if p.is_file():
            p.chmod(0o600)
        elif p.is_dir():
            p.chmod(0o700)
    output('installed', port=8777)


def _group_exists(name):
    import grp
    try:
        grp.getgrnam(name)
        return True
    except KeyError:
        return False


def verified_addons(manifest, manifest_path):
    rows = manifest.get('integrations', [])
    if len(rows) != len(ADDONS) or {row['kind'] for row in rows} != set(ADDONS):
        raise RuntimeError('发布包必须包含 SDK 和系统命令包装脚本')
    result = {}
    for row in rows:
        expected = 'addons/'+ADDONS[row['kind']]
        if row['file'] != expected:
            raise RuntimeError('集成脚本路径无效')
        path = Path(manifest_path).parent/expected
        if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            raise RuntimeError('集成脚本校验失败')
        result[row['kind']] = path
    return result


def integrate_sdk(app, installer):
    output('sdk_installing')
    prefix = app/'.integrated-sdk'
    subprocess.run(['/bin/bash', str(installer), '--prefix', str(prefix)], check=True, timeout=180)
    experiment = prefix/'experiment'
    if not (experiment/'SDK/lib/libdiantuoSDK.so').exists():
        raise RuntimeError('修改版 SDK 未提供平台所需的库')
    # Keep platform-specific Python helpers/log adapter and replace the bundled SDK assets.
    for folder, dirs, files in os.walk(experiment, followlinks=False):
        for name in dirs+files:
            source = Path(folder)/name
            target = app/'dabai-sdk/experiment'/source.relative_to(experiment)
            if (source.is_symlink() or target.is_symlink()) and (target.exists() or target.is_symlink()):
                target.unlink()
    shutil.copytree(experiment, app/'dabai-sdk/experiment', dirs_exist_ok=True, symlinks=True)
    shutil.rmtree(prefix)
    output('sdk_installed')


def integrate_display(installer):
    output('display_installing')
    subprocess.run(['/bin/sh', str(installer)], check=True, timeout=180)
    output('display_installed')


def main():
    import signal
    if hasattr(signal, 'SIGHUP'):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    parser = argparse.ArgumentParser()
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--payload')
    parser.add_argument('--manifest')
    parser.add_argument('--install-prerequisites', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    if args.preflight:
        lock = Path(__file__).parent/'environment-lock.json'
        if lock.exists():
            try:
                verify_environment(lock)
            except Exception as error:
                print(json.dumps({'compatible': False, 'errors': [str(error)]}))
                return
        print(json.dumps(preflight(), ensure_ascii=False))
        return
    if not args.payload or not args.manifest:
        parser.error('missing release payload')
    try:
        install(args)
    except Exception as error:
        output('failed', reason=str(error))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
