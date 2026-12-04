"""Task 4 RGB, depth, PCM audio and a portable local inference application.

All assets remain local. Hardware capture requires Linux, OpenCV for RGB,
and ALSA arecord for audio. Depth comes from a camera SDK export in JSON.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import wave
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageOps

import algorithm_runner as algorithms


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temporary, path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def identity():
    release = Path('/etc/nv_tegra_release')
    return {'hostname': socket.gethostname(), 'system': platform.system(), 'architecture': platform.machine(),
            'python': platform.python_version(), 'executable': sys.executable,
            'jetson_release': release.read_text(encoding='utf-8', errors='replace')[:600] if release.is_file() else None,
            'time': now()}


def probe(options):
    devices = sorted(str(path) for path in Path('/dev').glob('video[0-9]*')) if platform.system() == 'Linux' else []
    command = shutil.which('arecord')
    alsa, status = '', 'command_missing'
    if command:
        result = subprocess.run([command, '-l'], capture_output=True, timeout=8)
        alsa = (result.stdout + result.stderr).decode('utf-8', errors='replace')[:6000]
        status = 'available' if result.returncode == 0 else 'failed'
    audio_devices = ['plughw:' + a + ',' + b for a, b in re.findall(r'(?:card|卡)\s*(\d+).*?(?:device|设备)\s*(\d+)', alsa)]
    return {'identity': identity(), 'cameras': devices, 'audio_devices': audio_devices,
            'audio_status': status, 'audio_log': alsa, 'depth_sdk': 'not_probed', 'assets': []}


def uploaded(options, maximum=1_000_000):
    value = options.get('file', '')
    if not isinstance(value, str) or ',' not in value:
        raise ValueError('请选择符合本步骤格式的文件。')
    raw = base64.b64decode(value.split(',', 1)[1], validate=True)
    if len(raw) > maximum:
        raise ValueError('上传文件不得超过 1 MB。')
    return raw


def rgb(options):
    source = options.get('source', 'demo')
    if source == 'demo':
        image = algorithms.draw_shape(np.random.default_rng(27), 2).resize((256, 256), Image.Resampling.NEAREST)
    elif source == 'upload':
        with Image.open(io.BytesIO(uploaded(options))) as original:
            if original.format not in ('PNG', 'JPEG') or original.width * original.height > 4_000_000:
                raise ValueError('请选择不超过 400 万像素的 PNG 或 JPEG。')
            image = ImageOps.exif_transpose(original).convert('RGB')
    elif source == 'capture':
        if platform.system() != 'Linux':
            raise ValueError('服务端相机采集需要在 Linux / Jetson 运行本服务。当前运行在 ' + platform.system())
        device = options.get('camera', '')
        if not isinstance(device, str) or not re.fullmatch(r'/dev/video\d+', device) or not Path(device).exists():
            raise ValueError('请选择设备检查中实际存在的 /dev/videoN 节点。')
        import cv2
        capture = cv2.VideoCapture(device)
        try:
            if not capture.isOpened():
                raise ValueError('相机未能打开，请检查权限、占用与 RGB 节点。')
            success, frame = capture.read()
            if not success:
                raise ValueError('相机没有返回有效图像。')
            image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        finally:
            capture.release()
    else:
        raise ValueError('图像来源无效。')
    image.save('rgb.png')
    pixels = np.asarray(image)
    gray = np.rint(pixels.astype('float32') @ np.array([.299, .587, .114])).astype('uint8')
    Image.fromarray(gray).save('gray.png')
    resized = image.resize((32, 32), Image.Resampling.NEAREST)
    mask = algorithms.foreground(resized)
    Image.fromarray(mask.astype('uint8') * 255).save('rgb-mask.png')
    return {'source': source, 'width': image.width, 'height': image.height, 'channels': 3, 'color_order': 'RGB',
            'channel_means': pixels.mean(axis=(0, 1)).round(3).tolist(), 'foreground_ratio': float(mask.mean()),
            'sha256': sha('rgb.png'), 'identity': identity(),
            'assets': ['rgb.png', 'gray.png', 'rgb-mask.png']}


def depth_statistics(values, scale, roi, reference):
    x, y, width, height = roi
    image_height, image_width = values.shape
    if min(x, y) < 0 or min(width, height) < 1 or x + width > image_width or y + height > image_height:
        raise ValueError('ROI 超出深度图范围，请填写左上角 x、y 和区域宽、高。')
    mm = values * scale
    selected = mm[y:y + height, x:x + width]
    valid = np.isfinite(selected) & (selected > 0) & (selected <= 10000)
    if not valid.any():
        raise ValueError('ROI 内没有 0–10000 mm 的有效深度值，请检查单位、ROI 和数据。')
    numbers = selected[valid]
    median = float(np.median(numbers))
    return {'reference_mm': reference, 'median_mm': median, 'min_mm': float(numbers.min()),
            'max_mm': float(numbers.max()), 'valid_count': int(valid.sum()), 'pixel_count': int(selected.size),
            'valid_ratio': float(valid.mean()), 'error_mm': median - reference,
            'relative_error': abs(median - reference) / reference, 'roi': roi}


def validate_depth(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('depth'), list):
        raise ValueError('深度 JSON 需要 depth 二维数值数组。')
    rows = payload['depth']
    if not 1 <= len(rows) <= 240 or not isinstance(rows[0], list) or not 1 <= len(rows[0]) <= 320:
        raise ValueError('深度图最大 320×240，请从 SDK 导出或降采样后上传。')
    width = len(rows[0])
    for row in rows:
        if not isinstance(row, list) or len(row) != width or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in row):
            raise ValueError('深度数组应为等宽、有限数值二维数组，无效点可用 0 表示。')
    return np.asarray(rows, dtype='float64')


def depth(options):
    source = options.get('source', 'demo')
    scale = options.get('mm_per_unit', 1.0)
    roi = options.get('roi', [16, 12, 32, 24])
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(scale) or not 0.000001 <= scale <= 1000:
        raise ValueError('毫米/原始单位需为 0.000001–1000 的数值，请依据相机 SDK 确认。')
    if not isinstance(roi, list) or len(roi) != 4 or any(isinstance(v, bool) or not isinstance(v, int) for v in roi):
        raise ValueError('ROI 应为四个整数 [x,y,width,height]。')
    measurements = []
    if source == 'demo':
        rng = np.random.default_rng(42)
        for reference in (500, 1000, 1500):
            mm = np.rint(rng.normal(reference, 3, (48, 64)))
            mm[rng.random(mm.shape) < .12] = 0
            values = mm / scale
            measurements.append(depth_statistics(values, scale, roi, reference))
        # The application uses the final 1500 mm sample, saved with its explicit unit.
    elif source == 'upload':
        values = validate_depth(json.loads(uploaded(options).decode('utf-8-sig')))
        reference = options.get('reference_mm')
        if isinstance(reference, bool) or not isinstance(reference, (int, float)) or not math.isfinite(reference) or not 0 < reference <= 10000:
            raise ValueError('实测参考距离应在 0–10000 mm 之间。')
        measurements.append(depth_statistics(values, scale, roi, reference))
    else:
        raise ValueError('深度来源应为 demo 或 upload。')
    height, width = values.shape
    mm = values * scale
    valid = np.isfinite(mm) & (mm > 0) & (mm <= 10000)
    normalized = np.clip(mm / 3000, 0, 1)
    colors = np.stack((normalized * 255, (1 - np.abs(normalized - .5) * 2) * 200, (1 - normalized) * 255), axis=2).astype('uint8')
    colors[~valid] = (25, 30, 40)
    preview = Image.fromarray(colors).resize((width * 4, height * 4), Image.Resampling.NEAREST)
    x, y, rw, rh = roi
    ImageDraw.Draw(preview).rectangle((x * 4, y * 4, (x + rw) * 4 - 1, (y + rh) * 4 - 1), outline='white', width=2)
    preview.save('depth.png')
    payload = {'depth': values.tolist(), 'mm_per_unit': scale, 'source': source,
               'roi': roi, 'reference_mm': measurements[-1]['reference_mm']}
    write_json('depth.json', payload)
    return {'source': source, 'width': width, 'height': height, 'mm_per_unit': scale,
            'measurements': measurements, 'sha256': sha('depth.json'),
            'invalid_rule': '0、负值、非有限值及大于10000毫米的点不参与ROI统计',
            'assets': ['depth.png', 'depth.json']}


def read_audio(path):
    with wave.open(str(path), 'rb') as wav:
        rate, channels, width, frames = wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getnframes()
        if wav.getcomptype() != 'NONE' or width not in (1, 2) or channels not in (1, 2) or not 8000 <= rate <= 48000:
            raise ValueError('请选择8/16位、单/双声道、8000–48000Hz的未压缩PCM WAV。')
        if frames == 0 or frames / rate > 15:
            raise ValueError('音频应为非空且不超过15秒。')
        raw = wav.readframes(frames)
    if len(raw) != frames * channels * width:
        raise ValueError('WAV 数据不完整。')
    if width == 1:
        samples = (np.frombuffer(raw, dtype='uint8').astype('float64') - 128) / 128
    else:
        samples = np.frombuffer(raw, dtype='<i2').astype('float64') / 32768
    samples = samples.reshape((-1, channels))
    mono = samples.mean(axis=1)
    rms = float(np.sqrt(np.mean(samples ** 2)))
    peak = float(np.abs(samples).max())
    # Dominant frequency is an elementary signal statistic, not speech recognition.
    spectrum = np.abs(np.fft.rfft(mono * np.hanning(len(mono))))
    frequency = float(np.fft.rfftfreq(len(mono), 1 / rate)[int(spectrum.argmax())])
    chunks = np.array_split(mono, min(160, len(mono)))
    return {'sample_rate': rate, 'channels': channels, 'sample_width': width, 'frames': frames,
            'seconds': frames / rate, 'rms': rms, 'peak': peak, 'dbfs': 20 * math.log10(max(rms, 1e-12)),
            'clipped_ratio': float(np.mean(np.abs(samples) >= .999)), 'dominant_hz': frequency,
            'silence': rms < .01, 'waveform': [[float(v.min()), float(v.max())] for v in chunks]}


def audio(options):
    source = options.get('source', 'demo')
    if source == 'demo':
        rate = 16000
        times = np.arange(rate * 2) / rate
        values = (.35 * np.sin(2 * np.pi * 440 * times) * np.minimum(1, times * 10) * np.minimum(1, (2 - times) * 10))
        with wave.open('audio.wav', 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes((values * 32767).astype('<i2').tobytes())
    elif source == 'upload':
        Path('audio.wav').write_bytes(uploaded(options))
    elif source == 'capture':
        device = options.get('audio_device', '')
        if platform.system() != 'Linux' or not shutil.which('arecord'):
            raise ValueError('服务端录音需要 Linux / Jetson 上的 ALSA arecord。')
        if not isinstance(device, str) or not re.fullmatch(r'plughw:\d{1,2},\d{1,2}', device):
            raise ValueError('录音设备格式为 plughw:卡号,设备号，请从设备检查结果选择。')
        result = subprocess.run(['arecord', '-D', device, '-f', 'S16_LE', '-r', '16000', '-c', '1', '-d', '5', 'audio.wav'],
                                capture_output=True, timeout=12)
        if result.returncode:
            raise ValueError(result.stderr.decode('utf-8', errors='replace')[:2000])
    else:
        raise ValueError('音频来源无效。')
    return {'source': source, **read_audio('audio.wav'), 'sha256': sha('audio.wav'),
            'identity': identity(), 'assets': ['audio.wav']}


def model(options):
    if options.get('model_path'):
        path = Path(options['model_path'])
        shutil.copyfile(path, 'model.pdparams')
        source = 'task03'
        history = options.get('history', [])
    else:
        # Reuse the exact teaching algorithm, without downloading pretrained weights.
        dataset_args = argparse.Namespace(seed=42)
        algorithms.dataset(dataset_args)
        train_args = argparse.Namespace(seed=42, device='cpu', dataset='.', epochs=6, learning_rate=.003)
        result = algorithms.train(train_args)
        history = result['history']
        source = 'trained_in_task04'
    return {'source': source, 'model_sha256': sha('model.pdparams'), 'history': history,
            'model_scope': '固定浅色背景，圆形/方形/三角形三分类CNN', 'assets': ['model.pdparams']}


PACKAGE_FILES = ['rgb.png', 'depth.json', 'audio.wav', 'model.pdparams', 'algorithm_runner.py', 'basics_runner.py']


def bundle(options):
    root = Path(__file__).resolve().parent
    for name in PACKAGE_FILES:
        source = Path(options['files'][name]) if name in options['files'] else root / name
        if source.resolve() != (Path.cwd() / name).resolve():
            shutil.copyfile(source, name)
    manifest = {'schema_version': 1, 'created_at': now(), 'sources': options['sources'],
                'input_ids': options['input_ids'], 'model_id': options['model_id'], 'builder': identity(),
                'sha256': {name: sha(name) for name in PACKAGE_FILES},
                'dependencies': ['Python', 'NumPy', 'Pillow', 'PaddlePaddle'],
                'scope': '几何图形分类+固定背景前景定位；深度和音频为独立输入，采集时间不保证同步。'}
    write_json('manifest.json', manifest)
    with zipfile.ZipFile('edge_app.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in PACKAGE_FILES + ['manifest.json']:
            archive.write(name, name)
    return {'manifest': manifest, 'sha256': sha('edge_app.zip'), 'bytes': Path('edge_app.zip').stat().st_size,
            'assets': ['edge_app.zip', 'manifest.json']}


def block_network():
    attempts = []

    def denied(*args, **kwargs):
        attempts.append('blocked')
        raise OSError('Task 4 local inference blocks Python socket networking.')

    socket.socket.connect = denied
    socket.socket.connect_ex = denied
    socket.socket.sendto = denied
    socket.create_connection = denied
    socket.getaddrinfo = denied
    return attempts


def pipeline(options):
    package = Path(options['bundle'])
    output = Path('unpacked')
    output.mkdir(exist_ok=True)
    with zipfile.ZipFile(package) as archive:
        expected = PACKAGE_FILES + ['manifest.json']
        if sorted(archive.namelist()) != sorted(expected):
            raise ValueError('应用包的文件清单不符合本实训格式。')
        if sum(item.file_size for item in archive.infolist()) > 15_000_000:
            raise ValueError('应用包解压大小超过15MB。')
        manifest_raw = archive.read('manifest.json')
        manifest = json.loads(manifest_raw)
        for name in PACKAGE_FILES:
            raw = archive.read(name)
            if hashlib.sha256(raw).hexdigest() != manifest['sha256'].get(name):
                raise ValueError('应用包文件校验失败：' + name)
            (output / name).write_bytes(raw)
    attempts = block_network()
    # Test the guard itself; this intentional blocked probe is separated from algorithm attempts.
    try:
        socket.create_connection(('127.0.0.1', 9), timeout=.01)
    except OSError:
        pass
    guard_verified = len(attempts) == 1
    image = Image.open(output / 'rgb.png').convert('RGB')
    paddle, cnn = algorithms.paddle_model('cpu')
    cnn.set_state_dict(paddle.load(str(output / 'model.pdparams')))
    cnn.eval()
    resized = image.resize((32, 32), Image.Resampling.NEAREST)
    tensor = algorithms.foreground(resized)[None, None].astype('float32')

    def classify():
        start = time.perf_counter()
        with paddle.no_grad():
            scores = paddle.nn.functional.softmax(cnn(paddle.to_tensor(tensor)), axis=1).numpy()[0]
        return {'label': algorithms.LABELS[int(scores.argmax())], 'scores': scores.tolist(),
                'milliseconds': (time.perf_counter() - start) * 1000}

    def locate():
        start = time.perf_counter()
        small = image.copy()
        small.thumbnail((320, 240))
        boxes = algorithms.components(algorithms.foreground(small))
        # Map integer boxes back to original pixel coordinates.
        scaled = [[int(round(box[0] * image.width / small.width)), int(round(box[1] * image.height / small.height)),
                   int(round(box[2] * image.width / small.width)), int(round(box[3] * image.height / small.height))] for box in boxes]
        return {'boxes': scaled, 'milliseconds': (time.perf_counter() - start) * 1000}

    cpu_started = time.process_time()
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        classification_future = pool.submit(classify)
        detection_future = pool.submit(locate)
        classification, detection = classification_future.result(), detection_future.result()
    elapsed = (time.perf_counter() - started) * 1000
    annotated = image.copy()
    drawing = ImageDraw.Draw(annotated)
    for x1, y1, x2, y2 in detection['boxes']:
        drawing.rectangle((x1, y1, max(x1, x2 - 1), max(y1, y2 - 1)), outline=(40, 96, 223), width=2)
    annotated.save('application.png')
    depth_input = json.loads((output / 'depth.json').read_text(encoding='utf-8'))
    distance = depth_statistics(validate_depth(depth_input), depth_input['mm_per_unit'], depth_input['roi'], depth_input['reference_mm'])
    sound = read_audio(output / 'audio.wav')
    result = {'classification': classification, 'detection': detection, 'parallel_milliseconds': elapsed,
              'process_cpu_seconds': time.process_time() - cpu_started, 'depth': distance,
              'audio': {key: value for key, value in sound.items() if key != 'waveform'},
              'manifest_sha256': hashlib.sha256(manifest_raw).hexdigest(),
              'bundle_sha256': sha(package), 'file_checksums_verified': True,
              'network_guard': 'Python socket连接、sendto和DNS已拦截，未更改系统网络设置',
              'guard_self_test': guard_verified, 'algorithm_blocked_connections': max(0, len(attempts) - 1),
              'identity': identity(), 'device': paddle.get_device(), 'paddle_version': paddle.__version__,
              'input_sources': manifest['sources'], 'input_ids': manifest['input_ids'],
              'model_id': manifest['model_id'], 'assets': ['application.png', 'application.json']}
    write_json('application.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['probe', 'rgb', 'depth', 'audio', 'model', 'bundle', 'pipeline'])
    parser.add_argument('--request', type=Path)
    parser.add_argument('--bundle', type=Path)
    parser.add_argument('--source', choices=['demo', 'capture'], default='demo')
    parser.add_argument('--camera', default='/dev/video0')
    parser.add_argument('--audio-device', default='plughw:1,0')
    args = parser.parse_args()
    options = json.loads(args.request.read_text(encoding='utf-8')) if args.request else {
        'source': args.source, 'camera': args.camera, 'audio_device': args.audio_device}
    if args.bundle:
        options['bundle'] = str(args.bundle.resolve())
    try:
        result = globals()[args.action](options)
        result.update(success=True, action=args.action, completed_at=now())
        write_json('result.json', result)
        print(json.dumps({key: value for key, value in result.items() if key != 'waveform'}, ensure_ascii=False), flush=True)
    except Exception as error:
        write_json('result.json', {'success': False, 'error': type(error).__name__ + ': ' + str(error)})
        raise


if __name__ == '__main__':
    main()
