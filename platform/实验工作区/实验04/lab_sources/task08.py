"""Product ticket practical: session reports and the SQLite ledger API."""
import csv
import io
import json
import re
import sqlite3
import uuid

from storage import LOCK, now, write_json
import ticket_runner as tickets


API = '/api/task08/'
DEMO_CODE = 'LAB-DEMO-0001'


def load(root):
    path = root / 'state.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    profile = {'name': '', 'student_id': '', 'group': ''}
    for task in ('task07', 'task06', 'task05', 'task04', 'task03', 'task02', ''):
        previous = root.parent / task / 'state.json'
        if previous.is_file():
            profile.update(json.loads(previous.read_text(encoding='utf-8')).get('profile', {}))
            break
    return {'revision': 0, 'active_step': 0, 'profile': profile,
            'notes': {'design': '', 'scan': '', 'states': '', 'concurrency': ''},
            'submissions': [], 'updated_at': now()}


def update(root, state):
    state['updated_at'] = now()
    write_json(root / 'state.json', state)


def public(state, ledger):
    totals, normal = ledger['totals'], ledger['ordinary']
    steps = [bool(totals.get('issued') and totals.get('already_exists')), bool(totals.get('decoded')),
             bool(normal.get('accepted')), bool(normal.get('already_used') and normal.get('unknown')),
             any(row['passed'] for row in ledger['races'])]
    ready = all(steps) and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    ready = ready and all(value.strip() for value in state['notes'].values())
    last = state['submissions'][-1] if state['submissions'] else None
    submitted = bool(last and last['revision'] == state['revision'] and last['event_version'] == ledger['event_version'])
    return {**state, **ledger, 'demo_code': DEMO_CODE,
            'progress': {'steps': steps + [submitted], 'submitted': submitted, 'ready_to_submit': bool(ready)}}


def report(state, ledger):
    return {'course': '人工智能边缘设备应用', 'task': '产品票务管理系统搭建', 'exported_at': now(),
            **public(state, ledger)}


def write_draft(state, body):
    if 'active_step' in body:
        step = body['active_step']
        if type(step) is not int or not 0 <= step < 6:
            raise ValueError('步骤编号无效。')
        state['active_step'] = step
    for section in ('profile', 'notes'):
        fields = body.get(section, {})
        if not isinstance(fields, dict):
            raise ValueError('表单应为对象。')
        for key, value in fields.items():
            if key not in state[section] or not isinstance(value, str) or len(value) > 10000:
                raise ValueError('表单字段无效或内容过长。')
            if state[section][key] != value:
                state[section][key] = value
                state['revision'] += 1


def csv_text(events):
    out = io.StringIO(newline='')
    writer = csv.writer(out)
    fields = ('id', 'time', 'operation', 'status', 'code', 'method', 'session_name', 'race_id')
    writer.writerow(fields)
    for row in reversed(events):
        values = [row[key] for key in fields]
        writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')) else value
                         for value in values])
    return '\ufeff' + out.getvalue()


def db_path(root):
    path = root / 'tickets.sqlite3'
    tickets.setup(path)
    return path


def handle_get(handler, route, data):
    root = data / handler.session() / 'task08'
    if route in (API + 'state', API + 'export', API + 'events.csv'):
        try:
            ledger = tickets.ledger(db_path(root), full=route != API + 'state')
        except sqlite3.Error:
            return handler.respond({'error': '票务账本暂时不可用，请稍后重试。'}, 503)
        with LOCK:
            state = load(root)
        if route == API + 'state':
            return handler.respond(public(state, ledger))
        if route == API + 'export':
            return handler.respond(report(state, ledger), filename='task08_report.json')
        return handler.respond(csv_text(ledger['events']), content_type='text/csv; charset=utf-8', filename='task08_events.csv')
    match = re.fullmatch(API + r'submissions/([0-9a-f]{32})', route)
    if match:
        path = root / 'submissions' / (match[1] + '.json')
        if path.is_file():
            return handler.respond(path.read_bytes(), filename='task08_submission.json')
    return handler.respond({'error': '未找到当前会话的记录。'}, 404)


def handle_post(handler, route, body, data):
    root = data / handler.session() / 'task08'
    action = route[len(API):]
    try:
        path = db_path(root)
        result = None
        if action == 'demo':
            result = tickets.issue(path, DEMO_CODE, '产品体验票', '教学场次', method='demo')
        elif action == 'issue':
            result = tickets.issue(path, body.get('code'), body.get('category', ''),
                                   body.get('session_name', ''), body.get('expires_at'))
        elif action == 'scan':
            result = tickets.scan(path, body.get('content'), body.get('method'))
        elif action == 'lookup':
            result = tickets.lookup(path, body.get('code'), body.get('session_name', ''))
        elif action == 'redeem':
            method = body.get('method', 'manual')
            if method not in ('manual', 'scanned', 'repeat_demo'):
                raise ValueError('核销来源无效。')
            result = tickets.redeem(path, body.get('code'), body.get('session_name', ''), method)
        elif action == 'unknown':
            result = tickets.unused_demo(path)
        elif action == 'race':
            result = tickets.race(path, body.get('attempts', 2))
        elif action not in ('state', 'submit'):
            return handler.respond({'error': '操作不存在。'}, 404)
        # Redemptions race on independent SQLite connections, outside the draft-state lock.
        with LOCK:
            state = load(root)
            ledger = tickets.ledger(path, full=action == 'submit')
            if action == 'state':
                write_draft(state, body)
                update(root, state)
            elif action == 'submit':
                progress = public(state, ledger)['progress']
                if not progress['ready_to_submit']:
                    raise ValueError('请完成票号登记、识码、核销、异常和并发验证，再填写实验报告。')
                if not progress['submitted']:
                    entry = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision'],
                             'event_version': ledger['event_version']}
                    state['submissions'].append(entry)
                    write_json(root / 'submissions' / (entry['id'] + '.json'), report(state, ledger))
                    update(root, state)
        payload = public(state, ledger)
        if result is not None:
            payload['result'] = result
        return handler.respond(payload)
    except (sqlite3.Error, RuntimeError):
        return handler.respond({'error': '票务账本暂时不可用。已完成的尝试可在账本中核对。'}, 503)
