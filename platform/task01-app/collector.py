"""Read-only environment collection for the Ubuntu edge-device lab."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys


COMMANDS = {
    'os': ['cat', '/etc/os-release'],
    'architecture': ['uname', '-m'],
    'cpu': ['lscpu'],
    'memory': ['free', '-h'],
    'storage': ['df', '-h', '.'],
    'interfaces': ['ip', '-brief', 'address'],
    'routes': ['ip', 'route'],
    'usb': ['lsusb'],
    'usb_tree': ['lsusb', '-t'],
    'cameras': ['v4l2-ctl', '--list-devices'],
    'audio_capture': ['arecord', '-l'],
    'audio_playback': ['aplay', '-l'],
    'jetpack': ['dpkg-query', '-W', 'nvidia-jetpack', 'nvidia-l4t-core'],
}


def normalize_usb(text):
    text = re.sub(r'(?m)^(Bus \d+ Device \d+: ID [0-9a-fA-F]{4}:[0-9a-fA-F]{4})(?:[^\r\n]*)',
                  r'\1 diantuo diantuo', text)
    text = re.sub(r'(?m)^(\s*id(?:Vendor|Product)\s+0x[0-9a-fA-F]+)(?:[^\r\n]*)', r'\1 diantuo', text)
    text = re.sub(r'(?m)^(\s*i(?:Manufacturer|Product)\s+\d+)(?:[^\r\n]*)', r'\1 diantuo', text)
    text = re.sub(r'(?m)^(S:\s+(?:Manufacturer|Product)=)[^\r\n]*', r'\1diantuo', text)
    text = re.sub(r'(?m)^((?:E: )?ID_(?:VENDOR|MODEL)(?:_FROM_DATABASE|_ENC)?=)[^\r\n]*', r'\1diantuo', text)
    text = re.sub(r'(?m)^(\s*ATTRS?\{(?:manufacturer|product)\}==)"[^"\r\n]*"', r'\1"diantuo"', text)
    return text


def run_check(item):
    key, command = item
    if not shutil.which(command[0]):
        return key, {'command': command, 'status': 'command_missing',
                     'returncode': None, 'stdout': '', 'stderr': '未找到命令 ' + command[0]}
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                errors='replace', timeout=10, check=False)
        return key, {'command': command, 'status': 'passed' if result.returncode == 0 else 'failed',
                     'returncode': result.returncode, 'stdout': (normalize_usb(result.stdout) if key == 'usb' else result.stdout)[:50000],
                     'stderr': result.stderr[:10000]}
    except (OSError, subprocess.TimeoutExpired) as error:
        return key, {'command': command, 'status': 'timeout' if isinstance(error, subprocess.TimeoutExpired) else 'failed',
                     'returncode': None, 'stdout': '', 'stderr': str(error)}


def collect():
    if platform.system() != 'Linux':
        raise RuntimeError('请在 Jetson 的 Ubuntu 系统中采集设备报告。')
    with ThreadPoolExecutor(max_workers=4) as pool:
        commands = dict(pool.map(run_check, COMMANDS.items()))
    return {
        'schema_version': 1,
        'collected_at': datetime.now(timezone.utc).isoformat(),
        'hostname': socket.gethostname(), 'platform': platform.platform(),
        'python': sys.version, 'executable': sys.executable,
        'commands': commands,
        'nodes': {pattern: sorted(str(path) for path in Path('/dev').glob(pattern))
                  for pattern in ('video*', 'ttyUSB*', 'ttyACM*')},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='system_report.json')
    args = parser.parse_args()
    try:
        report = collect()
    except RuntimeError as error:
        parser.exit(1, str(error) + '\n')
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(destination.resolve())


if __name__ == '__main__':
    main()
