"""Framework lab state, execution and reports for task 2."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import uuid
from datetime import datetime

from framework_runner import EXPECTED, FRAMEWORKS, SAMPLES
from storage import LOCK, now, write_json


ROOT = Path(__file__).resolve().parent


def environments():
    path = ROOT / 'frameworks.local.json'
    if not path.is_file():
        path = ROOT / 'frameworks.json'
    try:
        settings = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(settings, dict):
            raise ValueError('框架配置应为 JSON 对象。')
    except (OSError, ValueError) as error:
        return {key: {'label': label, 'python': sys.executable, 'error': str(error)}
                for key, label in FRAMEWORKS.items()}
    result = {}
    for key, label in FRAMEWORKS.items():
        setting = settings.get(key, {})
        value = setting.get('python', '') if isinstance(setting, dict) else None
        if not isinstance(value, str):
            result[key] = {'label': label, 'python': sys.executable, 'error': 'python 配置应为解释器路径。'}
            continue
        executable = Path(value).expanduser() if value else Path(sys.executable)
        if not executable.is_absolute():
            executable = ROOT / executable
        result[key] = {'label': label, 'python': str(executable.resolve()),
                       'error': '' if executable.is_file() else '找不到配置的 Python 解释器。'}
    return result


def default_state(profile=None):
    return {'schema_version': 1, 'revision': 0, 'active_step': 0, 'intro_confirmed': False,
            'selected_framework': 'paddle', 'selected_case': 'tensor', 'selected_device': 'cpu',
            'probes': {}, 'runs': [], 'codes': {},
            'profile': dict(profile or {'name': '', 'student_id': '', 'group': ''}),
            'notes': {'environment': '', 'device_analysis': '', 'conclusion': '', 'troubleshooting': ''},
            'submissions': [], 'updated_at': now()}


def load(data, session):
    path = data / session / 'task02' / 'state.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    first_task = data / session / 'state.json'
    profile = None
    if first_task.is_file():
        profile = json.loads(first_task.read_text(encoding='utf-8')).get('profile')
    return default_state(profile)


def save(data, session, state):
    state['updated_at'] = now()
    write_json(data / session / 'task02' / 'state.json', state)


def source_for(state, framework, case):
    return state['codes'].get(framework + '.' + case, SAMPLES[framework][case])


def digest(code):
    return hashlib.sha256(code.encode('utf-8')).hexdigest()


def latest(state, framework, case, device):
    return next((item for item in reversed(state['runs'])
                 if item['framework'] == framework and item['case'] == case
                 and item['requested_device'] == device), None)


def current_run(state, case, device):
    item = latest(state, 'paddle', case, device)
    if item and item.get('code_sha256') == digest(source_for(state, 'paddle', case)):
        return item
    return None


def progress(state):
    probe = state['probes'].get('paddle', {})
    environment = len(state['probes']) == 3 and probe.get('status') == 'available'
    cpu = current_run(state, 'tensor', 'cpu')
    gpu = current_run(state, 'tensor', 'gpu')
    tensor = bool(cpu and cpu.get('verified'))
    gpu_checked = bool(gpu and (gpu.get('verified') or gpu.get('error_code') == 'gpu_unavailable'))
    device = tensor and gpu_checked and bool(state['notes']['device_analysis'].strip())
    linear = current_run(state, 'linear', 'cpu')
    inference = bool(linear and linear.get('verified'))
    steps = [state['intro_confirmed'], environment, tensor, device, inference]
    ready = all(steps) and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    ready = ready and all(state['notes'][key].strip() for key in state['notes'])
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    scope = 'pending'
    if tensor:
        scope = 'cpu_gpu' if gpu and gpu.get('verified') else 'cpu_only'
    return {'steps': steps + [submitted], 'ready_to_submit': bool(ready), 'submitted': submitted,
            'checked_frameworks': len(state['probes']),
            'available_frameworks': sum(item['status'] == 'available' for item in state['probes'].values()),
            'verification_scope': scope, 'gpu_checked': gpu_checked}


def public(state):
    return {**state, 'progress': progress(state), 'environments': environments(),
            'templates': SAMPLES, 'expected': EXPECTED}


def normalize_record(value):
    if not isinstance(value, dict) or not isinstance(value.get('framework'), str) or value.get('framework') not in FRAMEWORKS:
        raise ValueError('请选择 framework_runner.py 生成的框架报告。')
    kind = value.get('kind')
    if kind not in ('environment', 'execution'):
        raise ValueError('报告类型应为 environment 或 execution。')
    try:
        datetime.fromisoformat(str(value.get('collected_at', '')).replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('框架报告缺少有效的采集时间。')
    output = {'schema_version': 1, 'kind': kind, 'framework': value['framework']}
    fields = ('collected_at', 'python', 'executable', 'hostname', 'platform', 'architecture',
              'status', 'stage', 'error_code', 'error', 'version', 'actual_device')
    for field in fields:
        text = value.get(field, '')
        if not isinstance(text, str):
            raise ValueError('报告中的 ' + field + ' 应为文本。')
        output[field] = text[:6000]
    count = value.get('gpu_count', 0)
    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 1024:
        raise ValueError('gpu_count 应为有效的非负整数。')
    output['gpu_count'] = count
    output['cuda_build'] = value.get('cuda_build') is True
    if kind == 'environment':
        if output['status'] not in ('available', 'missing', 'failed', 'timeout'):
            raise ValueError('框架环境状态无效。')
        if output['status'] == 'available' and not output['version']:
            raise ValueError('可用框架缺少版本信息。')
        return output
    if not isinstance(value.get('case'), str) or value.get('case') not in EXPECTED or value.get('requested_device') not in ('cpu', 'gpu'):
        raise ValueError('实验类型或计算设备无效。')
    output['case'] = value['case']
    output['requested_device'] = value['requested_device']
    if output['error_code'] == 'gpu_unavailable' and (
        output['requested_device'] != 'gpu' or output['gpu_count'] != 0
        or output['status'] != 'failed' or output['stage'] != 'device'
    ):
        raise ValueError('GPU 不可用记录与请求设备或检测状态不一致。')
    code = value.get('code', '')
    if not isinstance(code, str) or not code.strip() or len(code) > 20000:
        raise ValueError('执行报告缺少示例源码，或源码超过 20000 字符。')
    output['code'] = code
    output['code_sha256'] = digest(code)
    output['verified'] = False
    output['result'] = None
    output['shape'] = value.get('shape', [])
    if not isinstance(output['shape'], list) or len(output['shape']) > 8 or not all(
        isinstance(size, int) and not isinstance(size, bool) and size >= 0 for size in output['shape']
    ):
        raise ValueError('张量形状应为非负整数数组。')
    output['dtype'] = str(value.get('dtype', ''))[:200]
    elapsed = value.get('elapsed_ms', 0)
    if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed) or elapsed < 0:
        raise ValueError('执行耗时无效。')
    output['elapsed_ms'] = elapsed
    if output['status'] == 'executed':
        result = value.get('result')
        expected = EXPECTED[output['case']]
        if not isinstance(result, list) or len(result) > 20:
            raise ValueError('结果应为二维数值数组。')
        for row in result:
            if not isinstance(row, list) or len(row) > 20 or not all(
                isinstance(number, (int, float)) and not isinstance(number, bool) and math.isfinite(number)
                for number in row
            ):
                raise ValueError('结果数组应仅包含有限数值。')
        output['result'] = result
        same_shape = len(result) == len(expected) and all(len(a) == len(b) for a, b in zip(result, expected))
        difference = max((abs(a - b) for row, target in zip(result, expected)
                          for a, b in zip(row, target)), default=0) if same_shape else None
        output['max_error'] = difference
        device = output['actual_device'].lower()
        actual_gpu = 'gpu' in device or 'cuda' in device
        device_matches = actual_gpu if output['requested_device'] == 'gpu' else 'cpu' in device
        expected_shape = [len(expected), len(expected[0])]
        output['verified'] = same_shape and difference <= 1e-5 and device_matches and output['shape'] == expected_shape
    return output


def execute(data, session, framework, case=None, device='cpu', code=None):
    environment = environments()[framework]
    run_id = uuid.uuid4().hex
    directory = data / session / 'task02' / 'runs' / run_id
    directory.mkdir(parents=True, exist_ok=True)
    output_path = directory / 'result.json'
    command = [environment['python'], '-u', str(ROOT / 'framework_runner.py'),
               '--framework', framework, '--output', str(output_path.resolve())]
    if case:
        source = directory / 'student.py'
        source.write_text(code, encoding='utf-8')
        command.extend(['--case', case, '--device', device, '--code', str(source.resolve())])
    else:
        command.append('--probe')
    fallback = {'schema_version': 1, 'kind': 'execution' if case else 'environment',
                'framework': framework, 'case': case or 'tensor', 'requested_device': device,
                'collected_at': now(), 'executable': environment['python'], 'status': 'failed',
                'stage': 'process', 'error_code': 'process_failed', 'error': '', 'code': code or ''}
    captured = []
    output_limit = threading.Event()
    runtime_environment = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
    if os.name == 'nt':
        runtime_profile = directory / 'runtime-profile'
        runtime_profile.mkdir(exist_ok=True)
        runtime_environment['USERPROFILE'] = str(runtime_profile.resolve())
    try:
        if environment['error']:
            raise OSError(environment['error'])
        process = subprocess.Popen(command, cwd=str(directory.resolve()), stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, env=runtime_environment)

        def read_output():
            length = 0
            for chunk in iter(lambda: process.stdout.read(1024), b''):
                length += len(chunk)
                if length <= 65536:
                    captured.append(chunk)
                else:
                    output_limit.set()
                    process.kill()
                    break

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        try:
            process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
            fallback.update(status='timeout', error_code='timeout', error='运行超过 60 秒，已结束本次进程。')
        reader.join(timeout=5)
        process.stdout.close()
        if output_limit.is_set():
            fallback.update(error_code='output_limit', error='运行输出超过 64 KB，请减少循环打印。')
        if output_path.is_file() and process.returncode == 0 and not output_limit.is_set():
            record = normalize_record(json.loads(output_path.read_text(encoding='utf-8')))
        else:
            if not fallback['error']:
                fallback['error'] = '运行进程未生成有效结果，返回码 ' + str(process.returncode)
            record = normalize_record(fallback)
    except (OSError, ValueError) as error:
        fallback['error'] = str(error)
        record = normalize_record(fallback)
    record.update(id=run_id, source='local', received_at=now(),
                  log=b''.join(captured).decode('utf-8', errors='replace')[-16000:])
    return record


def accept_record(state, record):
    if record['kind'] == 'environment':
        state['probes'][record['framework']] = record
    else:
        state['runs'].append(record)
        state['runs'] = state['runs'][-40:]
        key = record['framework'] + '.' + record['case']
        if record['source'] == 'imported':
            state['codes'][key] = record['code']
    state['revision'] += 1


def handle_get(handler, route, data):
    session = handler.session()
    if route == '/api/task02/state':
        with LOCK:
            handler.respond(public(load(data, session)))
    elif route == '/api/task02/export':
        with LOCK:
            handler.respond({'course': '人工智能边缘设备应用', 'task': '智能边缘设备计算框架应用',
                             'exported_at': now(), **public(load(data, session))}, filename='task02_report.json')
    elif route.startswith('/api/task02/submissions/'):
        identifier = route.rsplit('/', 1)[-1]
        if len(identifier) != 32 or any(character not in '0123456789abcdef' for character in identifier):
            raise ValueError('报告编号无效。')
        path = data / session / 'task02' / 'submissions' / (identifier + '.json')
        if not path.is_file():
            return handler.respond({'error': '未找到该报告。'}, 404)
        handler.respond(path.read_bytes(), filename='task02_submission.json')
    else:
        handler.respond({'error': '页面不存在。'}, 404)


def handle_post(handler, route, body, data):
    session = handler.session()
    record = None
    if route in ('/api/task02/probe', '/api/task02/execute'):
        framework = body.get('framework')
        if not isinstance(framework, str) or framework not in FRAMEWORKS:
            raise ValueError('请选择有效框架。')
        if route.endswith('/probe'):
            record = execute(data, session, framework)
        else:
            case, device, code = body.get('case'), body.get('device'), body.get('code')
            if not isinstance(case, str) or case not in EXPECTED or device not in ('cpu', 'gpu'):
                raise ValueError('实验类型或计算设备无效。')
            if not isinstance(code, str) or not code.strip() or len(code) > 20000:
                raise ValueError('请输入不超过 20000 字符的 Python 代码。')
            with LOCK:
                state = load(data, session)
                key = framework + '.' + case
                if state['codes'].get(key) != code:
                    state['codes'][key] = code
                    state['revision'] += 1
                    save(data, session, state)
            record = execute(data, session, framework, case, device, code)
    elif route == '/api/task02/import':
        record = normalize_record(body.get('report'))
        record.update(id=uuid.uuid4().hex, source='imported', received_at=now(), log='')
    with LOCK:
        state = load(data, session)
        if record:
            accept_record(state, record)
        elif route == '/api/task02/state':
            choices = {'selected_framework': tuple(FRAMEWORKS), 'selected_case': tuple(EXPECTED),
                       'selected_device': ('cpu', 'gpu'), 'active_step': range(6)}
            for key, options in choices.items():
                if key in body:
                    if body[key] not in options or isinstance(body[key], bool) or (
                        key == 'active_step' and not isinstance(body[key], int)
                    ):
                        raise ValueError('所选环境、步骤或实验类型无效。')
                    state[key] = body[key]
            if body.get('intro_confirmed') is True and not state['intro_confirmed']:
                state['intro_confirmed'] = True
                state['revision'] += 1
            for section in ('profile', 'notes', 'codes'):
                if section not in body:
                    continue
                if not isinstance(body[section], dict):
                    raise ValueError('表单格式不正确。')
                for key, value in body[section].items():
                    valid = key in state[section]
                    if section == 'codes':
                        valid = key in [framework + '.' + case for framework in FRAMEWORKS for case in EXPECTED]
                    if not valid or not isinstance(value, str) or len(value) > 20000:
                        raise ValueError('表单字段或代码内容无效。')
                    if state[section].get(key) != value:
                        state[section][key] = value
                        state['revision'] += 1
        elif route == '/api/task02/submit':
            status = progress(state)
            if not status['ready_to_submit']:
                return handler.respond({'error': '请完成前五步并填写姓名、学号和全部实验记录。'}, 400)
            if not status['submitted']:
                item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(item)
                write_json(data / session / 'task02' / 'submissions' / (item['id'] + '.json'),
                           {'task': '智能边缘设备计算框架应用', 'submitted_at': item['time'], **public(state)})
        else:
            return handler.respond({'error': '操作不存在。'}, 404)
        save(data, session, state)
        handler.respond(public(state))
