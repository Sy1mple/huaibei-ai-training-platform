from pathlib import Path
import json,urllib.request,urllib.parse,sys,tempfile
from concurrent.futures import ThreadPoolExecutor
BASE=Path('/home/nvidia/ai-course');ROOT=BASE/'backend/course_content/task08-application'
sys.path.insert(0,str(ROOT))
from application_sdk import TicketSDK,ServiceSDK,voice,panel
op=urllib.request.build_opener(urllib.request.ProxyHandler({}));base='http://127.0.0.1:8777';checks=[]
for task in ['01','02','03','04','05','08','09']:
    with op.open(base+f'/api/v2/courses/{task}/chapters') as r:m=json.load(r)
    checks.append({'course':task,'manifest':'passed','chapters':m['chapter_count']})
    if task not in ('08','09'):continue
    for c in m['chapters']:
        with op.open(base+c['launch_url'],timeout=40) as r:assert urllib.parse.unquote(r.url).endswith('/'+c['notebook']) and r.status==200
        with op.open(base+f'/student-labs/{task}/api/contents/'+urllib.parse.quote(c['notebook'])+'?content=1') as r:
            nb=json.load(r)['content'];assert len(nb['cells'])==c['cells']
        checks.append({'task':task,'chapter':c['index'],'launch':'passed','notebook':'passed'})
    with op.open(base+'/training/'+task) as r:assert r.status==200
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp);sdk=TicketSDK(folder/'tickets')
    for i in range(12):
        code=f'LAB-CANCEL-RACE-{i}';sdk.issue(code)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(sdk.redeem,code);b=pool.submit(sdk.cancel,code);redeem,cancel=a.result(),b.result()
        assert (redeem['status']=='accepted')+(cancel['status']=='cancelled')==1
        assert sdk.lookup(code)['status'] in ('already_used','cancelled')
    service=ServiceSDK(folder/'service')
    service.query(service.rows[0]['question']);assert service.query('再说一遍')['status']=='answer'
    service.query('退出');assert service.last is None
    switches=0
    for task,s in [(8,sdk),(9,service)]:
        if task==8:s.issue('LAB-SAMPLE');sample=s.qr('LAB-SAMPLE')
        else:sample=Path(voice.sample()[2]['file'])
        ns={'sdk':s,'SAMPLE':sample,'RESULTS':folder,'INPUT_READY':True};ui=panel(ns,task)
        children=ui['panel'].children;options=ui['source'].options
        for _ in range(10):
            for source in ['upload','device','sample']:
                ui['output'].append_stdout('old result');ui['source'].value=source
                assert not ui['output'].outputs and not ns['INPUT_READY']
                assert ui['panel'].children==children and ui['source'].options==options and ui['source'].comm
                switches+=1
        ui['button'].click();assert ns['INPUT_READY'] and ns['INPUT_FILE']==sample
        ui['panel'].close()
checks.extend([{'atomic_redemption_vs_cancellation':'passed','trials':12},{'input_switches':switches,'persistent_options':'passed','camera_auto_start':False}])
report={'status':'passed','checks':checks,'physical_hardware':'not_run','sdk_paths':{'task08':'rgbd_lab.capture_sequence -> modified camera SDK','task09':'microphone_smoke USB audio + device serial protocol; speech CUDA and local TTS'}}
(ROOT/'deployment-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('FINAL deployment checks passed',len(checks))
