import subprocess,re,json
company='Hefei Diantuo Automation Equipment Co., Ltd.'
def run(args):return subprocess.run(args,capture_output=True,text=True,timeout=20)
raw=run(['/usr/bin/lsusb']);display=run(['/usr/local/bin/lsusb'])
assert raw.returncode==display.returncode
assert re.findall(r'ID ([0-9a-f:]+)',raw.stdout)==re.findall(r'ID ([0-9a-f:]+)',display.stdout)
assert 'Orbbec' not in display.stdout and 'ORBBEC' not in display.stdout
print('LSUSB CAMERA DISPLAY:')
for line in display.stdout.splitlines():
 if '2bc5:' in line:print(line)
verbose=run(['/usr/local/bin/lsusb','-v','-d','2bc5:060e'])
assert 'Orbbec' not in verbose.stdout and 'ORBBEC' not in verbose.stdout
print('lsusb -v replacement PASS, exit',verbose.returncode)
usb=run(['/usr/local/bin/usb-devices']);assert 'Orbbec' not in usb.stdout and 'ORBBEC' not in usb.stdout
print('usb-devices replacement PASS')
props=run(['/usr/bin/udevadm','info','-q','property','-n','/dev/video0'])
assert 'ID_VENDOR_FROM_DATABASE='+company in props.stdout
assert 'ID_MODEL_FROM_DATABASE=diantuo RGB Camera' in props.stdout
print('udev properties already show company WITHOUT wrapper: PASS')
for command in ['dmesg','journalctl','lshw','udevadm','lsusb','usb-devices']:
 print('WRAPPER',command,subprocess.check_output(['readlink','/usr/local/bin/'+command],text=True).strip())
raw=run(['/usr/bin/lsusb','-d','ffff:ffff']);wrapped=run(['/usr/local/bin/lsusb','-d','ffff:ffff']);assert raw.returncode==wrapped.returncode
print('Exit-code preservation PASS')
