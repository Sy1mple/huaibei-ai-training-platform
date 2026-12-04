"""Capture depth through the installed, verified Diantuo SDK (no firmware changes)."""
from pathlib import Path
import sys,time,json,ctypes as C
import numpy as np
sys.path.insert(0,'/home/nvidia/ai-course/dabai-sdk')
from verify_depth import SDK,PTR,UINT
LIB='/home/nvidia/ai-course/dabai-sdk/experiment/SDK/lib/libdiantuoSDK.so'
def capture(output,width=640,height=400,fps=30):
 sdk=SDK(LIB);pipe=cfg=profile=listing=None;started=False
 try:
  pipe=sdk.call('create_pipeline',PTR,[])
  listing=sdk.call('pipeline_get_stream_profile_list',PTR,[PTR,C.c_int],pipe,3)
  options=sdk.profiles(listing)
  available=[x for x in options if x[:3]==(width,height,fps)]
  if not available:raise RuntimeError('Requested depth mode unavailable: '+str(options))
  fmt=available[0][3]
  profile=sdk.call('stream_profile_list_get_video_stream_profile',PTR,[PTR]+[C.c_int]*4,listing,width,height,fmt,fps)
  cfg=sdk.call('create_config',PTR,[]);sdk.call('config_enable_stream',None,[PTR,PTR],cfg,profile)
  sdk.call('pipeline_start_with_config',None,[PTR,PTR],pipe,cfg);started=True
  deadline=time.monotonic()+10
  while time.monotonic()<deadline:
   frames=sdk.call('pipeline_wait_for_frameset',PTR,[PTR,UINT],pipe,1000)
   if not frames:continue
   depth=None
   try:
    depth=sdk.call('frameset_depth_frame',PTR,[PTR],frames)
    if not depth:continue
    size=sdk.call('frame_data_size',UINT,[PTR],depth)
    if size!=width*height*2:raise RuntimeError('Unexpected depth pixel format')
    data=sdk.call('frame_data',PTR,[PTR],depth)
    values=np.frombuffer(C.string_at(data,size),dtype='<u2').reshape(height,width).copy()
    if not values.any():continue
    scale=sdk.call('depth_frame_get_value_scale',C.c_float,[PTR],depth)
    target=Path(output);target.parent.mkdir(parents=True,exist_ok=True);np.save(target,values)
    report={'file':str(target),'width':width,'height':height,'mm_per_unit':float(scale),'valid_ratio':float((values>0).mean()),'source':'Diantuo real depth'}
    target.with_suffix('.json').write_text(json.dumps(report),encoding='utf-8')
    return report
   finally:
    if depth:sdk.delete('frame',depth)
    sdk.delete('frame',frames)
  raise TimeoutError('No valid depth frame within 10 seconds')
 finally:
  if started:sdk.call('pipeline_stop',None,[PTR],pipe)
  for kind,handle in [('config',cfg),('stream_profile',profile),('stream_profile_list',listing),('pipeline',pipe)]:
   if handle:sdk.delete(kind,handle)
