"""Run the same transactional deployment locally on the target board."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def main():
    if not hasattr(os, 'geteuid') or os.geteuid() != 0:
        raise SystemExit('Run with sudo on the matching Jetson board.')
    release = ROOT/'distributor/release'
    if not (release/'platform.tar.gz').is_file():
        raise SystemExit('Run python3 fetch_release.py before installation.')
    subprocess.run([sys.executable, str(ROOT/'distributor/remote_install.py'),
                    '--payload', str(release/'platform.tar.gz'),
                    '--manifest', str(release/'manifest.json'),
                    '--install-prerequisites'], check=True)


if __name__ == '__main__':
    main()
