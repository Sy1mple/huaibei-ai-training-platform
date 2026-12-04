from pathlib import Path
import subprocess,json,re,os
results={}
for name,args in [('lsusb',['/usr/bin/lsusb','-v','-d','2bc5:']),('udev',['/usr/bin/udevadm','info','--export-db']),('lshw',['/usr/bin/lshw','-class','multimedia'])]:
 r=subprocess.run(args,capture_output=True,text=True)
 matches=[x for x in r.stdout.splitlines() if re.search('orbbec|sonix|astra',x,re.I)]
 results[name]={'exit':r.returncode,'residual_count':len(matches)}
 if r.returncode or matches:raise RuntimeError(name+' display check failed')
for unit in ['diantuo-usb-brand.service','diantuo-usb-brand.timer']:
 subprocess.run(['systemctl','is-enabled',unit],check=True)
subprocess.run(['systemctl','is-active','diantuo-usb-brand.timer'],check=True)
code="import os;assert not os.access('/opt/diantuo/command-display',os.R_OK);assert not os.access('/opt/diantuo/sysfs-branding/apply.py',os.R_OK);print('ORDINARY_USER_ACCESS_DENIED_OK')"
subprocess.run(['runuser','-u','nvidia','--','/usr/bin/python3','-c',code],check=True)
print(json.dumps(results,indent=2));print('COMMAND_DISPLAY_CHECKS_PASSED')
