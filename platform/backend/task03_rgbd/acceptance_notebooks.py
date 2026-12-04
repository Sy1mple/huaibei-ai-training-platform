"""Run actual student notebooks against a specified real camera recording."""
from pathlib import Path
import argparse
import hashlib
import json
import time
import traceback
import nbformat
from nbclient import NotebookClient

parser=argparse.ArgumentParser()
parser.add_argument('--dataset',required=True)
parser.add_argument('--output',required=True)
parser.add_argument('--chapters',default='')
args=parser.parse_args()
ROOT=Path(__file__).resolve().parent
WORKSPACE=ROOT.parent.parent/'实验工作区/实验03'
dataset=Path(args.dataset)
dest=Path(args.output)
dest.mkdir(parents=True,exist_ok=True)
manifest=json.loads((ROOT/'chapters.json').read_text(encoding='utf-8'))
sequence=json.loads((dataset/'sequence.json').read_text(encoding='utf-8'))
selected=set(map(int,args.chapters.split(','))) if args.chapters else None
rows=[]


def distance_values(obj):
    if isinstance(obj,dict):
        if 'z_m' in obj:
            yield obj['z_m']
        for value in obj.values():
            yield from distance_values(value)
    elif isinstance(obj,list):
        for value in obj:
            yield from distance_values(value)


for chapter in manifest['chapters']:
    index=chapter['index']
    if selected is not None and index not in selected:
        continue
    working=dest/f'{index:02d}'
    working.mkdir(exist_ok=True)
    source=WORKSPACE/chapter['notebook']
    raw=source.read_bytes()
    nb=nbformat.reads(raw.decode('utf-8'),as_version=4)
    replacements=0
    for cell in nb.cells:
        if cell.cell_type=='code' and "DATASET = BACKEND/'task03_rgbd'/'sample'" in cell.source:
            cell.source=cell.source.replace("DATASET = BACKEND/'task03_rgbd'/'sample'",f'DATASET = Path({str(dataset)!r})')
            replacements+=1
    assert replacements==1, '必须能明确设置本次真实采集输入'
    start=time.monotonic()
    try:
        NotebookClient(nb,kernel_name='python3',timeout=180,
                       resources={'metadata':{'path':str(working)}},allow_errors=False).execute()
        reports=list(working.glob('实验结果/*/report.json'))
        latest=max(reports,key=lambda p:p.stat().st_mtime)
        report=json.loads(latest.read_text(encoding='utf-8'))
        assert report['student_status']=='pending' and report['exercise_status']=='pending'
        assert report['evidence']['dataset']==str(dataset)
        code=[c for c in nb.cells if c.cell_type=='code']
        assert len(code)==chapter['code_cells'] and all(c.execution_count is not None for c in code)
        distances=list(distance_values(report['evidence']))
        valid=[z for z in distances if z is not None]
        assert all(.2<=z<=5. for z in valid), '距离单位或范围异常'
        videos=[]
        import cv2
        for file in latest.parent.glob('*.avi'):
            cap=cv2.VideoCapture(str(file));decoded=0
            while True:
                ok,image=cap.read()
                if not ok:break
                assert image.shape[:2]==(480,640)
                decoded+=1
            cap.release()
            assert decoded==sequence['count'],(file.name,decoded,sequence['count'])
            videos.append(dict(file=str(file),decoded_frames=decoded))
        gifs=[str(p) for p in latest.parent.glob('*.gif')]
        if index in (4,6,8,13):
            assert videos and gifs,'视频章节必须产生可解码完整视频和Notebook预览'
        nbformat.write(nb,working/'executed.ipynb')
        row=dict(index=index,title=chapter['title'],status='passed',seconds=round(time.monotonic()-start,2),
                 notebook_sha256=hashlib.sha256(raw).hexdigest(),code_cells=len(code),
                 valid_distance_records=len(valid),unknown_distance_records=len(distances)-len(valid),
                 report=str(latest),videos=videos,gifs=gifs)
    except Exception as e:
        row=dict(index=index,title=chapter['title'],status='failed',seconds=round(time.monotonic()-start,2),error=str(e))
        (working/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
    rows.append(row)
    print(json.dumps(row,ensure_ascii=False),flush=True)
    result=dict(dataset=str(dataset),mode=sequence['mode'],source=sequence['source'],
                dataset_sha256=hashlib.sha256((dataset/'sequence.json').read_bytes()).hexdigest(),
                status='running',chapters=rows)
    (dest/'notebook-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
result['status']='passed' if all(r['status']=='passed' for r in rows) else 'failed'
(dest/'notebook-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
raise SystemExit(0 if result['status']=='passed' else 1)
