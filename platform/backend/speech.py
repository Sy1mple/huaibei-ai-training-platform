"""Offline Chinese ASR and real microphone wake adapter."""
from pathlib import Path
import sys,wave,json
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'tools'))
from microphone_smoke import listen_serial,record_audio
def transcribe(path):
 import subprocess,tempfile,re,ctypes as C
 from trt_runtime import CUDA,check
 count=C.c_int()
 CUDA.cudaGetDeviceCount.argtypes=[C.POINTER(C.c_int)];CUDA.cudaGetDeviceCount.restype=C.c_int
 check(CUDA.cudaGetDeviceCount(C.byref(count)))
 if count.value<1:raise RuntimeError('CUDA GPU unavailable; ASR CPU fallback disabled')
 path=Path(path).resolve()
 with wave.open(str(path)) as w:
  if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000):raise ValueError('Expected 16 kHz mono PCM16 WAV')
 exe=ROOT/'whisper-cuda/build-gpu/bin/whisper-cli';model=ROOT/'models/ggml-tiny.bin'
 if not exe.exists() or not model.exists():raise RuntimeError('CUDA ASR runtime or model missing; CPU fallback disabled')
 with tempfile.TemporaryDirectory(prefix='gpu-asr-') as tmp:
  output=Path(tmp)/'transcript'
  proc=subprocess.run([str(exe),'-m',str(model),'-f',str(path),'-l','zh','-oj','-of',str(output),'-t','2'],capture_output=True,text=True,timeout=120)
  logs=proc.stdout+'\n'+proc.stderr
  if proc.returncode:raise RuntimeError('CUDA ASR failed: '+logs[-2000:])
  # Require evidence that the CUDA model buffer was actually allocated.
  if not re.search(r'using CUDA[0-9]+ backend',logs,re.I):raise RuntimeError('CUDA execution not confirmed; refusing to report a CPU transcript')
  data=json.loads(output.with_suffix('.json').read_text())
  text=''.join(x.get('text','') for x in data.get('transcription',[])).strip()
  return {'text':text,'engine':'Whisper.cpp CUDA / tiny multilingual','device':'cuda:0','cpu_fallback':False,'source':str(path),'gpu_evidence':[line for line in logs.splitlines() if 'CUDA' in line][-12:]}
def wake(seconds=10):
 import glob
 ports=glob.glob('/dev/serial/by-id/usb-WCH*')
 if not ports:raise RuntimeError('Microphone serial bridge missing')
 result=listen_serial(ports[0],seconds)
 result['detected']=any(f.get('command')==4 and f.get('wake_angle') is not None for f in result.get('frames',[]))
 result['wake_word']='小微小微';return result

def answer(text,faq,threshold=.25):
 def grams(value):
  import re
  value=''.join(c for c in value if c.isalnum()).lower()
  return set(zip(value,value[1:]))
 query=grams(text);best=None
 for row in faq:
  score=max((len(query&grams(q))/max(1,len(query|grams(q))) for q in [row['question'],*row.get('aliases',[])]),default=0)
  if best is None or score>best['score']:best={'id':row['id'],'answer':row['answer'],'score':score}
 return dict(best,status='answered') if best and best['score']>=threshold else {'status':'handoff','answer':'请联系人工服务','score':best['score'] if best else 0}
def synthesize(text,output):
 import subprocess,shutil
 exe=shutil.which('espeak-ng') or shutil.which('espeak')
 if not exe:raise RuntimeError('Chinese speech synthesizer is not installed')
 subprocess.run([exe,'-v','cmn','-w',str(output),text],check=True,timeout=20)
 return str(output)
