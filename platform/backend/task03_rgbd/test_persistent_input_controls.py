"""Exercise input callbacks in a real kernel; reject cell-wide clear messages."""
from pathlib import Path
import json,sys,tempfile
import nbformat
from nbclient import NotebookClient

ROOT=Path(__file__).resolve().parent
class Messages(NotebookClient):
    def process_message(self,msg,cell,cell_index):
        if msg['msg_type']=='clear_output':self.clears+=1
        return super().process_message(msg,cell,cell_index)

source=str(Path(sys.argv[1]).resolve()) if len(sys.argv)>1 else str(ROOT/'notebook_inputs.py')
code='''
import sys,importlib.util,tempfile
from pathlib import Path
sys.path.insert(0,ROOT_VALUE)
spec=importlib.util.spec_from_file_location('tested_inputs',SOURCE_VALUE)
inputs=importlib.util.module_from_spec(spec);spec.loader.exec_module(inputs)
def no_capture(*a,**k):raise AssertionError('切换入口不得访问摄像头')
inputs.lab.capture_sequence=no_capture
folder=tempfile.TemporaryDirectory();ns={'RESULTS':Path(folder.name)}
ui=inputs.controls(ns);ns['INPUT_PANEL']=ui
ui.setdefault('downloads',ui['panel'].children[-1])
model=ui['panel'].model_id;children=ui['panel'].children
options=ui['source'].options
for _ in range(10):
    for mode in ['camera','media','rgbd','sample']:
        ui['output'].append_stdout('old printed result')
        ui['output'].append_display_data({'image/png':'old preview'})
        ui['downloads'].append_display_data({'text/html':'old download link'})
        ui['source'].value=mode
        assert not ui['output'].outputs and not ui['downloads'].outputs
        assert ui['panel'].model_id==model and ui['panel'].children==children
        assert ui['source'].options==options and ui['source'] in children
        assert ui['source'].layout.display!='none' and not ui['source'].disabled
        assert ui['panel'].comm is not None and ui['source'].comm is not None
print('40 switches: persistent options, cleared results, no camera access')
'''.replace('ROOT_VALUE',repr(str(ROOT))).replace('SOURCE_VALUE',repr(source))
nb=nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell(code)])
client=Messages(nb,timeout=60,kernel_name='python3',resources={'metadata':{'path':str(ROOT)}});client.clears=0
client.execute()
views=[o for o in nb.cells[0].outputs if 'application/vnd.jupyter.widget-view+json' in o.get('data',{})]
result={'switches':40,'cell_clear_messages':client.clears,'persistent_panel_views':len(views)}
print(json.dumps(result),flush=True)
assert client.clears==0,'切换只允许清空结果控件，不能向整个单元格发送clear_output'
assert len(views)==1,'入口控件必须始终保留在单元格输出中'
result['status']='passed'
(ROOT/'persistent-input-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
