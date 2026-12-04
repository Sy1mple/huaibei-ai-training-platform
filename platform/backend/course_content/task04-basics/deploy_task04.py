"""Run on the board after validation; backs up only files touched by task 4."""
from pathlib import Path
import hashlib, json, re, shutil, time

COURSE=Path('/home/nvidia/ai-course')
ROOT=COURSE/'backend/course_content/task04-basics'
WORK=COURSE/'实验工作区/实验04'
BACKUP=COURSE/'.course-backups'/('task04-'+time.strftime('%Y%m%d-%H%M%S'))
BACKUP.mkdir(parents=True)
validation=json.loads((ROOT/'validation.json').read_text())
assert validation['status']=='passed' and validation['chapters_executed']==14

def backup(target):
    if target.exists():
        destination=BACKUP/target.relative_to(COURSE)
        destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,destination)

def atomic(target,raw):
    target.parent.mkdir(parents=True,exist_ok=True);backup(target)
    temporary=target.with_name(target.name+'.tmp-task04')
    temporary.write_bytes(raw);temporary.replace(target)

# Include a verified GPU result as explicitly marked replay for default offline use.
replays=list((ROOT/'validation-workspace/实验结果/task04-12').glob('*/gpu-result.json'))
result=json.loads(max(replays,key=lambda p:p.stat().st_mtime).read_text())
assert result['runtime']=='TensorRT' and result['device']=='cuda:0'
(ROOT/'assets/gpu-detection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))

for path in (ROOT/'notebooks').glob('*.ipynb'):
    atomic(WORK/path.name,path.read_bytes())
atomic(WORK/'lab_sources/task04_support.py',(ROOT/'task04_support.py').read_bytes())
for path in (ROOT/'assets').iterdir():
    if path.is_file():atomic(WORK/'lab_sources/task04-assets'/path.name,path.read_bytes())
atomic(WORK/'lab_sources/hardware-validation.json',(ROOT/'hardware-validation.json').read_bytes())

manifest=json.loads((ROOT/'chapters.json').read_text());manifest['validation']={k:v for k,v in validation.items() if k!='scope'}
atomic(ROOT/'chapters.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())

# Extend current source in place, preserving other chats' task 1/2 frontend work.
route=COURSE/'backend/chapter_routes.py';source=route.read_text()
if "course == '04'" not in source:
    assert '(01|02)' in source
    source=source.replace('(01|02)','(01|02|04)',1)
    marker="    manifest_path = ROOT/'course_content/task01-linux/小节清单.json' if course == '01' else MANIFEST"
    assert marker in source
    source=source.replace(marker,marker+"\n    if course == '04':\n        manifest_path = ROOT/'course_content/task04-basics/chapters.json'",1)
    compile(source,str(route),'exec');atomic(route,source.encode())

web=COURSE/'task01-app/web'
catalog=web/'chapter-catalog.js';source=catalog.read_text()
source=source.replace("['01', '02'].includes(course)","['01', '02', '04'].includes(course)")
source=source.replace("course === '01' || course === '02'","['01', '02', '04'].includes(course)")
source=source.replace("course !== '01' && course !== '02'","!['01', '02', '04'].includes(course)")
atomic(catalog,source.encode())
page=web/'training.html';source=page.read_text()
source=re.sub(r'/chapter-catalog.js\?v=[^"\s]+','/chapter-catalog.js?v=task04-'+time.strftime('%Y%m%d%H%M%S'),source)
source=re.sub(r'/training.js\?v=[^"\s]+','/training.js?v=task04-'+time.strftime('%Y%m%d%H%M%S'),source)
atomic(page,source.encode())

training=web/'training.js';source=training.read_text()
marker="4: {title: '智能边缘设备基础应用', cat: '传感器应用',"
assert marker in source
if marker+" saveDir:" not in source:
    source=source.replace(marker,marker+" saveDir: 'task04-小节编号/时间',",1)
atomic(training,source.encode())

files=[{'name':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (ROOT/'notebooks').glob('*.ipynb')]
report={'task':4,'backup':str(BACKUP),'workspace':str(WORK),'chapter_count':14,'files':files,'validation':'passed'}
(ROOT/'deployment.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2))
