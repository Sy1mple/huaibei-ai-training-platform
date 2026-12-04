"""Model-backed sorting rules, calibration, deduplication and software feedback."""
import base64
import csv
import hashlib
import io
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
CLASSES = {'circle': '圆形', 'square': '方形', 'triangle': '三角形'}
JOBS = set()


def folder(data, session):
    return data / session / 'task05'


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def load(data, session):
    path = folder(data, session) / 'state.json'
    if path.is_file():
        state = json.loads(path.read_text(encoding='utf-8'))
        changed = False
        for job in state['jobs']:
            if job['status'] == 'running' and job['id'] not in JOBS:
                job.update(status='failed', error='服务重启，识别已中断，请重新运行。', finished_at=now())
                changed = True
        if changed:
            state['revision'] += 1
            save(data, session, state)
        return state
    profile = {'name': '', 'student_id': '', 'group': ''}
    for suffix in ('task04/state.json', 'task03/state.json', 'task02/state.json', 'state.json'):
        previous = data / session / suffix
        if previous.is_file():
            profile.update(json.loads(previous.read_text(encoding='utf-8')).get('profile', {}))
            break
    return {'schema_version': 1, 'revision': 0, 'active_step': 0, 'intro_confirmed': False,
            'model_id': None, 'rules_confirmed': None, 'locked_config': None,
            'config': {'threshold': .9, 'mapping': {'circle': 'A号料箱', 'square': 'B号料箱', 'triangle': 'C号料箱'},
                       'review_bin': '人工复核区'},
            'jobs': [], 'records': [], 'simulation_events': [], 'profile': profile,
            'notes': {'mapping': '', 'calibration': '', 'results': '', 'exceptions': ''},
            'submissions': [], 'updated_at': now()}


def save(data, session, state):
    state['updated_at'] = now()
    write_json(folder(data, session) / 'state.json', state)


def find(state, identifier):
    return next((job for job in state['jobs'] if job['id'] == identifier), None)


def rule_signature(state):
    return signature({'model_id': state['model_id'], 'config': state['config']})


def latest(state, role):
    return next((job for job in reversed(state['jobs']) if job['status'] == 'completed'
                 and job['action'] == 'batch' and job['role'] == role and job['model_id'] == state['model_id']
                 and (role != 'test' or state['locked_config'] and job['config_id'] == state['locked_config']['id'])), None)


def decision(item, config):
    reasons = []
    if item['score'] < config['threshold']:
        reasons.append('类别得分低于阈值')
    if item['margin'] < .15:
        reasons.append('前两类得分差小于0.15')
    if not .03 <= item['foreground_ratio'] <= .85:
        reasons.append('前景比例超出0.03–0.85')
    if item['components'] != 1:
        reasons.append('前景目标数量不是1')
    return {'decision': 'review' if reasons else 'auto', 'reasons': reasons,
            'target_bin': config['review_bin'] if reasons else config['mapping'][item['label']]}


def metrics(rows):
    total = len(rows)
    automatic = [row for row in rows if row['decision'] == 'auto']
    labeled = [row for row in automatic if row.get('actual') is not None]
    correct = sum(row['label'] == row['actual'] for row in labeled)
    done = sum(row['execution']['status'] in ('simulated', 'reviewed') for row in rows)
    return {'total': total, 'auto_count': len(automatic), 'review_count': total - len(automatic),
            'auto_coverage': len(automatic) / total if total else None,
            'auto_accuracy': correct / len(labeled) if labeled else None,
            'auto_correct': correct, 'auto_labeled_count': len(labeled),
            'review_ratio': (total - len(automatic)) / total if total else None,
            'completed_count': done, 'software_completion': done / total if total else None}


def current_rows(state):
    batch = latest(state, 'test')
    return [row for row in state['records'] if batch and row['job_id'] == batch['id']]


def calibration(state):
    batch = latest(state, 'validation')
    if not batch:
        return []
    values = sorted({.5, .7, .9, .95, state['config']['threshold']})
    output = []
    for threshold in values:
        config = {**state['config'], 'threshold': threshold}
        rows = [{**item, **decision(item, config), 'execution': {'status': 'pending'}} for item in batch['result']['items']]
        output.append({'threshold': threshold, **metrics(rows)})
    return output


def progress(state):
    rows = current_rows(state)
    steps = [bool(state['intro_confirmed'] and state['model_id']),
             bool(state['model_id'] and state['rules_confirmed'] == rule_signature(state)),
             bool(state['locked_config']), bool(rows),
             bool(rows and all(row['execution']['status'] in ('simulated', 'reviewed') for row in rows))]
    running = any(job['status'] == 'running' for job in state['jobs'])
    ready = all(steps) and not running and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    ready = ready and all(value.strip() for value in state['notes'].values())
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    return {'steps': steps + [submitted], 'ready_to_submit': bool(ready), 'submitted': submitted, 'running': running}


def available_models(data, session):
    output = []
    for task in ('task03', 'task04'):
        path = data / session / task / 'state.json'
        if not path.is_file():
            continue
        previous = json.loads(path.read_text(encoding='utf-8'))
        identifier = previous.get('model_id')
        job = next((j for j in previous.get('jobs', []) if j['id'] == identifier and j['status'] == 'completed'), None)
        if job and (path.parent / 'jobs' / identifier / 'model.pdparams').is_file():
            output.append({'task': task, 'id': identifier, 'sha256': job['result']['model_sha256'],
                           'history': job['result'].get('history', [])})
    return output


def public(data, session, state):
    rows = current_rows(state)
    return {**state, 'progress': progress(state), 'classes': CLASSES, 'available_models': available_models(data, session),
            'current': {'model': find(state, state['model_id']), 'validation': latest(state, 'validation'), 'test': latest(state, 'test')},
            'current_records': rows, 'metrics': metrics(rows), 'calibration': calibration(state)}


def validate_config(value):
    if not isinstance(value, dict):
        raise ValueError('分拣配置应为对象。')
    threshold = value.get('threshold')
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or not .5 <= threshold <= .999:
        raise ValueError('类别得分阈值应为0.5–0.999。')
    mapping = value.get('mapping')
    if not isinstance(mapping, dict) or set(mapping) != set(CLASSES):
        raise ValueError('三个类别需分别配置料箱。')
    names = [*mapping.values(), value.get('review_bin')]
    if any(not isinstance(name, str) or not name.strip() or len(name) > 30 for name in names):
        raise ValueError('料箱和复核区名称应为1–30个字符。')
    names = [name.strip() for name in names]
    if len(set(names)) != 4:
        raise ValueError('三个料箱和人工复核区请使用不同名称。')
    return {'threshold': float(threshold), 'mapping': dict(zip(CLASSES, names[:3])), 'review_bin': names[3]}


def start(data, session, action, body):
    with LOCK:
        state = load(data, session)
        if progress(state)['running']:
            raise ValueError('当前识别作业正在运行，请等待完成。')
        options = {}
        role = body.get('role', 'validation')
        product_id, input_sha = None, None
        if action == 'prepare':
            source = body.get('source', 'demo')
            if source not in ('demo', 'task03', 'task04'):
                raise ValueError('模型来源无效。')
            if source != 'demo':
                model = next((item for item in available_models(data, session) if item['task'] == source), None)
                if not model:
                    raise ValueError('当前会话没有该实验的已准备模型。')
                options.update(model_path=str(data / session / source / 'jobs' / model['id'] / 'model.pdparams'),
                               history=model['history'])
            options['source'] = source
        else:
            if not state['model_id']:
                raise ValueError('请先准备分类模型。')
            options['model_path'] = str(folder(data, session) / 'jobs' / state['model_id'] / 'model.pdparams')
        if action == 'batch':
            if role not in ('validation', 'test'):
                raise ValueError('请选择验证批次或独立测试批次。')
            if role == 'test' and not state['locked_config']:
                raise ValueError('请先在验证批次上校准并锁定规则，再运行独立测试。')
            options.update(role=role, seed=1701 if role == 'validation' else 2903)
        if action == 'single':
            if not state['locked_config']:
                raise ValueError('请先锁定当前分拣规则。')
            product_id = body.get('product_id')
            if not isinstance(product_id, str) or not re.fullmatch(r'[\w-]{1,40}', product_id):
                raise ValueError('产品编号使用1–40个字母、数字、汉字、下划线或短横线。')
            value = body.get('file')
            if not isinstance(value, str) or not re.match(r'^data:image/(png|jpeg);base64,', value) or len(value) > 1_334_000:
                raise ValueError('请选择1MB以内的PNG或JPEG图片。')
            try:
                raw = base64.b64decode(value.split(',', 1)[1], validate=True)
            except ValueError:
                raise ValueError('图片编码无效。')
            if len(raw) > 1_000_000:
                raise ValueError('图片不得超过1MB。')
            input_sha = hashlib.sha256(raw).hexdigest()
            existing = next((row for row in state['records'] if row['product_id'] == product_id), None)
            if existing:
                if existing.get('upload_sha256') == input_sha and existing['config_id'] == state['locked_config']['id']:
                    return {**public(data, session, state), 'notice': '该产品编号已有记录，已复用原结果，没有重复识别或分拣。'}
                raise ValueError('产品编号已被其他输入或规则使用，请核对原记录或使用新的产品编号。')
            options['file'] = value
        identifier = uuid.uuid4().hex
        directory = folder(data, session) / 'jobs' / identifier
        directory.mkdir(parents=True)
        for name in ('sorting_runner.py', 'algorithm_runner.py'):
            shutil.copyfile(ROOT / name, directory / name)
        write_json(directory / 'request.json', options)
        job = {'id': identifier, 'action': action, 'role': role if action == 'batch' else None,
               'model_id': state['model_id'], 'config_id': (state['locked_config'] or {}).get('id'),
               'config': dict(state['config']), 'product_id': product_id, 'upload_sha256': input_sha,
               'status': 'running', 'started_at': now(), 'result': None, 'error': '', 'log': '',
               'source_sha256': {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                                 for name in ('sorting_runner.py', 'algorithm_runner.py')}}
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
        result, error, log = execute(env['python'], [str(directory / 'sorting_runner.py'), job['action'], '--request', str(directory / 'request.json')], directory)
    except Exception as failure:
        error = str(failure)
    finally:
        (directory / 'request.json').unlink(missing_ok=True)
        with LOCK:
            state = load(data, session)
            job = find(state, identifier)
            job.update(status='failed' if error else 'completed', result=result, error=error, log=log, finished_at=now())
            if not error and job['action'] == 'prepare':
                state.update(model_id=identifier, rules_confirmed=None, locked_config=None)
            elif not error and (job['action'] == 'single' or job['role'] == 'test'):
                for item in result['items']:
                    row = {**item, **decision(item, job['config']), 'id': uuid.uuid4().hex,
                           'product_id': job['product_id'] or 'TEST-' + identifier + '-' + str(item['index']).zfill(3),
                           'upload_sha256': job['upload_sha256'], 'job_id': identifier, 'time': now(),
                           'model_id': job['model_id'], 'model_sha256': result['model_sha256'],
                           'config_id': job['config_id'], 'config': job['config'], 'source': result['source'],
                           'execution': {'status': 'pending', 'mode': 'software_only'}, 'audit': []}
                    state['records'].append(row)
            state['revision'] += 1
            save(data, session, state)
            JOBS.discard(identifier)


def snapshot(data, session, state):
    return {'task': '产品智能分拣系统搭建', 'course': '人工智能边缘设备应用', 'exported_at': now(),
            'verification_scope': '软件分拣与人工复核记录；执行机构、到位反馈及Jetson性能未连接验证。教学产品为固定浅色背景下的几何图形。',
            **public(data, session, state)}


def handle_get(handler, route, data):
    session = handler.session()
    with LOCK:
        state = load(data, session)
        if route == '/api/task05/state':
            return handler.respond(public(data, session, state))
        if route == '/api/task05/export':
            return handler.respond(snapshot(data, session, state), filename='task05_report.json')
        if route == '/api/task05/records.csv':
            output = io.StringIO(newline='')
            writer = csv.writer(output)
            keys = ['product_id', 'job_id', 'config_id', 'model_sha256', 'actual', 'label', 'score', 'decision', 'target_bin', 'status', 'mode', 'actual_bin']
            writer.writerow(keys)
            for row in state['records']:
                flat = {**row, **row['execution']}
                cells = [str(flat.get(key, '') if flat.get(key) is not None else '') for key in keys]
                writer.writerow(["'" + cell if cell.startswith(('=', '+', '-', '@')) else cell for cell in cells])
            return handler.respond('\ufeff' + output.getvalue(), content_type='text/csv; charset=utf-8', filename='task05_sorting_records.csv')
        match = re.fullmatch(r'/api/task05/submissions/([0-9a-f]{32})', route)
        if match:
            path = folder(data, session) / 'submissions' / (match[1] + '.json')
            if path.is_file():
                return handler.respond(path.read_bytes(), filename='task05_submission.json')
        match = re.fullmatch(r'/api/task05/assets/([0-9a-f]{32})/([a-zA-Z0-9_.-]+)', route)
        if match:
            job = find(state, match[1])
            if job and job['status'] == 'completed' and match[2] in job['result'].get('assets', []):
                path = folder(data, session) / 'jobs' / match[1] / match[2]
                if path.is_file():
                    png = path.suffix == '.png'
                    return handler.respond(path.read_bytes(), content_type='image/png' if png else 'application/octet-stream',
                                           filename=None if png else path.name)
        return handler.respond({'error': '未找到当前会话的记录或文件。'}, 404)


def handle_post(handler, route, body, data):
    session = handler.session()
    action = route.rsplit('/', 1)[-1]
    if route == '/api/task05/' + action and action in ('prepare', 'batch', 'single'):
        result = start(data, session, action, body)
        return handler.respond(result, 200 if result.get('notice') else 202)
    with LOCK:
        state = load(data, session)
        if route == '/api/task05/state':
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
                    raise ValueError('表单数据应为对象。')
                for key, value in body[section].items():
                    if key not in state[section] or not isinstance(value, str) or len(value) > 10000:
                        raise ValueError('表单字段无效或内容过长。')
                    if state[section][key] != value:
                        state[section][key] = value
                        state['revision'] += 1
        elif route == '/api/task05/config':
            if progress(state)['running']:
                raise ValueError('请等待当前识别结束后修改规则。')
            config = validate_config(body.get('config'))
            if config != state['config']:
                state.update(config=config, locked_config=None)
                state['revision'] += 1
            state['rules_confirmed'] = rule_signature(state)
        elif route == '/api/task05/lock':
            if progress(state)['running'] or not latest(state, 'validation') or state['rules_confirmed'] != rule_signature(state):
                raise ValueError('请先保存规则并完成当前模型的验证批次。')
            if not state['locked_config']:
                state['locked_config'] = {'id': uuid.uuid4().hex, 'time': now(), 'config': state['config'],
                                          'model_id': state['model_id'], 'validation_id': latest(state, 'validation')['id']}
                state['revision'] += 1
        elif route == '/api/task05/simulate':
            if body.get('record_id'):
                candidates = [row for row in state['records'] if row['id'] == body['record_id']
                              and state['locked_config'] and row['config_id'] == state['locked_config']['id']
                              and row['decision'] == 'auto']
            else:
                candidates = [row for row in current_rows(state) if row['decision'] == 'auto']
            if not candidates:
                raise ValueError('当前测试批次没有可自动处理的产品。')
            processed = 0
            for row in candidates:
                if row['execution']['status'] == 'pending':
                    row['execution'] = {'status': 'simulated', 'mode': 'software_simulation', 'actual_bin': row['target_bin'], 'time': now()}
                    row['audit'].append({'action': 'simulate', 'time': now()})
                    processed += 1
            state['simulation_events'].append({'time': now(), 'batch_id': candidates[0]['job_id'],
                                               'new_actions': processed, 'skipped_duplicates': len(candidates) - processed})
            state['revision'] += 1
        elif route == '/api/task05/review':
            row = next((item for item in state['records'] if item['id'] == body.get('record_id')), None)
            label = body.get('label')
            if not row or row['decision'] != 'review' or label not in (*CLASSES, 'unknown'):
                raise ValueError('请选择当前会话中待复核产品及有效的复核类别。')
            destination = '未知产品拒收' if label == 'unknown' else row['config']['mapping'][label]
            execution = {'status': 'reviewed', 'mode': 'manual_review', 'reviewed_label': label, 'actual_bin': destination}
            if any(row['execution'].get(key) != value for key, value in execution.items()):
                row['execution'] = {**execution, 'time': now()}
                row['audit'].append({'action': 'manual_review', 'label': label, 'time': now()})
                state['revision'] += 1
        elif route == '/api/task05/submit':
            status = progress(state)
            if not status['ready_to_submit']:
                raise ValueError('请完成前五步和当前测试批次的软件执行/复核，填写姓名、学号及四项报告记录。')
            if not status['submitted']:
                item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(item)
                write_json(folder(data, session) / 'submissions' / (item['id'] + '.json'), snapshot(data, session, state))
        else:
            return handler.respond({'error': '操作不存在。'}, 404)
        save(data, session, state)
        return handler.respond(public(data, session, state))
