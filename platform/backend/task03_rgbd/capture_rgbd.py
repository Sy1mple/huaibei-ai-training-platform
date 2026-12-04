"""Real RGB-D collector using the user's modified SDK and its device calibration."""
from pathlib import Path
import ctypes as C
import fcntl
import sys
import time
import cv2
import numpy as np


def report_distance_quality(rows, folder):
    valid_frames = sum(r['valid_ratio'] > 0 for r in rows)
    paired_frames = sum(r['distance_allowed'] for r in rows)
    usable_frames = sum(r['valid_ratio'] > 0 and r['distance_allowed'] for r in rows)
    quality = dict(valid_depth_frames=valid_frames, paired_frames=paired_frames,
                   usable_distance_frames=usable_frames,
                   status='usable_approximate' if usable_frames else 'captured_distance_unavailable')
    if not valid_frames:
        print('距离不可用：已收到RGB和深度帧，但没有有效距离。目标可能过近、超出测距范围，'
              '或深度镜头被遮挡；画面显示Z=N/A。数据已保留：'+str(folder), flush=True)
    elif not usable_frames:
        print('距离不可用：RGB与有效深度的时间配对尚不满足要求；画面显示Z=N/A，'
              '请保持目标静止后重新测量。数据已保留：'+str(folder), flush=True)
    return quality


def project_depth(raw, scale, param, color_shape):
    """Calibrated depth->RGB projection with a nearest-surface Z-buffer, never raw resize."""
    h, w = raw.shape
    di, ci = param.depth, param.rgb
    if (di.width, di.height) != (w, h) or min(di.fx, di.fy, ci.fx, ci.fy) <= 0:
        raise ValueError('深度标定参数与输出尺寸不符，禁止伪造对齐')
    if (ci.height, ci.width) != color_shape:
        raise ValueError('彩色标定尺寸不符')
    yy, xx = np.nonzero(raw)
    if not len(xx):
        return np.zeros(color_shape, np.float32)
    kd = np.array([[di.fx, 0, di.cx], [0, di.fy, di.cy], [0, 0, 1]], np.float64)
    kc = np.array([[ci.fx, 0, ci.cx], [0, ci.fy, ci.cy], [0, 0, 1]], np.float64)
    def distortion(d):
        return np.array([d.k1, d.k2, d.p1, d.p2, d.k3, d.k4, d.k5, d.k6], np.float64)
    pixels = np.column_stack([xx, yy]).astype(np.float32).reshape(-1, 1, 2)
    rays = cv2.undistortPoints(pixels, kd, distortion(param.depth_distortion)).reshape(-1, 2)
    z = raw[yy, xx].astype(np.float32)*scale
    points = np.column_stack([rays*z[:, None], z])
    rot = np.array(param.transform.rot, np.float64).reshape(3, 3)
    trans = np.array(param.transform.trans, np.float64)
    if not np.allclose(rot.T@rot, np.eye(3), atol=.01):
        raise ValueError('相机外参旋转矩阵无效')
    color_xyz = points@rot.T+trans
    positive = color_xyz[:, 2] > 0
    color_xyz = color_xyz[positive]
    uv, _ = cv2.projectPoints(color_xyz, np.zeros(3), np.zeros(3), kc, distortion(param.rgb_distortion))
    uv = np.rint(uv.reshape(-1, 2)).astype(np.int32)
    ch, cw = color_shape
    inside = (uv[:, 0] >= 0) & (uv[:, 0] < cw) & (uv[:, 1] >= 0) & (uv[:, 1] < ch)
    uv, zz = uv[inside], color_xyz[inside, 2]
    buffer = np.full(ch*cw, np.inf, np.float32)
    np.minimum.at(buffer, uv[:, 1]*cw+uv[:, 0], zz)
    buffer[~np.isfinite(buffer)] = 0
    return buffer.reshape(color_shape)


def collect(folder, count=24, mode='1280x1024@7'):
    from rgbd_lab import BACKEND, SDK_ROOT, CameraParam, write_json, sha256
    if not 1 <= count <= 60:
        raise ValueError('一次采集1～60个深度帧；长视频按段采集')
    requested = {'1280x1024@7': (1280, 1024, 7), '640x480@30': (640, 480, 30)}
    if mode not in requested:
        raise ValueError('请选择1280x1024@7或640x480@30')
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if list(folder.iterdir()):
        raise FileExistsError('请使用新的空目录保存原始数据')
    sys.path.insert(0, str(SDK_ROOT))
    from verify_depth import SDK, PTR, UINT
    library = SDK_ROOT/'experiment/SDK/lib/libdiantuoSDK.so'
    sdk = SDK(str(library))
    with (BACKEND.parent/'.task03-camera.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise RuntimeError('其他Notebook正在采集，请等待其结束') from e
        pipe = cfg = None
        started = False
        depths, colors = [], []
        try:
            pipe = sdk.call('create_pipeline', PTR, [])
            cfg = sdk.call('create_config', PTR, [])
            source_mode = None
            compatibility = False
            for sensor in [2, 3]:
                listing = sdk.call('pipeline_get_stream_profile_list', PTR, [PTR, C.c_int], pipe, sensor)
                profile = None
                try:
                    options = sdk.profiles(listing)
                    desired = (640, 480, 30) if sensor == 2 else requested[mode]
                    available = [p for p in options if p[:3] == desired and p[3] == (5 if sensor == 2 else 11)]
                    if not available and sensor == 3 and mode == '640x480@30':
                        # Explicit course compatibility output, not a claimed native SDK mode.
                        available = [p for p in options if p == (640, 400, 30, 11)]
                        compatibility = True
                    if not available:
                        raise RuntimeError('修改版SDK未提供所需模式：'+str(desired)+'；实际列表：'+str(options))
                    width, height, fps, fmt = available[0]
                    if sensor == 3:
                        source_mode = (width, height, fps)
                    profile = sdk.call('stream_profile_list_get_video_stream_profile', PTR,
                                       [PTR]+[C.c_int]*4, listing, width, height, fmt, fps)
                    sdk.call('config_enable_stream', None, [PTR, PTR], cfg, profile)
                finally:
                    if profile:
                        sdk.delete('stream_profile', profile)
                    sdk.delete('stream_profile_list', listing)
            # Keep requested raw pixels. Project ourselves with SDK calibration; SDK Align filter
            # cannot handle the modified virtual profile's missing stream-profile metadata.
            sdk.call('config_set_frame_aggregate_output_mode', None, [PTR, C.c_int], cfg, 2)
            sdk.call('pipeline_start_with_config', None, [PTR, PTR], pipe, cfg)
            started = True
            param = sdk.call('pipeline_get_camera_param', CameraParam, [PTR], pipe)
            seen_depth, seen_color = set(), set()
            warmup = 0
            deadline = time.monotonic()+max(20, count/source_mode[2]+12)
            while len(depths) < count+2 and time.monotonic() < deadline:
                fs = sdk.call('pipeline_wait_for_frameset', PTR, [PTR, UINT], pipe, 1000)
                if not fs:
                    continue
                try:
                    for kind, output, seen in [('color', colors, seen_color), ('depth', depths, seen_depth)]:
                        frame = sdk.call('frameset_'+kind+'_frame', PTR, [PTR], fs)
                        if not frame:
                            continue
                        try:
                            host = sdk.call('frame_system_time_stamp_us', C.c_uint64, [PTR], frame)
                            index = sdk.call('frame_index', C.c_uint64, [PTR], frame)
                            if (host, index) in seen:
                                continue
                            seen.add((host, index))
                            if kind == 'depth':
                                if not colors:
                                    continue  # Do not retain depth before color has started arriving.
                                warmup += 1
                                if warmup <= 5:
                                    continue
                            size = sdk.call('frame_data_size', UINT, [PTR], frame)
                            data = C.string_at(sdk.call('frame_data', PTR, [PTR], frame), size)
                            width, height = [sdk.call('video_frame_'+v, UINT, [PTR], frame) for v in ['width', 'height']]
                            info = dict(host_us=host, device_us=sdk.call('frame_time_stamp_us', C.c_uint64, [PTR], frame), index=index)
                            if kind == 'color':
                                pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                                if pixels is None:
                                    raise ValueError('彩色帧解码失败')
                            else:
                                pixels = np.frombuffer(data, '<u2').reshape(height, width).copy()
                                info['scale_mm'] = float(sdk.call('depth_frame_get_value_scale', C.c_float, [PTR], frame))
                                if not np.isfinite(info['scale_mm']) or info['scale_mm'] <= 0:
                                    raise ValueError('SDK深度比例尺无效，不能计算物体距离')
                            output.append((info, pixels))
                        finally:
                            sdk.delete('frame', frame)
                finally:
                    sdk.delete('frame', fs)
            if len(depths) < count or not colors:
                raise TimeoutError('未采集到完整RGB-D序列；检查摄像头占用与USB连接')
        finally:
            try:
                if started:
                    sdk.call('pipeline_stop', None, [PTR], pipe)
            finally:
                for kind, handle in [('config', cfg), ('pipeline', pipe)]:
                    if handle:
                        sdk.delete(kind, handle)
        if compatibility:
            # This resamples depth raster only; measured depth values are never interpolated.
            old_h, old_w = depths[0][1].shape
            param.depth.fx *= 640/old_w
            param.depth.cx *= 640/old_w
            param.depth.fy *= 480/old_h
            param.depth.cy *= 480/old_h
            param.depth.width, param.depth.height = 640, 480
        intrinsic = {n: getattr(param.rgb, n) for n, _ in param.rgb._fields_}
        d = param.rgb_distortion
        rgb_distortion = [getattr(d,n) for n in ['k1','k2','p1','p2','k3','k4','k5','k6']]
        rows = []
        for i, (dinfo, native) in enumerate(depths[:count]):
            cinfo, bgr = min(colors, key=lambda value: abs(value[0]['host_us']-dinfo['host_us']))
            raw = cv2.resize(native, (640, 480), interpolation=cv2.INTER_NEAREST) if compatibility else native
            mm = project_depth(raw, dinfo['scale_mm'], param, bgr.shape[:2])
            gap = abs(cinfo['host_us']-dinfo['host_us'])/1000 if cinfo['host_us'] and dinfo['host_us'] else None
            allowed = gap is not None and gap <= 80
            name = f'frame-{i:04d}.npz'
            np.savez_compressed(folder/name, bgr=bgr, depth=raw, native_depth=native, aligned_mm=mm)
            meta = dict(index=i, file=name, source='real_depth_camera', alignment='sdk_calibrated_projection',
                        mode=mode, requested_depth_mode=requested[mode], sdk_depth_mode=source_mode,
                        compatibility_resample=compatibility, color_mode=[640, 480, 30],
                        raw_depth_shape=list(raw.shape), aligned_shape=list(mm.shape),
                        hardware_sync=False, temporal_status='host_approximate' if allowed else 'unverified',
                        pairing='nearest_host_arrival', host_gap_ms=gap, distance_allowed=allowed,
                        timestamps=dict(color_host_us=cinfo['host_us'], depth_host_us=dinfo['host_us'],
                                        color_device_us=cinfo['device_us'], depth_device_us=dinfo['device_us']),
                        color_frame_index=cinfo['index'], depth_frame_index=dinfo['index'],
                        scale_mm=dinfo['scale_mm'], width=bgr.shape[1], height=bgr.shape[0],
                        rgb_intrinsic=intrinsic, rgb_distortion=rgb_distortion,
                        valid_ratio=float((mm > 0).mean()), sha256=sha256(folder/name))
            write_json(folder/Path(name).with_suffix('.json'), meta)
            rows.append(meta)
        stamps = [r['timestamps']['depth_host_us'] for r in rows]
        effective = (len(stamps)-1)*1e6/(stamps[-1]-stamps[0]) if len(stamps)>1 and stamps[-1]>stamps[0] else None
        calibration = dict(depth_intrinsic={n:getattr(param.depth,n) for n,_ in param.depth._fields_},
                           rgb_intrinsic=intrinsic, rgb_distortion=rgb_distortion,
                           depth_distortion=[getattr(param.depth_distortion,n) for n in ['k1','k2','p1','p2','k3','k4','k5','k6']],
                           depth_to_rgb_rotation=list(param.transform.rot), depth_to_rgb_translation_mm=list(param.transform.trans),
                           mirrored=bool(param.mirrored))
        result = dict(version='3.1', source='real_depth_camera', mode=mode, count=len(rows), calibration=calibration,
                      sdk_library=str(library), sdk_sha256=sha256(library), depth_fps_measured=effective,
                      compatibility_resample=compatibility, sdk_depth_mode=source_mode, frames=rows,
                      limitation='Host arrival-time pairing only. Moving target range requires timing calibration; depth-mode resampling adds no native detail.')
        result['quality'] = report_distance_quality(rows, folder)
        write_json(folder/'sequence.json', result)
        return result
