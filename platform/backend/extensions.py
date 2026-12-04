"""Backend extensions kept outside api.py so they survive api.py rewrites.

api.py needs only:  `import engine,extensions`  and, first thing in do_GET / do_POST,
`if extensions.handle(self,path):return`.

Endpoints
  GET  /api/v2/stream?task=detection&device=/dev/video0&sid=<hex>
       Live camera as MJPEG (multipart/x-mixed-replace). Camera decode and scaling run on Jetson
       hardware (camera_reader.py). task=none streams the camera only; otherwise every frame goes
       through engine.image() (the GPU inference in engine.py) and the annotated frame is sent.
  GET  /api/v2/stream/status?sid=<hex>   latest fps / timing / inference result for one stream.
  POST /api/v2/playback {"id": "<tts job id>"}   play that job's reply.wav on the board speaker.

While a live stream holds a camera, engine.capture() (rgb_capture jobs) takes its photo from the
running stream instead of opening the busy device.
"""
import json
import mmap
import os
import re
import struct
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np

import engine

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / 'runs'
READER = ROOT / 'camera_reader.py'
SYSTEM_PYTHON = '/usr/bin/python3'
SHM = Path('/dev/shm')
HEADER = 32
CAPTURE_SIZE = (1920, 1080)   # MJPEG mode requested from the camera
FRAME_SIZE = (960, 540)       # size after hardware scaling, used for inference and display
TASKS = ('classification', 'detection', 'segmentation', 'face', 'pose')
MAX_STREAMS = 3
MAX_SECONDS = 30 * 60
SPEAKER = os.environ.get('EDGE_SPEAKER', 'plughw:CARD=Device,DEV=0')
DECODER = 'Jetson 硬件解码 nvv4l2decoder（MJPEG）+ nvvidconv 硬件缩放'

_lock = threading.Lock()
_cameras = {}
_status = {}
_play_lock = threading.Lock()


class Camera:
    def __init__(self, device):
        self.device, self.users = device, 0
        w, h = FRAME_SIZE
        self.shape = (h, w, 3)
        self.path = SHM / f'edge-cam-{os.path.basename(device)}.bgr'
        self.proc = subprocess.Popen(
            [SYSTEM_PYTHON, str(READER), device, *map(str, CAPTURE_SIZE), str(w), str(h), str(self.path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        size = HEADER + w * h * 3
        deadline = time.monotonic() + 8
        while True:
            if self.proc.poll() is not None:
                raise RuntimeError('Camera pipeline failed: ' + self.proc.stderr.read().decode(errors='replace')[-300:])
            if self.path.exists() and self.path.stat().st_size == size:
                fd = os.open(self.path, os.O_RDONLY)
                self.mm = mmap.mmap(fd, size, prot=mmap.PROT_READ)
                os.close(fd)
                if struct.unpack_from('<Q', self.mm, 0)[0] >= 2:
                    break
                self.mm.close()
            if time.monotonic() > deadline:
                self.proc.kill()
                raise TimeoutError('Camera produced no frame within 8 seconds')
            time.sleep(0.05)

    @property
    def fps(self):
        return round(struct.unpack_from('<d', self.mm, 16)[0], 1)

    def read(self, after=0, timeout=3.0):
        """Return (seq, BGR frame) newer than `after`, copied out under the seqlock."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError('Camera pipeline stopped')
            s1 = struct.unpack_from('<Q', self.mm, 0)[0]
            if s1 > after and not s1 & 1:
                frame = np.frombuffer(self.mm, np.uint8, count=self.shape[0] * self.shape[1] * 3, offset=HEADER).reshape(self.shape).copy()
                if struct.unpack_from('<Q', self.mm, 0)[0] == s1:
                    return s1, frame
            time.sleep(0.003)
        raise TimeoutError('No new camera frame')

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.mm.close()
        self.path.unlink(missing_ok=True)


def _acquire(device):
    with _lock:
        cam = _cameras.get(device)
        if cam is None:
            cam = _cameras[device] = Camera(device)
        cam.users += 1
        return cam


def _release(cam):
    with _lock:
        cam.users -= 1
        if cam.users <= 0:
            _cameras.pop(cam.device, None)
            cam.close()


_original_capture = engine.capture


def _capture(output, device='/dev/video0'):
    with _lock:
        cam = _cameras.get(str(device))
    if cam is None:
        return _original_capture(output, device)
    _, frame = cam.read(0)
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output), frame):
        raise OSError('Cannot write image')
    return str(output)


engine.capture = _capture


# --- CPU savings for the live stream (engine.py / yolox.py files stay untouched) ---------------
#
# 1) YOLOX post-processing: the stock code decodes boxes for all 8400 anchors and converts them to
#    Python lists before NMS, although NMS discards every score <= confThreshold. Filtering first
#    gives identical detections (same NMS, same rows) at a fraction of the CPU cost.
def _fast_yolox_postprocess(self, outputs):
    dets = outputs[0]
    scores = dets[:, 4:5] * dets[:, 5:]
    max_scores = scores.max(axis=1)
    sel = np.flatnonzero(max_scores > self.confThreshold)  # OpenCV NMS keeps score > threshold
    if sel.size == 0:
        return np.array([])
    grids = np.asarray(self.grids).reshape(-1, 2)[sel]
    strides = np.asarray(self.expanded_strides).reshape(-1, 1)[sel]
    d = dets[sel]
    centers = (d[:, :2] + grids) * strides
    wh = np.exp(d[:, 2:4]) * strides
    boxes_xywh = np.concatenate([centers - wh / 2., wh], axis=1)
    ms, idx = max_scores[sel], scores[sel].argmax(axis=1)
    keep = cv2.dnn.NMSBoxesBatched(boxes_xywh.tolist(), ms.tolist(), idx.tolist(), self.confThreshold, self.nmsThreshold)
    if len(keep) == 0:
        return np.array([])
    return np.concatenate([boxes_xywh, ms[:, None], idx[:, None]], axis=1)[keep]


try:
    _yolox_module = engine.wrapper('detection')[0]
    _yolox_module.YoloX._stock_postprocess = _yolox_module.YoloX.postprocess
    _yolox_module.YoloX.postprocess = _fast_yolox_postprocess
except Exception as _e:  # keep the backend usable if the detection wrapper changes
    print('extensions: YOLOX fast post-processing not installed:', _e, flush=True)

# 2) Live-stream frames: engine.image() saves its annotated picture with cv2.imwrite (JPEG q95 to a
#    file). For stream paths the picture is kept in memory instead and encoded once, at q80.
_tls = threading.local()
STREAM_PREFIX = str(SHM / 'edge-stream-')
STREAM_JPEG_QUALITY = 80


class _EngineCv2:
    """cv2 as seen by engine.py: identical except imwrite() for live-stream paths."""
    def __getattr__(self, name):
        return getattr(cv2, name)

    @staticmethod
    def imwrite(path, img, *args):
        if str(path).startswith(STREAM_PREFIX):
            if not str(path).endswith('.mask.png'):
                _tls.vis = img
            return True
        return cv2.imwrite(path, img, *args)


engine.cv2 = _EngineCv2()


def _json(handler, data, status=200):
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('Content-Length', str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def _summary(result):
    out = {k: v for k, v in result.items() if k not in ('output',)}
    if 'poses' in out:
        out['pose_count'] = len(out.pop('poses'))
    return out


def _stream(handler, query):
    task = query.get('task', ['detection'])[0]
    device = query.get('device', ['/dev/video0'])[0]
    sid = query.get('sid', [''])[0]
    if task not in TASKS + ('none',):
        return _json(handler, {'error': 'Unsupported task'}, 400)
    if not re.fullmatch(r'/dev/video\d{1,2}', device):
        return _json(handler, {'error': 'Choose a video node'}, 400)
    if not re.fullmatch(r'[0-9a-f]{8,32}', sid):
        return _json(handler, {'error': 'sid must be 8-32 hex characters'}, 400)
    with _lock:
        if sum(1 for s in _status.values() if s.get('active')) >= MAX_STREAMS:
            return _json(handler, {'error': 'Too many live streams'}, 429)
        _status[sid] = {'active': True, 'task': task, 'device': device, 'frames': 0, 'decoder': DECODER}
    try:
        cam = _acquire(device)
    except Exception as e:
        _status[sid].update(active=False, error=str(e))
        return _json(handler, {'error': str(e)}, 503)
    out = SHM / f'edge-stream-{sid}.jpg'
    handler.send_response(200)
    handler.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('X-Accel-Buffering', 'no')
    handler.end_headers()
    seq, started, last, fps = 0, time.monotonic(), time.monotonic(), 0.0
    st = _status[sid]
    try:
        while time.monotonic() - started < MAX_SECONDS:
            seq, frame = cam.read(seq)
            if task == 'none':
                vis, result = frame, None
            else:
                _tls.vis = None
                result = engine.image(frame, task, out)
                vis = _tls.vis if _tls.vis is not None else frame
            ok, buf = cv2.imencode('.jpg', vis, [cv2.IMWRITE_JPEG_QUALITY, STREAM_JPEG_QUALITY])
            jpg = buf.tobytes()
            handler.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '
                                + str(len(jpg)).encode() + b'\r\n\r\n' + jpg + b'\r\n')
            handler.wfile.flush()
            now = time.monotonic()
            fps = 0.8 * fps + 0.2 / max(1e-3, now - last) if st['frames'] else 0.0
            last = now
            st.update(frames=st['frames'] + 1, stream_fps=round(fps, 1), camera_fps=cam.fps,
                      size=f'{frame.shape[1]}x{frame.shape[0]}', updated=time.time())
            if result is not None:
                st.update(infer_ms=result.get('elapsed_ms'), runtime=result.get('runtime'),
                          inference_device=result.get('device'), result=_summary(result))
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        pass
    except Exception as e:
        st['error'] = str(e)
    finally:
        st['active'] = False
        _release(cam)
        out.unlink(missing_ok=True)
        out.with_suffix('.mask.png').unlink(missing_ok=True)
        with _lock:
            for key in [k for k, v in _status.items() if not v.get('active') and time.time() - v.get('updated', 0) > 600]:
                _status.pop(key, None)


def _playback(handler):
    origin = handler.headers.get('Origin')
    if handler.headers.get('Sec-Fetch-Site') == 'cross-site' or (origin and urlsplit(origin).netloc != handler.headers.get('Host')):
        return _json(handler, {'error': 'Cross-origin submission rejected'}, 403)
    try:
        size = int(handler.headers.get('Content-Length', '0'))
        if not 0 < size <= 1000:
            raise ValueError('Invalid request')
        payload = json.loads(handler.rfile.read(size))
        volume = payload.get('volume',100)
        if isinstance(volume,bool) or not isinstance(volume,(int,float)) or not 0<=volume<=100:raise ValueError('Volume must be 0-100')
        job = payload.get('id')
        if not isinstance(job, str) or not re.fullmatch(r'[0-9a-f]{32}', job):
            raise ValueError('Unknown speech job: generate the reply first')
        path = RUNS / job / 'reply.wav'
        if not path.is_file():
            raise ValueError('Unknown speech job: generate the reply first')
        import wave
        with wave.open(str(path)) as w:
            seconds = w.getnframes() / max(1, w.getframerate())
        if seconds > 120:
            raise ValueError('Audio longer than 120 seconds')
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        return _json(handler, {'error': str(e)}, 400)
    if not _play_lock.acquire(timeout=30):
        return _json(handler, {'error': 'Speaker busy'}, 429)
    try:
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'tools'))
        import board_audio_io
        board_audio_io.play(path,volume)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        return _json(handler, {'error': 'Playback failed: ' + str(e)}, 500)
    finally:
        _play_lock.release()
    return _json(handler, {'played': 'reply.wav', 'device': SPEAKER, 'seconds': round(seconds, 2)})


def handle(handler, path):
    import device_audio
    if device_audio.handle(handler,path):return True
    import chapter_routes
    if chapter_routes.handle(handler, path):
        return True
    """Return True when this module answered the request."""
    if handler.command == 'GET' and path == '/api/v2/stream':
        _stream(handler, parse_qs(urlsplit(handler.path).query))
        return True
    if handler.command == 'GET' and path == '/api/v2/stream/status':
        sid = parse_qs(urlsplit(handler.path).query).get('sid', [''])[0]
        st = _status.get(sid)
        _json(handler, st if st else {'error': 'Stream not found'}, 200 if st else 404)
        return True
    if handler.command == 'POST' and path == '/api/v2/playback':
        _playback(handler)
        return True
    return False
