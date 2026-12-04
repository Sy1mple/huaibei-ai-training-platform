"""Shared notebook utilities. Student exercise solutions stay in the notebooks."""
from pathlib import Path
import csv
import hashlib
import json
import math
import time
import urllib.request


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    return str(path)


def save_csv(path, rows):
    path = Path(path)
    if not rows:
        raise ValueError('没有记录，不能生成看似完整的空统计表')
    with path.open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


def check(name, operation, checks):
    """Report pending/failed explicitly; a runnable demo is not exercise completion."""
    try:
        details = operation()
        row = {'name': name, 'status': 'passed', 'details': details}
    except NotImplementedError:
        row = {'name': name, 'status': 'pending', 'details': '请先完成上方学生代码，再重新运行本验收单元'}
    except Exception as error:
        row = {'name': name, 'status': 'failed', 'details': f'{type(error).__name__}: {error}'}
    checks[name] = row
    print(json.dumps(row, ensure_ascii=False, indent=2))
    return row


def api(path, payload=None, timeout=30):
    url = 'http://127.0.0.1:8780/api/v2/' + path.lstrip('/')
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def wait_job(job, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = api('jobs/' + job['id'])
        if row['status'] == 'failed':
            raise RuntimeError(row.get('error', '后端任务失败'))
        if row['status'] == 'completed':
            return row['result']
        time.sleep(0.5)
    raise TimeoutError('后端任务超时：' + job['id'])


def timed(operation, repeats=3):
    if not 1 <= repeats <= 20:
        raise ValueError('重复次数应为 1～20')
    samples = []
    value = None
    for _ in range(repeats):
        start = time.perf_counter()
        value = operation()
        samples.append(round((time.perf_counter() - start) * 1000, 3))
    ordered = sorted(samples)
    return {'milliseconds': samples, 'median_ms': ordered[len(ordered)//2], 'result': value}


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_report(directory, task, checks, observations, evidence, student):
    pending = [key for key, value in checks.items() if value['status'] != 'passed']
    unanswered = [key for key, value in observations.items() if not str(value).strip()]
    identified = bool(student.get('name', '').strip() and student.get('student_id', '').strip())
    report = {'task': task, 'course_version': '3.0', 'student': student, 'checks': checks,
              'observations': observations, 'evidence': evidence,
              'status': 'complete' if identified and checks and not pending and not unanswered else 'incomplete',
              'pending_exercises': pending, 'unanswered_questions': unanswered,
              'scope': '完成教学任务不等于模型在真实生产环境通过验收'}
    path = save_json(Path(directory)/'learning-report.json', report)
    print('报告：', path, '\n当前状态：', report['status'], '\n待完成练习：', pending, '\n待填写观察：', unanswered)
    return report
