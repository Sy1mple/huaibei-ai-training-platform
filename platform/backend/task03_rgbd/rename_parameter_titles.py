"""Rename task 3 labels to the specification; keep all executable cells intact."""
from pathlib import Path
import json,shutil,time,hashlib
BASE=Path('/home/nvidia/ai-course');ROOT=BASE/'backend/task03_rgbd'
BACKUP=BASE/'backups'/('task03-parameter-titles-'+time.strftime('%Y%m%d-%H%M%S'))
names={3:'图像目标分类',4:'视频目标分类',5:'图像目标检测',6:'视频目标检测',7:'图像目标分割',8:'视频目标分割',9:'人脸检测',10:'姿态检测'}
manifest=json.loads((ROOT/'chapters.json').read_text());renames={};mapping=[]
for c in manifest['chapters']:
    if c['index'] in names:
        title=names[c['index']];new=f"03_{c['index']:02d}_{title}.ipynb"
        renames[c['title']]=title
        mapping.append({'index':c['index'],'old_title':c['title'],'title':title,'old_notebook':c['notebook'],'notebook':new})
def labels(value):
    if isinstance(value,str):
        for old,new in renames.items():value=value.replace(old,new)
        return value
    if isinstance(value,list):return [labels(v) for v in value]
    if isinstance(value,dict):return {k:labels(v) for k,v in value.items()}
    return value
def backup(path):
    if path.exists():
        dest=BACKUP/path.relative_to(BASE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
def write(path,data):
    backup(path);tmp=path.with_name(path.name+'.rename-tmp');tmp.write_bytes(data);tmp.replace(path)
folders=[ROOT/'notebooks',BASE/'实验工作区/实验03',BASE/'backend/notebooks']
unchanged=0
for folder in folders:
    for c in manifest['chapters']+[{'notebook':manifest.get('index_notebook','03_智能边缘设备算法应用.ipynb')}]:
        old=folder/c['notebook']
        if not old.exists():continue
        nb=json.loads(old.read_text());original=[cell['source'] for cell in nb['cells'] if cell['cell_type']=='code']
        for cell in nb['cells']:
            if cell['cell_type']=='markdown':cell['source']=labels(cell['source'])
        nb['metadata']=labels(nb.get('metadata',{}))
        assert original==[cell['source'] for cell in nb['cells'] if cell['cell_type']=='code']
        new=folder/labels(old.name);write(new,json.dumps(nb,ensure_ascii=False,indent=1).encode())
        if new!=old:backup(old);old.unlink()
        unchanged+=1
manifest=labels(manifest)
for c in manifest['chapters']:
    if c['index'] in (5,6):c['goal']='物体检测实训：'+c['goal'].removeprefix('物体检测实训：')
    c['sha256']=hashlib.sha256((ROOT/'notebooks'/c['notebook']).read_bytes()).hexdigest()
write(ROOT/'chapters.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
path=BASE/'backend/courses.json';courses=json.loads(path.read_text());task=next(c for c in courses if c['id']==3)
task['chapters']=[c['title'] for c in manifest['chapters']]
write(path,json.dumps(courses,ensure_ascii=False,indent=2).encode())
report={'status':'passed','backup':str(BACKUP),'renamed':mapping,'notebooks_checked':unchanged,'executable_cells':'unchanged'}
(ROOT/'parameter-title-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
