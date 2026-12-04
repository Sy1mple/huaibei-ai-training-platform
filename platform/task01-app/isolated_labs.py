"""Start local JupyterLab with a separate file root for each experiment."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
from threading import Lock
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from course_portal import notebook_root, notebook_url, TASKS


class LabUnavailable(RuntimeError):
    pass


class IsolatedLabs:
    def __init__(self, roots, executable, port_base, token_file=None, portal_url=None):
        if not 1024 <= port_base <= 65535 - len(TASKS):
            raise ValueError('实验端口范围无效。')
        self.roots = Path(roots).resolve()
        self.executable = executable
        self.port_base = port_base
        self.portal_url = portal_url
        self.runtime = Path(tempfile.mkdtemp(prefix='edge-course-labs-'))
        # Open course mode requires no login token or persisted credential file.
        self.token_file = None
        self.token = '' if portal_url else secrets.token_hex(24)
        self.processes = {}
        self.locks = {number: Lock() for number in range(1, len(TASKS) + 1)}
        self.opener = build_opener(ProxyHandler({}))

    def origin(self, number):
        return f'http://127.0.0.1:{self.port_base + number}'

    def base_url(self, number):
        prefix = f'/student-labs/{number:02}' if self.portal_url else ''
        return self.origin(number) + prefix

    def ready(self, number, filename):
        runtime = self.runtime / f'task{number:02}'
        # The Windows virtual-environment launcher can give Jupyter a child PID.
        if not any(runtime.glob('jpserver-*.json')):
            return False
        address = self.base_url(number) + '/api/contents'
        request = Request(address, headers=({'Authorization': 'token ' + self.token} if self.token else {}))
        try:
            with self.opener.open(request, timeout=1) as response:
                items = json.load(response)['content']
            return any(item['name'] == filename and item['type'] == 'notebook' for item in items)
        except (OSError, URLError, ValueError, KeyError):
            return False

    def launch(self, number, directory):
        runtime = self.runtime / f'task{number:02}'
        runtime.mkdir(exist_ok=True)
        env = dict(os.environ)
        env.pop('JUPYTER_TOKEN_FILE', None)
        env['JUPYTER_TOKEN'] = self.token
        env.update({
            'JUPYTER_RUNTIME_DIR': str(runtime),
            'JUPYTERLAB_SETTINGS_DIR': str(runtime / 'settings'),
            'JUPYTERLAB_WORKSPACES_DIR': str(runtime / 'workspaces'),
            'JUPYTER_CONFIG_DIR': str(runtime / 'config'),
            'JUPYTER_DATA_DIR': str(runtime / 'data'),
            'IPYTHONDIR': str(runtime / 'ipython'),
        })
        auth_options = []
        if self.portal_url:
            env['EDGE_LAB_PORTAL_URL'] = self.portal_url
            env['PYTHONPATH'] = os.pathsep.join(filter(None, (
                str(Path(__file__).resolve().parent), env.get('PYTHONPATH'),
            )))
            auth_options = [
                '--ServerApp.identity_provider_class=lab_identity.CourseIdentity',
                '--IdentityProvider.token=',
                '--IdentityProvider.login_handler_class=lab_identity.CourseLoginHandler',
                f'--ServerApp.base_url=/student-labs/{number:02}/',
                '--ServerApp.terminals_enabled=False',
            ]
        with (runtime / 'jupyter.log').open('ab') as log:
            return subprocess.Popen([
                self.executable, '-m', 'jupyterlab', '--no-browser', '--ip=127.0.0.1',
                f'--ServerApp.port={self.port_base + number}', '--ServerApp.port_retries=0',
                f'--ServerApp.root_dir={directory}', '--ServerApp.no_browser_open_file=True',
                '--ServerApp.log_level=ERROR', *auth_options,
            ], cwd=directory, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def open(self, number):
        filename = f'{number:02}_{TASKS[number - 1][0]}.ipynb'
        directory = self.roots / f'实验{number:02}'
        if not (directory / filename).is_file():
            raise LabUnavailable(f'实验{number}的工作目录或 Notebook 缺失。')
        with self.locks[number]:
            process = self.processes.get(number)
            if process is None or process.poll() is not None:
                try:
                    process = self.launch(number, directory)
                except OSError as error:
                    raise LabUnavailable('无法启动 JupyterLab，请核对 Python 解释器配置。') from error
                self.processes[number] = process
            deadline = monotonic() + 20
            while process.poll() is None and monotonic() < deadline:
                if self.ready(number, filename):
                    return notebook_url(notebook_root(self.base_url(number), ''), number)
                sleep(.25)
        raise LabUnavailable(f'实验{number}的 JupyterLab 未就绪，请检查该实验的启动日志。')

    def close(self):
        # Shutting down owned lab servers lets Jupyter close their kernels.
        def stop(number):
            with self.locks[number]:
                process = self.processes.get(number)
                if process is None or process.poll() is not None:
                    return
                address = self.base_url(number) + '/api/shutdown'
                request = Request(address, data=b'{}', headers=({'Authorization': 'token ' + self.token} if self.token else {}),
                                  method='POST')
                try:
                    with self.opener.open(request, timeout=2):
                        pass
                    process.wait(timeout=4)
                except (OSError, subprocess.TimeoutExpired):
                    process.terminate()
        with ThreadPoolExecutor(max_workers=len(TASKS)) as pool:
            list(pool.map(stop, self.locks))
