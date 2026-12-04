"""Student sessions and evidence for the offline product-help practical."""
import base64
import binascii
from collections import Counter
import json
from pathlib import Path
import re
import uuid

from storage import LOCK, now, write_json
import service_runner as service


API = '/api/task09/'
NOTES = ('knowledge', 'wake', 'comparison', 'deployment')
SAMPLES = {
    'wake': ('wake', '唤醒词样本', '你好客服', True),
    'quiet': ('question', '安静问句', '如何查询产品保修期限', None),
    'noisy': ('question', '带背景噪声的问句', '如何查询产品保修期限', None),
    'other': ('wake', '无关语音', '今天的天气怎么样', False),
    'noise': ('wake', '无语音背景噪声', '', False),
}
CASES = [
    ('exact', '如何查询产品保修期限', 'FAQ-01'),
    ('paraphrase', '怎样查看产品的保修期限', 'FAQ-01'),
    ('paraphrase', '设备保修多久能查到吗', 'FAQ-01'),
    ('paraphrase', '我需要下载这台产品的说明书', 'FAQ-03'),
    ('paraphrase', '怎么知道现在的维修状态', 'FAQ-05'),
    ('paraphrase', '这台设备在哪儿看序列号', 'FAQ-06'),
    ('paraphrase', '如何申请更换这个商品', 'FAQ-02'),
    ('unrelated', '今天的天气怎么样', None),
    ('unrelated', '能推荐一家附近的餐厅吗', None),
    ('unrelated', '我想换算摄氏温度', None),
]


def load(root):
    path = root / 'state.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    profile = {'name': '', 'student_id': '', 'group': ''}
    for task in ('task08', 'task07', 'task06', 'task05', 'task04', 'task03', 'task02', ''):
        previous = root.parent / task / 'state.json'
        if previous.is_file():
            profile.update(json.loads(previous.read_text(encoding='utf-8')).get('profile', {}))
            break
    knowledge = service.validate_knowledge(json.loads((service.RESOURCES / 'faq.json').read_text(encoding='utf-8')))
    return {'profile': profile, 'notes': dict.fromkeys(NOTES, ''), 'active_step': 0, 'updated_at': now(),
            'revision': 0, 'knowledge': knowledge, 'knowledge_version': service.version(knowledge),
            'changes': [], 'tests': [], 'assets': [], 'voices': [], 'comparisons': [], 'submissions': []}


def save(root, state):
    state['updated_at'] = now()
    write_json(root / 'state.json', state)


def wake_metrics(state):
    labelled = {}
    for run in state['voices']:
        wake = run['wake']
        if wake['expected'] is not None:
            labelled[wake['sha256']] = wake
    expected = Counter(item['expected'] for item in labelled.values())
    false_alarms = sum(not item['expected'] and item['detected'] for item in labelled.values())
    misses = sum(item['expected'] and not item['detected'] for item in labelled.values())
    return {'positives': expected[True], 'negatives': expected[False], 'misses': misses, 'false_alarms': false_alarms}


def public(state, full=False):
    outcomes = wake_metrics(state)
    case_groups = {row['kind'] for row in state['tests'] if row['knowledge_version'] == state['knowledge_version']}
    recorded_roles = {row['role'] for row in state['assets']}
    completed = [bool(state['changes']), {'exact', 'paraphrase', 'unrelated'} <= case_groups,
                 {'wake', 'question'} <= recorded_roles,
                 bool(outcomes['negatives'] and any(run['wake']['detected'] and run['match'] for run in state['voices'])),
                 any(row['raw']['cer'] is not None for row in state['comparisons'])]
    ready = (all(completed) and any(run['playback_at'] for run in state['voices'])
             and all(state['profile'][key].strip() for key in ('name', 'student_id'))
             and all(value.strip() for value in state['notes'].values()))
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    data = dict(state)
    if not full:
        for key in ('tests', 'voices', 'comparisons'):
            data[key] = data[key][-30:]
    return {**data, 'wake_metrics': outcomes, 'engine': service.engine_status(),
            'progress': {'steps': completed + [submitted], 'submitted': submitted, 'ready_to_submit': ready},
            'counts': {key: len(state[key]) for key in ('tests', 'voices', 'comparisons')}}


def export(state):
    return {'course': '人工智能边缘设备应用', 'task': '智能客户服务系统搭建', 'exported_at': now(),
            **public(state, full=True)}


def validated_draft(state, body):
    step = body.get('active_step', state['active_step'])
    if type(step) is not int or not 0 <= step < 6:
        raise ValueError('步骤编号无效。')
    changed = False
    for section in ('profile', 'notes'):
        values = body.get(section, {})
        if not isinstance(values, dict) or set(values) - state[section].keys():
            raise ValueError('报告表单字段无效。')
        for key, value in values.items():
            words = service.clean_text(value, '报告内容', 4000 if section == 'notes' else 100, optional=True)
            changed |= state[section][key] != words
            state[section][key] = words
    state['active_step'] = step
    state['revision'] += int(changed)


def change_knowledge(root, state, body):
    rows = state['knowledge']
    action = body.get('operation')
    if action == 'import':
        updated = service.validate_knowledge(body.get('entries'))
        touched = None
    elif action in ('add', 'edit'):
        entry = service.faq_entry(body.get('entry'))
        touched = entry['id']
        exists = any(row['id'] == touched for row in rows)
        if action == 'add' and exists:
            raise ValueError('此 FAQ 编号已存在，请选中该条后编辑。')
        if action == 'edit' and not exists:
            raise ValueError('未找到要编辑的 FAQ。')
        updated = service.validate_knowledge([entry if row['id'] == touched else row for row in rows]
                                             if exists else rows + [entry])
    else:
        raise ValueError('知识库操作无效。')
    digest = service.version(updated)
    if digest != state['knowledge_version']:
        for key, contents in ((state['knowledge_version'], rows), (digest, updated)):
            write_json(root / 'knowledge' / (key + '.json'), contents)
        state['changes'].append({'operation': action, 'faq_id': touched, 'from': state['knowledge_version'],
                                 'to': digest, 'time': now()})
        state.update(knowledge=updated, knowledge_version=digest)
        state['revision'] += 1


def row_with_id(rows, identifier, label):
    row = next((row for row in rows if row['id'] == identifier), None)
    if row is None:
        raise ValueError(f'未找到{label}。')
    return row


def audio_path(root, identifier):
    return root / 'audio' / (identifier + '.wav')


def write_audio(root, data):
    identifier = uuid.uuid4().hex
    target = audio_path(root, identifier)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return identifier


def sample_meta(body):
    role = body.get('role')
    if role not in ('wake', 'question'):
        raise ValueError('请选择录音用途。')
    reference = service.clean_text(body.get('reference', ''), '人工文本', 240, optional=True)
    expected = body.get('expected')
    if expected is not None and (role != 'wake' or type(expected) is not bool):
        raise ValueError('唤醒标注无效。')
    return role, reference, expected


def save_sample(root, data, role, label, reference, expected, source):
    meta = service.audio_metadata(data)
    identifier = write_audio(root, data)
    return {**meta, 'id': identifier, 'role': role, 'label': label, 'reference': reference,
            'expected': expected, 'source': source, 'time': now(), 'node': service.engine_status()['node']}


def samples(root, action, body):
    if action == 'demo':
        selection = body.get('sample', 'quiet')
        if selection not in ('quiet', 'noisy', 'other', 'noise'):
            raise ValueError('示例录音无效。')
        names = ['wake', selection] if selection in ('quiet', 'noisy') else [selection]
        result = []
        for name in names:
            path = service.RESOURCES / (name + '.wav')
            if not path.is_file():
                raise service.SpeechUnavailable('示例音频缺失，请核对实训资源文件。')
            result.append(save_sample(root, path.read_bytes(), *SAMPLES[name], 'demo'))
        return result
    role, reference, expected = sample_meta(body)
    if action == 'capture':
        import sys,tempfile
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'tools'))
        from microphone_smoke import record_audio
        with tempfile.TemporaryDirectory(prefix='legacy-usb-record-') as folder:
            path=Path(folder)/'recording.wav';record_audio(path,seconds=5)
            return [save_sample(root,path.read_bytes(),role,'开发板USB麦克风录音',reference,expected,'edge')]
    source = body.get('source')
    if source != 'upload':
        raise ValueError('录音来源无效。')
    try:
        data = base64.b64decode(body.get('data', ''), validate=True)
    except (ValueError, TypeError, binascii.Error) as error:
        raise ValueError('无法解析 WAV 录音。') from error
    label = service.clean_text(body.get('label', 'WAV 样本'), '录音名称', 100)
    return [save_sample(root, data, role, label, reference, expected, source)]


def get_signal(root, asset):
    values, metadata = service.audio_values(audio_path(root, asset['id']).read_bytes())
    return service.resample(values, metadata['sample_rate'])


def voice_run(root, state, body):
    trigger = row_with_id(state['assets'], body.get('wake_id'), '唤醒录音')
    if trigger['role'] != 'wake':
        raise ValueError('请选用标注为唤醒的录音。')
    question_id = body.get('question_id')
    question = row_with_id(state['assets'], question_id, '问句录音') if question_id else None
    if question and question['role'] != 'question':
        raise ValueError('请选择一段业务问句录音。')
    minimum = service.threshold(body.get('threshold', service.DEFAULT_THRESHOLD))
    wake = service.wake(get_signal(root, trigger))
    wake.update({key: trigger[key] for key in ('sha256', 'expected', 'label')})
    wake['time'] = now()
    asr = match = tts = None
    if wake['detected'] and question:
        asr = service.decode(get_signal(root, question))
        asr['cer'] = service.cer(question['reference'], asr['text'])
        asr['reference'] = question['reference']
        if service.compact(asr['text']):
            match = service.rank(state['knowledge'], asr['text'], minimum)
            try:
                audio, tts = service.synthesize(match['answer'])
                tts['audio_id'] = write_audio(root, audio)
            except service.SpeechUnavailable as error:
                tts = {'error': str(error)}
    return {'id': uuid.uuid4().hex, 'time': now(), 'wake_id': trigger['id'], 'question_id': question_id,
            'wake': wake, 'asr': asr, 'match': match, 'tts': tts, 'playback_at': None, 'engine': service.engine_status()}


def compare(root, state, body):
    asset = row_with_id(state['assets'], body.get('question_id'), '问句录音')
    if asset['role'] != 'question':
        raise ValueError('请选择业务问句录音。')
    reference = service.clean_text(body.get('reference', asset['reference']), '人工文本', 240)
    original = get_signal(root, asset)
    raw = service.decode(original)
    from time import perf_counter
    start = perf_counter()
    filtered, metrics = service.denoise(original)
    elapsed = round((perf_counter() - start) * 1000, 2)
    enhanced_wav = service.wav_bytes(filtered)
    enhanced = service.decode(filtered)
    for item in (raw, enhanced):
        item['cer'] = service.cer(reference, item['text'])
    return {'id': uuid.uuid4().hex, 'time': now(), 'asset_id': asset['id'], 'label': asset['label'],
            'reference': reference, 'original_sha256': asset['sha256'], 'raw': raw, 'enhanced': enhanced,
            'enhanced_id': write_audio(root, enhanced_wav), 'enhanced_audio': service.audio_metadata(enhanced_wav),
            'samples': len(original), 'preprocess_ms': elapsed, **metrics}


def test_cases(state, minimum):
    records = []
    for kind, question, expected in CASES:
        result = service.rank(state['knowledge'], question, minimum)
        records.append({**result, 'kind': kind, 'expected': expected, 'correct': result['faq_id'] == expected,
                        'time': now()})
    return records


def handle_get(handler, route, data):
    root = data / handler.session() / 'task09'
    if route == API + 'state':
        with LOCK:
            return handler.respond(public(load(root)))
    if route == API + 'export':
        with LOCK:
            return handler.respond(export(load(root)), filename='task09_report.json')
    if route == API + 'knowledge':
        with LOCK:
            return handler.respond(load(root)['knowledge'], filename='task09_faq.json')
    match = re.fullmatch(API + r'(submissions|audio|knowledge)/([a-f0-9]{32}|[a-f0-9]{64})', route)
    if match:
        kind, identifier = match.groups()
        if kind == 'audio' and len(identifier) == 32:
            target = audio_path(root, identifier)
            if target.is_file():
                return handler.respond(target.read_bytes(), content_type='audio/wav')
        elif len(identifier) == (64 if kind == 'knowledge' else 32):
            target = root / kind / (identifier + '.json')
            if target.is_file():
                return handler.respond(target.read_bytes(), filename='task09_faq.json' if kind == 'knowledge' else 'task09_submission.json')
    return handler.respond({'error': '未找到本组实训记录。'}, 404)


def handle_post(handler, route, body, data):
    root = data / handler.session() / 'task09'
    action = route[len(API):]
    with LOCK:
        snapshot = load(root)
    result = None
    target = None
    try:
        if action in ('demo', 'audio', 'capture'):
            target, result = 'assets', samples(root, action, body)
        elif action == 'voice':
            target, result = 'voices', [voice_run(root, snapshot, body)]
        elif action == 'compare':
            target, result = 'comparisons', [compare(root, snapshot, body)]
        elif action in ('ask', 'test'):
            target = 'tests'
            minimum = service.threshold(body.get('threshold', service.DEFAULT_THRESHOLD))
            if action == 'test':
                result = test_cases(snapshot, minimum)
            else:
                result = [{**service.rank(snapshot['knowledge'], body.get('question'), minimum),
                           'kind': 'manual', 'time': now()}]
    except service.SpeechUnavailable as error:
        return handler.respond({'error': str(error)}, 503)
    with LOCK:
        state = load(root)
        if target:
            state[target].extend(result)
            state['revision'] += 1
        elif action == 'state':
            validated_draft(state, body)
        elif action == 'knowledge':
            change_knowledge(root, state, body)
        elif action == 'playback':
            run = row_with_id(state['voices'], body.get('run_id'), '语音会话')
            if not run['tts'] or not run['tts'].get('audio_id'):
                raise ValueError('该会话没有可播报的音频。')
            if not run['playback_at']:
                run['playback_at'] = now()
                state['revision'] += 1
        elif action == 'submit':
            progress = public(state)['progress']
            if not progress['ready_to_submit']:
                raise ValueError('请完成知识库、问答、录音、唤醒与对照，试听一次客服答复并填写报告。')
            if not progress['submitted']:
                item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                state['submissions'].append(item)
                write_json(root / 'submissions' / (item['id'] + '.json'), export(state))
        else:
            return handler.respond({'error': '此实训操作不存在。'}, 404)
        save(root, state)
        response = public(state)
    if result is not None:
        response['result'] = result
    return handler.respond(response)
