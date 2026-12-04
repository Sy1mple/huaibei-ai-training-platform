"""Execute shipped examples in fresh Jupyter kernels; keep student work pending."""
from pathlib import Path
import json
import os
import time
import traceback
import nbformat
from nbclient import NotebookClient

ROOT=Path(__file__).resolve().parent
DEST=Path('/home/nvidia/ai-course/.course-upgrades/task03-validation')
DEST.mkdir(parents=True,exist_ok=True)
manifest=json.loads((ROOT/'chapters.json').read_text(encoding='utf-8'))
rows=[]
for chapter in manifest['chapters']:
    index=chapter['index']
    working=DEST/f'{index:02d}'
    working.mkdir(exist_ok=True)
    nb=nbformat.read(ROOT/'notebooks'/chapter['notebook'],as_version=4)
    start=time.monotonic()
    try:
        client=NotebookClient(nb,kernel_name='python3',timeout=180,
                              resources={'metadata':{'path':str(working)}},allow_errors=False)
        client.execute()
        reports=list(working.glob('实验结果/*/report.json'))
        report=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text(encoding='utf-8'))
        assert report['student_status']=='pending', '默认独立题不能显示已完成'
        assert report['exercise_status']=='pending'
        code=[c for c in nb.cells if c.cell_type=='code']
        assert all(c.execution_count is not None for c in code)
        nbformat.write(nb,working/'executed.ipynb')
        row=dict(index=index,title=chapter['title'],status='passed',seconds=round(time.monotonic()-start,2),
                 code_cells=len(code),student_status=report['student_status'],report=str(max(reports,key=lambda p:p.stat().st_mtime)))
    except Exception as e:
        row=dict(index=index,title=chapter['title'],status='failed',seconds=round(time.monotonic()-start,2),error=str(e))
        (working/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
    rows.append(row)
    print(json.dumps(row,ensure_ascii=False),flush=True)
    result=dict(status='passed' if len(rows)==len(manifest['chapters']) and all(r['status']=='passed' for r in rows) else 'in_progress',
                chapters_executed=len(rows),chapters=rows,kernel='python3',scope='真实RGB-D默认示例；学生独立题保持pending，现场尺量和标注未代填')
    (ROOT/'chapter-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
if not all(r['status']=='passed' for r in rows):
    raise SystemExit(1)
