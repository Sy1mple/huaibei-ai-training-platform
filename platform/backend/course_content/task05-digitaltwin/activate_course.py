"""Run after real browser runtime and independent notebook validation pass."""
from pathlib import Path
import json,shutil,time
ROOT=Path(__file__).parent;COURSE=Path('/home/nvidia/ai-course');WORK=COURSE/'实验工作区/实验05'
assert json.loads((ROOT/'notebook-validation.json').read_text())['status']=='passed'
assert json.loads((ROOT/'board-runtime-validation.json').read_text())['status']=='passed'
backup=COURSE/'.course-backups'/('task05-digitaltwin-'+time.strftime('%Y%m%d-%H%M%S'));backup.mkdir(parents=True)
def put(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        old=backup/p.relative_to(COURSE);old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,old)
    temp=p.with_name(p.name+'.tmp-digitaltwin');temp.write_bytes(data);temp.replace(p)
for file in (ROOT/'notebooks').glob('*.ipynb'):put(WORK/file.name,file.read_bytes())
runtime=WORK/'digitaltwin-line'
if not runtime.exists():runtime.symlink_to(ROOT/'webgl',target_is_directory=True)
for path in (ROOT/'source').rglob('*'):
    if path.is_file():put(WORK/'lab_sources/digitaltwin-source'/path.relative_to(ROOT/'source'),path.read_bytes())
manifest=json.loads((ROOT/'chapters.json').read_text());manifest['validation']=json.loads((ROOT/'notebook-validation.json').read_text())
put(ROOT/'chapters.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
route=COURSE/'backend/chapter_routes.py';source=route.read_text()
old="manifest_path = ROOT/'course_content/task05-line/chapters.json'"
new="manifest_path = ROOT/'course_content/task05-digitaltwin/chapters.json'"
assert old in source or new in source;source=source.replace(old,new);compile(source,str(route),'exec');put(route,source.encode())
web=COURSE/'task01-app/web';p=web/'training.js';source=p.read_text();a=source.index(' 5: {title:');b=source.index(' 6: {title:',a)
source=source[:a]+''' 5: {title: '产品智能分拣系统搭建', cat: '团结引擎三维产线', saveDir: 'task05-digitaltwin-会话ID',
  results: ['团结WebGL产线、配置与事件JSON', '检测工位、气缸推料、滑槽收料与复核报告'],
  limits: '12节独立Notebook直接嵌入真正的团结引擎产线，基于MIT开源项目DigitalTwinUnity。实训3模型接口预留，当前未接入；预设缺陷仅是教学外观，当前主线收料计入复核。',
  tabs: [{name:'产线源码与接口', items:[NB(['Notebook内运行团结引擎WebGL','源码与MIT许可位于实验目录lab_sources/digitaltwin-source','模型未接入时转待复核','从场景导出会话事件并上传Notebook核对'])]}]},
'''+source[b:];put(p,source.encode())
p=web/'training.html';source=p.read_text();import re
source=re.sub(r'/training.js\?v=[^"\s]+','/training.js?v=digitaltwin-'+time.strftime('%Y%m%d%H%M%S'),source);put(p,source.encode())
report={'task':5,'status':'deployed','backup':str(backup),'engine':'Tuanjie WebGL','model_connected':False,'chapter_count':12,'runtime_url':'/course-assets/task05-digitaltwin/notebook.html'}
(ROOT/'deployment.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
