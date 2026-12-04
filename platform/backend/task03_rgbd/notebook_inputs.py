"""Notebook input controls: camera, ordinary media, and matched RGB-D files."""
from pathlib import Path
import io
import json
import time
import zipfile
import cv2
import numpy as np
import rgbd_lab as lab

MAX_BYTES=128*1024*1024


def public_example():
    folder=lab.BACKEND/'task03_rgbd'/'public_examples'/'tum_sitting_static'
    manifest=json.loads((folder/'sequence.json').read_text(encoding='utf-8'))
    if manifest.get('source')!='public_rgbd_dataset':
        raise ValueError('默认示例必须是公开数据集，不允许回退到现场采集文件')
    return folder


def safe_name(name):
    if Path(name).name!=name or name in ('','.', '..') or '\\' in name:
        raise ValueError('文件名不能包含目录')
    return name


def save_uploads(items,folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if isinstance(items,dict):items=[dict(v,name=k) for k,v in items.items()]
    total=0
    for item in items:
        name=safe_name(item['name']);data=bytes(item['content']);total+=len(data)
        if total>MAX_BYTES:raise ValueError('本节输入总大小不能超过128MiB，请缩短视频或减少帧数')
        target=folder/name
        if target.exists():raise ValueError('存在重名上传文件，请重新选择')
        target.write_bytes(data)
    return folder


def publish(folder,frames,source,fps=None,mode='not_applicable'):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    rows=[]
    for index,frame in enumerate(frames):
        name=f'frame-{index:04d}.npz'
        np.savez_compressed(folder/name,bgr=frame['bgr'],depth=frame['raw'],aligned_mm=frame['mm'])
        meta=dict(frame['meta'],index=index,file=name,source=source,
                  valid_ratio=float((frame['mm']>0).mean()),sha256=lab.sha256(folder/name))
        lab.write_json(folder/Path(name).with_suffix('.json'),meta);rows.append(meta)
    seq=dict(source=source,count=len(rows),frames=rows,mode=mode,sdk_depth_mode=None,
             depth_fps_measured=fps,compatibility_resample=False,has_depth=all(r['has_depth'] for r in rows))
    lab.write_json(folder/'sequence.json',seq)
    return folder


def no_depth_frame(image,index=0,fps=None):
    if image is None or image.size==0 or image.shape[0]*image.shape[1]>16000000:
        raise ValueError('无法读取图像，或图像超过1600万像素')
    zeros=np.zeros(image.shape[:2],np.float32)
    return dict(bgr=image,raw=zeros,mm=zeros.copy(),meta=dict(has_depth=False,alignment='not_applicable',
                scale_mm=None,width=image.shape[1],height=image.shape[0],hardware_sync=False,
                temporal_status='not_applicable',distance_allowed=False,host_gap_ms=None,
                timestamps=dict(depth_host_us=round(index*1e6/fps) if fps else 0,color_host_us=0),
                rgb_intrinsic={},rgb_distortion=[0]*8))


def ordinary_media(path,folder,video_required=False):
    path=Path(path)
    if path.suffix.lower() in ('.png','.jpg','.jpeg','.bmp','.webp'):
        if video_required:raise ValueError('本节是视频实验，请上传视频或选择摄像头序列；不会把单张图片复制成视频')
        image=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),cv2.IMREAD_COLOR)
        frames=[no_depth_frame(image)];source='uploaded_image';fps=None
    else:
        cap=cv2.VideoCapture(str(path));frames=[]
        try:
            if not cap.isOpened():raise ValueError('视频无法解码，请使用MP4或AVI')
            fps=float(cap.get(cv2.CAP_PROP_FPS))
            if not np.isfinite(fps) or fps<=0:raise ValueError('视频没有有效帧率，无法建立时间轴')
            for i in range(60):
                ok,image=cap.read()
                if not ok:break
                frames.append(no_depth_frame(image,i,fps))
            if len(frames)<2:raise ValueError('视频至少需要2个可解码帧')
        finally:cap.release()
        source='uploaded_video'
    return publish(folder,frames,source,fps)


def frame_from_pair(image,depth,meta,static_confirmed=False):
    if image is None or image.ndim!=3 or image.shape[2]!=3 or image.dtype!=np.uint8 or image.size==0 or image.shape[0]*image.shape[1]>16000000:
        raise ValueError('RGB图像无效或超过1600万像素')
    depth=np.asarray(depth)
    if depth.ndim!=2 or depth.dtype.kind not in 'uif' or depth.size>16000000:
        raise ValueError('深度应为二维数值数组，不接受对象、字符串或三通道深度伪彩图')
    scale=meta.get('scale_mm',meta.get('mm_per_unit'))
    if scale is None or not np.isfinite(float(scale)) or float(scale)<=0:
        raise ValueError('配套参数必须提供有效scale_mm（每个深度单位对应的毫米数）')
    alignment=meta.get('alignment')
    if alignment not in ('rgb_aligned','sdk_calibrated_projection'):
        raise ValueError('请提供已与RGB配准的深度，并在参数文件中声明alignment=rgb_aligned；不能仅按尺寸拉伸原始深度')
    if depth.shape!=image.shape[:2]:raise ValueError('已配准深度的尺寸必须与RGB一致')
    mm=depth.astype(np.float32)*float(scale);mm[~np.isfinite(mm)|(mm<0)]=0
    timestamps=meta.get('timestamps',{})
    a=timestamps.get('color_host_us',0);b=timestamps.get('depth_host_us',0)
    gap=abs(a-b)/1000 if a>0 and b>0 else None
    static=bool(static_confirmed or meta.get('static_pair_confirmed',False))
    allowed=static or (gap is not None and gap<=80)
    out=dict(meta,has_depth=True,alignment=alignment,scale_mm=float(scale),
             raw_depth_shape=list(depth.shape),aligned_shape=list(mm.shape),
             width=image.shape[1],height=image.shape[0],hardware_sync=bool(meta.get('hardware_sync',False)),
             distance_allowed=allowed,host_gap_ms=gap,
             temporal_status='static_pair_confirmed' if static else 'host_approximate' if allowed else 'unverified',
             timestamps=dict(color_host_us=a,depth_host_us=b),rgb_intrinsic=meta.get('rgb_intrinsic',{}),
             rgb_distortion=meta.get('rgb_distortion',[0]*8))
    return dict(bgr=image,raw=depth,mm=mm,meta=out)


def extract_archive(path,folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        entries=archive.infolist()
        if sum(e.file_size for e in entries)>MAX_BYTES or len(entries)>200:
            raise ValueError('数据包过大，请缩短序列')
        for entry in entries:
            target=(folder/entry.filename).resolve()
            if not target.is_relative_to(folder.resolve()) or '\\' in entry.filename:
                raise ValueError('数据包包含不安全路径')
            if entry.is_dir():target.mkdir(parents=True,exist_ok=True);continue
            if target.suffix.lower() not in ('.json','.npy','.npz','.png','.jpg','.jpeg'):
                raise ValueError('RGB-D包只接受图像、数值数组和JSON参数文件')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.read(entry))
    return folder


def rgbd_files(folder,output,static_confirmed=False,video_required=False):
    folder=Path(folder)
    archives=list(folder.glob('*.zip'))
    if archives:folder=extract_archive(archives[0],Path(output)/'解包')
    sequences=list(folder.rglob('sequence.json'))
    if sequences:
        source=sequences[0].parent
        frames=lab.load_sequence(source)
        if video_required and len(frames)<2:raise ValueError('视频实验需要至少2个真实RGB-D帧')
        return source
    if video_required:raise ValueError('请上传含sequence.json和多帧数据的RGB-D序列ZIP包')
    metadata=list(folder.glob('*.json'))
    if len(metadata)!=1:raise ValueError('单张RGB-D输入需要一个配套JSON参数文件')
    meta=json.loads(metadata[0].read_text(encoding='utf-8'))
    packs=list(folder.glob('*.npz'))
    if len(packs)==1:
        with np.load(packs[0],allow_pickle=False) as data:
            if not {'bgr','aligned_mm'}.issubset(data.files):raise ValueError('NPZ需要包含bgr和aligned_mm数组')
            image=data['bgr'].copy();depth=data['aligned_mm'].copy()
        meta=dict(meta,scale_mm=1.)
    else:
        rgb_file=folder/safe_name(meta.get('rgb_file','rgb.png'))
        depth_file=folder/safe_name(meta.get('depth_file','depth.npy'))
        image=cv2.imdecode(np.frombuffer(rgb_file.read_bytes(),np.uint8),cv2.IMREAD_COLOR)
        depth=np.load(depth_file,allow_pickle=False) if depth_file.suffix.lower()=='.npy' else cv2.imdecode(np.frombuffer(depth_file.read_bytes(),np.uint8),cv2.IMREAD_UNCHANGED)
    frame=frame_from_pair(image,depth,meta,static_confirmed)
    return publish(output,[frame],'uploaded_rgbd',mode='uploaded_rgbd')


def show_pair(frame):
    from IPython.display import display,HTML
    if not frame['meta'].get('has_depth',True):
        print('未提供深度，距离不适用。分类、检测、分割、人脸和姿态结果正常输出。')
        lab.show(frame['bgr']);return
    rgb=frame['bgr'].copy();depth=lab.depth_view(frame)
    lab.draw_label(rgb,'RGB',(8,22));lab.draw_label(depth,'Aligned depth: 0.2m - 4.0m; black = invalid',(8,22))
    lab.show(np.hstack([rgb,depth]),width=1100)
    stats=lab.measure(frame)
    print('RGB尺寸：',rgb.shape[:2],'原始深度：',frame['raw'].shape,'配准深度：',frame['mm'].shape)
    print('深度单位：毫米；有效深度比例：',f"{(frame['mm']>0).mean():.1%}")
    print(stats['message'])
    y,x=np.array(frame['mm'].shape)//2
    print('中心7×7区域深度（毫米，0为无效）：\n',np.round(frame['mm'][max(0,y-3):y+4,max(0,x-3):x+4],1))


def export_example(dataset,output,video=False):
    """Matched RGB, aligned depth and metadata; no substituted or synthesized depth."""
    import shutil
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    if video:
        dataset=Path(dataset)
        manifest=json.loads((dataset/'sequence.json').read_text(encoding='utf-8'))
        archive=output.parent/'配套RGB-D序列示例.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(dataset/'sequence.json','sequence.json')
            for row in manifest['frames']:
                bundle.write(dataset/row['file'],row['file'])
        return archive
    frame=lab.load_sequence(dataset)[0]
    cv2.imwrite(str(output/'rgb.png'),frame['bgr'])
    np.save(output/'depth.npy',frame['mm'])
    np.save(output/'native_depth.npy',frame['raw'])
    meta=dict(frame['meta'],rgb_file='rgb.png',depth_file='depth.npy',scale_mm=1.,alignment='rgb_aligned')
    lab.write_json(output/'depth.json',meta)
    archive=output.parent/'配套RGB-D示例.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in ['rgb.png','depth.npy','depth.json']:bundle.write(output/name,name)
    return archive


def apply_dataset(namespace,dataset):
    dataset=Path(dataset);frames=lab.load_sequence(dataset)
    seq=json.loads((dataset/'sequence.json').read_text(encoding='utf-8'))
    namespace.update(DATASET=dataset,frames=frames,frame=frames[0],sequence=seq)
    namespace['EVIDENCE'].update(input_source=seq['source'],dataset=str(dataset),
            dataset_sha256=lab.sha256(dataset/'sequence.json'),depth_mode=seq['mode'],
            compatibility_resample=seq['compatibility_resample'])
    describe_source(dataset,seq)
    show_pair(frames[0])
    print('输入已就绪。请从下面的实验单元继续运行；选择新输入后无需重新运行上面的准备单元。')


def describe_source(dataset,seq):
    from datetime import datetime
    print('当前输入文件：',str(Path(dataset)))
    if seq['source']=='real_depth_camera':
        timestamp=seq['frames'][0].get('timestamps',{}).get('depth_host_us',0)
        when=datetime.fromtimestamp(timestamp/1e6).strftime('%Y-%m-%d %H:%M:%S') if timestamp else '未记录'
        print('来源：开发板深度摄像头保存的RGB-D文件；录制时间：'+when)
        print('当前显示的是文件回放，不是电脑摄像头，也不是实时画面。')
    elif seq['source']=='public_rgbd_dataset':
        print('来源：公开RGB-D数据集 '+seq.get('dataset_name',''))
        print('来源页面：'+seq.get('source_url',''))
        print('这是已下载的公开文件，不使用电脑或开发板摄像头。')
    else:
        print('来源：上传的文件；不调用电脑或开发板摄像头。')


def controls(namespace,video_required=False):
    import ipywidgets as widgets
    from IPython.display import display,FileLink
    results=namespace['RESULTS']
    previous=namespace.get('INPUT_PANEL')
    if isinstance(previous,dict) and previous.get('panel') is not None:
        previous['panel'].close()
    source=widgets.ToggleButtons(options=[('公开配套示例','sample'),('开发板摄像头采集','camera'),('上传图片/视频','media'),('上传RGB-D','rgbd')],description='输入方式：',style={'button_width':'auto'})
    media=widgets.FileUpload(accept='.jpg,.jpeg,.png,.bmp,.webp,.mp4,.avi,.mov',multiple=False,description='选择图片/视频')
    rgbd=widgets.FileUpload(accept='.png,.jpg,.jpeg,.npy,.npz,.json,.zip',multiple=True,description='选择配套文件')
    static=widgets.Checkbox(value=False,description='确认这组RGB与深度来自同一静止场景（无时间戳时使用）',indent=False,layout=widgets.Layout(width='auto'))
    mode=widgets.Dropdown(options=['1280x1024@7','640x480@30'],description='深度模式：')
    run=widgets.Button(description='导入并预览',button_style='primary')
    out=widgets.Output()
    instructions=widgets.HTML()
    downloads=widgets.Output()
    ready=widgets.HTML('尚未点击导入。本单元不会自动开启任何摄像头。请选择输入方式后点击按钮。')
    def clear_results():
        # Clear only these widget models. IOPub clear_output can also clear the
        # containing notebook cell (and its persistent input controls).
        for target in (out,downloads):
            target.outputs=()
            target.send_state('outputs')
    def visibility(*_):
        clear_results()
        media.layout.display='' if source.value=='media' else 'none'
        rgbd.layout.display='' if source.value=='rgbd' else 'none'
        static.layout.display='' if source.value=='rgbd' else 'none'
        mode.layout.display='' if source.value=='camera' else 'none'
        explanations={
            'sample':'读取已下载的公开RGB-D数据集示例，包含配套彩色图与真实深度；不调用任何摄像头。',
            'camera':'只有点击下方采集按钮，才通过SDK调用开发板上的深度摄像头；不会访问电脑摄像头。',
            'media':'选择电脑上的图片或视频文件。正常输出识别结果；未提供深度时距离不适用。',
            'rgbd':'上传同次采集的RGB、已配准深度和JSON参数，或配套ZIP；导入后显示RGB与深度。'}
        instructions.value=explanations[source.value]
        run.description='采集并预览' if source.value=='camera' else '加载示例并预览' if source.value=='sample' else '导入并预览'
        namespace['_input_pending']=True
        ready.value='旧预览已清除。请点击按钮加载当前输入方式；加载前请勿运行后续识别单元。'
    def import_input(_):
        run.disabled=True
        source.disabled=True
        clear_results()
        with out:
            try:
                folder=results/('输入-'+str(time.time_ns()))
                if source.value=='sample':dataset=public_example()
                elif source.value=='camera':
                    print('正在从开发板深度摄像头采集…',flush=True)
                    lab.capture_sequence(folder,count=12 if video_required else 1,mode=mode.value);dataset=folder
                elif source.value=='media':
                    if not media.value:raise ValueError('请先选择图片或视频')
                    uploads=save_uploads(media.value,folder/'上传文件')
                    dataset=ordinary_media(next(uploads.iterdir()),folder/'输入数据',video_required)
                else:
                    if not rgbd.value:raise ValueError('请先选择配套RGB-D文件')
                    uploads=save_uploads(rgbd.value,folder/'上传文件')
                    dataset=rgbd_files(uploads,folder/'输入数据',static.value,video_required)
                apply_dataset(namespace,dataset)
                namespace['_input_pending']=False
                ready.value='当前已加载：'+{'sample':'公开RGB-D配套示例（文件回放）','camera':'开发板摄像头本次采集（采集已结束）','media':'上传图片/视频','rgbd':'上传配套RGB-D'}[source.value]
                with downloads:
                    if namespace['frame']['meta'].get('has_depth',True):
                        archive=export_example(dataset,folder/'配套RGB-D示例',video_required)
                        print('下载本次输入的配套RGB、深度和参数：')
                        display(FileLink(str(archive.relative_to(Path.cwd()))))
            except Exception as error:print('输入提示：',str(error))
            finally:
                run.disabled=False
                source.disabled=False
    source.observe(visibility,names='value');run.on_click(import_input);visibility()
    panel=widgets.VBox([source,instructions,mode,media,rgbd,static,run,ready,out,downloads])
    display(panel)
    return dict(source=source,media=media,rgbd=rgbd,static=static,mode=mode,run=run,output=out,downloads=downloads,panel=panel)
