"""Restricted-area replay, evaluation evidence and reports."""
import csv
import hashlib
import io
import json
import re
import uuid

from safety_runner import annotations, config_for, evaluate, normalize, scene, validate_config
from storage import LOCK, now, write_json


API = '/api/task07/'
ID = r'[0-9a-f]{32}'


def load(root):
    path = root / 'state.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    profile = {'name': '', 'student_id': '', 'group': ''}
    for task in ('task06', 'task05', 'task04', 'task03', 'task02', ''):
        previous = root.parent / task / 'state.json'
        if previous.is_file():
            profile.update(json.loads(previous.read_text(encoding='utf-8')).get('profile', {}))
            break
    return {'schema_version': 1, 'revision': 0, 'active_step': 0, 'source_id': None, 'sources': [],
            'runs': [], 'submissions': [], 'profile': profile,
            'notes': {'zone': '', 'rule': '', 'evidence': '', 'evaluation': ''}, 'updated_at': now()}


def save(root, state):
    state['updated_at'] = now()
    write_json(root / 'state.json', state)


def find(rows, identifier):
    return next((item for item in rows if item['id'] == identifier), None)


def source_for(state):
    return find(state['sources'], state['source_id'])


def read_sequence(root, source):
    path = root / 'sources' / (source['id'] + '.json')
    return json.loads(path.read_text(encoding='utf-8'))


def current_run(state, source):
    if not source or not source['configured']:
        return None
    return next((run for run in reversed(state['runs']) if run['source_id'] == source['id']
                 and run['config'] == source['config'] and run['truth'] == source['truth']), None)


def public(state):
    source = source_for(state)
    run = current_run(state, source)
    steps = [bool(source), bool(source and source['configured']), bool(run),
             bool(run and (run['reviews'] or run['no_alert_note'])),
             bool(run and run['result']['metrics'] is not None)]
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    ready = all(steps) and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    ready = ready and all(value.strip() for value in state['notes'].values())
    history = [{**{key: value for key, value in run_item.items() if key != 'result'},
                'metrics': run_item['result']['metrics'], 'event_count': len(run_item['result']['events'])}
               for run_item in state['runs']]
    return {**state, 'runs': history, 'source': source, 'run': run,
            'progress': {'steps': steps + [submitted], 'submitted': submitted, 'ready_to_submit': bool(ready)}}


def add_source(root, state, sequence, kind, name):
    serialized = json.dumps(sequence, sort_keys=True, ensure_ascii=False, allow_nan=False).encode('utf-8')
    sha256 = hashlib.sha256(serialized).hexdigest()
    source = next((item for item in state['sources'] if item['sha256'] == sha256 and item['kind'] == kind), None)
    if not source:
        identifier = uuid.uuid4().hex
        source = {key: sequence[key] for key in ('camera_id', 'width', 'height', 'fps', 'time_basis', 'truth')}
        source.update(id=identifier, kind=kind, name=name, sha256=sha256, time=now(),
                      frame_count=len(sequence['frames']), config=config_for(sequence['width'], sequence['height']),
                      configured=False)
        write_json(root / 'sources' / (identifier + '.json'), sequence)
        state['sources'].append(source)
        state['revision'] += 1
    choose(state, source['id'])


def choose(state, identifier):
    if not find(state['sources'], identifier):
        raise ValueError('未找到当前会话的序列。')
    if state['source_id'] != identifier:
        state['source_id'] = identifier
        state['revision'] += 1


def report(state):
    return {'course': '人工智能边缘设备应用', 'task': '生产安全监控系统搭建', 'exported_at': now(),
            **public(state)}


def csv_export(state):
    out = io.StringIO(newline='')
    writer = csv.writer(out)
    writer.writerow(['run_id', 'source', 'camera_id', 'event_id', 'start_frame', 'trigger_frame', 'trigger_ms',
                     'rule_delay_ms', 'truth_delay_ms', 'people_at_trigger', 'close_frame', 'close_reason',
                     'match', 'review', 'review_note', 'review_time'])
    for run in state['runs']:
        source = find(state['sources'], run['source_id'])
        for event in run['result']['events']:
            review = run['reviews'].get(event['id'], {})
            values = [run['id'], source['kind'], source['camera_id'], event['id']]
            values.extend(event.get(key) for key in ('start_frame', 'trigger_frame', 'trigger_ms', 'rule_delay_ms',
                                                   'truth_delay_ms', 'people_at_trigger', 'close_frame', 'close_reason', 'match'))
            values.extend(review.get(key) for key in ('status', 'note', 'time'))
            writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')) else value
                             for value in values])
    return '\ufeff' + out.getvalue()


def handle_get(handler, route, data):
    root = data / handler.session() / 'task07'
    with LOCK:
        state = load(root)
        if route == API + 'state':
            return handler.respond(public(state))
        if route == API + 'export':
            return handler.respond(report(state), filename='task07_report.json')
        if route == API + 'events.csv':
            return handler.respond(csv_export(state), content_type='text/csv; charset=utf-8', filename='task07_events.csv')
        match = re.fullmatch(API + rf'sources/({ID})(/download)?', route)
        if match:
            source = find(state['sources'], match[1])
            if source:
                sequence = read_sequence(root, source)
                sequence['truth'] = source['truth']
                if match[2]:
                    sequence['origin'] = source['kind']
                    sequence['time_basis'] = source['time_basis']
                    return handler.respond(sequence, filename='task07_detections.json')
                return handler.respond(sequence)
        match = re.fullmatch(API + rf'runs/({ID})', route)
        if match:
            run = find(state['runs'], match[1])
            if run:
                return handler.respond(run)
        match = re.fullmatch(API + rf'submissions/({ID})', route)
        if match:
            path = root / 'submissions' / (match[1] + '.json')
            if path.is_file():
                return handler.respond(path.read_bytes(), filename='task07_submission.json')
    return handler.respond({'error': '未找到当前会话的数据。'}, 404)


def text_value(value, length):
    if not isinstance(value, str) or len(value) > length:
        raise ValueError('输入须为文本且长度在允许范围内。')
    return value.strip()


def update_draft(state, body):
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
            if key not in state[section]:
                raise ValueError('表单字段无效。')
            value = text_value(value, 10000)
            if value != state[section][key]:
                state[section][key] = value
                state['revision'] += 1


def inspect(root, state, source):
    if not source or not source['configured']:
        raise ValueError('请先保存当前序列的警戒区与告警规则。')
    if current_run(state, source):
        return
    sequence = read_sequence(root, source)
    result = evaluate(sequence, source['config'], source['truth'])
    state['runs'].append({'id': uuid.uuid4().hex, 'source_id': source['id'], 'camera_id': source['camera_id'],
                          'source_sha256': source['sha256'], 'source_kind': source['kind'], 'time': now(),
                          'config': source['config'], 'truth': source['truth'], 'result': result,
                          'reviews': {}, 'no_alert_note': ''})
    state['revision'] += 1


def review(state, source, body):
    run = current_run(state, source)
    if not run or body.get('run_id') != run['id']:
        raise ValueError('请先打开当前规则对应的告警记录。')
    note = text_value(body.get('note', ''), 1000)
    if not note:
        raise ValueError('请填写复核依据或处理说明。')
    identifier = body.get('event_id')
    if identifier is None and not run['result']['events']:
        if note != run['no_alert_note']:
            run['no_alert_note'] = note
            state['revision'] += 1
        return
    if not find(run['result']['events'], identifier):
        raise ValueError('告警编号无效。')
    verdict = body.get('status')
    if verdict not in ('confirmed', 'false_alarm', 'needs_followup'):
        raise ValueError('请选择复核结论。')
    previous = run['reviews'].get(identifier)
    if not previous or previous['status'] != verdict or previous['note'] != note:
        run['reviews'][identifier] = {'status': verdict, 'note': note, 'time': now()}
        state['revision'] += 1


def handle_post(handler, route, body, data):
    root = data / handler.session() / 'task07'
    action = route[len(API):]
    with LOCK:
        state = load(root)
        source = source_for(state)
        if action == 'state':
            update_draft(state, body)
        elif action == 'demo':
            scenario = body.get('scenario')
            sequence = scene(scenario)
            name = '基础连续入区' if scenario == 'basic' else '边界、短停与遮挡'
            add_source(root, state, sequence, scenario, name)
        elif action == 'import':
            sequence = normalize(body.get('sequence'), (body.get('width'), body.get('height')), body.get('fps'))
            name = text_value(body.get('name', '导入检测序列'), 100) or '导入检测序列'
            add_source(root, state, sequence, 'import', name)
        elif action == 'select':
            choose(state, body.get('source_id'))
        elif action in ('config', 'truth', 'run', 'review'):
            if not source or body.get('source_id') != source['id']:
                raise ValueError('当前序列已变更，请刷新后再操作。')
            if action == 'config':
                config = validate_config(body.get('config'), source['width'], source['height'])
                if config != source['config'] or not source['configured']:
                    source.update(config=config, configured=True)
                    state['revision'] += 1
            elif action == 'truth':
                if source['kind'] != 'import':
                    raise ValueError('教学标注已随序列固定。')
                truth = annotations(body.get('truth'), read_sequence(root, source)['frames'])
                if truth != source['truth']:
                    source['truth'] = truth
                    state['revision'] += 1
            elif action == 'run':
                inspect(root, state, source)
            elif action == 'review':
                review(state, source, body)
        elif action == 'submit':
            progress = public(state)['progress']
            if not progress['ready_to_submit']:
                raise ValueError('请完成当前序列的告警复核和标注评估，再填写实验报告。')
            if not progress['submitted']:
                entry = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(entry)
                write_json(root / 'submissions' / (entry['id'] + '.json'), report(state))
        else:
            return handler.respond({'error': '操作不存在。'}, 404)
        save(root, state)
        return handler.respond(public(state))
