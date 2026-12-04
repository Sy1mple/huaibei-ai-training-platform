"""Independent JSON backend. No UI or arbitrary server-path inference endpoints."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
import json,base64,uuid,threading,traceback
import engine,extensions
ROOT=Path(__file__).resolve().parent
COURSES=json.loads((ROOT/'courses.json').read_text())
POOL=ThreadPoolExecutor(max_workers=1)
JOBS={};GUARD=threading.Lock()
STORE=ROOT/'runs';STORE.mkdir(exist_ok=True)
TASKS=['classification','detection','segmentation','face','pose']
def run_job(job,body):
 try:
  with GUARD:JOBS[job]['status']='running'
  folder=STORE/job;folder.mkdir()
  task=body.get('task')
  if task in ['tts','wake','audio_capture','depth_capture','rgb_capture']:
   import speech
   if task=='tts':result={'output':speech.synthesize(body['text'],folder/'reply.wav')}
   elif task=='wake':result=speech.wake(body.get('seconds',10))
   elif task=='audio_capture':result=speech.record_audio(folder/'capture.wav',body.get('seconds',5))
   elif task=='depth_capture':
    import depth
    result=depth.capture(folder/'depth.npy')
   elif body.get('camera_sdk') is True:
    import sys,shutil
    sys.path.insert(0,str(ROOT/'course_content/task08-application'))
    from application_sdk import TicketSDK
    mode=body.get('depth_mode','640x480@30')
    if mode not in ('640x480@30','1280x1024@7'):raise ValueError('Unsupported SDK camera mode')
    captured=TicketSDK(folder/'camera-sdk').capture(mode)
    shutil.copy2(captured,folder/'camera.jpg')
    result={'output':str(folder/'camera.jpg'),'source':'modified_camera_sdk','depth_mode':mode}
   else:result={'output':engine.capture(folder/'camera.jpg',body.get('device','/dev/video0'))}
   with GUARD:JOBS[job].update(status='completed',result=result)
   return
  raw=base64.b64decode(body['data_base64'],validate=True)
  if not raw or len(raw)>12_000_000:raise ValueError('Input must be between 1 byte and 12 MB')
  media=body.get('media','image')
  source=folder/('input.wav' if task=='asr' else 'input.png' if media=='image' else 'input.mp4');source.write_bytes(raw)
  task=body.get('task','detection')
  if task=='asr':
   import speech
   result=speech.transcribe(source)
  else:result=engine.image(source,task,folder/'output.jpg') if media=='image' else engine.video(source,task,folder,max_frames=body.get('max_frames',30),stride=body.get('stride',1))
  with GUARD:JOBS[job].update(status='completed',result=result)
 except Exception as e:
  with GUARD:JOBS[job].update(status='failed',error=str(e))
 finally:
  (STORE/(job+'.json')).write_text(json.dumps(JOBS[job],ensure_ascii=False),encoding='utf-8')
class Handler(BaseHTTPRequestHandler):
 def reply(self,data,status=200):
  raw=json.dumps(data,ensure_ascii=False,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  path=urlsplit(self.path).path
  if extensions.handle(self,path):return
  extra={'/api/v2/courses/02/outline':'outline.json','/api/v2/courses/02/reference-results':'reference-results.json','/api/v2/courses/02/validation':'validation.json'}.get(path)
  if extra:
   target=ROOT/'task02_gpu'/extra
   return self.reply(json.loads(target.read_text(encoding='utf-8'))) if target.is_file() else self.reply({'error':'Course resource not found'},404)
  if path=='/api/v2/health':return self.reply({'status':'ok','version':'2.0','frontend':'independent','runtime':'TensorRT CUDA','device':'cuda:0','cpu_fallback':False})
  if path=='/api/v2/courses':return self.reply({'courses':COURSES})
  if path=='/api/v2/devices':
   import glob
   return self.reply({'cameras':glob.glob('/dev/video*'),'serial':glob.glob('/dev/serial/by-id/*')})
  if path=='/api/v2/models':return self.reply({'models':engine.registry()})
  if path=='/api/v2/capabilities':return self.reply({'image':TASKS,'video':TASKS,'vision_runtime':'TensorRT CUDA','cpu_fallback':False,'asr_runtime':'Whisper.cpp CUDA / tiny multilingual','paddle_gpu_training':{'configured':True,'validated':True,'kernel':'paddle-gpu','display_name':'Python 3 (Paddle GPU)','python':'/home/nvidia/ai-course/.venv-paddle-gpu/bin/python','device':'gpu:0','cpu_fallback':False},'segmentation_scope':'human foreground','video_classification':'frame-wise classification','pending':['TensorFlow/PyTorch conversion validation','cloud orchestration','industrial pretrained defect model'],'hardware':'notebook adapters use installed local SDKs'})
  if '/artifacts/' in path and path.startswith('/api/v2/jobs/'):
   import mimetypes
   parts=path.split('/')
   if len(parts)!=7 or parts[5]!='artifacts':return self.reply({'error':'Not found'},404)
   job,name=parts[4],parts[6]
   target=(STORE/job/name).resolve()
   if not job.isalnum() or target.parent!=(STORE/job).resolve() or not target.is_file():return self.reply({'error':'Not found'},404)
   raw=target.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(name)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
  if path.startswith('/api/v2/jobs/'):

   with GUARD:result=JOBS.get(path.rsplit('/',1)[-1])
   return self.reply(result if result else {'error':'Job not found'},200 if result else 404)
  return self.reply({'error':'Not found'},404)
 def do_POST(self):
  if extensions.handle(self,urlsplit(self.path).path):return
  if urlsplit(self.path).path not in ['/api/v2/inference','/api/v2/speech','/api/v2/devices/capture']:return self.reply({'error':'Not found'},404)
  origin=self.headers.get('Origin')
  if self.headers.get('Sec-Fetch-Site')=='cross-site' or (origin and urlsplit(origin).netloc!=self.headers.get('Host')):return self.reply({'error':'Cross-origin submission rejected'},403)
  try:
   size=int(self.headers.get('Content-Length','0'))
   if not 0<size<=17_000_000:raise ValueError('JSON request limited to 17 MB')
   body=json.loads(self.rfile.read(size))
   task=body.get('task')
   endpoint=urlsplit(self.path).path
   allowed=TASKS if endpoint.endswith('inference') else ['asr','tts','wake'] if endpoint.endswith('speech') else ['audio_capture','depth_capture','rgb_capture']
   if task not in allowed:raise ValueError('Task not supported by this endpoint')
   if task=='tts' and (not isinstance(body.get('text'),str) or not 1<=len(body['text'])<=300):raise ValueError('Text must contain 1-300 characters')
   if task in TASKS+['asr'] and not isinstance(body.get('data_base64'),str):raise ValueError('Base64 input required')
   if body.get('media','image') not in ['image','video']:raise ValueError('Invalid media')
   if task in ['wake','audio_capture'] and (type(body.get('seconds',5)) is not int or not 1<=body.get('seconds',5)<=30):raise ValueError('Seconds must be 1-30')
   with GUARD:
    if sum(v['status'] in ['queued','running'] for v in JOBS.values())>=8:return self.reply({'error':'Queue full'},429)
    if len(JOBS)>=200:
     for key in list(JOBS):
      if JOBS[key]['status'] in ['completed','failed']:del JOBS[key];break
    job=uuid.uuid4().hex;JOBS[job]={'id':job,'status':'queued'}
   POOL.submit(run_job,job,body);return self.reply({'id':job,'status':'queued','status_url':'/api/v2/jobs/'+job},202)
  except (ValueError,TypeError,AttributeError) as e:return self.reply({'error':str(e)},400)
if __name__=='__main__':ThreadingHTTPServer(('127.0.0.1',8780),Handler).serve_forever()
