"""Shared offline inference for notebooks and the separate JSON API."""
from pathlib import Path
import sys,json,time,hashlib,threading,importlib
from functools import lru_cache
import cv2
import numpy as np
ROOT=Path(__file__).resolve().parent
LOCK=threading.RLock()
MANIFEST=json.loads((ROOT/'models/manifest.json').read_text())
def registry():
 return [{**m,'installed':(ROOT/'models'/m['id']/m['filename']).is_file(),'runtime':'TensorRT 10 / CUDA','device':'cuda:0','gpu_ready':(ROOT/'models'/m['id']/m['filename']).with_suffix('.engine').is_file()} for m in MANIFEST]
def wrapper(kind):
 m=next(x for x in MANIFEST if x['id']==kind)
 folder=ROOT/'models'/kind
 if str(folder) not in sys.path:sys.path.insert(0,str(folder))
 return importlib.import_module(Path(m['wrapper']).stem),str(folder/m['filename'])
@lru_cache(maxsize=6)
def model(kind):
 from gpu_models import make
 module,path=wrapper(kind)
 return make(kind,module,path)
def plain(x):
 if isinstance(x,np.ndarray):return x.tolist()
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,(tuple,list)):return [plain(v) for v in x]
 if isinstance(x,dict):return {k:plain(v) for k,v in x.items()}
 return x
def image(source,kind='detection',output=None):
 if kind not in ['classification','detection','segmentation','face','pose']:raise ValueError('Unsupported task')
 frame=cv2.imread(str(source)) if not isinstance(source,np.ndarray) else source.copy()
 if frame is None or frame.size==0:raise ValueError('Image cannot be decoded')
 h,w=frame.shape[:2]
 if h*w>16000000:raise ValueError('Image exceeds 16 megapixels')
 result={'task':kind,'width':w,'height':h,'device':'cuda:0','runtime':'TensorRT','cpu_fallback':False};vis=frame.copy();start=time.perf_counter()
 with LOCK:
  m=model(kind)
  if kind=='classification':result['top5']=m.infer(cv2.cvtColor(cv2.resize(frame,(224,224)),cv2.COLOR_BGR2RGB))[0]
  elif kind=='detection':
   ratio=min(640/w,640/h);ww,hh=int(w*ratio),int(h*ratio)
   canvas=np.full((640,640,3),114,dtype=np.uint8);canvas[:hh,:ww]=cv2.resize(frame,(ww,hh))
   raw=m.infer(canvas);items=[]
   for row in raw:
    x,y,bw,bh,score,label=map(float,row)
    box=np.clip([x/ratio,y/ratio,(x+bw)/ratio,(y+bh)/ratio],[0,0,0,0],[w,h,w,h]).tolist()
    items.append({'class_id':int(label),'score':score,'box':box})
    x1,y1,x2,y2=map(int,box);cv2.rectangle(vis,(x1,y1),(x2,y2),(45,210,80),2);cv2.putText(vis,str(int(label)),(x1,max(15,y1)),0,.5,(45,210,80),1)
   result['detections']=items
  elif kind=='segmentation':
   mask=m.infer(frame)[0];result['foreground_ratio']=float((mask>0).mean())
   vis[mask>0]=(vis[mask>0]*.5+np.array([30,200,70])*.5).astype(np.uint8)
   if output:cv2.imwrite(str(Path(output).with_suffix('.mask.png')),mask*255)
  elif kind=='face':
   m.setInputSize([w,h]);faces=m.infer(frame);result['faces']=plain(faces)
   for row in faces:
    x,y,bw,bh=map(int,row[:4]);cv2.rectangle(vis,(x,y),(x+bw,y+bh),(255,170,30),2)
  elif kind=='pose':
   people=model('person').infer(frame);poses=[]
   for person in people[:3]:
    value=m.infer(frame,person)
    if value is not None:
     poses.append(plain(value))
     for point in value[1][:33]:
      if point[3]>.5 and point[4]>.5:cv2.circle(vis,(int(point[0]),int(point[1])),3,(40,220,255),-1)
   result['poses']=poses;result['person_count']=len(people)
 result['elapsed_ms']=round((time.perf_counter()-start)*1000,2)
 if output:
  Path(output).parent.mkdir(parents=True,exist_ok=True)
  if not cv2.imwrite(str(output),vis):raise OSError('Cannot write image')
  result['output']=str(output)
 return result

def video(source,kind='detection',output_dir='results/video',max_frames=30,stride=1):
 if not 1<=max_frames<=300 or not 1<=stride<=60:raise ValueError('Invalid frame limit or stride')
 folder=Path(output_dir);folder.mkdir(parents=True,exist_ok=True)
 cap=cv2.VideoCapture(str(source));rows=[];index=0
 try:
  if not cap.isOpened():raise ValueError('Cannot open video')
  fps=cap.get(cv2.CAP_PROP_FPS)
  while len(rows)<max_frames:
   ok,frame=cap.read()
   if not ok:break
   if index%stride==0:
    record=image(frame,kind,folder/f'frame-{index:06}.jpg');record.update(frame=index,time_ms=round(index/fps*1000,2) if fps>0 else None);rows.append(record)
   index+=1
 finally:cap.release()
 if not rows:raise ValueError('No video frames decoded')
 report={'task':kind,'source':str(source),'fps':fps,'processed':len(rows),'frames':rows,'classification_scope':'frame-wise object classification; not temporal action recognition'}
 (folder/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 return report

def capture(output,device='/dev/video0'):
 if not str(device).startswith('/dev/video') or not str(device)[10:].isdigit():raise ValueError('Choose a video node')
 cap=cv2.VideoCapture(str(device))
 try:
  ok,frame=cap.read()
  if not ok:raise RuntimeError('Camera did not return a frame')
 finally:cap.release()
 Path(output).parent.mkdir(parents=True,exist_ok=True);cv2.imwrite(str(output),frame);return str(output)

def _parallel_work(args):
 source,task,destination=args
 return image(source,task,destination)
def parallel_image(source,output_dir):
 """Classification and detection in separate worker processes, using local weights."""
 from concurrent.futures import ProcessPoolExecutor
 import multiprocessing
 folder=Path(output_dir);folder.mkdir(parents=True,exist_ok=True)
 tasks=[(str(source),kind,str(folder/(kind+'.jpg'))) for kind in ['classification','detection']]
 with ProcessPoolExecutor(max_workers=2,mp_context=multiprocessing.get_context('spawn')) as pool:
  return list(pool.map(_parallel_work,tasks))
