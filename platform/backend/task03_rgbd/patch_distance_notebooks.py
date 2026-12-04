"""Apply small reviewed changes without rebuilding student notebooks or cell IDs."""
from pathlib import Path
import hashlib
import json
import shutil
import time

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent.parent
manifest_path=ROOT/'chapters.json'
manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
backup=BASE/'.course-backups'/('task03-distance-'+time.strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True)
old_pose="cv2.putText(canvas,f'{index} '+lab.distance_text(stats),(int(x)+3,int(y)),0,.35,(0,220,255),1)"
new_pose="lab.draw_label(canvas,f'{index} '+lab.distance_text(stats),(int(x)+3,int(y)),(0,220,255),scale=.35)"
panel_point="lab.draw_label(canvas,str(index),(int(x)+3,int(y)),(0,220,255),scale=.3)"
changes=[]
for ch in manifest['chapters']:
    canonical=ROOT/'notebooks'/ch['notebook']
    edited=0
    for number,folder in enumerate([ROOT/'notebooks',BASE/'实验工作区/实验03',BASE/'backend/notebooks']):
        path=folder/ch['notebook']
        nb=json.loads(path.read_text(encoding='utf-8'))
        file_edits=0
        for cell in nb['cells']:
            if cell['cell_type']!='code':continue
            source=cell['source']
            if isinstance(source,list):source=''.join(source)
            before=source
            if 'import rgbd_lab as lab\n' in source and 'importlib.reload(lab)' not in source:
                source=source.replace('import sys, json, time, csv, hashlib, copy','import sys, json, time, csv, hashlib, copy, importlib')
                source=source.replace('import rgbd_lab as lab\n', 'import rgbd_lab as lab\nimportlib.reload(lab)\nimport capture_rgbd\nimportlib.reload(capture_rgbd)\n')
            source=source.replace(old_pose,new_pose)
            source=source.replace(new_pose,panel_point)
            source=source.replace("lab.show(canvas);cv2.imwrite(str(RESULTS/'pose-depth.jpg'),canvas)",
                                  "canvas=lab.keypoint_distance_panel(canvas,keypoint_records)\nlab.show(canvas,width=1000);cv2.imwrite(str(RESULTS/'pose-depth.jpg'),canvas)")
            if source!=before:
                cell['source']=source;file_edits+=1
        if not file_edits:continue
        edited+=file_edits
        raw=json.dumps(nb,ensure_ascii=False,indent=1).encode('utf-8')
        shutil.copy2(path,backup/(str(number)+'-'+path.name))
        temp=path.with_suffix('.ipynb.tmp');temp.write_bytes(raw);temp.replace(path)
    ch['sha256']=hashlib.sha256(canonical.read_bytes()).hexdigest()
    if edited:changes.append(ch['index'])
shutil.copy2(manifest_path,backup/'chapters.json')
manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'updated_chapters':changes,'backup':str(backup)},ensure_ascii=False))
