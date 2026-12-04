"""Change only task 4 playback controls, preserving each notebook's other edits."""
from pathlib import Path
import json,hashlib,ast,shutil,time
BASE=Path('/home/nvidia/ai-course');ROOT=BASE/'backend/course_content/task04-voice'
BACKUP=BASE/'backups'/('task04-board-playback-'+time.strftime('%Y%m%d-%H%M%S'));BACKUP.mkdir(parents=True)
def write(path,text):
    saved=BACKUP/path.relative_to(BASE);saved.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(path,saved);temp=path.with_name(path.name+'.playback-tmp');temp.write_text(text,encoding='utf8');temp.replace(path)
helper=ROOT/'voice_lab.py';text=helper.read_text()
assert 'def board_audio(' not in text,'Already patched; inspect before reapplying'
addition=(ROOT/'board_playback.py.txt').read_text()
text=text.replace('def input_panel(namespace):',addition+'\ndef input_panel(namespace):')
text=text.replace('from IPython.display import display,Audio','from IPython.display import display')
text=text.replace('display(Audio(x,rate=rate,normalize=False))','display(board_audio(x,rate=rate,normalize=False))')
text=text.replace("description='加载并试听'","description='加载音频'")
ast.parse(text);write(helper,text)
wording={
 'Notebook的Audio控件在浏览器电脑播放；aplay从开发板声卡播放。两者必须明确区分。':'本课程播放控件调用开发板USB声卡。点击“开发板播放”后出声；运行单元格只生成按钮，不自动播放。',
 '默认只生成并提供Notebook试听，不自动向现场扬声器播放。':'默认只生成音频与开发板播放按钮，点击按钮后才从开发板USB扬声器播放。',
 '只在浏览器试听，不自动播到现场扬声器。':'点击开发板播放按钮试听；执行单元格不会自动向扬声器播放。',
 '未从开发板扬声器播放；上方仅供浏览器试听。':'此单元未自动播放；点击上方开发板播放按钮可试听。',
 '声音来自哪台设备？单击Notebook试听不会证明开发板扬声器已播放。':'点击开发板播放按钮后，检查USB扬声器是否出声，并区分命令成功与实际听感。',
 'Notebook试听在浏览器电脑播放':'Notebook播放按钮从开发板USB扬声器输出',
}
def patch_text(text):
    text=text.replace('display(Audio(', 'display(lab.board_audio(')
    for old,new in wording.items():text=text.replace(old,new)
    return text
changed=[]
for folder in [ROOT/'notebooks',BASE/'backend/notebooks',BASE/'实验工作区/实验04']:
    for path in folder.glob('04_*.ipynb'):
        nb=json.loads(path.read_text());dirty=False
        for cell in nb['cells']:
            src=cell['source'];src=''.join(src) if isinstance(src,list) else src
            new=patch_text(src)
            if src!=new:
                cell['source']=new;dirty=True
                if cell['cell_type']=='code':cell['outputs']=[];cell['execution_count']=None;ast.parse(new)
            elif cell['cell_type']=='code' and 'VOICE_INPUT=lab.input_panel(' in src and cell.get('outputs'):
                cell['outputs']=[];cell['execution_count']=None;dirty=True
        if dirty:write(path,json.dumps(nb,ensure_ascii=False,indent=1));changed.append(str(path.relative_to(BASE)))
manifest=ROOT/'chapters.json';m=json.loads(manifest.read_text())
for chapter in m['chapters']:chapter['sha256']=hashlib.sha256((ROOT/'notebooks'/chapter['notebook']).read_bytes()).hexdigest()
m['playback']={'target':'board_usb','device':'plughw:CARD=Device,DEV=0','autoplay':False}
write(manifest,json.dumps(m,ensure_ascii=False,indent=2))
result={'backup':str(BACKUP),'changed':changed,'playback':m['playback']}
(ROOT/'board-playback-deployment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print('Updated playback notebooks:',len(changed))
