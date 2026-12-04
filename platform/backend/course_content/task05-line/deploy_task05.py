from pathlib import Path
import json,shutil,time,re
COURSE=Path('/home/nvidia/ai-course');ROOT=COURSE/'backend/course_content/task05-line';WORK=COURSE/'实验工作区/实验05'
BACKUP=COURSE/'.course-backups'/('task05-'+time.strftime('%Y%m%d-%H%M%S'));BACKUP.mkdir(parents=True)
report=json.loads((ROOT/'validation.json').read_text());assert report['status']=='passed' and report['chapters_executed']==12
def put(target,data):
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        backup=BACKUP/target.relative_to(COURSE);backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,backup)
    temporary=target.with_name(target.name+'.tmp-task05');temporary.write_bytes(data);temporary.replace(target)
for file in (ROOT/'notebooks').glob('*.ipynb'):put(WORK/file.name,file.read_bytes())
put(WORK/'lab_sources/task05-line-runtime.py',(ROOT/'line_runtime.py').read_bytes())
for name in ['line-3d.html','line-scene.json']:
    put(WORK/'产线预览'/name,(ROOT/'preview'/name).read_bytes())
manifest=json.loads((ROOT/'chapters.json').read_text());manifest['validation']=report
put(ROOT/'chapters.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
route=COURSE/'backend/chapter_routes.py';source=route.read_text()
if "course == '05'" not in source:
    match=re.search(r'courses/\(([0-9|]+)\)/chapters',source);assert match
    group=match[1];source=source[:match.start(1)]+group+'|05'+source[match.end(1):]
    marker='    if not manifest_path.is_file():';assert marker in source
    source=source.replace(marker,"    if course == '05':\n        manifest_path = ROOT/'course_content/task05-line/chapters.json'\n"+marker,1)
    compile(source,str(route),'exec');put(route,source.encode())
web=COURSE/'task01-app/web';catalog=web/'chapter-catalog.js';source=catalog.read_text()
def add_course(match):
    items=re.findall(r"'0[1-9]'",match[0])
    if "'05'" not in items:items.append("'05'")
    return '['+', '.join(items)+'].includes(course)'
source=re.sub(r"\[(?:'0[1-9]'\s*,?\s*)+\]\.includes\(course\)",add_course,source)
put(catalog,source.encode())
training=web/'training.js';source=training.read_text()
start=source.index(" 5: {title:");end=source.index(" 6: {title:",start)
source=source[:start]+''' 5: {title: '产品智能分拣系统搭建', cat: '三维产线编程', saveDir: 'task05-小节编号/时间',
  results: ['Notebook内可运行三维产线、场景JSON、事件日志', '分拣规则、手工调试记录与课程报告'],
  limits: '上方12节Notebook包含完整可编辑产线源码，直接运行可显示三维流水线。实训3模型接口已预留，尚未接入；手工调试不等于模型推理。',
  tabs: [
   {name: '产线编程与模型接口', items: [NB(['逐节运行并修改Notebook中的产线代码', '导出line-3d.html和line-scene.json', 'predict(frame_bgr, context)接口预留', '默认未接入模型时转人工复核；可显式切换手工调试'])]}
  ]},
'''+source[end:]
put(training,source.encode())
page=web/'training.html';source=page.read_text()
for script in ['training','chapter-catalog']:
    source=re.sub('/'+script+r'.js\?v=[^"\s]+','/'+script+'.js?v=task05-'+time.strftime('%Y%m%d%H%M%S'),source)
put(page,source.encode())
deployment={'task':5,'chapter_count':12,'workspace':str(WORK),'backup':str(BACKUP),'model_connected':False,'validation':'passed'}
(ROOT/'deployment.json').write_text(json.dumps(deployment,ensure_ascii=False,indent=2));print(json.dumps(deployment,ensure_ascii=False))
