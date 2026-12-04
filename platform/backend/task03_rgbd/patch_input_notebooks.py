"""Add genuine input widgets and matched depth previews, retaining existing cells."""
from pathlib import Path
import json
import hashlib
import shutil
import time

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent.parent
manifest=json.loads((ROOT/'chapters.json').read_text(encoding='utf-8'))
backup=BASE/'.course-backups'/('task03-input-'+time.strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True)

for chapter in manifest['chapters']:
    index=chapter['index']
    for number,folder in enumerate([ROOT/'notebooks',BASE/'实验工作区/实验03',BASE/'backend/notebooks']):
        path=folder/chapter['notebook']
        nb=json.loads(path.read_text(encoding='utf-8'))
        if any(c.get('id')=='task03-input-entry' for c in nb['cells']):continue
        insert=None
        for position,cell in enumerate(nb['cells']):
            source=cell['source'];source=''.join(source) if isinstance(source,list) else source
            source=source.replace('本节独立使用真实深度摄像头 RGB-D 数据。','本节可使用摄像头、上传的图片/视频或配套RGB-D数据。未提供深度时距离不适用，其他识别正常运行。')
            if cell['cell_type']=='code' and "k=frame['meta']['rgb_intrinsic']" in source and 'def ' not in source:
                begin=source.index('K=np.array(');end=source.index('print(xyz)')
                body=source[begin:end]
                source=source[:begin]+"xyz=[]\nif not frame['meta'].get('has_depth',True) or not k:\n    print('未提供配套深度或相机内参，三维坐标不适用；二维姿态结果正常输出。')\nelse:\n"+'\n'.join('    '+line for line in body.splitlines())+'\n'+source[end:]
            if cell['cell_type']=='code' and "DATASET = BACKEND/'task03_rgbd'/'sample'" in source:
                marker="print('深度模式：'"
                if marker in source:
                    start=source.index(marker)
                    tail=source[start:]
                    source=source[:start]+"EVIDENCE['input_source'] = sequence['source']\nprint('输入来源：',sequence['source'])\nif frame['meta'].get('has_depth',True):\n"+'\n'.join('    '+line for line in tail.splitlines())+"\nelse:\n    print('未提供深度，距离不适用；其他识别结果正常输出。')\n"
                insert=position+1
            cell['source']=source
        assert insert is not None
        intro={'cell_type':'markdown','id':'task03-input-guide','metadata':{},'source':'''## 选择图片、视频与配套深度输入

运行下方入口，选择输入方式，点击“导入并预览”，再从后面的实验单元继续运行。

- **普通图片/视频：** 只选图片或视频即可，正常输出分类、检测、分割、人脸和姿态结果。未提供深度时只提示“距离不适用”，不会中断识别。
- **摄像头：** 从开发板摄像头现场采集，图像小节拍一组RGB-D，视频小节采集连续序列。
- **配套RGB-D：** 可直接选下方下载的ZIP。单张也可同时选择RGB图、深度NPY和JSON参数；深度必须已与RGB配准，不能上传深度伪彩图当作数值深度。

配套示例来自同次真实采集。导入后显示RGB、深度伪彩、有效深度比例及中心7×7毫米数值；完整深度可下载。视频小节使用多帧序列，不把单张图片复制成视频。

单张配套参数至少包含 `rgb_file`、`depth_file`、`scale_mm` 和 `alignment: "rgb_aligned"`。没有帧时间戳时，仅在确认为同一静止场景后勾选确认；未确认时识别仍正常进行，距离保持未知。'''}
        code={'cell_type':'code','id':'task03-input-entry','metadata':{},'execution_count':None,'outputs':[],
              'source':f'import notebook_inputs as inputs\nimportlib.reload(inputs)\nINPUT_PANEL = inputs.controls(globals(), video_required={index in (4,6,8)})\n'}
        nb['cells'][insert:insert]=[intro,code]
        nb['metadata']['input_modes']=['sample','camera','ordinary_media','rgbd_files']
        nb['metadata']['real_rgbd_required']=False
        shutil.copy2(path,backup/(str(number)+'-'+path.name))
        path.write_text(json.dumps(nb,ensure_ascii=False,indent=1),encoding='utf-8')
        if number==0:
            chapter['cells']=len(nb['cells']);chapter['code_cells']=sum(c['cell_type']=='code' for c in nb['cells'])
            chapter['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    print('updated',index,chapter['notebook'],flush=True)
manifest['input_modes']=['camera','ordinary_image','ordinary_video','matched_rgbd']
manifest['validation']['status']='pending_input_validation'
(ROOT/'chapters.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print('backup',backup)
