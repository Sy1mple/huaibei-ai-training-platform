"""Bookkeeping, labelled fixtures, bounded device jobs; algorithms live in notebooks."""
from pathlib import Path
import hashlib, json, os, time, urllib.request, wave
import numpy as np
import cv2

CANONICAL = Path('/home/nvidia/ai-course/backend/course_content/task04-basics')

def save(path, value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    return path

def run_dir(chapter):
    path=Path.cwd()/'实验结果'/f'task04-{chapter:02d}'/time.strftime('%Y%m%d-%H%M%S')
    path.mkdir(parents=True,exist_ok=True)
    return path

def assets():
    local=Path.cwd()/'lab_sources/task04-assets'
    return local if local.is_dir() else CANONICAL/'assets'

def sample_rgb():
    path=assets()/'rgb.jpg'
    if path.exists():
        image=cv2.imread(str(path))
        if image is None: raise ValueError('真实图像损坏，请检查文件；不自动替换为模拟数据')
        return image, {'source':'real_hardware_replay','file':str(path)}
    image=np.full((240,320,3),35,np.uint8)
    cv2.rectangle(image,(30,40),(140,180),(30,40,220),-1)
    cv2.circle(image,(230,100),45,(30,200,60),-1)
    return image, {'source':'synthetic_fixture','reason':'真实RGB样本尚未采集'}

def sample_depth():
    path=assets()/'depth.npy';meta=assets()/'depth-meta.json'
    if path.exists() and meta.exists():
        return np.load(path,allow_pickle=False),json.loads(meta.read_text()),'real_hardware_replay'
    y,x=np.indices((200,320));values=(1100+x+2*y).astype(np.uint16)
    values[60:120,100:180]=650;values[:15]=0
    return values,{'mm_per_unit':1.,'source':'synthetic_fixture'},'synthetic_fixture'

def sample_audio():
    path=assets()/'microphone.wav'
    if path.exists():
        with wave.open(str(path)) as stream:
            assert stream.getnchannels()==1 and stream.getsampwidth()==2
            rate=stream.getframerate();values=np.frombuffer(stream.readframes(stream.getnframes()),'<i2').astype(np.float32)/32768
        return rate,values,{'source':'real_hardware_replay','file':str(path)}
    rate=16000;t=np.arange(rate*3)/rate;rng=np.random.default_rng(4)
    values=.002*rng.standard_normal(t.size)+.2*np.sin(2*np.pi*440*t)*((t>.7)&(t<2.2))
    return rate,values.astype(np.float32),{'source':'synthetic_fixture','reason':'真实WAV样本尚未采集'}

def api(path, body=None, timeout=20):
    data=None if body is None else json.dumps(body).encode()
    request=urllib.request.Request('http://127.0.0.1:8780/api/v2/'+path.lstrip('/'),data=data,headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=timeout) as response:
        return json.load(response)

def job(endpoint, body, timeout=150):
    item=api(endpoint,body);deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        item=api('jobs/'+item['id'])
        if item['status']=='completed':return item
        if item['status']=='failed':raise RuntimeError(item.get('error','设备任务失败'))
        time.sleep(.25)
    raise TimeoutError('设备任务超时；请检查后端队列，避免重复提交')

def check(name, operation, checks):
    try:
        details=operation(); result={'status':'passed','details':details}
    except NotImplementedError:
        result={'status':'pending','details':'请完成学生函数，再运行本验收单元'}
    except Exception as error:
        result={'status':'failed','details':f'{type(error).__name__}: {error}'}
    checks[name]=result;print(json.dumps({name:result},ensure_ascii=False,indent=2));return result

def finish(folder, chapter, student, checks, observations, provenance):
    evidence=[]
    for path in sorted(Path(folder).iterdir()):
        if path.is_file() and path.name!='learning-report.json':
            evidence.append({'name':path.name,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    complete=bool(student.get('name','').strip() and student.get('student_id','').strip() and checks
                  and all(row['status']=='passed' for row in checks.values())
                  and observations and all(str(v).strip() for v in observations.values()))
    report={'task':4,'chapter':chapter,'student':student,'checks':checks,'observations':observations,
            'provenance':provenance,'evidence':evidence,'status':'complete' if complete else 'incomplete',
            'scope':'自动运行示例不代表学生独立任务完成；回放与模拟数据不证明现场硬件验收通过'}
    save(Path(folder)/'learning-report.json',report);print('报告状态：',report['status']);return report
