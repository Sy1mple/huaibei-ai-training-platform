"""Versioned reference inspection, calibration, held-out evaluation and reports."""
import csv
import hashlib
import io
import json
import math
import re
import shutil
import threading
import uuid
from pathlib import Path

from local_jobs import execute
from storage import LOCK, now, write_json
from task02 import environments


ROOT = Path(__file__).resolve().parent
API = '/api/task06/'
ACTIONS = ('reference', 'model', 'baseline', 'stress', 'test', 'sample')
JOBS = set()


def load(root):
    path = root / 'state.json'
    if path.is_file():
        state = json.loads(path.read_text(encoding='utf-8'))
        for job in state['jobs']:
            if job['status'] == 'running' and job['id'] not in JOBS:
                job.update(status='failed', error='服务重启，检测中断，请重新操作。', finished_at=now())
                state['revision'] += 1
                save(root, state)
        return state
    profile = {'name': '', 'student_id': '', 'group': ''}
    for task in ('task05', 'task04', 'task03', 'task02', ''):
        previous = root.parent / task / 'state.json'
        if previous.is_file():
            profile.update(json.loads(previous.read_text(encoding='utf-8')).get('profile', {}))
            break
    return {'schema_version': 1, 'revision': 0, 'active_step': 0, 'profile': profile,
            'config': {'pixel_delta': 28, 'area_percent': .2, 'roi': None},
            'reference_id': None, 'model_id': None, 'locked': None, 'jobs': [], 'submissions': [],
            'notes': {'setup': '', 'calibration': '', 'localization': '', 'evaluation': ''},
            'updated_at': now()}


def save(root, state):
    state['updated_at'] = now()
    write_json(root / 'state.json', state)


def find(state, identifier):
    return next((job for job in state['jobs'] if job['id'] == identifier), None)


def completed(state, action, *, same_setup=False):
    return [job for job in state['jobs'] if job['action'] == action and job['status'] == 'completed'
            and (not same_setup or (job['reference_id'] == state['reference_id'] and job['config'] == state['config']))]


def status(state):
    reference = find(state, state['reference_id'])
    model = find(state, state['model_id'])
    baseline = completed(state, 'baseline', same_setup=True)
    stress = completed(state, 'stress', same_setup=True)
    locked_id = (state['locked'] or {}).get('id')
    trials = [job for job in completed(state, 'sample', same_setup=True) if job['phase'] == 'trial']
    trial_labels = {job['result']['rows'][0]['label'] for job in trials}
    if reference and reference['result']['source'] == 'upload':
        baseline_ok = 'OK' in trial_labels
        calibration_ok = {'OK', 'NG'} <= trial_labels
    else:
        baseline_ok = bool(baseline)
        calibration_ok = bool(stress)
    tests = [job for job in completed(state, 'test') if locked_id and job['lock_id'] == locked_id]
    uploads = [job for job in completed(state, 'sample') if locked_id and job['lock_id'] == locked_id and job['phase'] == 'test']
    measures = summarize(tests[-1:] or uploads)
    evaluated = measures.get('difference', {})
    steps = [bool(reference), baseline_ok, calibration_ok, bool(model),
             bool(locked_id and evaluated.get('positives') and evaluated.get('negatives'))]
    running = any(job['status'] == 'running' for job in state['jobs'])
    ready = all(steps) and not running and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    ready = ready and all(value.strip() for value in state['notes'].values())
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    return {'current': {'reference': reference, 'model': model, 'baseline': next(reversed(baseline), None),
                        'stress': next(reversed(stress), None), 'test': next(reversed(tests), None)},
            'trials': trials, 'uploads': uploads, 'demo_metrics': summarize(tests[-1:]),
            'upload_metrics': summarize(uploads),
            'progress': {'steps': steps + [submitted], 'can_lock': all(steps[:4]) and not running,
                         'ready_to_submit': bool(ready), 'submitted': submitted, 'running': running}}


def summarize(jobs):
    rows = [row for job in jobs for row in job['result']['rows']]
    output = {}
    for method in ('difference', 'segmentation'):
        available = [(row, row['methods'][method]) for row in rows if method in row['methods']]
        if not available:
            continue
        labeled = [(row, result) for row, result in available if row['label'] in ('OK', 'NG')]
        positives = sum(row['label'] == 'NG' for row, _ in labeled)
        negatives = len(labeled) - positives
        fp = sum(row['label'] == 'OK' and result['decision'] == 'NG' for row, result in labeled)
        fn = sum(row['label'] == 'NG' and result['decision'] == 'OK' for row, result in labeled)
        ious = [result['iou'] for row, result in available if row['label'] == 'NG' and result['iou'] is not None]
        output[method] = {'total': len(available), 'labeled': len(labeled), 'positives': positives, 'negatives': negatives,
                          'fp': fp, 'fn': fn, 'tp': positives - fn, 'tn': negatives - fp,
                          'fpr': fp / negatives if negatives else None, 'fnr': fn / positives if positives else None,
                          'mean_iou': sum(ious) / len(ious) if ious else None, 'iou_count': len(ious)}
    return output


def public(state):
    return {**state, **status(state)}


def number(value, low, high):
    return type(value) in (int, float) and low <= value <= high and math.isfinite(value)


def config_from(body):
    if not isinstance(body, dict):
        raise ValueError('检测设置应为对象。')
    pixel, area, roi = (body.get(key) for key in ('pixel_delta', 'area_percent', 'roi'))
    if type(pixel) is not int or not 1 <= pixel <= 255 or not number(area, .01, 100):
        raise ValueError('像素差阈值须为 1–255 的整数，面积阈值须在 0.01%–100% 之间。')
    if roi is not None:
        if (not isinstance(roi, list) or len(roi) != 4 or
                any(type(value) is not int or not 0 <= value <= 100 for value in roi) or
                roi[0] >= roi[2] or roi[1] >= roi[3]):
            raise ValueError('ROI 需填写 0–100 的整数百分比，左边界小于右边界，上边界小于下边界。')
    return {'pixel_delta': pixel, 'area_percent': float(area), 'roi': roi}


def image_input(value, png_only=False):
    pattern = r'^data:image/png;base64,' if png_only else r'^data:image/(?:png|jpeg);base64,'
    if not isinstance(value, str) or len(value) > 933_400 or not re.match(pattern, value):
        raise ValueError('请选择符合格式且在 700 KB 内的图像。')
    return value


def start(root, state, action, body):
    info = status(state)
    if info['progress']['running']:
        raise ValueError('当前检测正在运行，请等待结果。')
    options = {}
    phase = None
    lock_id = None
    if action == 'reference':
        source = body.get('source')
        if source not in ('demo', 'upload'):
            raise ValueError('请选择教学参考或上传参考。')
        options['source'] = source
        if source == 'upload':
            options['file'] = image_input(body.get('file'))
    elif action != 'model':
        reference = info['current']['reference']
        if not reference:
            raise ValueError('请先准备合格参考图。')
        origin = reference['result']['source']
        if action != 'sample' and origin != 'demo':
            raise ValueError('当前为上传参考图，请使用同工位产品图进行检测。')
        options.update(reference_path=str(root / 'jobs' / reference['id'] / 'reference.png'),
                       reference_source=origin, config=state['config'])
        if state['model_id']:
            options['model_path'] = str(root / 'jobs' / state['model_id'] / 'pixel_model.json')
        if action == 'sample':
            phase = body.get('phase', 'trial')
            label, sample_id = body.get('label', 'unknown'), body.get('sample_id', '')
            if phase not in ('trial', 'test') or label not in ('OK', 'NG', 'unknown'):
                raise ValueError('样本用途或人工标签无效。')
            if not isinstance(sample_id, str) or not re.fullmatch(r'[\w-]{1,40}', sample_id):
                raise ValueError('样本编号为 1–40 个字母、数字、汉字、下划线或短横线。')
            options.update(file=image_input(body.get('file')), label=label, sample_id=sample_id)
            if body.get('mask') is not None:
                options['mask'] = image_input(body['mask'], png_only=True)
        if action == 'test' or phase == 'test':
            if not state['locked']:
                raise ValueError('请先锁定检测参数，再运行独立评估。')
            lock_id = state['locked']['id']
            if action == 'test' and info['current']['test']:
                return {**public(state), 'notice': '当前锁定版本已有教学评估结果。'}
    identifier = uuid.uuid4().hex
    directory = root / 'jobs' / identifier
    directory.mkdir(parents=True)
    runner = directory / 'quality_runner.py'
    shutil.copyfile(ROOT / runner.name, runner)
    write_json(directory / 'request.json', options)
    job = {'id': identifier, 'action': action, 'phase': phase, 'status': 'running', 'started_at': now(),
           'reference_id': state['reference_id'], 'model_id': state['model_id'], 'lock_id': lock_id,
           'config': state['config'], 'sample_id': options.get('sample_id'),
           'source_sha256': hashlib.sha256(runner.read_bytes()).hexdigest(), 'result': None, 'error': '', 'log': ''}
    state['jobs'].append(job)
    state['revision'] += 1
    JOBS.add(identifier)
    save(root, state)
    threading.Thread(target=run_job, args=(root, identifier), daemon=True).start()
    return public(state)


def sample_conflict(state, job, result):
    candidate = result['rows'][0]
    if job['reference_id'] and candidate['image_sha256'] == find(state, job['reference_id'])['result']['sha256']:
        return '待测图与参考图完全相同，请使用独立的待测图。'
    for previous in completed(state, 'sample'):
        if previous['reference_id'] != job['reference_id']:
            continue
        old = previous['result']['rows'][0]
        if previous['phase'] != job['phase'] and old['image_sha256'] == candidate['image_sha256']:
            return '同一张图不能同时用于调试和独立评估。'
        if job['phase'] == 'test' and previous['lock_id'] == job['lock_id']:
            if previous['sample_id'] == job['sample_id'] or old['image_sha256'] == candidate['image_sha256']:
                return '当前评估已有同编号或同图的记录，请使用另一件样本。'
    return ''


def run_job(root, identifier):
    directory = root / 'jobs' / identifier
    result, error, log = None, '', ''
    try:
        with LOCK:
            job = find(load(root), identifier)
        env = environments()['paddle']
        if env['error']:
            raise ValueError(env['error'])
        result, error, log = execute(env['python'], [str(directory / 'quality_runner.py'), job['action'],
                                                     '--request', str(directory / 'request.json')], directory)
    except Exception as failure:
        error = str(failure)
    finally:
        (directory / 'request.json').unlink(missing_ok=True)
        with LOCK:
            state = load(root)
            job = find(state, identifier)
            if not error and job['action'] == 'sample':
                error = sample_conflict(state, job, result)
            job.update(status='failed' if error else 'completed', result=None if error else result,
                       error=error, log=log, finished_at=now())
            if not error and job['action'] in ('reference', 'model'):
                state[job['action'] + '_id'] = identifier
                state['locked'] = None
            state['revision'] += 1
            save(root, state)
            JOBS.discard(identifier)


def snapshot(state):
    return {'task': '产品质量检测系统搭建', 'course': '人工智能边缘设备应用',
            'exported_at': now(), **public(state)}


def csv_report(state):
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['job_id', 'source', 'phase', 'sample', 'truth', 'method', 'decision', 'changed_pixels',
                     'roi_pixels', 'changed_ratio', 'iou', 'reference_id', 'model_id', 'lock_id',
                     'pixel_delta', 'area_percent', 'image_sha256'])
    for job in state['jobs']:
        if job['status'] != 'completed' or job['action'] not in ('baseline', 'stress', 'test', 'sample'):
            continue
        for row in job['result']['rows']:
            for method, result in row['methods'].items():
                writer.writerow([job['id'], 'upload' if job['action'] == 'sample' else 'demo',
                                 job['phase'] or job['action'], row['case'], row['label'], method,
                                 result['decision'], result['changed_pixels'], result['roi_pixels'],
                                 result['changed_ratio'], result['iou'], job['reference_id'], job['model_id'],
                                 job['lock_id'], job['config']['pixel_delta'], job['config']['area_percent'], row['image_sha256']])
    return '\ufeff' + output.getvalue()


def handle_get(handler, route, data):
    root = data / handler.session() / 'task06'
    with LOCK:
        state = load(root)
        if route == API + 'state':
            return handler.respond(public(state))
        if route == API + 'export':
            return handler.respond(snapshot(state), filename='task06_report.json')
        if route == API + 'records.csv':
            return handler.respond(csv_report(state), content_type='text/csv; charset=utf-8', filename='task06_inspection.csv')
        match = re.fullmatch(API + r'submissions/([0-9a-f]{32})', route)
        if match:
            path = root / 'submissions' / (match[1] + '.json')
            if path.is_file():
                return handler.respond(path.read_bytes(), filename='task06_submission.json')
        match = re.fullmatch(API + r'assets/([0-9a-f]{32})/([\w.-]+)', route)
        if match:
            job = find(state, match[1])
            if job and job['status'] == 'completed' and match[2] in job['result']['assets']:
                path = root / 'jobs' / job['id'] / match[2]
                if path.is_file():
                    if path.suffix == '.png':
                        return handler.respond(path.read_bytes(), content_type='image/png')
                    return handler.respond(path.read_bytes(), filename=path.name)
    return handler.respond({'error': '未找到当前会话的记录或文件。'}, 404)


def handle_post(handler, route, body, data):
    root = data / handler.session() / 'task06'
    action = route[len(API):]
    with LOCK:
        state = load(root)
        if action in ACTIONS:
            response = start(root, state, action, body)
            return handler.respond(response, 200 if response.get('notice') else 202)
        if action == 'state':
            if 'active_step' in body:
                step = body['active_step']
                if type(step) is not int or not 0 <= step < 6:
                    raise ValueError('步骤编号无效。')
                state['active_step'] = step
            for section in ('profile', 'notes'):
                values = body.get(section, {})
                if not isinstance(values, dict):
                    raise ValueError('表单应为对象。')
                for key, value in values.items():
                    if key not in state[section] or not isinstance(value, str) or len(value) > 10000:
                        raise ValueError('表单字段无效或内容过长。')
                    if state[section][key] != value:
                        state[section][key] = value
                        state['revision'] += 1
        elif action == 'config':
            if status(state)['progress']['running']:
                raise ValueError('请等待检测结束再修改设置。')
            config = config_from(body.get('config'))
            if config != state['config']:
                state.update(config=config, locked=None)
                state['revision'] += 1
        elif action == 'lock':
            if not status(state)['progress']['can_lock']:
                raise ValueError('请用当前参数完成基线、校准并准备像素分割模型。')
            if not state['locked']:
                state['locked'] = {'id': uuid.uuid4().hex, 'time': now(), 'reference_id': state['reference_id'],
                                   'model_id': state['model_id'], 'config': state['config']}
                state['revision'] += 1
        elif action == 'submit':
            progress = status(state)['progress']
            if not progress['ready_to_submit']:
                raise ValueError('请完成各步与含合格、缺陷样本的独立评估，再填写报告。')
            if not progress['submitted']:
                item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(item)
                write_json(root / 'submissions' / (item['id'] + '.json'), snapshot(state))
        else:
            return handler.respond({'error': '操作不存在。'}, 404)
        save(root, state)
        return handler.respond(public(state))
