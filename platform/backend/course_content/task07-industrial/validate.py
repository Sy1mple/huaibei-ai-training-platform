from pathlib import Path
import json,time,os,traceback
import nbformat
from nbclient import NotebookClient
ROOT=Path(__file__).resolve().parent;WORK=ROOT/'validation-workspace';WORK.mkdir(exist_ok=True)
report={'status':'running','kernel':'python3','chapters':[]}
selected={int(x) for x in os.getenv('SELECT_CHAPTERS','').split(',') if x}
if selected and (ROOT/'validation.json').exists():report['chapters']=[r for r in json.loads((ROOT/'validation.json').read_text())['chapters'] if r['index'] not in selected]
for path in sorted((ROOT/'notebooks').glob('*_??_*.ipynb')):
    index=int(path.name.split('_')[1])
    if selected and index not in selected:continue
    start=time.monotonic();row={'index':index,'notebook':path.name}
    try:
        nb=nbformat.read(path,as_version=4)
        nb.cells.insert(0,nbformat.v4.new_code_cell("import sys\nsys.path.insert(0,"+repr(str(ROOT))+ ")\nimport industrial_lab as tested\nfrom application_sdk import ServiceSDK\nimport capture_rgbd\ndef blocked(*a,**k):raise AssertionError('默认示例不能启动现场采集、录音或唤醒')\ncapture_rgbd.collect=blocked\nServiceSDK.record=blocked\nServiceSDK.wake=blocked"))
        NotebookClient(nb,timeout=240,kernel_name='python3',resources={'metadata':{'path':str(WORK)}}).execute()
        for c in nb.cells:
            for o in c.get('outputs',[]):assert '<audio' not in str(o.get('data',{}).get('text/html','')),'不能从电脑浏览器默认播放'
        reports=list((WORK/'实验结果').glob(f'*-{index:02d}-*/learning-report.json'));r=json.loads(max(reports,key=lambda p:p.stat().st_mtime).read_text())
        assert r['status']=='incomplete' and r['exercise']=='pending'
        row.update(status='passed',cells=len(nb.cells)-1,exercise='pending',report='incomplete',default_hardware='blocked')
    except Exception as e:row.update(status='failed',error=str(e),traceback=traceback.format_exc())
    row['seconds']=round(time.monotonic()-start,2);report['chapters'].append(row)
    (ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({k:(v[-500:] if k=='error' else v) for k,v in row.items() if k!='traceback'},ensure_ascii=False),flush=True)
report['chapters'].sort(key=lambda r:r['index']);report['chapters_executed']=sum(r['status']=='passed' for r in report['chapters'])
report['status']='passed' if report['chapters_executed']==len(list((ROOT/'notebooks').glob('*_??_*.ipynb'))) else 'failed'
(ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('FINAL',report['status'],report['chapters_executed'],flush=True)
