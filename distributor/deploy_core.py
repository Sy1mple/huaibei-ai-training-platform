"""SSH distribution with transient connection information and no credential files."""
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
import base64
import hashlib
import ipaddress
import json
import logging
import re
import shlex
import threading
import time

import paramiko
from remote_install import verified_addons

_ssh_logger = logging.getLogger('paramiko')
_ssh_logger.addHandler(logging.NullHandler())
_ssh_logger.propagate = False
_ssh_logger.disabled = True


class DeploymentError(RuntimeError):
    pass


class Cancelled(DeploymentError):
    pass


@dataclass(repr=False)
class Connection:
    host: str = field(repr=False)
    username: str = field(repr=False)
    password: str = field(repr=False)
    port: int = 22

    def __repr__(self):
        return '<Connection: transient credentials>'

    def validate(self):
        self.host = str(ipaddress.ip_address(self.host.strip().strip('[]')))
        if not self.username or any(x in self.username for x in '\r\n\x00'):
            raise ValueError('请填写有效账号')
        if not self.password or any(x in self.password for x in '\r\n\x00'):
            raise ValueError('请填写有效密码（不支持换行）')
        if not 1 <= self.port <= 65535:
            raise ValueError('SSH 端口无效')

    def redact(self, text):
        for value in sorted((self.password, self.username, self.host), key=len, reverse=True):
            if value:
                text = str(text).replace(value, '<连接信息>')
        return text

    def forget(self):
        self.host = self.username = self.password = ''


class OnceHostKeyPolicy(paramiko.MissingHostKeyPolicy):
    def __init__(self, confirm):
        self.confirm = confirm

    def missing_host_key(self, client, hostname, key):
        fingerprint = 'SHA256:'+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
        if not self.confirm(key.get_name(), fingerprint):
            raise DeploymentError('未信任本次连接的主机密钥')
        # Only the current SSHClient's in-memory key set is changed.
        client.get_host_keys().add(hostname, key.get_name(), key)


class Distributor:
    def __init__(self, root, emit, confirm_host, cancel=None):
        self.root = Path(root)
        self.emit = emit
        self.confirm_host = confirm_host
        self.cancel = cancel or threading.Event()
        self._verified = None

    def release(self):
        try:
            manifest = json.loads((self.root/'release/manifest.json').read_text(encoding='utf-8'))
            payload = self.root/'release'/manifest['payload']
            if manifest['payload'] != 'platform.tar.gz' or not payload.is_file():
                raise ValueError()
            verified_addons(manifest, self.root/'release/manifest.json')
        except (OSError, ValueError, KeyError, TypeError):
            raise DeploymentError('发布包缺失或清单无效') from None
        signature = (payload.stat().st_size, payload.stat().st_mtime_ns, manifest['sha256'])
        if self._verified != signature:
            self.emit('正在校验本地发布包…')
            digest = hashlib.sha256()
            with payload.open('rb') as stream:
                for chunk in iter(lambda: stream.read(8*1024*1024), b''):
                    self.check_cancel()
                    digest.update(chunk)
            if digest.hexdigest() != manifest['sha256']:
                raise DeploymentError('发布包校验失败，请重新生成发布包')
            self._verified = signature
        return manifest, payload

    def check_cancel(self):
        if self.cancel.is_set():
            raise Cancelled('已取消')

    @staticmethod
    def command(client, command, timeout=30):
        stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
        stdin.close()
        output = stdout.read().decode('utf-8', errors='replace')
        error = stderr.read().decode('utf-8', errors='replace')
        status = stdout.channel.recv_exit_status()
        if status:
            raise DeploymentError(error[-1500:] or '远程检查未通过')
        return output

    def connect(self, connection):
        connection.validate()
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(OnceHostKeyPolicy(self.confirm_host))
        try:
            client.connect(connection.host, port=connection.port, username=connection.username,
                           password=connection.password, look_for_keys=False, allow_agent=False,
                           timeout=15, auth_timeout=20, banner_timeout=20)
            client.get_transport().set_keepalive(20)
            return client
        except BaseException:
            client.close()
            raise

    @staticmethod
    def safe_remote_directory(value):
        value = value.strip()
        path = PurePosixPath(value)
        if not re.fullmatch(r'/tmp/diantuo-upload-[A-Za-z0-9_-]+', value) or len(path.parts) != 3:
            raise DeploymentError('远程临时目录校验失败')
        return value

    @staticmethod
    def cleanup(sftp, remote):
        if not remote:
            return
        for name in ('addons/diantuo-sdk-modified-jetson-arm64.sh', 'addons/diantuo-command-display.run',
                     'remote_install.py', 'manifest.json', 'platform.tar.gz', 'environment-lock.json'):
            try:
                sftp.remove(remote+'/'+name)
            except OSError:
                pass
        try:
            sftp.rmdir(remote+'/addons')
        except OSError:
            pass
        try:
            sftp.rmdir(remote)
        except OSError:
            pass

    @staticmethod
    def sudo_check(client, connection):
        stdin, stdout, stderr = client.exec_command('sudo -S -p "" /usr/bin/true', timeout=30)
        stdin.write(connection.password+'\n')
        stdin.flush()
        stdin.channel.shutdown_write()
        stdout.read()
        stderr.read()
        if stdout.channel.recv_exit_status():
            raise DeploymentError('sudo 验证失败，请检查账号权限或密码')

    def run(self, connection, *, install=False, prerequisites=True):
        client = sftp = None
        remote = None
        try:
            if install:
                manifest, payload = self.release()
            self.check_cancel()
            self.emit('正在连接设备…')
            client = self.connect(connection)
            self.emit('SSH 连接成功')
            code = "import tempfile;print(tempfile.mkdtemp(prefix='diantuo-upload-'))"
            remote = self.safe_remote_directory(self.command(client, 'python3 -c '+shlex.quote(code)))
            sftp = client.open_sftp()
            sftp.chmod(remote, 0o700)
            sftp.put(str(self.root/'remote_install.py'), remote+'/remote_install.py')
            sftp.chmod(remote+'/remote_install.py', 0o600)
            environment = self.root/'release/environment-lock.json'
            if environment.is_file():
                sftp.put(str(environment), remote+'/environment-lock.json')
                sftp.chmod(remote+'/environment-lock.json', 0o600)
            result = json.loads(self.command(client, 'python3 '+shlex.quote(remote+'/remote_install.py')+' --preflight', timeout=40))
            if not result.get('compatible'):
                raise DeploymentError('；'.join(result.get('errors', ['兼容检查失败'])))
            if result['free_bytes'] < 12*1024**3:
                raise DeploymentError('目标设备剩余空间不足 12 GiB')
            self.sudo_check(client, connection)
            self.emit('系统兼容性和 sudo 检查通过')
            if result['missing_packages']:
                self.emit('目标设备需要补齐系统组件')
                if install and not prerequisites:
                    raise DeploymentError('请允许安装缺少的系统组件后重试')
            if not install:
                return {'checked': True}
            self.check_cancel()
            self.emit('正在上传平台发布包…')
            last = [-1]
            def progress(sent, total):
                self.check_cancel()
                percentage = int(sent*100/max(total, 1))
                if percentage != last[0]:
                    last[0] = percentage
                    self.emit('上传进度：'+str(percentage)+'%')
            sftp.put(str(payload), remote+'/platform.tar.gz', callback=progress)
            sftp.chmod(remote+'/platform.tar.gz', 0o600)
            # Release metadata contains versions and hashes, never connection fields.
            sftp.put(str(self.root/'release/manifest.json'), remote+'/manifest.json')
            sftp.chmod(remote+'/manifest.json', 0o600)
            sftp.mkdir(remote+'/addons', mode=0o700)
            for addon in manifest['integrations']:
                self.emit('正在上传 SDK / 系统包装集成脚本…')
                sftp.put(str(self.root/'release'/addon['file']), remote+'/'+addon['file'])
                sftp.chmod(remote+'/'+addon['file'], 0o600)
            self.check_cancel()
            self.emit('INSTALLING')
            command = ('sudo -S -p "" /usr/bin/python3 '+shlex.quote(remote+'/remote_install.py')+
                       ' --payload '+shlex.quote(remote+'/platform.tar.gz')+
                       ' --manifest '+shlex.quote(remote+'/manifest.json'))
            if prerequisites:
                command += ' --install-prerequisites'
            stdin, stdout, stderr = client.exec_command(command, timeout=1800)
            stdin.write(connection.password+'\n')
            stdin.flush()
            stdin.channel.shutdown_write()
            channel = stdout.channel
            channel.set_combine_stderr(True)
            pending = ''
            tail = ''
            success = False
            deadline = time.monotonic()+1800
            while True:
                if time.monotonic() > deadline or not client.get_transport().is_active():
                    raise DeploymentError('连接中断或检查超时，请重新检查目标设备状态')
                if channel.recv_ready():
                    text = channel.recv(65536).decode('utf-8', errors='replace')
                    pending += text
                    tail = (tail+text)[-6000:]
                    while '\n' in pending:
                        line, pending = pending.split('\n', 1)
                        if line.strip():
                            try:
                                event = json.loads(line)
                                if not isinstance(event, dict):
                                    self.emit(connection.redact(line))
                                    continue
                                success = success or event.get('event') == 'installed'
                                labels = {'system_packages': '正在补齐系统组件…', 'extracting': '正在展开平台文件…',
                                          'environment_pinned': '硬件和 CUDA/TensorRT 版本与基准一致',
                                          'sdk_installing': '正在安装修改版 SDK…', 'sdk_installed': '修改版 SDK 安装完成',
                                          'display_installing': '正在安装系统显示命令包装和持久化配置…',
                                          'display_installed': '系统命令包装安装及检查通过',
                                          'switching': '正在备份原平台并切换版本…', 'runtime_ok': 'Python、相机 SDK、TensorRT 和 GPU 检查通过',
                                          'rolling_back': '检查未通过，正在恢复原平台…', 'installed': '安装完成，平台入口检查通过'}
                                text = labels.get(event.get('event'), line)
                                if event.get('event') == 'failed':
                                    text = '安装未完成：'+event.get('reason', '')
                            except ValueError:
                                text = line
                            self.emit(connection.redact(text))
                elif channel.exit_status_ready():
                    break
                else:
                    time.sleep(.05)
            status = channel.recv_exit_status()
            if status or not success:
                raise DeploymentError('安装未通过，已尝试回滚。'+connection.redact(tail[-1400:]))
            self.emit('平台安装和运行检查通过，访问目标设备的 8777 端口。')
            return {'installed': True, 'port': 8777}
        except Cancelled:
            raise
        except paramiko.AuthenticationException:
            raise DeploymentError('SSH 认证失败，请重新填写账号和密码') from None
        except Exception as error:
            raise DeploymentError(connection.redact(str(error))) from None
        finally:
            try:
                if sftp is not None:
                    try:
                        self.cleanup(sftp, remote)
                        sftp.close()
                    except Exception:
                        self.emit('临时上传目录未完全清理，可在设备上检查。')
            finally:
                try:
                    if client is not None:
                        try:
                            client.close()
                        except Exception:
                            pass
                finally:
                    connection.forget()
