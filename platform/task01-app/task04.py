"""Multimodal basic applications, versioned inputs and portable application jobs."""
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import threading
import uuid

from local_jobs import execute
from storage import LOCK, now, write_json
from task02 import environments


ROOT = Path(__file__).resolve().parent
JOBS = set()
ACTIONS = ('probe', 'rgb', 'depth', 'audio', 'model', 'bundle', 'pipeline')


def folder(data, session):
    return data / session / 'task04'


def load(data, session):
    path = folder(data, session) / 'state.json'
    if path.is_file():
        state = json.loads(path.read_text(encoding='utf-8'))
        changed = False
        for job in state['jobs']:
            if job['status'] == 'running' and job['id'] not in JOBS:
                job.update(status='failed', error='服务已重启，运行中断，请重新操作。', finished_at=now())
                changed = True
        if changed:
            state['revision'] += 1
            save(data, session, state)
        return state
    profile = {'name': '', 'student_id': '', 'group': ''}
    for path in (data / session / 'task03/state.json', data / session / 'task02/state.json', data / session / 'state.json'):
        if path.is_file():
            profile.update(json.loads(path.read_text(encoding='utf-8')).get('profile', {}))
            break
    return {'schema_version': 1, 'revision': 0, 'active_step': 0, 'intro_confirmed': False,
            'input_ids': {'rgb': None, 'depth': None, 'audio': None}, 'model_id': None, 'bundle_id': None,
            'jobs': [], 'profile': profile, 'notes': {'capture': '', 'depth': '', 'audio': '', 'deployment': ''},
            'submissions': [], 'updated_at': now()}


def save(data, session, state):
    state['updated_at'] = now()
    write_json(folder(data, session) / 'state.json', state)


def find(state, identifier):
    return next((job for job in state['jobs'] if job['id'] == identifier), None)


def current(state, action):
    if action in state['input_ids']:
        return find(state, state['input_ids'][action])
    if action in ('model', 'bundle'):
        return find(state, state[action + '_id'])
    return next((job for job in reversed(state['jobs']) if job['action'] == action and job['status'] == 'completed'
                 and (action != 'pipeline' or state['bundle_id'] and job['bundle_id'] == state['bundle_id'])), None)


def measurements(state):
    rows = []
    for job in state['jobs']:
        if job['action'] == 'depth' and job['status'] == 'completed':
            for item in job['result']['measurements']:
                rows.append({**item, 'job_id': job['id'], 'source': job['result']['source'],
                             'mm_per_unit': job['result']['mm_per_unit']})
    return rows


def progress(state):
    depth = current(state, 'depth')
    calibrated = len({row['reference_mm'] for row in measurements(state)}) >= 3
    steps = [bool(state['intro_confirmed'] and current(state, 'probe')), bool(current(state, 'rgb')),
             bool(depth and calibrated), bool(current(state, 'audio')), bool(current(state, 'pipeline'))]
    running = any(job['status'] == 'running' for job in state['jobs'])
    ready = all(steps) and not running and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    ready = ready and all(value.strip() for value in state['notes'].values())
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    return {'steps': steps + [submitted], 'ready_to_submit': bool(ready), 'submitted': submitted, 'running': running}


def reusable_model(data, session):
    path = data / session / 'task03/state.json'
    if not path.is_file():
        return None
    state = json.loads(path.read_text(encoding='utf-8'))
    identifier = state.get('model_id')
    job = next((item for item in state.get('jobs', []) if item['id'] == identifier and item['status'] == 'completed'), None)
    if job and (path.parent / 'jobs' / identifier / 'model.pdparams').is_file():
        return {'id': identifier, 'sha256': job['result']['model_sha256'], 'history': job['result']['history']}
    return None


def public(data, session, state):
    return {**state, 'progress': progress(state), 'measurements': measurements(state),
            'current': {action: current(state, action) for action in ACTIONS},
            'task03_model': reusable_model(data, session)}


def validate_request(action, body):
    options = {}
    if action in ('rgb', 'depth', 'audio'):
        source = body.get('source', 'demo')
        allowed = ('demo', 'upload') if action == 'depth' else ('demo', 'upload', 'capture')
        if source not in allowed:
            raise ValueError('数据来源无效。')
        options['source'] = source
        if source == 'upload':
            value = body.get('file')
            if not isinstance(value, str) or not value.startswith('data:') or ',' not in value:
                raise ValueError('缺少上传文件内容。')
            if len(value) > 1_334_000:
                raise ValueError('上传文件不得超过1MB。')
            try:
                if len(base64.b64decode(value.split(',', 1)[1], validate=True)) > 1_000_000:
                    raise ValueError('上传文件不得超过1MB。')
            except (ValueError, TypeError):
                raise ValueError('上传文件编码无效或超过1MB。')
            options['file'] = value
        if source == 'capture':
            key = 'camera' if action == 'rgb' else 'audio_device'
            value = body.get(key)
            pattern = r'/dev/video\d+' if action == 'rgb' else r'plughw:\d{1,2},\d{1,2}'
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ValueError('采集设备格式不正确，请参考设备检查结果。')
            options[key] = value
        if action == 'depth':
            scale = body.get('mm_per_unit', 1)
            reference = body.get('reference_mm', 1000)
            for value, low, high, label in ((scale, .000001, 1000, '单位比例'), (reference, .000001, 10000, '参考距离')):
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                    raise ValueError(label + '超出可用范围。')
            roi = body.get('roi', [16, 12, 32, 24])
            if not isinstance(roi, list) or len(roi) != 4 or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 320 for v in roi) or min(roi[2:]) < 1:
                raise ValueError('ROI 为 [x,y,宽,高] 四个整数，宽、高需大于0。')
            options.update(mm_per_unit=scale, reference_mm=reference, roi=roi)
    if action == 'model':
        if body.get('source', 'demo') not in ('demo', 'task03'):
            raise ValueError('模型来源无效。')
        options['source'] = body.get('source', 'demo')
    return options


def start(data, session, action, body):
    options = validate_request(action, body)
    with LOCK:
        state = load(data, session)
        if progress(state)['running']:
            raise ValueError('当前作业正在运行，请等待完成后继续。')
        jobs_root = folder(data, session) / 'jobs'
        if action == 'model' and options['source'] == 'task03':
            model = reusable_model(data, session)
            if not model:
                raise ValueError('当前会话没有实验三的已训练模型，可先准备教学模型。')
            options.update(model_path=str(data / session / 'task03/jobs' / model['id'] / 'model.pdparams'),
                           history=model['history'], source_job_id=model['id'])
        if action == 'bundle':
            if not all(state['input_ids'].values()) or not state['model_id']:
                raise ValueError('请先准备RGB、深度、音频和本地模型。')
            options.update(files={name: str(jobs_root / state['input_ids'][action_name] / name)
                                  for name, action_name in (('rgb.png', 'rgb'), ('depth.json', 'depth'), ('audio.wav', 'audio'))},
                           sources={key: current(state, key)['result']['source'] for key in state['input_ids']},
                           input_ids=dict(state['input_ids']), model_id=state['model_id'])
            options['files']['model.pdparams'] = str(jobs_root / state['model_id'] / 'model.pdparams')
        if action == 'pipeline':
            if not state['bundle_id']:
                raise ValueError('请先生成当前输入对应的离线应用包。')
            options['bundle'] = str(jobs_root / state['bundle_id'] / 'edge_app.zip')
        identifier = uuid.uuid4().hex
        directory = jobs_root / identifier
        directory.mkdir(parents=True)
        for name in ('basics_runner.py', 'algorithm_runner.py'):
            shutil.copyfile(ROOT / name, directory / name)
        write_json(directory / 'request.json', options)
        job = {'id': identifier, 'action': action, 'status': 'running', 'started_at': now(),
               'input_ids': dict(state['input_ids']), 'model_id': state['model_id'], 'bundle_id': state['bundle_id'],
               'params': {key: value for key, value in options.items() if key not in ('file', 'files', 'history', 'model_path', 'bundle')},
               'source_sha256': {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                                 for name in ('basics_runner.py', 'algorithm_runner.py')},
               'result': None, 'error': '', 'log': ''}
        state['jobs'].append(job)
        state['revision'] += 1
        JOBS.add(identifier)
        save(data, session, state)
        threading.Thread(target=run_job, args=(data, session, identifier), daemon=True).start()
        return public(data, session, state)


def run_job(data, session, identifier):
    directory = folder(data, session) / 'jobs' / identifier
    result, error, log = None, '', ''
    try:
        with LOCK:
            job = find(load(data, session), identifier)
        env = environments()['paddle']
        if env['error']:
            raise ValueError(env['error'])
        result, error, log = execute(env['python'], [str(directory / 'basics_runner.py'), job['action'],
                                                   '--request', str(directory / 'request.json')], directory)
    except Exception as failure:
        error = str(failure)
    finally:
        (directory / 'request.json').unlink(missing_ok=True)
        with LOCK:
            state = load(data, session)
            job = find(state, identifier)
            job.update(status='failed' if error else 'completed', result=result, error=error, log=log, finished_at=now())
            if not error:
                if job['action'] in state['input_ids']:
                    state['input_ids'][job['action']] = identifier
                    state['bundle_id'] = None
                elif job['action'] == 'model':
                    state['model_id'] = identifier
                    state['bundle_id'] = None
                elif job['action'] == 'bundle':
                    state['bundle_id'] = identifier
            state['revision'] += 1
            save(data, session, state)
            JOBS.discard(identifier)


def snapshot(data, session, state):
    return {'course': '人工智能边缘设备应用', 'task': '智能边缘设备基础应用', 'exported_at': now(),
            'verification_scope': '数据来源按每项记录区分。Python socket拦截不代表系统断网。SSH远程连接、Jetson及传感器性能需在实机上验证。',
            **public(data, session, state)}


def handle_get(handler, route, data):
    session = handler.session()
    with LOCK:
        state = load(data, session)
        if route == '/api/task04/state':
            return handler.respond(public(data, session, state))
        if route == '/api/task04/export':
            return handler.respond(snapshot(data, session, state), filename='task04_report.json')
        match = re.fullmatch(r'/api/task04/submissions/([0-9a-f]{32})', route)
        if match:
            path = folder(data, session) / 'submissions' / (match[1] + '.json')
            if path.is_file():
                return handler.respond(path.read_bytes(), filename='task04_submission.json')
        match = re.fullmatch(r'/api/task04/assets/([0-9a-f]{32})/([a-zA-Z0-9_.-]+)', route)
        if match:
            job = find(state, match[1])
            result = (job or {}).get('result') or {}
            if job and job['status'] == 'completed' and match[2] in result.get('assets', []):
                path = folder(data, session) / 'jobs' / match[1] / match[2]
                if path.is_file():
                    suffix = path.suffix
                    types = {'.png': 'image/png', '.wav': 'audio/wav', '.json': 'application/json; charset=utf-8', '.zip': 'application/zip'}
                    return handler.respond(path.read_bytes(), content_type=types.get(suffix, 'application/octet-stream'),
                                           filename=None if suffix in ('.png', '.wav') else path.name)
        return handler.respond({'error': '未找到当前会话的文件或记录。'}, 404)


def handle_post(handler, route, body, data):
    session = handler.session()
    action = route.rsplit('/', 1)[-1]
    if route == '/api/task04/' + action and action in ACTIONS:
        return handler.respond(start(data, session, action, body), 202)
    with LOCK:
        state = load(data, session)
        if route == '/api/task04/state':
            if 'active_step' in body:
                value = body['active_step']
                if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 6:
                    raise ValueError('步骤编号无效。')
                state['active_step'] = value
            if body.get('intro_confirmed') is True and not state['intro_confirmed']:
                state['intro_confirmed'] = True
                state['revision'] += 1
            for section in ('profile', 'notes'):
                if section not in body:
                    continue
                if not isinstance(body[section], dict):
                    raise ValueError('表单数据格式无效。')
                for key, value in body[section].items():
                    if key not in state[section] or not isinstance(value, str) or len(value) > 10000:
                        raise ValueError('表单字段无效或内容过长。')
                    if state[section][key] != value:
                        state[section][key] = value
                        state['revision'] += 1
        elif route == '/api/task04/submit':
            status = progress(state)
            if not status['ready_to_submit']:
                raise ValueError('请完成前五步，填写姓名、学号和四项实验记录。')
            if not status['submitted']:
                item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(item)
                write_json(folder(data, session) / 'submissions' / (item['id'] + '.json'), snapshot(data, session, state))
        else:
            return handler.respond({'error': '操作不存在。'}, 404)
        save(data, session, state)
        return handler.respond(public(data, session, state))
