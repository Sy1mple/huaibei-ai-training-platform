from pathlib import Path
import json,urllib.request,urllib.parse,http.cookiejar
ROOT=Path(__file__).resolve().parent
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
jar=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(jar),NoRedirect())
BASE='http://127.0.0.1:8777'
def get(path,data=None):
    try:r=op.open(urllib.request.Request(BASE+path,data=data),timeout=40)
    except urllib.error.HTTPError as e:r=e
    body=r.read();return r.code,dict(r.headers),body
import os
course_code=os.environ.get('COURSE_CODE')
if course_code:
    code,_,_=get('/courses/login',urllib.parse.urlencode({'code':course_code}).encode());assert code==303
checks=[]
for course in ['01','02','03','04','05']:
    code,_,raw=get('/api/v2/courses/'+course+'/chapters');assert code==200
    m=json.loads(raw);checks.append({'course':course,'chapter_count':m['chapter_count'],'manifest':'passed'})
    if course!='04':continue
    for chapter in m['chapters']:
        status,headers,_=get(chapter['launch_url']);assert status==303,(chapter,status)
        url=headers.get('Location') or headers.get('location')
        if url=='/courses' and not course_code:
            checks.append({'chapter':chapter['index'],'launch':303,'authentication_gate':'passed','authenticated_notebook':'pending'})
            continue
        assert url.startswith('/student-labs/04/lab/tree/'),url
        status,_,_=get(url);assert status==200,(url,status)
        status,_,raw=get('/student-labs/04/api/contents/'+urllib.parse.quote(chapter['notebook'])+'?content=1')
        assert status==200,(chapter,status)
        nb=json.loads(raw)['content'];assert len(nb['cells'])==chapter['cells']
        checks.append({'chapter':chapter['index'],'launch':303,'view':200,'notebook':200,'cells':len(nb['cells'])})
code,_,raw=get('/training/04');assert code==200
code,_,raw=get('/training.js');assert code==200
text=raw.decode();task=text[text.index(' 4: {title:'):text.index(' 5: {title:')]
assert 'capture-rgb' not in task and 'capture-depth' not in task and '语音降噪' in task
code,_,raw=get('/api/v2/courses');assert code==200
courses=json.loads(raw);courses=courses.get('courses',[]) if isinstance(courses,dict) else courses
four=next(c for c in courses if c['id']==4);assert four['version']=='4.0' and len(four['chapters'])==14
report={'status':'passed','checks':checks,'voice_only_page':'passed','metadata':'passed'}
(ROOT/'http-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
