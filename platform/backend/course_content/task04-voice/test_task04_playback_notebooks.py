"""Execute the current task 4 notebooks and test every rendered playback callback."""
from pathlib import Path
import json,time,traceback,hashlib,os
import nbformat
from nbclient import NotebookClient

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parents[2]
stamp=time.strftime('%Y%m%d-%H%M%S')
OUT=ROOT/'playback-tests'/stamp;OUT.mkdir(parents=True)
WORK=OUT/'work';WORK.mkdir()
PRELUDE='''
import sys
sys.path[:0]=['/home/nvidia/ai-course/backend','/home/nvidia/ai-course/tools']
import microphone_smoke,speech
def no_hardware(*a,**k):raise AssertionError('默认示例不得启动录音或真实唤醒')
microphone_smoke.record_audio=no_hardware
microphone_smoke.listen_serial=no_hardware
speech.record_audio=no_hardware
speech.listen_serial=no_hardware
speech.wake=no_hardware
'''
HOOK='''
PLAYERS=[]
original_board_audio=lab.board_audio
def checked_board_audio(*args,**kwargs):
    player=original_board_audio(*args,**kwargs)
    slider,button=player.children[1].children
    assert slider.value==100 and slider.min==0 and slider.max==100
    assert button.description=='开发板播放'
    PLAYERS.append(player)
    return player
lab.board_audio=checked_board_audio
'''
FINAL='''
from unittest.mock import patch
import subprocess,wave
VOICE_INPUT['button'].click()
assert INPUT_READY and provenance['source']=='public_audio'
assert PLAYERS
commands=[]
def simulated(command,**kwargs):
    if command[0]=='aplay':
        with wave.open(command[-1]) as wav:
            assert wav.getnchannels()==1 and wav.getsampwidth()==2 and wav.getnframes()>0
    commands.append(command)
    return subprocess.CompletedProcess(command,0,stdout='',stderr='')
with patch('subprocess.run',side_effect=simulated):
    for player in PLAYERS:
        slider,button=player.children[1].children
        button.click()
        assert not button.disabled
assert len(commands)==2*len(PLAYERS)
for i in range(0,len(commands),2):
    assert commands[i]==['amixer','-q','-c','Device','sset','PCM','100%','unmute']
    assert commands[i+1][:4]==['aplay','-q','-D','plughw:CARD=Device,DEV=0']
assert EXERCISE=='pending'
lab.save(Path(TELEMETRY_PATH),{'players':len(PLAYERS),'callbacks':len(commands)//2,'volume_percent':100,'usb_target':True,'public_input':True})
'''
report={'status':'running','chapters':[],'scope':'14个当前Notebook完整执行；所有渲染的播放回调使用命令替身检查路由及音量，不重复现场放音。真实唤醒/录音另列未执行。'}
selected={int(i) for i in os.environ.get('PLAYBACK_CHAPTERS','').split(',') if i}
if selected:
    previous=json.loads((ROOT/'playback-notebook-validation.json').read_text())
    report['chapters']=[r for r in previous['chapters'] if r['index'] not in selected]
for path in sorted((ROOT/'notebooks').glob('04_??_*.ipynb')):
    index=int(path.name.split('_')[1]);start=time.monotonic();row={'index':index,'notebook':path.name}
    if selected and index not in selected:continue
    try:
        original=nbformat.read(path,as_version=4)
        code=lambda book:[c.source for c in book.cells if c.cell_type=='code']
        student=nbformat.read(BASE/'实验工作区/实验04'/path.name,as_version=4)
        live_override=index==7 and code(student)!=code(original)
        if live_override:
            assert code(student)==[s.replace('LIVE_WAKE=False','LIVE_WAKE=True') for s in code(original)],'存在其他学生修改，需要单独核对'
            original=student
        assert code(nbformat.read(BASE/'backend/notebooks'/path.name,as_version=4))==code(nbformat.read(path,as_version=4))
        prelude=PRELUDE
        if live_override:
            prelude=prelude.replace('microphone_smoke.listen_serial=no_hardware','').replace('speech.listen_serial=no_hardware','').replace('speech.wake=no_hardware','')
        else:assert code(student)==code(original)
        nb=nbformat.from_dict(original);nb.cells.insert(0,nbformat.v4.new_code_cell(prelude))
        boot=next(i for i,c in enumerate(nb.cells) if c.cell_type=='code' and 'importlib.reload(lab)' in c.source)
        nb.cells.insert(boot+1,nbformat.v4.new_code_cell(HOOK))
        telemetry=OUT/f'chapter-{index:02d}.json'
        nb.cells.append(nbformat.v4.new_code_cell(FINAL.replace('TELEMETRY_PATH',repr(str(telemetry)))))
        NotebookClient(nb,timeout=180,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
        for cell in nb.cells:
            for output in cell.get('outputs',[]):
                assert '<audio' not in str(output.get('data',{}).get('text/html','')).lower(),'发现浏览器音频控件'
        nbformat.write(nb,OUT/path.name)
        row.update(json.loads(telemetry.read_text()),status='passed',code_cells=sum(c.cell_type=='code' for c in original.cells),source_copies='student_live_wake_setting_preserved' if live_override else 'matched',student_exercise='pending')
        if live_override:
            reports=list((WORK/'实验结果').glob('task04-voice-7-practice-*/learning-report.json'))
            result=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text())
            row['hardware_wake']=result['evidence']['hardware_wake']
        if index in (8,12):
            reports=list((WORK/'实验结果').glob(f'task04-voice-{index}-practice-*/learning-report.json'))
            result=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text());asr=result['evidence']['asr']
            assert asr['device']=='cuda:0' and asr['cpu_fallback'] is False
            row['asr_device']=asr['device']
    except Exception as error:row.update(status='failed',error=str(error),traceback=traceback.format_exc())
    row['seconds']=round(time.monotonic()-start,2);report['chapters'].append(row)
    (OUT/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in row.items() if k!='traceback'},ensure_ascii=False),flush=True)
report.update(status='passed' if len(report['chapters'])==14 and all(r['status']=='passed' for r in report['chapters']) else 'failed',
              hardware={'real_wake':'not_run','far_field_wake':'not_run','microphone_recording':'not_run'},results_dir=str(OUT))
report['chapters'].sort(key=lambda r:r['index'])
for row in report['chapters']:
    if 'hardware_wake' in row:report['hardware']['real_wake']='detected' if row['hardware_wake'].get('detected') else 'not_observed'
(OUT/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
(ROOT/'playback-notebook-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('FINAL',report['status'],sum(r['status']=='passed' for r in report['chapters']),flush=True)
