import os,fcntl
from pathlib import Path
for d in Path('/sys/bus/usb/devices').iterdir():
 try:
  if (d/'idVendor').read_text().strip()=='2bc5' and (d/'idProduct').read_text().strip()=='060e':
   path='/dev/bus/usb/%03d/%03d'%(int((d/'busnum').read_text()),int((d/'devnum').read_text()))
   fd=os.open(path,os.O_WRONLY)
   try:fcntl.ioctl(fd,0x5514,0)
   finally:os.close(fd)
   print('Reset depth camera USB',path)
 except FileNotFoundError:pass
