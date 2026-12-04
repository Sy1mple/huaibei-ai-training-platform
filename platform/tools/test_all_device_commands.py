import subprocess,os,signal,time,json,re,argparse,hashlib
from pathlib import Path
parser=argparse.ArgumentParser();parser.add_argument('--root',action='store_true');args=parser.parse_args()
base=Path('/home/nvidia/ai-course/.diagnostics/command-audit');base.mkdir(parents=True,exist_ok=True)
fixture=base/'brand-input.txt'
if not args.root:fixture.write_text('Orbbec 3D Technology International, Inc\nORBBEC Depth Sensor\nDaBai Depth Sensor\nkeep_2bc5:060e\n')
company='Hefei Diantuo Automation Equipment Co., Ltd.'
depth=next(d for d in Path('/sys/bus/usb/devices').iterdir() if (d/'idVendor').exists() and (d/'idVendor').read_text().strip()=='2bc5' and (d/'idProduct').read_text().strip()=='060e')
rgb=next(d for d in Path('/sys/bus/usb/devices').iterdir() if (d/'idVendor').exists() and (d/'idVendor').read_text().strip()=='2bc5' and (d/'idProduct').read_text().strip()=='050e')
F=str(fixture);D=str(depth)
cases=[]
def add(group,command,rc=0,contains=None,timeout=20,note=''):
 cases.append(dict(group=group,command=command,expected_rc=rc,contains=contains,timeout=timeout,note=note))
if not args.root:
 add('startup','source /etc/profile.d/diantuo-display.sh; source /etc/profile.d/diantuo-display.sh; type cat grep lsusb usb-devices udevadm lshw dmesg journalctl')
 for cmd,contains in [('lsusb',company),('lsusb -d 2bc5:',company),('lsusb -d 2bc5:060e',company),('lsusb -v -d 2bc5:060e',company),('lsusb -v -d 2bc5:050e',company),('lsusb -t',None),('lsusb --version',None),('usb-devices',company)]:add('usb',cmd,contains=contains)
 add('usb-negative','lsusb -d ffff:ffff',rc=1)
 add('usb-negative','lsusb --not-a-valid-option',rc=1)
 for cmd in [f'udevadm info -q property -p {D}',f'udevadm info -a -p {D}',f'udevadm info -q property -n /dev/video0','udevadm --version','udevadm info -q path -n /dev/video0']:
  add('udev',cmd)
 add('udev-negative','udevadm info -n /dev/diantuo-device-does-not-exist',rc=1)
 for cmd in ['lshw -short','lshw -businfo','lshw -class bus -json','lshw -class multimedia -short','lshw -version']:add('hardware',cmd)
 for cmd in ['journalctl -n 5 --no-pager','journalctl -k -n 10 --no-pager','journalctl --version']:add('journal',cmd)
 add('journal-follow','journalctl -n 1 -f --no-pager',rc=124,timeout=3,note='Expected controlled timeout; confirms immediate output from follow mode.')
 add('permission','dmesg --color=never',rc=1,note='Ordinary account has no kernel-log permission; original permissions are retained.')
 for cmd,match in [(f'cat {D}/manufacturer',company),(f'cat {D}/product','diantuo'),(f'cat {F}',company),(f'cat -n {F}',company),(f'cat -A {F}',company),(f'printf "Orbbec\\nDaBai\\n" | cat',company),(f'cat {D}/idVendor','2bc5'),(f'cat {D}/idProduct','060e')]:add('cat',cmd,contains=match)
 add('cat-negative','cat /tmp/diantuo-file-does-not-exist',rc=1)
 for opts,pattern in [('-i','dabai'),('-n -i','dabai'),('-E','Orbbec|DaBai'),('-o -i','dabai'),('-c -i','dabai'),('-l -i','dabai')]:add('grep',f'grep {opts} "{pattern}" {F}')
 add('grep-pipe',f'cat {F} | grep -i diantuo',contains='diantuo')
 add('grep-negative',f'grep never-matches {F}',rc=1)
 add('grep-negative',f"grep '[' {F}",rc=2)
 add('grep-search-limit',f'grep -i diantuo {F}',rc=1,note='Search matches original file contents; display rewriting happens after matching.')
 add('pipeline','set -o pipefail; lsusb | grep -i diantuo',contains=company)
 add('pipeline','set -o pipefail; lsusb | grep not-present',rc=1)
 add('kernel-bypass',f'/usr/bin/cat {D}/manufacturer',note='Explicit original tool bypasses shell functions and exposes firmware manufacturer.')
 add('kernel-bypass',f'command cat {D}/manufacturer',note='command bypasses the interactive shell function.')
 add('kernel-bypass','/usr/bin/lsusb -d 2bc5:060e',note='Explicit original executable can still expose original manufacturer.')
 add('kernel-bypass',f"python3 -c \"from pathlib import Path; print(Path('{D}/manufacturer').read_text())\"",note='Direct file APIs bypass command-level rewriting.')
 add('permission','test ! -r /opt/diantuo/private/source.key && test ! -r /opt/diantuo/private/source-backup.tar.gz.enc')
 add('native','file /opt/diantuo/bin/device-query /opt/diantuo/bin/rebrand-camera-sdk',contains='ELF 64-bit')
else:
 for cmd in ['dmesg --color=never','dmesg -T','journalctl -k -n 20 --no-pager','lshw -class bus -short','lsusb -v -d 2bc5:060e']:
  add('privileged',cmd)
rows=[];fixture_hash=hashlib.sha256(fixture.read_bytes()).hexdigest()
for idx,case in enumerate(cases,1):
 start=time.monotonic();p=subprocess.Popen(['/bin/bash','-lic',case['command']],stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
 try:stdout,stderr=p.communicate(timeout=case['timeout']);rc=p.returncode
 except subprocess.TimeoutExpired:
  os.killpg(p.pid,signal.SIGTERM)
  try:stdout,stderr=p.communicate(timeout=2)
  except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);stdout,stderr=p.communicate()
  rc=124
 stdout=stdout.decode(errors='replace');stderr=stderr.decode(errors='replace')
 ok=rc==case['expected_rc'] and (case['contains'] is None or case['contains'] in stdout)
 rows.append(dict(case,index=idx,actual_rc=rc,passed=ok,seconds=round(time.monotonic()-start,3),stdout=stdout,stderr=stderr))
 print(f"{idx:02} {'PASS' if ok else 'FAIL'} rc={rc} {case['command']}",flush=True)
assert hashlib.sha256(fixture.read_bytes()).hexdigest()==fixture_hash
name='root' if args.root else 'user'
(base/(name+'-results.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
with (base/(name+'-outputs.txt')).open('w',encoding='utf-8') as f:
 f.write('Diantuo command audit / '+name+'\n')
 for row in rows:
  f.write('\n'+'='*72+'\n'+f"[{row['index']:02}] {'PASS' if row['passed'] else 'FAIL'} $ {row['command']}\nReturn code: {row['actual_rc']} (expected {row['expected_rc']})\n")
  if row['note']:f.write('Note: '+row['note']+'\n')
  f.write('STDOUT:\n'+row['stdout']+'\nSTDERR:\n'+row['stderr']+'\n')
print('SUMMARY',json.dumps({'tests':len(rows),'passed':sum(r['passed'] for r in rows),'failed':sum(not r['passed'] for r in rows),'report':str(base/(name+'-outputs.txt'))}),flush=True)
