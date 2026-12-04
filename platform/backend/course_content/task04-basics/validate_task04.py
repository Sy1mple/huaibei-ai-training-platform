"""Execute each chapter in a fresh kernel, check exercise/report honesty."""
from pathlib import Path
import json, os, time, traceback
import nbformat
from nbclient import NotebookClient

ROOT=Path(__file__).resolve().parent
WORK=ROOT/'validation-workspace';WORK.mkdir(exist_ok=True)
EXECUTED=ROOT/'executed';EXECUTED.mkdir(exist_ok=True)
report={'task':4,'status':'running','chapters':[],'scope':'示例逐节独立执行，学生练习保持pending；现场硬件另见hardware-validation.json'}
selected={int(x) for x in os.environ.get('TASK04_CHAPTERS','').split(',') if x.strip()}
if selected and (ROOT/'validation.json').exists():
    previous=json.loads((ROOT/'validation.json').read_text())
    report['chapters']=[row for row in previous['chapters'] if row['index'] not in selected]
os.environ['TASK04_GPU']='1'
for path in sorted((ROOT/'notebooks').glob('04_??_*.ipynb')):
    start=time.monotonic();index=int(path.name.split('_')[1]);row={'index':index,'notebook':path.name}
    if selected and index not in selected:continue
    try:
        notebook=nbformat.read(path,as_version=4)
        NotebookClient(notebook,timeout=180,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
        nbformat.write(notebook,EXECUTED/path.name)
        reports=list((WORK/'实验结果'/f'task04-{index:02d}').glob('*/learning-report.json'))
        result=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text())
        assert result['status']=='incomplete','空白学生报告不应算完成'
        assert result['checks'] and all(x['status']=='pending' for x in result['checks'].values()),result['checks']
        assert not any(output.get('output_type')=='error' for cell in notebook.cells if cell.cell_type=='code' for output in cell.outputs)
        if index==12:assert result['provenance']['inference_source']=='live_gpu_inference'
        row.update(status='passed',cells=len(notebook.cells),student_exercise_status='pending',report_status='incomplete')
    except Exception as error:
        row.update(status='failed',error=str(error),traceback=traceback.format_exc())
    row['seconds']=round(time.monotonic()-start,2);report['chapters'].append(row)
    print(json.dumps({k:v for k,v in row.items() if k!='traceback'},ensure_ascii=False),flush=True)
    (ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
report['status']='passed' if len(report['chapters'])==14 and all(r['status']=='passed' for r in report['chapters']) else 'failed'
report['chapters_executed']=sum(r['status']=='passed' for r in report['chapters'])
report['chapters'].sort(key=lambda row:row['index'])
(ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('FINAL',report['status'],report['chapters_executed'],flush=True)
