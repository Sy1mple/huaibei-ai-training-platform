"""Task 3 jobs, immutable algorithm artifacts and student reports."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import uuid

from storage import LOCK, now, write_json
from task02 import environments


ROOT = Path(__file__).resolve().parent
JOBS = set()
TITLE = '智能边缘设备算法应用'


def folder(data, session):
    return data / session / 'task03'


def load(data, session):
    path = folder(data, session) / 'state.json'
    if path.is_file():
        state = json.loads(path.read_text(encoding='utf-8'))
        # A server restart cannot silently leave a learner waiting forever.
        changed = False
        for job in state['jobs']:
            if job['status'] == 'running' and job['id'] not in JOBS:
                job.update(status='failed', error='服务已重启，本次操作中断，请重新运行。', finished_at=now())
                changed = True
        if changed:
            state['revision'] += 1
            save(data, session, state)
        return state
    profile = {'name': '', 'student_id': '', 'group': ''}
    for previous in (data / session / 'task02/state.json', data / session / 'state.json'):
        if previous.is_file():
            profile.update(json.loads(previous.read_text(encoding='utf-8')).get('profile', {}))
            break
    return {'schema_version': 1, 'revision': 0, 'active_step': 0, 'intro_confirmed': False,
            'dataset_id': None, 'model_id': None, 'jobs': [], 'profile': profile,
            'notes': {'data': '', 'training': '', 'analysis': '', 'conclusion': ''},
            'submissions': [], 'updated_at': now()}


def save(data, session, state):
    state['updated_at'] = now()
    write_json(folder(data, session) / 'state.json', state)


def find(state, identifier):
    return next((job for job in state['jobs'] if job['id'] == identifier), None)


def latest(state, action):
    return next((job for job in reversed(state['jobs']) if job['action'] == action
                 and job['status'] == 'completed' and job['dataset_id'] == state['dataset_id']
                 and (action not in ('evaluate', 'infer') or job['model_id'] == state['model_id'])), None)


def progress(state):
    tested = latest(state, 'evaluate')
    inferred = latest(state, 'infer')
    compared = latest(state, 'compare')
    steps = [state['intro_confirmed'], bool(state['dataset_id']), bool(state['model_id']),
             bool(tested and inferred), bool(compared)]
    running = any(job['status'] == 'running' for job in state['jobs'])
    ready = (all(steps) and not running
             and all(state['profile'][key].strip() for key in ('name', 'student_id'))
             and all(value.strip() for value in state['notes'].values()))
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    return {'steps': steps + [submitted], 'ready_to_submit': bool(ready), 'submitted': submitted,
            'running': running}


def public(data, session, state):
    output = {**state, 'progress': progress(state), 'environment': environments()['paddle']}
    output['current'] = {key: latest(state, key) for key in ('evaluate', 'infer', 'compare')}
    output['current']['dataset'] = find(state, state['dataset_id'])
    output['current']['train'] = find(state, state['model_id'])
    output['jobs'] = []
    for value in state['jobs']:
        job = dict(value)
        if job['status'] == 'running':
            path = folder(data, session) / 'jobs' / job['id'] / 'progress.json'
            if path.is_file():
                job['progress'] = json.loads(path.read_text(encoding='utf-8'))
        output['jobs'].append(job)
    return output


def integer(value, minimum, maximum, label):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(label + '超出可用范围。')
    return value


def start(data, session, action, body):
    with LOCK:
        state = load(data, session)
        if progress(state)['running']:
            raise ValueError('当前操作正在运行，请等待结果后继续。')
        if action != 'dataset' and not state['dataset_id']:
            raise ValueError('请先生成本次实训数据集。')
        if action in ('evaluate', 'infer') and not state['model_id']:
            raise ValueError('请先完成模型训练。')
        seed = integer(body.get('seed', 42), 0, 2**31 - 1, '随机种子')
        params = {'seed': seed}
        if action == 'train':
            params['epochs'] = integer(body.get('epochs', 10), 1, 30, '训练轮数')
            rate = body.get('learning_rate', 0.003)
            if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not math.isfinite(rate) or not 0.0001 <= rate <= 0.03:
                raise ValueError('学习率应为 0.0001–0.03。')
            params['learning_rate'] = float(rate)
            if body.get('device', 'cpu') not in ('cpu', 'gpu'):
                raise ValueError('设备应为 cpu 或 gpu。')
            params['device'] = body.get('device', 'cpu')
        upload = body.get('image')
        if upload is not None and (action != 'infer' or not isinstance(upload, str)
                                   or not re.match(r'^data:image/(png|jpeg);base64,', upload)):
            raise ValueError('请选择 PNG 或 JPEG 图像。')
        identifier = uuid.uuid4().hex
        directory = folder(data, session) / 'jobs' / identifier
        directory.mkdir(parents=True)
        shutil.copyfile(ROOT / 'algorithm_runner.py', directory / 'algorithm_runner.py')
        if upload:
            write_json(directory / 'upload.json', {'image': upload})
        job = {'id': identifier, 'action': action, 'status': 'running', 'started_at': now(),
               'dataset_id': state['dataset_id'], 'model_id': state['model_id'], 'params': params,
               'source_sha256': hashlib.sha256((directory / 'algorithm_runner.py').read_bytes()).hexdigest(),
               'result': None, 'error': '', 'log': ''}
        state['jobs'].append(job)
        state['revision'] += 1
        JOBS.add(identifier)
        save(data, session, state)
        threading.Thread(target=run_job, args=(data, session, identifier, bool(upload)), daemon=True).start()
        return public(data, session, state)


def run_job(data, session, identifier, uploaded):
    directory = folder(data, session) / 'jobs' / identifier
    result, error, log = None, '', ''
    try:
        with LOCK:
            job = find(load(data, session), identifier)
        environment = environments()['paddle']
        if environment['error']:
            raise ValueError(environment['error'])
        command = [environment['python'], str(directory / 'algorithm_runner.py'), job['action'],
                   '--seed', str(job['params']['seed'])]
        if job['dataset_id']:
            command += ['--dataset', str(directory.parent / job['dataset_id'])]
        if job['model_id']:
            command += ['--model', str(directory.parent / job['model_id'])]
        if job['action'] == 'train':
            command += ['--epochs', str(job['params']['epochs']), '--learning-rate', str(job['params']['learning_rate']),
                        '--device', job['params']['device']]
        if uploaded:
            command += ['--upload', str(directory / 'upload.json')]
        env = os.environ.copy()
        env.update(PYTHONUTF8='1', PYTHONUNBUFFERED='1', OMP_NUM_THREADS='1')
        if os.name == 'nt':
            profile = directory / 'runtime-profile'
            profile.mkdir(exist_ok=True)
            env['USERPROFILE'] = str(profile)
        process = subprocess.Popen(command, cwd=directory, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        chunks = bytearray()
        overflow = threading.Event()

        def capture():
            while True:
                part = process.stdout.read(4096)
                if not part:
                    return
                if len(chunks) + len(part) > 131072:
                    overflow.set()
                    process.kill()
                    return
                chunks.extend(part)

        reader = threading.Thread(target=capture, daemon=True)
        reader.start()
        try:
            process.wait(timeout=120)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            error = '操作超过 120 秒，请减少训练轮数或检查环境。'
        reader.join(timeout=3)
        log = bytes(chunks).decode('utf-8', errors='replace')[-16000:]
        (directory / 'run.log').write_text(log, encoding='utf-8')
        if overflow.is_set():
            error = '运行日志超过 128 KB，操作已停止。'
        path = directory / 'result.json'
        if path.is_file() and path.stat().st_size <= 131072:
            result = json.loads(path.read_text(encoding='utf-8'))
        if not error and (process.returncode != 0 or not result or not result.get('success')):
            error = (result or {}).get('error') or '运行失败，请查看日志，并检查 PaddlePaddle、NumPy 和 Pillow 环境。'
    except Exception as failure:
        error = str(failure)
    finally:
        # Uploads are decoded to an ordinary PNG in the isolated job directory.
        (directory / 'upload.json').unlink(missing_ok=True)
        with LOCK:
            state = load(data, session)
            job = find(state, identifier)
            job.update(status='failed' if error else 'completed', result=result, error=error,
                       log=log, finished_at=now())
            if not error and job['action'] == 'dataset':
                state['dataset_id'] = identifier
                state['model_id'] = None
            elif not error and job['action'] == 'train':
                state['model_id'] = identifier
            state['revision'] += 1
            save(data, session, state)
            JOBS.discard(identifier)


def snapshot(data, session, state):
    return {'course': '人工智能边缘设备应用', 'task': TITLE, 'exported_at': now(),
            'verification_scope': '教学几何图形数据；训练设备和测试结果以记录为准。真实场景泛化与 Jetson 性能需现场验证。',
            **public(data, session, state)}


def handle_get(handler, route, data):
    session = handler.session()
    with LOCK:
        state = load(data, session)
        if route == '/api/task03/state':
            return handler.respond(public(data, session, state))
        if route == '/api/task03/export':
            return handler.respond(snapshot(data, session, state), filename='task03_report.json')
        match = re.fullmatch(r'/api/task03/submissions/([0-9a-f]{32})', route)
        if match:
            path = folder(data, session) / 'submissions' / (match[1] + '.json')
            if path.is_file():
                return handler.respond(path.read_bytes(), filename='task03_submission.json')
        match = re.fullmatch(r'/api/task03/assets/([0-9a-f]{32})/([a-zA-Z0-9_.-]+)', route)
        if match:
            job = find(state, match[1])
            assets = (job or {}).get('result') or {}
            if job and job['status'] == 'completed' and match[2] in assets.get('assets', []):
                path = folder(data, session) / 'jobs' / match[1] / match[2]
                if path.is_file():
                    image = match[2].endswith('.png')
                    return handler.respond(path.read_bytes(), content_type='image/png' if image else 'application/octet-stream',
                                           filename=None if image else match[2])
        return handler.respond({'error': '未找到当前会话的记录或文件。'}, 404)


def handle_post(handler, route, body, data):
    session = handler.session()
    action = route.rsplit('/', 1)[-1]
    if route == '/api/task03/' + action and action in ('dataset', 'train', 'evaluate', 'infer', 'compare'):
        return handler.respond(start(data, session, action, body), 202)
    with LOCK:
        state = load(data, session)
        if route == '/api/task03/state':
            if 'active_step' in body:
                state['active_step'] = integer(body['active_step'], 0, 5, '步骤编号')
            if body.get('intro_confirmed') is True and not state['intro_confirmed']:
                state['intro_confirmed'] = True
                state['revision'] += 1
            for section in ('profile', 'notes'):
                if section not in body:
                    continue
                if not isinstance(body[section], dict):
                    raise ValueError('表单数据应为对象。')
                for key, value in body[section].items():
                    if key not in state[section] or not isinstance(value, str) or len(value) > 10000:
                        raise ValueError('表单字段无效或内容过长。')
                    if state[section][key] != value:
                        state[section][key] = value
                        state['revision'] += 1
        elif route == '/api/task03/submit':
            status = progress(state)
            if not status['ready_to_submit']:
                raise ValueError('请完成前五步，填写姓名、学号和四项实验记录后提交。')
            if not status['submitted']:
                item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(item)
                write_json(folder(data, session) / 'submissions' / (item['id'] + '.json'), snapshot(data, session, state))
        else:
            return handler.respond({'error': '操作不存在。'}, 404)
        save(data, session, state)
        return handler.respond(public(data, session, state))
