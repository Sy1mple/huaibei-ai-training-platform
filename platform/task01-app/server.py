"""Local edge-device labs. Start with python3 server.py and open its printed URL."""
import argparse
from datetime import datetime
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import io
import mimetypes
from pathlib import Path
import platform
import re
import shlex
import shutil
import socket
import sys
from urllib.parse import parse_qs, urlparse
import uuid
import zipfile

from collector import COMMANDS, collect
from storage import LOCK, now, write_json
import task02
import task03
import task04
import task05
import task06
import task07
import task08
import task09
import course_portal
from course_access import TEACHER_URL
from isolated_labs import IsolatedLabs, LabUnavailable


ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
LABS = None
MAX_BODY = 2_000_000
CHECK_LABELS = {
    'os': '操作系统', 'architecture': 'CPU 架构', 'cpu': '处理器信息',
    'memory': '内存状态', 'storage': '存储空间', 'interfaces': '网络接口',
    'routes': '路由信息', 'usb': 'USB 设备', 'usb_tree': 'USB 拓扑',
    'cameras': '视频设备', 'audio_capture': '录音设备', 'audio_playback': '播放设备',
    'jetpack': 'JetPack 与 L4T',
}


def default_state():
    return {'schema_version': 1, 'revision': 0, 'active_step': 0,
            'intro_confirmed': False, 'report': None, 'report_source': None,
            'report_received_at': None, 'cwd': '.', 'history': [],
            'profile': {'name': '', 'student_id': '', 'group': ''},
            'notes': {'devices': '', 'conclusion': '', 'troubleshooting': ''},
            'submissions': [], 'updated_at': now()}


def load_state(session):
    path = DATA / session / 'state.json'
    if not path.exists():
        return default_state()
    return json.loads(path.read_text(encoding='utf-8'))


def save_state(session, state):
    state['updated_at'] = now()
    write_json(DATA / session / 'state.json', state)


def workspace(session):
    path = DATA / session / 'workspace'
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def within(root, current, name):
    candidate = (current / name).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise ValueError('文件操作请保持在本组实训目录内。')
    return candidate


def normalize_report(value):
    if not isinstance(value, dict) or not isinstance(value.get('commands'), dict):
        raise ValueError('报告格式不正确，请选择 collector.py 生成的 JSON。')
    if not isinstance(value.get('collected_at'), str) or not value.get('collected_at'):
        raise ValueError('报告缺少采集时间 collected_at。')
    try:
        datetime.fromisoformat(value['collected_at'].replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('报告的采集时间格式不正确。')
    for key in ('os', 'architecture'):
        if key not in value['commands']:
            raise ValueError('报告缺少操作系统或 CPU 架构检测项。')
    output = {'schema_version': 1, 'collected_at': value['collected_at'][:100],
              'commands': {}, 'nodes': {}}
    for key in ('hostname', 'platform', 'python', 'executable'):
        if key in value and not isinstance(value[key], str):
            raise ValueError('报告的 ' + key + ' 字段应为文本。')
        output[key] = value.get(key, '')[:2000]
    for key, entry in value['commands'].items():
        if key not in CHECK_LABELS:
            continue
        if not isinstance(entry, dict):
            raise ValueError('检测项格式错误 ' + key)
        returncode = entry.get('returncode')
        if returncode is not None and (isinstance(returncode, bool) or not isinstance(returncode, int)):
            raise ValueError('检测项 returncode 应为整数。')
        stdout, stderr = entry.get('stdout', ''), entry.get('stderr', '')
        if not isinstance(stdout, str) or not isinstance(stderr, str):
            raise ValueError('检测输出应为文本。')
        status = entry.get('status')
        if status in ('command_missing', 'timeout'):
            normalized_status = status
        else:
            normalized_status = 'passed' if returncode == 0 else 'failed'
        output['commands'][key] = {'command': COMMANDS[key], 'returncode': returncode,
                                   'status': normalized_status, 'stdout': stdout[:50000],
                                   'stderr': stderr[:10000]}
    nodes = value.get('nodes', {})
    if not isinstance(nodes, dict):
        raise ValueError('nodes 字段应为对象。')
    for pattern in ('video*', 'ttyUSB*', 'ttyACM*'):
        items = nodes.get(pattern, [])
        if not isinstance(items, list) or len(items) > 1000 or not all(isinstance(item, str) for item in items):
            raise ValueError('设备节点列表格式不正确。')
        output['nodes'][pattern] = [item[:200] for item in items]
    return output


def exercise_status(session):
    root = workspace(session)
    folder = root / 'task01'
    original, copied = folder / 'note.txt', folder / 'note_copy.txt'
    original_ok = original.is_file() and original.stat().st_size > 0
    copied_ok = False
    if original_ok and copied.is_file() and max(original.stat().st_size, copied.stat().st_size) <= 65536:
        copied_ok = original.read_bytes() == copied.read_bytes()
    permission = None
    if original_ok and platform.system() == 'Linux':
        permission = oct(original.stat().st_mode & 0o777)
    return {'folder': folder.is_dir(), 'original': original_ok, 'copy': copied_ok,
            'permission': permission, 'complete': original_ok and copied_ok and folder.is_dir()}


def progress(session, state):
    checks = (state.get('report') or {}).get('commands', {})
    passed = lambda key: checks.get(key, {}).get('status') == 'passed'
    exercise = exercise_status(session)
    file_done = exercise['complete']
    if platform.system() == 'Linux':
        file_done = file_done and exercise['permission'] == '0o640'
    system_done = all(passed(key) for key in ('os', 'architecture', 'cpu', 'memory', 'storage'))
    network_done = passed('interfaces') and passed('routes')
    device_done = passed('usb') and bool(state['notes']['devices'].strip())
    ready = [state['intro_confirmed'], bool(file_done), system_done, network_done, device_done]
    report_ready = all(ready) and all(state['profile'][key].strip() for key in ('name', 'student_id'))
    report_ready = report_ready and all(state['notes'][key].strip() for key in ('conclusion', 'troubleshooting'))
    submitted = bool(state['submissions'] and state['submissions'][-1]['revision'] == state['revision'])
    return {'steps': ready + [submitted], 'ready_to_submit': bool(report_ready),
            'submitted': submitted, 'exercise': exercise,
            'passed_checks': sum(entry.get('status') == 'passed' for entry in checks.values()),
            'total_checks': len(CHECK_LABELS)}


def public_state(session, state):
    result = dict(state)
    result['progress'] = progress(session, state)
    result['host'] = {'system': platform.system(), 'hostname': socket.gethostname(),
                      'live_collection': platform.system() == 'Linux'}
    result['check_labels'] = CHECK_LABELS
    return result


def run_exercise(session, state, command):
    root = workspace(session)
    current = within(root, root, state['cwd'])
    parts = shlex.split(command)
    if not parts:
        raise ValueError('请输入实训命令。')
    verb, arguments = parts[0], parts[1:]
    if verb == 'pwd' and not arguments:
        return str(current)
    if verb == 'cd' and len(arguments) == 1:
        path = within(root, current, arguments[0])
        if not path.is_dir():
            raise ValueError('目录不存在。')
        state['cwd'] = str(path.relative_to(root)).replace('\\', '/')
        return ''
    if verb == 'ls' and len(arguments) <= 2:
        names = [value for value in arguments if value != '-l']
        if len(names) > 1:
            raise ValueError('用法 ls 或 ls -l 目录')
        path = within(root, current, names[0] if names else '.')
        if not path.is_dir():
            raise ValueError('目录不存在。')
        return '\n'.join(('d ' if item.is_dir() else '- ') + item.name for item in sorted(path.iterdir())) or '目录为空'
    if verb == 'mkdir':
        parents = bool(arguments and arguments[0] == '-p')
        names = arguments[1:] if parents else arguments
        if len(names) != 1:
            raise ValueError('用法 mkdir -p task01')
        within(root, current, names[0]).mkdir(parents=parents, exist_ok=parents)
        return ''
    if verb == 'printf' and len(arguments) == 3 and arguments[1] == '>':
        content, _, filename = arguments
        if len(content) > 10000:
            raise ValueError('练习文本请控制在 10000 字符以内。')
        text = content.replace('\\n', '\n').replace('\\t', '\t')
        within(root, current, filename).write_text(text, encoding='utf-8')
        return ''
    if verb == 'cp' and len(arguments) == 2:
        source = within(root, current, arguments[0])
        target = within(root, current, arguments[1])
        if not source.is_file() or source.stat().st_size > 65536:
            raise ValueError('请选择不超过 64 KB 的练习文本文件。')
        if target.is_dir():
            raise ValueError('请明确指定目标文件名。')
        shutil.copyfile(source, target)
        return ''
    if verb == 'cat' and len(arguments) == 1:
        path = within(root, current, arguments[0])
        if not path.is_file() or path.stat().st_size > 65536:
            raise ValueError('请选择不超过 64 KB 的练习文本文件。')
        return path.read_text(encoding='utf-8')
    if verb == 'chmod' and len(arguments) == 2 and re.fullmatch('[0-7]{3}', arguments[0]):
        if platform.system() != 'Linux':
            raise ValueError('Linux 权限练习请在 Ubuntu 服务端完成。')
        within(root, current, arguments[1]).chmod(int(arguments[0], 8))
        return ''
    raise ValueError('本任务支持 pwd、ls、cd、mkdir、printf、cp、cat、chmod。请按步骤中的格式输入。')


class Handler(BaseHTTPRequestHandler):
    server_version = 'EdgeLab-Windows/1.0'

    def log_message(self, format, *args):
        pass

    def session(self):
        if hasattr(self, '_session'):
            return self._session
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except Exception:
            cookie = SimpleCookie()
        session = cookie.get('edge_lab_session')
        value = session.value if session else ''
        self._session = value if re.fullmatch('[0-9a-f]{32}', value) else uuid.uuid4().hex
        return self._session

    def respond(self, value, status=200, content_type='application/json; charset=utf-8', filename=None):
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False).encode('utf-8')
        elif isinstance(value, str):
            value = value.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(value)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Set-Cookie', 'edge_lab_session=' + self.session() + '; HttpOnly; SameSite=Strict; Path=/')
        if filename:
            self.send_header('Content-Disposition', 'attachment; filename="' + filename + '"')
        self.end_headers()
        if status != 204:
            self.wfile.write(value)

    def html(self, value, status=200):
        return self.respond(value, status, 'text/html; charset=utf-8')

    def redirect(self, url, status=303, cookies=()):
        self.send_response(status)
        self.send_header('Location', url)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        for cookie in cookies:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()

    def do_GET(self):
        route = urlparse(self.path).path
        if route == '/courses/session':
            self.send_response(204)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', '0')
            return self.end_headers()
        if route in ('/', '/courses/login', '/courses/logout') or route == TEACHER_URL or route.startswith(TEACHER_URL + '/'):
            return self.redirect('/courses')
        if route in ('/courses', '/courses/'):
            try:
                page = course_portal.render(ROOT / 'web' / 'courses.html', signed_in=False)
                return self.respond(page, content_type='text/html; charset=utf-8')
            except (OSError, ValueError):
                return self.respond({'error': '无法加载课程入口，请检查 JupyterLab 地址与课程部署。'}, 500)
        if route == '/board-audio.js':
            return self.respond((ROOT / 'web' / 'board-audio.js').read_bytes(), content_type='application/javascript; charset=utf-8')
        if route == '/courses.css':
            return self.respond((ROOT / 'web' / 'courses.css').read_bytes(), content_type='text/css; charset=utf-8')
        experiment = re.fullmatch(r'/experiments/(0[1-9])/?', route)
        if experiment:
            try:
                number = int(experiment[1])
                location = (LABS.open(number) if LABS else
                            course_portal.notebook_url(course_portal.configured_root(), number))
            except LabUnavailable as error:
                message = escape(str(error))
                return self.respond(
                    f'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/styles.css">'
                    f'<title>实验暂不可用</title><div style="margin:2rem"><h1>实验暂不可用</h1>'
                    f'<p>{message}</p><a class="button" href="/courses">返回课程首页</a></div>',
                    503, 'text/html; charset=utf-8',
                )
            except ValueError:
                return self.respond({'error': '请检查 JupyterLab 地址与课程部署。'}, 500)
            return self.redirect(location, 302)
        if route.startswith('/api/task09/'):
            try:
                return task09.handle_get(self, route, DATA)
            except OSError:
                return self.respond({'error': '无法读取本组实训资源。'}, 500)
        if route.startswith('/api/task08/'):
            try:
                return task08.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route.startswith('/api/task07/'):
            try:
                return task07.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route.startswith('/api/task06/'):
            try:
                return task06.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route.startswith('/api/task05/'):
            try:
                return task05.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route.startswith('/api/task04/'):
            try:
                return task04.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route.startswith('/api/task03/'):
            try:
                return task03.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route.startswith('/api/task02/'):
            try:
                return task02.handle_get(self, route, DATA)
            except (ValueError, OSError) as error:
                return self.respond({'error': str(error)}, 400)
        if route == '/api/state':
            with LOCK:
                session = self.session()
                self.respond(public_state(session, load_state(session)))
        elif route == '/api/export':
            with LOCK:
                session = self.session()
                state = load_state(session)
                self.respond({'course': '人工智能边缘设备应用', 'task': '智能边缘设备操作系统实训',
                              'exported_at': now(), **public_state(session, state)}, filename='task01_report.json')
        elif route.startswith('/api/submissions/'):
            identifier = route.rsplit('/', 1)[-1]
            if not re.fullmatch('[0-9a-f]{32}', identifier):
                return self.respond({'error': '报告编号无效。'}, 400)
            path = DATA / self.session() / 'submissions' / (identifier + '.json')
            if not path.is_file():
                return self.respond({'error': '未找到该报告。'}, 404)
            self.respond(path.read_bytes(), filename='task01_submission.json')
        elif route == '/downloads/collector.py':
            self.respond((ROOT / 'collector.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='collector.py')
        elif route == '/downloads/framework_runner.py':
            self.respond((ROOT / 'framework_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='framework_runner.py')
        elif route == '/downloads/algorithm_runner.py':
            self.respond((ROOT / 'algorithm_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='algorithm_runner.py')
        elif route == '/downloads/basics_runner.py':
            self.respond((ROOT / 'basics_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='basics_runner.py')
        elif route == '/downloads/task04_scripts.zip':
            output = io.BytesIO()
            with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
                for name in ('basics_runner.py', 'algorithm_runner.py'):
                    archive.write(ROOT / name, name)
                archive.writestr('README.txt', 'Keep both Python files in the same directory. Requires NumPy, Pillow and PaddlePaddle.\nRun python3 basics_runner.py --help. Run each operation in a separate output directory.\nHardware RGB capture additionally requires Linux and OpenCV; audio capture requires ALSA arecord.\n')
            self.respond(output.getvalue(), content_type='application/zip', filename='task04_scripts.zip')
        elif route == '/downloads/task05_scripts.zip':
            output = io.BytesIO()
            with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
                for name in ('sorting_runner.py', 'algorithm_runner.py'):
                    archive.write(ROOT / name, name)
                archive.writestr('prepare.json', '{"source":"demo"}\n')
                archive.writestr('README.txt', 'Keep both Python files together. Requires NumPy, Pillow and PaddlePaddle.\nRun python3 sorting_runner.py prepare --request /path/to/prepare.json in a separate output directory.\nBusiness rules, deduplication and software execution are in task05.py in the full application package.\n')
            self.respond(output.getvalue(), content_type='application/zip', filename='task05_scripts.zip')
        elif route == '/downloads/quality_runner.py':
            self.respond((ROOT / 'quality_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='quality_runner.py')
        elif route == '/downloads/safety_runner.py':
            self.respond((ROOT / 'safety_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='safety_runner.py')
        elif route == '/downloads/ticket_runner.py':
            self.respond((ROOT / 'ticket_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='ticket_runner.py')
        elif route == '/downloads/service_runner.py':
            self.respond((ROOT / 'service_runner.py').read_bytes(), content_type='text/x-python; charset=utf-8', filename='service_runner.py')
        elif route == '/downloads/task09_scripts.zip':
            output = io.BytesIO()
            with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
                root = ROOT / 'task09_resources'
                for path in (ROOT / 'service_runner.py', ROOT / 'phrase_recognizer.py', ROOT / 'requirements-task09.txt',
                             root / 'faq.json', *root.glob('*.wav'), *(root / 'templates').glob('*.wav')):
                    archive.write(path, path.relative_to(ROOT).as_posix())
            self.respond(output.getvalue(), content_type='application/zip', filename='task09_scripts.zip')
        elif route in ('/task09', '/task09/', '/task09.js', '/task09.css', '/task09-audio.js'):
            name = 'task09.html' if route in ('/task09', '/task09/') else route[1:]
            content_type = mimetypes.guess_type(name)[0] or 'text/plain'
            self.respond((ROOT / 'web' / name).read_bytes(), content_type=content_type + '; charset=utf-8')
        elif route in ('/task08', '/task08/', '/task08.js', '/task08.css', '/vendor/jsQR.js', '/vendor/qrcode.js'):
            name = 'task08.html' if route in ('/task08', '/task08/') else route[1:]
            content_type = mimetypes.guess_type(name)[0] or 'text/plain'
            self.respond((ROOT / 'web' / name).read_bytes(), content_type=content_type + '; charset=utf-8')
        elif route in ('/task07', '/task07/', '/task07.js', '/task07.css'):
            name = 'task07.html' if route in ('/task07', '/task07/') else route[1:]
            content_type = mimetypes.guess_type(name)[0] or 'text/plain'
            self.respond((ROOT / 'web' / name).read_bytes(), content_type=content_type + '; charset=utf-8')
        elif route in ('/task06', '/task06/', '/task06.js', '/task06.css'):
            name = 'task06.html' if route in ('/task06', '/task06/') else route[1:]
            content_type = mimetypes.guess_type(name)[0] or 'text/plain'
            self.respond((ROOT / 'web' / name).read_bytes(), content_type=content_type + '; charset=utf-8')
        elif route in ('/', '/index.html', '/app.js', '/styles.css', '/shared.js', '/task02', '/task02/', '/task02.js', '/task02.css', '/task03', '/task03/', '/task03.js', '/task03.css', '/task04', '/task04/', '/task04.js', '/task04.css', '/task05', '/task05/', '/task05.js', '/task05.css'):
            name = {'/': 'index.html', '/task02': 'task02.html', '/task02/': 'task02.html', '/task03': 'task03.html', '/task03/': 'task03.html', '/task04': 'task04.html', '/task04/': 'task04.html', '/task05': 'task05.html', '/task05/': 'task05.html'}.get(route, route[1:])
            content_type = mimetypes.guess_type(name)[0] or 'text/plain'
            self.respond((ROOT / 'web' / name).read_bytes(), content_type=content_type + '; charset=utf-8')
        elif route in ('/training.js', '/training.css', '/chapter-catalog.js', '/chapter-catalog.css', '/theme.css') or re.fullmatch(r'/training/0[1-9]/?', route):
            name = route[1:] if route in ('/training.js', '/training.css', '/chapter-catalog.js', '/chapter-catalog.css', '/theme.css') else 'training.html'
            content_type = mimetypes.guess_type(name)[0] or 'text/plain'
            self.respond((ROOT / 'web' / name).read_bytes(), content_type=content_type + '; charset=utf-8')
        elif route == '/favicon.ico':
            self.respond(b'', status=204, content_type='image/x-icon')
        else:
            self.respond({'error': '页面不存在。'}, 404)

    def do_POST(self):
        origin = self.headers.get('Origin')
        if self.headers.get('Sec-Fetch-Site') == 'cross-site' or (origin and urlparse(origin).netloc != self.headers.get('Host')):
            return self.respond({'error': '请从本平台页面提交操作。'}, 403)
        route = urlparse(self.path).path
        if route in ('/courses/login', '/courses/logout', TEACHER_URL + '/settings', TEACHER_URL + '/logout'):
            return self.redirect('/courses')
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                raise ValueError('请求内容为空或超过 2 MB。')
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            if not isinstance(body, dict):
                raise ValueError('请求内容应为 JSON 对象。')
            if route.startswith('/api/task09/'):
                return task09.handle_post(self, route, body, DATA)
            if route.startswith('/api/task08/'):
                return task08.handle_post(self, route, body, DATA)
            if route.startswith('/api/task07/'):
                return task07.handle_post(self, route, body, DATA)
            if route.startswith('/api/task06/'):
                return task06.handle_post(self, route, body, DATA)
            if route.startswith('/api/task05/'):
                return task05.handle_post(self, route, body, DATA)
            if route.startswith('/api/task04/'):
                return task04.handle_post(self, route, body, DATA)
            if route.startswith('/api/task03/'):
                return task03.handle_post(self, route, body, DATA)
            if route.startswith('/api/task02/'):
                return task02.handle_post(self, route, body, DATA)
            report = None
            if route == '/api/collect':
                if platform.system() != 'Linux':
                    return self.respond({'error': '当前服务运行在 Windows，请在 Jetson 启动服务，或导入设备报告。'}, 409)
                report = normalize_report(collect())
            elif route == '/api/import':
                report = normalize_report(body.get('report'))
            with LOCK:
                session = self.session()
                state = load_state(session)
                if route in ('/api/collect', '/api/import'):
                    state['report'] = report
                    state['report_source'] = 'local' if route == '/api/collect' else 'imported'
                    state['report_received_at'] = now()
                    state['revision'] += 1
                elif route == '/api/state':
                    if 'active_step' in body:
                        step = body['active_step']
                        if not isinstance(step, int) or isinstance(step, bool) or not 0 <= step < 6:
                            raise ValueError('步骤编号无效。')
                        state['active_step'] = step
                    if body.get('intro_confirmed') is True and not state['intro_confirmed']:
                        state['intro_confirmed'] = True
                        state['revision'] += 1
                    for section in ('profile', 'notes'):
                        if section in body:
                            if not isinstance(body[section], dict):
                                raise ValueError('表单数据格式不正确。')
                            for key, value in body[section].items():
                                if key not in state[section] or not isinstance(value, str) or len(value) > 10000:
                                    raise ValueError('表单字段不正确或内容过长。')
                                if state[section][key] != value:
                                    state[section][key] = value
                                    state['revision'] += 1
                elif route == '/api/command':
                    command = body.get('command')
                    if not isinstance(command, str) or not command.strip() or len(command) > 2000:
                        raise ValueError('命令为空或超过 2000 字符。')
                    entry = {'id': uuid.uuid4().hex, 'time': now(), 'command': command,
                             'cwd': state['cwd'], 'success': True, 'output': ''}
                    try:
                        entry['output'] = run_exercise(session, state, command)
                    except (ValueError, OSError, UnicodeError) as error:
                        entry['success'] = False
                        entry['output'] = str(error)
                    state['history'].append(entry)
                    state['history'] = state['history'][-200:]
                    state['revision'] += 1
                elif route == '/api/submit':
                    status = progress(session, state)
                    if not status['ready_to_submit']:
                        return self.respond({'error': '请完成前五步，填写姓名、学号、实验结论和问题处理记录。'}, 400)
                    if status['submitted']:
                        return self.respond(public_state(session, state))
                    item = {'id': uuid.uuid4().hex, 'time': now(), 'revision': state['revision']}
                    state['submissions'].append(item)
                    snapshot = {'task': '智能边缘设备操作系统实训', 'submitted_at': item['time'],
                                **public_state(session, state)}
                    write_json(DATA / session / 'submissions' / (item['id'] + '.json'), snapshot)
                else:
                    return self.respond({'error': '操作不存在。'}, 404)
                save_state(session, state)
                self.respond(public_state(session, state))
        except (ValueError, UnicodeError, json.JSONDecodeError) as error:
            self.respond({'error': str(error)}, 400)
        except OSError as error:
            self.respond({'error': '文件读写失败 ' + str(error)}, 500)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8766, type=int)
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--lab-root', type=Path, default=ROOT.parent / '实验工作区')
    parser.add_argument('--jupyter-python', default=sys.executable)
    parser.add_argument('--lab-port-base', type=int, default=8891)
    parser.add_argument('--lab-token-file', type=Path)
    parser.add_argument('--course-access-dir', type=Path, default=ROOT.parent / '.course-access')
    args = parser.parse_args()
    global DATA, LABS
    if args.data_dir:
        DATA = args.data_dir.resolve()
    if args.lab_root.is_dir() and args.host != '127.0.0.1':
        parser.error('课程实训服务请绑定127.0.0.1，通过现有平台入口访问。')
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    if args.lab_root.is_dir():
        portal_url = f'http://127.0.0.1:{server.server_port}'
        LABS = IsolatedLabs(args.lab_root, args.jupyter_python, args.lab_port_base, args.lab_token_file, portal_url)
    server.daemon_threads = True
    print('Edge labs http://' + args.host + ':' + str(server.server_port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if LABS:
            LABS.close()


if __name__ == '__main__':
    main()
