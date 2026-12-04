from pathlib import Path
import nbformat,json,time
from nbclient import NotebookClient
root=Path(__file__).resolve().parent
rows=[]
for path in sorted((root/'notebooks').glob('*.ipynb')):
 work=root/'validation'/path.stem;work.mkdir(parents=True,exist_ok=True)
 try:
  nb=nbformat.read(path,as_version=4);nbformat.validate(nb)
  NotebookClient(nb,timeout=180,kernel_name=nb.metadata.get('kernelspec',{}).get('name','python3'),resources={'metadata':{'path':str(work)}}).execute()
  nbformat.write(nb,work/'executed.ipynb')
  rows.append({'notebook':path.name,'status':'passed'})
  print('PASS',path.name,flush=True)
 except Exception as e:
  rows.append({'notebook':path.name,'status':'failed','error':str(e)})
  print('FAIL',path.name,str(e)[:600],flush=True)
(root/'validation.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
raise SystemExit(any(row['status']!='passed' for row in rows))
