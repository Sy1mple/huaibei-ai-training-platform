from pathlib import Path
import json,nbformat
from nbclient import NotebookClient
work=Path('/home/nvidia/ai-course/实验工作区/实验04')
path=next(work.glob('04_12_*.ipynb'))
nb=nbformat.read(path,as_version=4)
NotebookClient(nb,timeout=150,kernel_name='python3',resources={'metadata':{'path':str(work)}}).execute()
reports=list((work/'实验结果/task04-12').glob('*/learning-report.json'))
r=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text())
assert r['provenance']['inference_source']=='real_gpu_result_replay'
assert r['status']=='incomplete'
print('deployed default replay: passed')
