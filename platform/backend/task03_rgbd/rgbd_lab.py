"""Task 3 RGB-D teaching tools; existing inference engines and streams are untouched."""
from pathlib import Path
import ctypes as C
import fcntl
import hashlib
import json
import sys
import time
import cv2
import numpy as np

BACKEND = Path('/home/nvidia/ai-course/backend')
SDK_ROOT = BACKEND.parent/'dabai-sdk'
COCO_LABELS = ('person,bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,'
               'stop sign,parking meter,bench,bird,cat,dog,horse,sheep,cow,elephant,bear,zebra,giraffe,'
               'backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,baseball bat,'
               'baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,bowl,'
               'banana,apple,sandwich,orange,broccoli,carrot,hot dog,pizza,donut,cake,chair,couch,potted plant,'
               'bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,cell phone,microwave,oven,toaster,sink,'
               'refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush').split(',')
assert len(COCO_LABELS) == 80


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                               default=lambda x: x.item() if isinstance(x, np.generic) else x.tolist()), encoding='utf-8')
    return path


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda: f.read(1024*1024), b''):
            h.update(data)
    return h.hexdigest()


class Intrinsic(C.Structure):
    _fields_ = [(n, C.c_float) for n in ['fx', 'fy', 'cx', 'cy']] + [('width', C.c_int16), ('height', C.c_int16)]


class Distortion(C.Structure):
    _fields_ = [(n, C.c_float) for n in ['k1', 'k2', 'k3', 'k4', 'k5', 'k6', 'p1', 'p2']]


class Transform(C.Structure):
    _fields_ = [('rot', C.c_float*9), ('trans', C.c_float*3)]


class CameraParam(C.Structure):
    _fields_ = [('depth', Intrinsic), ('rgb', Intrinsic), ('depth_distortion', Distortion),
                ('rgb_distortion', Distortion), ('transform', Transform), ('mirrored', C.c_bool)]


def capture_sequence(folder, count=24, mode='1280x1024@7'):
    from capture_rgbd import collect
    return collect(folder, count=count, mode=mode)


def load_sequence(folder):
    folder = Path(folder)
    manifest = json.loads((folder/'sequence.json').read_text(encoding='utf-8'))
    if manifest.get('source') not in ('real_depth_camera','public_rgbd_dataset','uploaded_image','uploaded_video','uploaded_rgbd') or not manifest['frames']:
        raise ValueError('输入应为摄像头数据、普通图片/视频或配套RGB-D数据')
    result = []
    for row in manifest['frames']:
        target=(folder/row['file']).resolve()
        if not target.is_relative_to(folder.resolve()):raise ValueError('样本路径超出输入目录')
        if row.get('sha256') and sha256(target)!=row['sha256']:raise ValueError('输入文件校验不一致：'+row['file'])
        with np.load(target, allow_pickle=False) as data:
            bgr, raw = data['bgr'].copy(), data['depth'].copy()
            mm = data['aligned_mm'].copy()
        if bgr.shape[:2] != mm.shape or row.get('alignment') not in ('sdk_calibrated_projection','rgb_aligned','not_applicable'):
            raise ValueError('RGB-D 配准记录或尺寸异常')
        row=dict(row,has_depth=row.get('has_depth',True))
        result.append(dict(bgr=bgr, raw=raw, mm=mm, meta=row))
    return result


def region(shape, box=None, mask=None, shrink=0.0):
    h, w = shape
    selected = np.zeros((h, w), bool)
    if box is None:
        selected[:] = True
    else:
        x1, y1, x2, y2 = map(float, box)
        if not np.isfinite([x1, y1, x2, y2]).all() or x2 <= x1 or y2 <= y1 or not 0 <= shrink < .5:
            return selected
        dx, dy = (x2-x1)*shrink, (y2-y1)*shrink
        xa, ya = max(0, int(np.ceil(x1+dx))), max(0, int(np.ceil(y1+dy)))
        xb, yb = min(w, int(np.floor(x2-dx))), min(h, int(np.floor(y2-dy)))
        if xb > xa and yb > ya:
            selected[ya:yb, xa:xb] = True
    if mask is not None:
        if mask.shape != shape:
            raise ValueError('掩码与已配准深度尺寸不同')
        selected &= mask.astype(bool)
    return selected


def measure(frame, box=None, mask=None, shrink=.2, min_mm=200, max_mm=5000, min_pixels=25, min_ratio=.2):
    if not frame['meta'].get('has_depth',True):
        return dict(valid_pixels=0,region_pixels=0,valid_ratio=0.,z_m=None,spread_m=None,
                    unit='m',metric='optical_axis_Z',temporal_status='not_applicable',
                    status='not_applicable',message='未提供深度，距离不适用；其他识别结果正常输出。')
    selected = region(frame['mm'].shape, box, mask, shrink if box is not None else 0)
    z = frame['mm']
    valid = selected & np.isfinite(z) & (z >= min_mm) & (z <= max_mm)
    count, total = int(valid.sum()), int(selected.sum())
    ratio = count/total if total else 0.
    base = dict(valid_pixels=count, region_pixels=total, valid_ratio=ratio, z_m=None,
                spread_m=None, unit='m', metric='optical_axis_Z', temporal_status=frame['meta']['temporal_status'])
    if not frame['meta'].get('distance_allowed'):
        return dict(base, status='unverified_timing',
                    message='距离不可用：RGB与深度时间配对尚未满足要求，请保持目标静止后重新测量。')
    if count < min_pixels or ratio < min_ratio:
        values = z[selected & np.isfinite(z) & (z > 0)]
        if not total:
            message = '距离不可用：目标区域为空或位于画面之外。'
        elif values.size and np.all(values < min_mm):
            message = f'距离不可用：该区域的深度小于本节设定的{min_mm:g}毫米下限，目标可能过近。'
        elif values.size and np.all(values > max_mm):
            message = f'距离不可用：该区域超出本节设定的{max_mm:g}毫米测距上限。'
        else:
            message = '距离不可用：目标区域有效深度不足，可能过近、超出测距范围、被遮挡或表面无法有效测量。'
        return dict(base, status='invalid_depth', message=message)
    values = z[valid]
    p10, p50, p90 = np.percentile(values, [10, 50, 90])/1000
    return dict(base, status='ok_approximate', z_m=float(p50), spread_m=float(p90-p10),
                message=f'近似轴向距离：{p50:.2f}米；有效深度覆盖率：{ratio:.0%}。')


def distance_text(stats):
    if stats.get('status')=='not_applicable':return ''
    return f"Z~{stats['z_m']:.2f}m" if stats['z_m'] is not None else 'Z=N/A'


def depth_view(frame, low=200, high=4000):
    if not frame['meta'].get('has_depth',True):
        image=np.zeros_like(frame['bgr'])
        draw_label(image,'No depth supplied - distance not applicable',(12,24))
        return image
    z = frame['mm']
    scaled = np.clip((z-low)/(high-low)*255, 0, 255).astype(np.uint8)
    image = cv2.applyColorMap(scaled, cv2.COLORMAP_TURBO)
    image[(z < low) | (z > high) | ~np.isfinite(z)] = 0
    return image


def draw_box(image, box, text, color=(30, 220, 80)):
    h, w = image.shape[:2]
    x1, y1, x2, y2 = map(int, box)
    x1, x2 = np.clip([x1, x2], 0, w-1)
    y1, y2 = np.clip([y1, y2], 0, h-1)
    cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
    draw_label(image, text, (x1, y1), color)
    return image


def draw_label(image, text, origin, color=(30, 220, 80), scale=.48):
    """Keep the complete label (especially the distance suffix) inside the frame."""
    h, w = image.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    text = str(text)
    (tw, th), baseline = cv2.getTextSize(text, font, scale, 1)
    if tw > w-8:
        scale *= (w-8)/max(1,tw)
        (tw, th), baseline = cv2.getTextSize(text, font, scale, 1)
    x = int(np.clip(origin[0], 4, max(4,w-tw-4)))
    y = int(np.clip(origin[1], th+4, max(th+4,h-baseline-4)))
    cv2.rectangle(image, (max(0,x-3),max(0,y-th-3)),
                  (min(w-1,x+tw+3),min(h-1,y+baseline+3)), (15,15,15), -1)
    cv2.putText(image, text, (x,y), font, scale, color, 1, cv2.LINE_AA)
    return image


def keypoint_distance_panel(image, records):
    """List crowded keypoint ranges beside the image instead of covering one another."""
    if not records or all(r['distance'].get('status')=='not_applicable' for r in records):
        return image
    height = image.shape[0]
    per_column = max(1,(height-48)//20)
    columns = (len(records)+per_column-1)//per_column
    panel = np.full((height,240*columns,3),24,np.uint8)
    for col in range(columns):
        cv2.putText(panel,'Keypoint distances',(col*240+12,24),0,.48,(230,230,230),1,cv2.LINE_AA)
    for position,item in enumerate(records):
        col,row = divmod(position,per_column)
        stats = item['distance']
        color = (50,220,90) if stats['z_m'] is not None else (0,190,255)
        text = f"KP {item['index']:02d}  {distance_text(stats)}"
        cv2.putText(panel,text,(col*240+12,48+row*20),0,.44,color,1,cv2.LINE_AA)
    return np.hstack([image,panel])


def show(image, width=640):
    from IPython.display import Image, display
    ok, encoded = cv2.imencode('.jpg', image)
    if not ok:
        raise ValueError('图像编码失败')
    display(Image(data=encoded.tobytes(), width=width))


def preview_video(images, fps, output):
    """Short in-notebook animated preview; full AVI and timestamps remain separate."""
    from PIL import Image as PILImage
    from IPython.display import Image, display
    if not images or not np.isfinite(fps) or fps <= 0:
        raise ValueError('视频预览需要图像帧和正帧率')
    selected = images[:30]
    frames = [PILImage.fromarray(cv2.cvtColor(cv2.resize(x, (480, 360)), cv2.COLOR_BGR2RGB)) for x in selected]
    frames[0].save(str(output), save_all=True, append_images=frames[1:], duration=max(20, round(1000/fps)), loop=0)
    display(Image(filename=str(output), width=480))
    print('以上为前30帧以内的动画预览；完整结果与时间轴另见AVI和JSON。')


def infer(frame, task, output=None):
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    import engine
    return engine.image(frame['bgr'], task, output)


def detection_distance(frame, threshold=.45):
    result = infer(frame, 'detection')
    canvas = frame['bgr'].copy()
    objects = []
    for item in result['detections']:
        if item['score'] < threshold:
            continue
        stats = measure(frame, box=item['box'])
        class_id = item['class_id']
        label = COCO_LABELS[class_id] if 0 <= class_id < len(COCO_LABELS) else f'id={class_id}'
        objects.append(dict(item, label=label, distance=stats))
        draw_box(canvas, item['box'], f"{label} {item['score']:.2f} {distance_text(stats)}")
    if not objects:
        cv2.putText(canvas, 'No detected object; no object distance', (12, 24), 0, .5, (0, 180, 255), 1)
    return objects, canvas


def save_report(folder, chapter, evidence, answers, exercise_status):
    complete = exercise_status == 'passed' and len(answers.strip()) >= 40
    report = dict(task=3, chapter=chapter, version='3.1', example_status='executed',
                  student_status='complete' if complete else 'pending', answers=answers,
                  exercise_status=exercise_status, evidence=evidence,
                  distance_definition='Optical-axis Z; SDK calibrated projection; host approximate pairing; not Euclidean range',
                  files=[p.name for p in Path(folder).iterdir() if p.is_file()])
    return write_json(Path(folder)/'report.json', report)
