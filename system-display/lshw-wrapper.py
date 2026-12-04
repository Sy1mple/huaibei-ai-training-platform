#!/usr/bin/python3
"""System lshw display adapter; forward options and preserve exit status."""
import subprocess,sys,re
r=subprocess.run(['/usr/lib/diantuo/lshw.real',*sys.argv[1:]],stdout=subprocess.PIPE)
data=r.stdout
for source,target in [
 (rb'Orbbec\(R\) Astra\(TM\) 3D Camera\(F\) Depth',b'Diantuo Depth Camera'),
 (rb'Orbbec 3D Technology International, Inc',b'Hefei Diantuo Automation Equipment Co., Ltd.'),
 (rb'Sonix Technology Co\., Ltd\.',b'Hefei Diantuo Automation Equipment Co., Ltd.'),
 (rb'Orbbec\(R\)',b'Hefei Diantuo Automation Equipment Co., Ltd.'),
 (rb'ORBBEC Depth Sensor',b'diantuo Depth Sensor'),
 (rb'Orbbec|Sonix|Astra',b'Diantuo')]:
 data=re.sub(source,target,data,flags=re.I)
try:sys.stdout.buffer.write(data)
except BrokenPipeError:sys.exit(0)
sys.exit(r.returncode if r.returncode>=0 else 128-r.returncode)
