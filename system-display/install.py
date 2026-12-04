from pathlib import Path
import os,sys,json,shutil,subprocess,datetime,stat
if os.geteuid()!=0:raise SystemExit('Use sudo to run this installer.')
os.umask(0o077)
here=Path(__file__).resolve().parent
anchor=Path('/opt/diantuo');anchor.mkdir(parents=True,exist_ok=True);os.chown(anchor,0,0);anchor.chmod(0o755)
admin=Path('/opt/diantuo/command-display');admin.mkdir(parents=True,exist_ok=True);admin.chmod(0o700)
backup=admin/'backups'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
backup.mkdir(parents=True,mode=0o700)
saved=set()
def preserve(p):
 p=Path(p)
 if str(p) in saved:return
 saved.add(str(p))
 if p.is_symlink():
  target=backup/str(p).lstrip('/');target.parent.mkdir(parents=True,exist_ok=True);target.with_name(target.name+'.symlink.json').write_text(json.dumps(os.readlink(p)))
 elif p.is_file():
  target=backup/str(p).lstrip('/');target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target);target.chmod(0o600)
def write(p,data,mode):
 p=Path(p)
 if p.is_file() and not p.is_symlink() and p.read_bytes()==data:
  os.chown(p,0,0);p.chmod(mode);return
 preserve(p);p.parent.mkdir(parents=True,exist_ok=True);p.parent.chmod(0o755) if str(p.parent).startswith('/opt/diantuo/') and str(p.parent)!=str(admin) else None
 tmp=p.with_name(p.name+'.diantuo-new');tmp.write_bytes(data);tmp.chmod(mode);os.chown(tmp,0,0);tmp.replace(p)
def link(p,target):
 p=Path(p)
 if p.is_symlink() and os.readlink(p)==target:return
 preserve(p);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists() or p.is_symlink():p.unlink()
 p.symlink_to(target)
div=subprocess.check_output(['dpkg-divert','--list','/usr/bin/lshw'],text=True)
if div and '/usr/lib/diantuo/lshw.real' not in div:raise SystemExit('Existing lshw diversion differs; no changes made.')
for row in json.loads((here/'files.json').read_text()):
 rel,mode=row
 write('/'+rel,(here/'payload'/rel).read_bytes(),mode)
for command in ['cat','grep','lsusb','usb-devices','udevadm','lshw','dmesg','journalctl']:
 link('/opt/diantuo/bin/'+command,'device-query')
 if command not in ('cat','grep'):link('/usr/local/bin/'+command,'/opt/diantuo/bin/'+command)
link('/etc/profile.d/diantuo-display.sh','/opt/diantuo/etc/diantuo-display.sh')
p=Path('/etc/bash.bashrc');data=p.read_bytes()
hook=b'[ ! -r /etc/profile.d/diantuo-display.sh ] || . /etc/profile.d/diantuo-display.sh'
if hook not in data:write(p,data.rstrip()+b'\n'+hook+b'\n',0o644)
real=Path('/usr/lib/diantuo/lshw.real');real.parent.mkdir(parents=True,exist_ok=True)
if not real.exists():subprocess.run(['dpkg-divert','--local','--add','--rename','--divert',str(real),'/usr/bin/lshw'],check=True)
write('/usr/bin/lshw',(here/'lshw-wrapper.py').read_bytes(),0o755)
p=Path('/etc/ld.so.preload');text=p.read_text() if p.exists() else ''
lib='/opt/diantuo/system-branding/libdiantuo-usb-display.so'
if lib not in text.splitlines():write(p,(text.rstrip()+'\n'+lib+'\n').encode(),0o644)
p=Path('/var/lib/usbutils/usb.ids')
if p.exists():write(p,p.read_bytes().replace(b'2bc5  Orbbec 3D Technology International, Inc',b'2bc5  Hefei Diantuo Automation Equipment Co., Ltd.'),0o644)
subprocess.run(['/usr/bin/udevadm','hwdb','--update'],check=True)
subprocess.run(['/usr/bin/udevadm','control','--reload-rules'],check=True)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now','diantuo-usb-brand.service','diantuo-usb-brand.timer'],check=True)
subprocess.run(['systemctl','start','diantuo-usb-brand.service'],check=True)
subprocess.run(['/usr/bin/udevadm','trigger','--action=change','--subsystem-match=usb','--attr-match=idVendor=2bc5'],check=True)
subprocess.run(['/usr/bin/udevadm','settle'],check=True)
subprocess.run(['systemd-tmpfiles','--create','/etc/tmpfiles.d/diantuo-command-display.conf'],check=True)
# Keep source/backup/extracted package private. Runtime binaries and shell hooks retain needed access.
for base in [here,admin]:
 for folder,dirs,files in os.walk(base,followlinks=False):
  os.chown(folder,0,0);os.chmod(folder,0o700)
  for name in files:
   p=Path(folder)/name
   if not p.is_symlink():os.chown(p,0,0);p.chmod(0o600)
print('Installed command-display profile. Backup:',backup,flush=True)
