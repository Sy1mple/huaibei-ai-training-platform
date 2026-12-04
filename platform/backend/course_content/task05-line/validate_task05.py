from pathlib import Path
import json,time,traceback,os
import nbformat
from nbclient import NotebookClient
ROOT=Path(__file__).parent
WORK=ROOT/'validation-workspace';WORK.mkdir(exist_ok=True)
EXEC=ROOT/'executed';EXEC.mkdir(exist_ok=True)
report={'task':5,'status':'running','model_connected':False,'chapters':[]}
selected={int(x) for x in os.environ.get('TASK05_CHAPTERS','').split(',') if x.strip()}
if selected and (ROOT/'validation.json').exists():
    report['chapters']=[r for r in json.loads((ROOT/'validation.json').read_text())['chapters'] if r['index'] not in selected]
for path in sorted((ROOT/'notebooks').glob('05_??_*.ipynb')):
    index=int(path.name.split('_')[1])
    if selected and index not in selected:continue
    started=time.monotonic();row={'index':index,'notebook':path.name}
    try:
        nb=nbformat.read(path,as_version=4)
        NotebookClient(nb,timeout=180,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
        nbformat.write(nb,EXEC/path.name)
        folder=max((WORK/'实验结果'/f'task05-{index:02d}').iterdir(),key=lambda p:p.stat().st_mtime)
        r=json.loads((folder/'report.json').read_text());scene=json.loads((folder/'line-scene.json').read_text())
        assert r['status']=='incomplete' and r['checks']['exercise']['status']=='pending'
        assert r['model_connected'] is False and scene['model'] in ['task03_reserved_not_connected','manual_debug_not_ai']
        assert scene['frames'] and (folder/'line-3d.html').stat().st_size>10000
        outputs=[o for c in nb.cells if c.cell_type=='code' for o in c.outputs if 'text/html' in o.get('data',{})]
        assert any('<iframe' in o['data']['text/html'] for o in outputs),'未生成嵌入式视图'
        row.update(status='passed',cells=len(nb.cells),frames=len(scene['frames']),embedded_view=True,exercise='pending')
    except Exception as error:row.update(status='failed',error=str(error),traceback=traceback.format_exc())
    row['seconds']=round(time.monotonic()-started,2);report['chapters'].append(row)
    print(index,row['status'],row.get('error','')[-800:],flush=True)
    (ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
report['chapters'].sort(key=lambda r:r['index']);report['chapters_executed']=sum(r['status']=='passed' for r in report['chapters'])
report['status']='passed' if report['chapters_executed']==12 else 'failed'
(ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(report['status'],report['chapters_executed'])
