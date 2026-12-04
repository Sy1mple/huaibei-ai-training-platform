from pathlib import Path
import json,urllib.request,urllib.parse,hashlib
BASE=Path('/home/nvidia/ai-course');root=BASE/'backend/course_content/task06-industrial'
op=urllib.request.build_opener(urllib.request.ProxyHandler({}));base='http://127.0.0.1:8777';checks=[]
for task in range(1,10):
    number=f'{task:02d}'
    with op.open(base+f'/api/v2/courses/{number}/chapters') as r:m=json.load(r)
    checks.append({'task':task,'manifest':'passed','chapters':m['chapter_count']})
    if task not in (6,7):continue
    for c in m['chapters']:
        with op.open(base+c['launch_url'],timeout=40) as r:assert r.status==200 and urllib.parse.unquote(r.url).endswith('/'+c['notebook'])
        with op.open(base+f'/student-labs/{number}/api/contents/'+urllib.parse.quote(c['notebook'])+'?content=1') as r:
            nb=json.load(r)['content'];assert len(nb['cells'])==c['cells']
            first=nb['cells'][0]['source'];assert c['title'] in (''.join(first) if isinstance(first,list) else first)
        data=(BASE/f'backend/course_content/task{number}-industrial/notebooks'/c['notebook']).read_bytes();assert hashlib.sha256(data).hexdigest()==c['sha256']
        assert data==(BASE/f'实验工作区/实验{number}'/c['notebook']).read_bytes()
        checks.append({'task':task,'chapter':c['index'],'launch':'passed','content':'passed','integrity':'passed'})
    with op.open(base+'/training/'+number) as r:assert r.status==200
    with op.open('http://192.168.1.105:8777/training/'+number) as r:assert r.status==200
report={'status':'passed','checks':checks,'auth':'no_course_password','network':'localhost_and_lan'}
(root/'http-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('HTTP PASSED',len(checks))
