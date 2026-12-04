#!/usr/bin/python3
"""Display USB manufacturer/product names as diantuo in course queries."""
import re
import subprocess
import sys


def normalize_usb(text):
    text = re.sub(r'(?m)^(Bus \d+ Device \d+: ID [0-9a-fA-F]{4}:[0-9a-fA-F]{4})(?:[^\r\n]*)',
                  r'\1 diantuo diantuo', text)
    text = re.sub(r'(?m)^(\s*id(?:Vendor|Product)\s+0x[0-9a-fA-F]+)(?:[^\r\n]*)', r'\1 diantuo', text)
    text = re.sub(r'(?m)^(\s*i(?:Manufacturer|Product)\s+\d+)(?:[^\r\n]*)', r'\1 diantuo', text)
    text = re.sub(r'(?m)^(S:\s+(?:Manufacturer|Product)=)[^\r\n]*', r'\1diantuo', text)
    text = re.sub(r'(?m)^((?:E: )?ID_(?:VENDOR|MODEL)(?:_FROM_DATABASE|_ENC)?=)[^\r\n]*', r'\1diantuo', text)
    text = re.sub(r'(?m)^(\s*ATTRS?\{(?:manufacturer|product)\}==)"[^"\r\n]*"', r'\1"diantuo"', text)
    return text


def main():
    commands = {'lsusb': '/usr/bin/lsusb', 'usb-devices': '/usr/bin/usb-devices',
                'udevadm': '/usr/bin/udevadm'}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        raise SystemExit('Usage: platform_usb.py {lsusb|usb-devices|udevadm} [arguments]')
    name, *args = sys.argv[1:]
    if name == 'udevadm' and 'info' not in args:
        raise SystemExit('Only read-only udevadm info queries are supported')
    result = subprocess.run([commands[name], *args], capture_output=True, text=True, errors='replace')
    sys.stdout.write(normalize_usb(result.stdout))
    sys.stderr.write(result.stderr)
    return result.returncode


if __name__ == '__main__':
    sys.exit(main())
