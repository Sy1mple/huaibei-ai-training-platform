"""Shared Jupyter helpers for the local edge-device course."""
from datetime import datetime, timezone
from html import escape
import base64
import json
from pathlib import Path
import sys
from uuid import uuid4

from IPython.display import HTML, Image, display
from local_jobs import execute
from framework_runner import SAMPLES
from task02 import environments, execute as execute_framework


SOURCES = Path(__file__).resolve().parent
COURSE = SOURCES.parent


def new_run(task):
    name = datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid4().hex[:6]
    folder = COURSE / '实验结果' / f'task{task:02}' / name
    folder.mkdir(parents=True)
    print('本次结果目录', folder.relative_to(COURSE))
    return folder


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save_json(path, value):
    path = Path(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    return path


def table(headers, rows):
    def format_row(items, tag):
        return '<tr>' + ''.join(f'<{tag}>{escape(str(item))}</{tag}>' for item in items) + '</tr>'
    body = ''.join(format_row(row, 'td') for row in rows)
    display(HTML('<table><thead>' + format_row(headers, 'th') + '</thead><tbody>' + body + '</tbody></table>'))


def png(path, width=None):
    display(Image(filename=str(path), width=width))


def data_image(path):
    path = Path(path)
    media = 'jpeg' if path.suffix.lower() in {'.jpg', '.jpeg'} else 'png'
    return f'data:image/{media};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def interpreter(framework):
    configured = environments()[framework].get('python') or sys.executable
    path = Path(configured).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f'{framework} 的解释器路径不可用。请检查 lab_sources/frameworks.local.json。')
    return str(path)


def framework(run, name, case='tensor', device='cpu', probe=False, code=None):
    suffix = 'environment' if probe else case + '-' + device
    record = execute_framework(
        run, 'framework', name, case=None if probe else case, device=device,
        code=None if probe else code if code is not None else SAMPLES[name][case],
    )
    save_json(run / (name + '-' + suffix + '.json'), record)
    return record


def runner(run, name, action, *, options=None, flags=(), python=None):
    directory = run / (name + '-' + action + '-' + uuid4().hex[:6])
    directory.mkdir()
    arguments = [str(SOURCES / (name + '.py')), action, *[str(item) for item in flags]]
    if options is not None:
        arguments += ['--request', str(save_json(directory / 'request.json', options))]
    result, error, _ = execute(python or sys.executable, arguments, directory, timeout=120)
    if error:
        raise RuntimeError(f'{error} 日志位置 {directory.relative_to(COURSE) / "run.log"}')
    return directory, result


def report(run, task, name, student_id, notes, evidence):
    destination = save_json(run / f'任务{task}_实验报告.json', {
        'task': task, 'time_utc': datetime.now(timezone.utc).isoformat(),
        'student': {'name': name, 'student_id': student_id},
        'status': '已填写' if name.strip() and student_id.strip() and notes.strip() else '草稿',
        'notes': notes, 'evidence': evidence,
    })
    print('已生成报告', destination.relative_to(COURSE))
    return destination
