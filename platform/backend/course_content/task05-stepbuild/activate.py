from pathlib import Path
import json,shutil,time,re
ROOT=Path(__file__).parent;COURSE=Path('/home/nvidia/ai-course');WORK=COURSE/'实验工作区/实验05'
assert json.loads((ROOT/'notebook-validation.json').read_text())['status']=='passed'
assert json.loads((ROOT/'board-preview-validation.json').read_text())['status']=='passed'
BACKUP=COURSE/'.course-backups'/('task05-stepbuild-'+time.strftime('%Y%m%d-%H%M%S'));BACKUP.mkdir(parents=True)
def put(path,data):
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():
  dest=BACKUP/path.relative_to(COURSE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
 temp=path.with_name(path.name+'.tmp-stepbuild');temp.write_bytes(data);temp.replace(path)
for path in (ROOT/'notebooks').glob('*.ipynb'):put(WORK/path.name,path.read_bytes())
for path in (ROOT/'source').rglob('*'):
 if path.is_file():put(WORK/'lab_sources/stepbuild-source'/path.relative_to(ROOT/'source'),path.read_bytes())
manifest=json.loads((ROOT/'chapters.json').read_text());manifest['validation']=json.loads((ROOT/'notebook-validation.json').read_text());put(ROOT/'chapters.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
path=COURSE/'backend/chapter_routes.py';source=path.read_text();old="manifest_path = ROOT/'course_content/task05-digitaltwin/chapters.json'";new="manifest_path = ROOT/'course_content/task05-stepbuild/chapters.json'";assert old in source or new in source;source=source.replace(old,new);compile(source,str(path),'exec');put(path,source.encode())
web=COURSE/'task01-app/web';path=web/'training.js';source=path.read_text();a=source.index(' 5: {title:');b=source.index(' 6: {title:',a)
source=source[:a]+''' 5: {title: '产品智能分拣系统搭建', cat: '从零逐步搭建三维产线', saveDir: 'task05-build-小节编号-时间',
  results: ['每节实际构建的部件、场景JSON与预览', '最后一节的完整输送、检测、推料与收料联动记录'],
  limits: '参照DigitalTwinUnity源码逐步搭建。前面各节只增加并单独测试对应模块，完整联动放在最后一节。预览界面为中文；本节新增部件高亮，可与前节对比。不使用实训3模型，分拣采用学生编写的教学规则。',
  tabs: [{name:'分步搭建说明',items:[NB(['每节运行代码生成不同的场景，不是反复打开同一完整产线','修改Notebook中的部件坐标和尺寸会直接改变三维预览','前面逐节搭建与模块测试，最后才整线联动','原MIT源码与控制代码保存在lab_sources/stepbuild-source'])]}]},
'''+source[b:];put(path,source.encode())
path=web/'training.html';source=path.read_text();source=re.sub(r'/training.js\?v=[^"\s]+','/training.js?v=stepbuild-'+time.strftime('%Y%m%d%H%M%S'),source);put(path,source.encode())
report={'task':5,'status':'deployed','version':'6.0-stepbuild','backup':str(BACKUP),'chapters':12,'interface_language':'zh-CN','integration_only_last':True,'preview':'/course-assets/task05-stepbuild/lesson.html?scene=example-11'}
(ROOT/'deployment.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
