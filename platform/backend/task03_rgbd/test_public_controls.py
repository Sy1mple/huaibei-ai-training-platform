"""Verify public sample access never opens a camera, and mode changes clear old output."""
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import time
import json
import os
import ipywidgets as widgets
import rgbd_lab as lab
import notebook_inputs as inputs

root=Path(__file__).resolve().parent
dest=root/'input-validation'/('public-'+time.strftime('%Y%m%d-%H%M%S'))
dest.mkdir(parents=True)
os.chdir(dest)
namespace=dict(RESULTS=dest,BACKEND=lab.BACKEND,EVIDENCE={})
seq=json.loads((root/'sample/sequence.json').read_text())
assert seq['source']=='public_rgbd_dataset' and seq['dataset_name'].startswith('TUM')
with patch.object(lab,'capture_sequence',side_effect=AssertionError('不得访问摄像头')) as camera:
    with patch.object(inputs,'show_pair') as preview:
        panel=inputs.controls(namespace)
        namespace['INPUT_PANEL']=panel
        assert preview.call_count==0,'运行入口时不能自动显示旧画面'
        panel['run'].click()
        assert namespace['sequence']['source']=='public_rgbd_dataset'
        assert preview.call_count==1
        for next_mode in ['camera','media','rgbd','sample']:
            panel['output'].outputs=({'output_type':'stream','name':'stdout','text':'old printed output'},)
            panel['output'].append_display_data('old image')
            download_panel=panel['panel'].children[-1]
            download_panel.outputs=({'output_type':'stream','name':'stdout','text':'old download link'},)
            panel['source'].value=next_mode
            assert panel['output'].outputs==(),next_mode
            assert download_panel.outputs==(),next_mode
            assert namespace['_input_pending'] is True
        panel['run'].click()
        assert namespace['_input_pending'] is False
        assert preview.call_count==2
        camera.assert_not_called()
        replacement=inputs.controls(namespace)
        assert panel['panel'].comm is None,'重新运行入口必须关闭旧控件'
result={'status':'passed','public_source':seq['dataset_name'],'camera_calls_on_sample':0,
        'automatic_preview_calls':0,'cleared_on_modes':['camera','media','rgbd','sample'],
        'outputs_cleared':['text','image','download'],'old_widget_closed':True}
lab.write_json(dest/'results.json',result)
print('PUBLIC_CONTROLS',json.dumps(result,ensure_ascii=False))
