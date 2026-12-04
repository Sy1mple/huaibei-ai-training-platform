from pathlib import Path
import json,time
import nbformat
from nbclient import NotebookClient
ROOT=Path(__file__).parent;WORK=ROOT/'validation-workspace';WORK.mkdir(exist_ok=True)
link=WORK/'digitaltwin-line'
if not link.exists():link.symlink_to(ROOT/'webgl',target_is_directory=True)
report={'task':5,'engine':'Tuanjie WebGL','model_connected':False,'chapters':[]}
for path in sorted((ROOT/'notebooks').glob('05_??_*.ipynb')):
    started=time.monotonic();index=int(path.name.split('_')[1]);row={'index':index}
    try:
        nb=nbformat.read(path,as_version=4)
        NotebookClient(nb,timeout=120,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
        htmls=[out['data']['text/html'] for c in nb.cells if c.cell_type=='code' for out in c.outputs if 'text/html' in out.get('data',{})]
        assert any('course-assets/task05-digitaltwin/notebook.html' in s for s in htmls)
        reports=sorted((WORK/'实验结果').glob('*/report.json'),key=lambda p:p.stat().st_mtime)
        r=json.loads(reports[-1].read_text());assert r['section']==index and r['checks']['budget']=='pending' and r['status']=='incomplete'
        row.update(status='passed',cells=len(nb.cells),iframe=True,exercise='pending')
    except Exception as error:row.update(status='failed',error=str(error))
    row['seconds']=round(time.monotonic()-started,2);report['chapters'].append(row);print(index,row['status'],row.get('error','')[-600:],flush=True)
    (ROOT/'notebook-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
report['status']='passed' if len(report['chapters'])==12 and all(r['status']=='passed' for r in report['chapters']) else 'failed'
(ROOT/'notebook-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('final',report['status'])
