"""Capture course fixtures through the existing device job queue; no credentials."""
from pathlib import Path
import json, shutil, time, urllib.request

ROOT = Path('/home/nvidia/ai-course/backend/course_content/task04-basics')
ASSETS = ROOT/'assets'
ASSETS.mkdir(parents=True, exist_ok=True)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def api(path, data=None):
    request = urllib.request.Request('http://127.0.0.1:8780/api/v2/'+path,
        data=None if data is None else json.dumps(data).encode(),
        headers={'Content-Type':'application/json'})
    with opener.open(request, timeout=15) as response:
        return json.load(response)

report = {'captured_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'source':'real hardware', 'devices':api('devices'), 'checks':{}}
for name, endpoint, body, filename in [
    ('rgb','devices/capture',{'task':'rgb_capture','device':'/dev/video0'},'rgb.jpg'),
    ('depth','devices/capture',{'task':'depth_capture'},'depth.npy'),
    ('audio','devices/capture',{'task':'audio_capture','seconds':3},'microphone.wav'),
    ('wake','speech',{'task':'wake','seconds':4},None),
]:
    try:
        job=api(endpoint,body); deadline=time.monotonic()+70
        while time.monotonic()<deadline:
            status=api('jobs/'+job['id'])
            if status['status'] in ['completed','failed']: break
            time.sleep(.25)
        if status['status']!='completed': raise RuntimeError(status)
        result=status['result']
        if filename:
            source=Path(result.get('file',result.get('output','')))
            shutil.copy2(source,ASSETS/filename)
            if name=='depth':
                (ASSETS/'depth-meta.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
        report['checks'][name]={'status':'passed' if name!='wake' or result.get('detected') else 'not_observed','details':result}
    except Exception as error:
        report['checks'][name]={'status':'failed','error':str(error)}
    print(name,json.dumps(report['checks'][name],ensure_ascii=False),flush=True)
(ROOT/'hardware-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
