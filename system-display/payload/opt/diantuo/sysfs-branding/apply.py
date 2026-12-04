#!/usr/bin/python3
from pathlib import Path
import subprocess, json, fcntl
base=Path('/opt/diantuo/sysfs-branding')
lock=open('/run/diantuo-usb-brand.lock','w')
fcntl.flock(lock,fcntl.LOCK_EX)
state=Path('/run/diantuo-usb-brand.json')
old=json.loads(state.read_text()) if state.exists() else {}
if isinstance(old,list): old={x:None for x in old}
wanted={}
devices=[]
generations={}
for d in Path('/sys/bus/usb/devices').iterdir():
 try:
  if (d/'idVendor').read_text().strip()!='2bc5': continue
  pid=(d/'idProduct').read_text().strip()
  if pid not in ('050e','060e'): continue
  d=d.resolve()
 except (FileNotFoundError,NotADirectoryError): continue
 devices.append(d)
 generation=(d/'devnum').read_text().strip()
 for attr,source in [('manufacturer','manufacturer'),('product','product-'+pid)]:
  if (d/attr).exists(): wanted[str(d/attr)]=str(base/source)
 for p in d.rglob('interface'):
  wanted[str(p)]=str(base/('interface-depth' if pid=='060e' else 'interface-rgb'))
 for p in d.rglob('video4linux/*/name'):
  wanted[str(p)]=str(base/'video-name')
for target in wanted:
 for d in devices:
  if target.startswith(str(d)+'/'):
   generations[target]=(d/'devnum').read_text().strip();break
for target in old:
 if target not in wanted or old[target]!=generations.get(target):
  subprocess.run(['/bin/umount','-l',target],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
changed=False
for target,source in wanted.items():
 if subprocess.run(['/usr/bin/mountpoint','-q',target]).returncode==0: continue
 subprocess.run(['/bin/mount','--bind',source,target],check=True)
 subprocess.run(['/bin/mount','-o','remount,bind,ro',target],check=True)
 changed=True
temp=state.with_suffix('.tmp')
temp.write_text(json.dumps(generations))
temp.replace(state)
if changed:
 for d in devices:
  subprocess.run(['/usr/bin/udevadm','trigger','--action=change',str(d)],check=True)
  for p in d.rglob('uevent'):
   if not (p.parent/'subsystem').exists() or (p.parent/'subsystem').resolve().name!='video4linux':continue
   subprocess.run(['/usr/bin/udevadm','trigger','--action=change',str(p.parent)],check=True)
