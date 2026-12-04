from pathlib import Path
import json,hashlib,shutil,time,ast
BASE=Path('/home/nvidia/ai-course');BACKUP=BASE/'backups'/('task08-09-board-playback-'+time.strftime('%Y%m%d-%H%M%S'))
replacement=(BASE/'backend/course_content/task09-application/application_sdk.board-update.py').read_bytes()
def write(p,data):
    if p.exists():
        target=BACKUP/p.relative_to(BASE);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
    temp=p.with_name(p.name+'.playback-tmp');temp.write_bytes(data);temp.replace(p)
def change(s):
    if isinstance(s,list):return [change(v) for v in s]
    return (s.replace('from IPython.display import display,Image,Audio','from IPython.display import display,Image')
        .replace('voice,save,panel','voice,save,panel,audio_output')
        .replace('display(Audio(','display(audio_output(')
        .replace('Notebook试听在浏览器播放，开发板USB扬声器播放需明确开启。','统一点击“开发板播放”按钮从开发板USB扬声器输出，不在浏览器电脑播放。')
        .replace('默认只合成WAV供Notebook试听，不自动从现场扬声器播出。','默认只合成WAV；点击“开发板播放”按钮后从开发板USB扬声器输出。')
        .replace('未从开发板扬声器播放，仅提供浏览器试听。','未自动播放，请点击上方开发板播放按钮。'))
for task in [8,9]:
    root=BASE/f'backend/course_content/task{task:02d}-application'
    assert hashlib.sha256((root/'application_sdk.py').read_bytes()).hexdigest()=='81feb260e36ca7ba576557bf2a0aed7121fffe86b546af04106bfd84c27164d4','SDK代码已变化，先合并现有修改'
    write(root/'application_sdk.py',replacement)
    m=json.loads((root/'chapters.json').read_text())
    for folder in [root/'notebooks',BASE/f'实验工作区/实验{task:02d}',BASE/'backend/notebooks']:
        for c in m['chapters']:
            p=folder/c['notebook'];nb=json.loads(p.read_text())
            for cell in nb['cells']:
                cell['source']=change(cell['source'])
                if cell['cell_type']=='code':
                    code=''.join(cell['source']) if isinstance(cell['source'],list) else cell['source'];ast.parse(code)
                    cell['outputs']=[];cell['execution_count']=None
            if task==9 and c['index']==3:
                extra='\n\n**唤醒说明：** 配套公开语音用于文件加载和开发板播放，并非“小微小微”硬件唤醒样本。真实唤醒需开启下方限时监听，再对开发板麦克风说“小微小微”。播放文件不等于收到硬件唤醒事件。\n'
                cell=nb['cells'][3];cell['source']=(''.join(cell['source']) if isinstance(cell['source'],list) else cell['source'])+extra
            write(p,json.dumps(nb,ensure_ascii=False,indent=1).encode())
    for c in m['chapters']:c['sha256']=hashlib.sha256((root/'notebooks'/c['notebook']).read_bytes()).hexdigest()
    m['audio_output']='explicit_board_usb_speaker';write(root/'chapters.json',json.dumps(m,ensure_ascii=False,indent=2).encode())
print('Patched 20 notebooks and both SDK adapters; backup:',BACKUP)
