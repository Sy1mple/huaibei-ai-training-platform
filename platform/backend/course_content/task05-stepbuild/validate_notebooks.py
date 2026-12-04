from pathlib import Path
import json,time
import nbformat
from nbclient import NotebookClient
ROOT=Path(__file__).parent;WORK=ROOT/'validation-workspace';WORK.mkdir(exist_ok=True)
report={'task':5,'version':'6.0-stepbuild','chapters':[]};counts=[]
for path in sorted((ROOT/'notebooks').glob('05_??_*.ipynb')):
 index=int(path.name.split('_')[1]);row={'index':index};started=time.monotonic()
 try:
  nb=nbformat.read(path,as_version=4);NotebookClient(nb,timeout=120,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
  folder=max((WORK/'实验结果').glob(f'task05-build-{index:02d}-*'),key=lambda p:p.stat().st_mtime)
  result=json.loads((folder/'report.json').read_text());scene=json.loads((folder/'scene.json').read_text());assert result['chapter']==index and result['status']=='incomplete' and result['checks']['exercise']=='pending'
  assert scene['stage']==index;count=len(scene['parts'])
  if index<11 and counts:assert count>counts[-1]
  counts.append(count)
  htmls=[o['data']['text/html'] for c in nb.cells if c.cell_type=='code' for o in c.outputs if 'text/html' in o.get('data',{})];assert any('task05-stepbuild/lesson.html?scene=' in s for s in htmls)
  if index<6:assert '工业相机' not in {p['id'] for p in scene['parts']}
  if index==11:assert 'reject' in scene['trainingPlan'] and 'pass' in scene['trainingPlan']
  row.update(status='passed',parts=count,cells=len(nb.cells),exercise='pending')
 except Exception as error:row.update(status='failed',error=str(error))
 row['seconds']=round(time.monotonic()-started,2);report['chapters'].append(row);print(index,row['status'],row.get('error','')[-700:],flush=True)
 (ROOT/'notebook-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
report['status']='passed' if len(report['chapters'])==12 and all(r['status']=='passed' for r in report['chapters']) else 'failed';report['parts_by_stage']=counts
(ROOT/'notebook-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('final',report['status'])
