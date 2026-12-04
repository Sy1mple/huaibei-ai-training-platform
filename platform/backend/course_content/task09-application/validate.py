from pathlib import Path
import sys,json,time,traceback,os
import nbformat
from nbclient import NotebookClient
ROOT=Path(__file__).resolve().parent;work=ROOT/'validation-workspace';work.mkdir(exist_ok=True)
report={'status':'running','kernel':'python3','chapters':[]}
selected={int(x) for x in os.getenv('SELECT_CHAPTERS','').split(',') if x}
if selected and (ROOT/'validation.json').exists():report['chapters']=[c for c in json.loads((ROOT/'validation.json').read_text())['chapters'] if c['index'] not in selected]
for path in sorted((ROOT/'notebooks').glob('*_??_*.ipynb')):
    index=int(path.name.split('_')[1])
    if selected and index not in selected:continue
    start=time.monotonic();row={'index':index,'notebook':path.name}
    try:
        nb=nbformat.read(path,as_version=4)
        nb.cells.insert(0,nbformat.v4.new_code_cell("import sys\nsys.path.insert(0,"+repr(str(ROOT))+ ")\nfrom application_sdk import TicketSDK,ServiceSDK\ndef blocked(*a,**k):raise AssertionError('默认示例不能访问现场设备')\nTicketSDK.capture=blocked\nServiceSDK.record=blocked\nServiceSDK.wake=blocked"))
        NotebookClient(nb,timeout=180,kernel_name='python3',resources={'metadata':{'path':str(work)}}).execute()
        for cell in nb.cells:
            for output in cell.get('outputs',[]):
                data=output.get('data',{})
                assert not any(k.startswith('audio/') for k in data),'禁止向浏览器嵌入音频'
                assert '<audio' not in str(data.get('text/html','')),'禁止浏览器本机播放器'
        result=sorted((work/'实验结果').glob(f'*-{index:02d}-*/learning-report.json'),key=lambda p:p.stat().st_mtime)[-1]
        r=json.loads(result.read_text());assert r['status']=='incomplete' and r['student_exercise']=='pending'
        row.update(status='passed',cells=len(nb.cells)-1,student_exercise='pending',report='incomplete',hardware_default='blocked')
    except Exception as e:row.update(status='failed',error=str(e),traceback=traceback.format_exc())
    row['seconds']=round(time.monotonic()-start,2);report['chapters'].append(row)
    (ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in row.items() if k!='traceback'},ensure_ascii=False),flush=True)
report['chapters'].sort(key=lambda c:c['index']);report['chapters_executed']=sum(c['status']=='passed' for c in report['chapters'])
report['status']='passed' if report['chapters_executed']==10 else 'failed'
(ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('FINAL',report['status'],report['chapters_executed'],flush=True)
