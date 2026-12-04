"""Replace private recording defaults with public-file input and clarify the notebook flow."""
from pathlib import Path
import json
import hashlib
import shutil
import time

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent.parent
manifest=json.loads((ROOT/'chapters.json').read_text(encoding='utf-8'))
backup=BASE/'.course-backups'/('task03-public-input-'+time.strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True)
old_capture="""if CAPTURE_NEW:
    DATASET = RESULTS/'现场RGBD采集'
    lab.capture_sequence(DATASET, count=12, mode=DEPTH_MODE)
"""
for chapter in manifest['chapters']:
    for number,folder in enumerate([ROOT/'notebooks',BASE/'实验工作区/实验03',BASE/'backend/notebooks']):
        path=folder/chapter['notebook'];nb=json.loads(path.read_text(encoding='utf-8'))
        for cell in nb['cells']:
            source=cell['source'];source=''.join(source) if isinstance(source,list) else source
            if cell['cell_type']=='code' and "DATASET = BACKEND/'task03_rgbd'/'sample'" in source:
                source=source.replace(old_capture,'# 本准备单元仅读取公开示例文件。现场采集仅通过下面入口明确选择后启动。\n')
                source=source.replace('# 每节可独立运行。默认回放本机深度摄像头真实采集的数据，便于公平比较。','# 每节独立运行。默认读取TUM公开RGB-D配套示例文件，不开启任何摄像头。')
                source=source.replace('# 换场景时，将 CAPTURE_NEW 改为 True；采集结束后释放设备，不接管已有视频流。','# 切换输入方式请使用下一单元入口；改选后点击按钮，再运行后续实验。')
                source=source.replace('CAPTURE_NEW = False','CAPTURE_NEW = False  # 保留旧变量兼容；不在本单元触发采集')
                source=source.replace("print('输入来源：',sequence['source'])", "print('默认输入：TUM公开RGB-D数据集文件；不使用电脑或开发板摄像头。')\nprint('请选择下一单元输入方式，点击按钮后预览；再继续后续实验。')")
                # Avoid a misleading SDK depth-mode transcript for downloaded dataset files.
                pos=source.find("if frame['meta'].get('has_depth',True):")
                if pos>=0:source=source[:pos]
            if cell.get('id')=='task03-input-guide':
                source=source.replace('**摄像头：**','**开发板深度摄像头（可选）：**')
                source=source.replace('配套示例来自同次真实采集。','默认配套示例来自公开的TUM RGB-D freiburg3_sitting_static数据集，不使用本机电脑或开发板的历史画面。来源：https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download 。RGB与深度为数据集配对帧，已配准；每个PNG深度单位为0.2毫米。')
                source+='\n\n切换模式会清空旧预览、打印和下载链接。请点击当前模式的按钮后继续实验；重新运行本入口会关闭上一份控件，避免堆积。'
            if cell['cell_type']=='markdown':
                source=source.replace('默认数据来自本机深度摄像头实拍序列，不是网上图片、随机深度或单张图复制成视频。需要新场景时开启采集；关闭其他占用摄像头的实验后再开始，采集器不会停止既有视频流。','默认输入为已下载的TUM公开RGB-D连续序列，彩色和深度成对保存。也可上传普通图片或视频；未提供深度时距离不适用，其他识别正常运行。需要现场采集时，请明确选择“开发板摄像头采集”再点击按钮。')
                source=source.replace('默认回放本机深度摄像头真实采集的数据','默认回放公开RGB-D配套数据集')
            cell['source']=source
            if cell['cell_type']=='code' and (cell.get('id')=='task03-input-entry' or "DATASET = BACKEND/'task03_rgbd'/'sample'" in source):
                cell['outputs']=[];cell['execution_count']=None
        shutil.copy2(path,backup/(str(number)+'-'+path.name))
        path.write_text(json.dumps(nb,ensure_ascii=False,indent=1),encoding='utf-8')
        if number==0:chapter['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    print('public input updated',chapter['index'],flush=True)
manifest['default_sample']='TUM RGB-D / freiburg3_sitting_static (public files; no device access)'
manifest['validation']['status']='pending_public_sample_validation'
(ROOT/'chapters.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print('backup',backup)
