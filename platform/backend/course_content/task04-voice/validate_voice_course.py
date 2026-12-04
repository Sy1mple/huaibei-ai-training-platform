"""Run every chapter with real software engines and reject default hardware actions."""
from pathlib import Path
import json,time,traceback,os
import nbformat
from nbclient import NotebookClient
ROOT=Path(__file__).resolve().parent
WORK=ROOT/'validation-workspace';WORK.mkdir(exist_ok=True)
OUT=ROOT/'executed';OUT.mkdir(exist_ok=True)
report={'task':4,'status':'running','chapters':[],'kernel':'python3','scope':'公开语音默认示例；真实CUDA识别及本地合成。现场唤醒、录音及扬声器另行验收。'}
prelude='''
import sys
sys.path.insert(0,'/home/nvidia/ai-course/backend')
sys.path.insert(0,'/home/nvidia/ai-course/tools')
import microphone_smoke, speech
def blocked(*args,**kwargs):raise AssertionError('默认示例不得访问现场录音或唤醒')
microphone_smoke.record_audio=blocked
microphone_smoke.listen_serial=blocked
speech.record_audio=blocked
speech.listen_serial=blocked
speech.wake=blocked
'''
selected={int(i) for i in os.getenv('VOICE_CHAPTERS','').split(',') if i}
if selected and (ROOT/'validation.json').exists():
    report['chapters']=[r for r in json.loads((ROOT/'validation.json').read_text())['chapters'] if r['index'] not in selected]
for path in sorted((ROOT/'notebooks').glob('04_??_*.ipynb')):
    index=int(path.name.split('_')[1])
    if selected and index not in selected:continue
    start=time.monotonic();row={'index':index,'notebook':path.name}
    try:
        nb=nbformat.read(path,as_version=4);nb.cells.insert(0,nbformat.v4.new_code_cell(prelude))
        NotebookClient(nb,timeout=180,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
        nbformat.write(nb,OUT/path.name)
        reports=list((WORK/'实验结果').glob(f'task04-voice-{index}-practice-*/learning-report.json'))
        result=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text())
        assert result['status']=='incomplete' and result['student_exercise']=='pending'
        assert result['evidence']['input']['source']=='public_audio'
        if index in (8,12):
            asr=result['evidence']['asr'];assert asr['device']=='cuda:0' and not asr['cpu_fallback'] and asr['gpu_evidence']
            row['asr_text']=asr['text'];row['asr_device']=asr['device']
        row.update(status='passed',cells=len(nb.cells)-1,student_exercise_status='pending',report_status='incomplete',default_hardware_blocked=True)
    except Exception as e:row.update(status='failed',error=str(e),traceback=traceback.format_exc())
    row['seconds']=round(time.monotonic()-start,2);report['chapters'].append(row)
    (ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in row.items() if k!='traceback'},ensure_ascii=False),flush=True)
report['chapters'].sort(key=lambda r:r['index'])
report['chapters_executed']=sum(r['status']=='passed' for r in report['chapters'])
report['status']='passed' if report['chapters_executed']==14 else 'failed'
(ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('FINAL',report['status'],report['chapters_executed'],flush=True)
