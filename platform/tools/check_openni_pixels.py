"""Request native depth modes directly through OpenNI C API, without Orbbec pipeline matching."""
import ctypes as C
import os,json
from pathlib import Path
LIB=Path('/home/nvidia/ai-course/.diagnostics/camera/openni')
os.chdir(LIB)
dll=C.CDLL(str(LIB/'libOpenNI2.so'))
P=C.c_void_p; I=C.c_int
class Mode(C.Structure):
    _fields_=[('pixelFormat',I),('width',I),('height',I),('fps',I)]
class Info(C.Structure):
    _fields_=[('sensorType',I),('count',I),('modes',C.POINTER(Mode))]
class Frame(C.Structure):
    _fields_=[('dataSize',I),('data',P),('sensorType',I),('timestamp',C.c_uint64),('frameIndex',I),('width',I),('height',I),('videoMode',Mode),('croppingEnabled',I),('cropOriginX',I),('cropOriginY',I),('stride',I)]
def bind(name,ret,args):
    f=getattr(dll,name); f.restype=ret; f.argtypes=args; return f
init=bind('oniInitialize',I,[I]); shutdown=bind('oniShutdown',None,[])
error=bind('oniGetExtendedError',C.c_char_p,[])
op=bind('oniDeviceOpen',I,[C.c_char_p,C.POINTER(P)])
close=bind('oniDeviceClose',I,[P])
info=bind('oniDeviceGetSensorInfo',C.POINTER(Info),[P,I])
create=bind('oniDeviceCreateStream',I,[P,I,C.POINTER(P)])
destroy=bind('oniStreamDestroy',None,[P])
setprop=bind('oniStreamSetProperty',I,[P,I,P,I])
getprop=bind('oniStreamGetProperty',I,[P,I,P,C.POINTER(I)])
start=bind('oniStreamStart',I,[P]); stop=bind('oniStreamStop',None,[P])
wait=bind('oniWaitForAnyStream',I,[C.POINTER(P),I,C.POINTER(I),I])
read=bind('oniStreamReadFrame',I,[P,C.POINTER(C.POINTER(Frame))])
release=bind('oniFrameRelease',None,[C.POINTER(Frame)])
def check(status):
    if status: raise RuntimeError(f'{status}: {error().decode(errors="replace")}')

import numpy as np
check(init(2003)); device=P(); stream=P()
try:
 check(op(None,C.byref(device)));check(create(device,3,C.byref(stream)))
 for w,h,f in [(640,480,30),(640,400,30),(1280,800,7)]:
  mode=Mode(100,w,h,f)
  try:
   check(setprop(stream,3,C.byref(mode),C.sizeof(mode)));check(start(stream))
   best=0;frames=0
   try:
    for j in range(70):
     idx=I()
     if wait(C.byref(stream),1,C.byref(idx),1000):continue
     frame=C.POINTER(Frame)();check(read(stream,C.byref(frame)))
     try:
      raw=np.ctypeslib.as_array(C.cast(frame.contents.data,C.POINTER(C.c_uint16)),shape=(frame.contents.dataSize//2,)).copy()
      nz=int(np.count_nonzero(raw));frames+=1
      if nz>best:
       best=nz
       np.save('/home/nvidia/ai-course/.diagnostics/camera/openni-depth.npy',raw.reshape(frame.contents.height,frame.contents.width))
     finally:release(frame)
   finally:stop(stream)
   print('OPENNI_RESULT',w,h,f,'frames',frames,'max_nonzero',best,flush=True)
  except Exception as e:print('OPENNI_ERROR',w,h,str(e),flush=True)
finally:
 if stream:destroy(stream)
 if device:close(device)
 shutdown()
