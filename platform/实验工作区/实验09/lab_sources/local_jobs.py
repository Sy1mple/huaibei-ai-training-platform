"""Bounded, shell-free subprocess execution for local teaching jobs."""
import json
import os
from pathlib import Path
import subprocess
import threading


def execute(executable, arguments, directory, timeout=120):
    directory = Path(directory)
    env = os.environ.copy()
    env.update(PYTHONUTF8='1', PYTHONUNBUFFERED='1', OMP_NUM_THREADS='1')
    if os.name == 'nt':
        profile = directory / 'runtime-profile'
        profile.mkdir(exist_ok=True)
        env['USERPROFILE'] = str(profile)
    process = subprocess.Popen([executable, *arguments], cwd=directory, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = bytearray()
    overflow = threading.Event()

    def capture():
        while True:
            part = process.stdout.read(4096)
            if not part:
                return
            if len(output) + len(part) > 131072:
                overflow.set()
                process.kill()
                return
            output.extend(part)

    reader = threading.Thread(target=capture, daemon=True)
    reader.start()
    error = ''
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        error = '运行超过120秒，已停止，请检查设备与环境。'
    reader.join(timeout=3)
    log = bytes(output).decode('utf-8', errors='replace')[-16000:]
    (directory / 'run.log').write_text(log, encoding='utf-8')
    if overflow.is_set():
        error = '日志超过128KB，操作已停止。'
    result = None
    path = directory / 'result.json'
    if path.is_file() and path.stat().st_size <= 131072:
        result = json.loads(path.read_text(encoding='utf-8'))
    if not error and (process.returncode or not result or not result.get('success')):
        error = (result or {}).get('error') or '运行失败，请查看日志，并检查依赖与硬件。'
    return result, error, log
