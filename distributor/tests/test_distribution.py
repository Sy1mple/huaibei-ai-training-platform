import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deploy_core import Connection, Distributor, DeploymentError, OnceHostKeyPolicy
import remote_install


class Channel:
    def recv_exit_status(self):
        return 0

    def shutdown_write(self):
        pass


class ReadStream(io.BytesIO):
    channel = Channel()


class WriteStream:
    channel = Channel()

    def __init__(self):
        self.value = ''

    def write(self, value):
        self.value += value

    def close(self):
        pass

    def flush(self):
        pass


class SFTP:
    def __init__(self, fail_close=False):
        self.fail_close = fail_close

    def chmod(self, *_):
        pass

    def put(self, *_):
        pass

    def remove(self, *_):
        pass

    def rmdir(self, *_):
        pass

    def close(self):
        if self.fail_close:
            raise RuntimeError('cleanup error')


class Client:
    def __init__(self, fail_close=False):
        self.commands = []
        self.inputs = []
        self.sftp = SFTP(fail_close)
        self.closed = False

    def exec_command(self, command, **_):
        self.commands.append(command)
        data = b''
        if 'mkdtemp' in command:
            data = b'/tmp/diantuo-upload-test123\n'
        if '--preflight' in command:
            data = json.dumps({'compatible': True, 'errors': [], 'free_bytes': 30*1024**3, 'missing_packages': []}).encode()
        write = WriteStream()
        self.inputs.append(write)
        return write, ReadStream(data), ReadStream()

    def open_sftp(self):
        return self.sftp

    def close(self):
        self.closed = True


class CredentialTests(unittest.TestCase):
    def connection(self):
        return Connection('203.0.113.8', 'temporary-account', uuid.uuid4().hex)

    def test_repr_and_error_redaction(self):
        connection = self.connection()
        secret = connection.password
        text = connection.host+' '+connection.username+' '+secret
        self.assertNotIn(secret, repr(connection))
        self.assertNotIn(connection.host, repr(connection))
        for value in (secret, connection.host, connection.username):
            self.assertNotIn(value, connection.redact(text))

    def test_check_only_uses_stdin_for_sudo_and_clears_every_field(self):
        connection = self.connection()
        secret = connection.password
        client = Client()
        messages = []
        distributor = Distributor(Path(__file__).parents[1], messages.append, lambda *_: True)
        with patch.object(distributor, 'connect', return_value=client):
            self.assertEqual(distributor.run(connection, install=False), {'checked': True})
        self.assertTrue(client.closed)
        self.assertEqual((connection.host, connection.username, connection.password), ('', '', ''))
        self.assertTrue(any(stream.value == secret+'\n' for stream in client.inputs))
        self.assertTrue(all(secret not in command for command in client.commands))
        self.assertTrue(all(secret not in message for message in messages))

    def test_cleanup_failure_still_clears_credentials(self):
        connection = self.connection()
        client = Client(fail_close=True)
        distributor = Distributor('.', lambda *_: None, lambda *_: True)
        with patch.object(distributor, 'connect', return_value=client):
            distributor.run(connection)
        self.assertEqual(connection.password, '')
        self.assertEqual(connection.username, '')

    def test_error_does_not_expose_connection_information(self):
        connection = self.connection()
        values = (connection.host, connection.username, connection.password)
        distributor = Distributor('.', lambda *_: None, lambda *_: True)
        with patch.object(distributor, 'connect', side_effect=RuntimeError(' '.join(values))):
            with self.assertRaises(DeploymentError) as result:
                distributor.run(connection)
        self.assertTrue(all(value not in str(result.exception) for value in values))
        self.assertEqual(connection.password, '')

    def test_connect_disables_key_and_agent_login(self):
        from unittest.mock import MagicMock
        client = MagicMock()
        connection = self.connection()
        distributor = Distributor('.', lambda *_: None, lambda *_: True)
        with patch('deploy_core.paramiko.SSHClient', return_value=client):
            distributor.connect(connection)
        kwargs = client.connect.call_args.kwargs
        self.assertFalse(kwargs['look_for_keys'])
        self.assertFalse(kwargs['allow_agent'])
        client.load_system_host_keys.assert_not_called()
        client.save_host_keys.assert_not_called()

    def test_untrusted_host_is_not_saved(self):
        from unittest.mock import MagicMock
        client = MagicMock()
        key = MagicMock()
        key.asbytes.return_value = b'public-test-key'
        policy = OnceHostKeyPolicy(lambda *_: False)
        with self.assertRaises(DeploymentError):
            policy.missing_host_key(client, 'example', key)
        client.get_host_keys.assert_not_called()
        client.save_host_keys.assert_not_called()

    def test_server_directory_cannot_inject_shell_commands(self):
        for name in ['/etc', '/tmp/diantuo-upload-x;touch x', '/tmp/diantuo-upload-x\ncommand', '/tmp/diantuo-upload-../x']:
            with self.assertRaises(DeploymentError):
                Distributor.safe_remote_directory(name)


class ArchiveTests(unittest.TestCase):
    def test_environment_baseline_rejects_version_drift(self):
        from unittest.mock import MagicMock
        paths = {}
        lock = {'board_model': 'reference board', 'critical_system_packages': {'core': '1.0'}}
        def read_path(value):
            obj = MagicMock()
            obj.read_text.return_value = json.dumps(lock) if str(value) == 'lock.json' else 'reference board\x00'
            return obj
        with patch.object(remote_install, 'Path', side_effect=read_path), \
             patch.object(remote_install.subprocess, 'check_output', return_value='core\t2.0\n'):
            with self.assertRaisesRegex(RuntimeError, '版本'):
                remote_install.verify_environment('lock.json')

    def test_environment_baseline_accepts_matching_versions(self):
        from unittest.mock import MagicMock
        lock = {'board_model': 'reference board', 'critical_system_packages': {'core': '1.0'}}
        def read_path(value):
            obj = MagicMock()
            obj.read_text.return_value = json.dumps(lock) if str(value) == 'lock.json' else 'reference board\x00'
            return obj
        with patch.object(remote_install, 'Path', side_effect=read_path), \
             patch.object(remote_install.subprocess, 'check_output', return_value='core\t1.0\n'):
            remote_install.verify_environment('lock.json')

    def test_both_addons_required_and_tampering_rejected(self):
        import hashlib
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/'addons').mkdir()
            rows = []
            for kind, name in remote_install.ADDONS.items():
                p = root/'addons'/name
                p.write_bytes(b'script-test')
                rows.append({'kind': kind, 'file': 'addons/'+name,
                             'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
            self.assertEqual(set(remote_install.verified_addons({'integrations': rows}, root/'manifest.json')), set(remote_install.ADDONS))
            with self.assertRaises(RuntimeError):
                remote_install.verified_addons({'integrations': rows[:1]}, root/'manifest.json')
            p.write_bytes(b'changed')
            with self.assertRaises(RuntimeError):
                remote_install.verified_addons({'integrations': rows}, root/'manifest.json')

    def test_sdk_overlay_keeps_helpers_and_replaces_existing_links(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            target = root/'dabai-sdk/experiment/SDK/lib'
            target.mkdir(parents=True)
            (target/'libdiantuoSDK.so').write_text('old')
            helper = root/'dabai-sdk/camera_branding.py'
            helper.write_text('keep this helper')
            def fake_install(command, **kwargs):
                prefix = Path(command[-1])
                lib = prefix/'experiment/SDK/lib'
                lib.mkdir(parents=True)
                (lib/'libdiantuoSDK.so').write_text('new')
            with patch.object(remote_install.subprocess, 'run', side_effect=fake_install):
                remote_install.integrate_sdk(root, root/'sdk.sh')
            self.assertEqual((target/'libdiantuoSDK.so').read_text(), 'new')
            self.assertEqual(helper.read_text(), 'keep this helper')
            self.assertFalse((root/'.integrated-sdk').exists())

    def test_display_installer_failure_is_not_reported_as_success(self):
        import subprocess
        with patch.object(remote_install.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'display')):
            with self.assertRaises(subprocess.CalledProcessError):
                remote_install.integrate_display(Path('display.run'))

    def test_display_installer_must_finish_and_check_successfully(self):
        with patch.object(remote_install.subprocess, 'run') as run:
            remote_install.integrate_display(Path('display.run'))
            self.assertEqual(run.call_args.args[0], ['/bin/sh', 'display.run'])
            self.assertTrue(run.call_args.kwargs['check'])

    def test_path_traversal_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive = root/'bad.tar.gz'
            with tarfile.open(archive, 'w:gz') as writer:
                member = tarfile.TarInfo('../escape')
                member.size = 3
                writer.addfile(member, io.BytesIO(b'bad'))
            target = root/'out'
            target.mkdir()
            with self.assertRaises(ValueError):
                remote_install.extract_release(archive, target)
            self.assertEqual(list(target.iterdir()), [])

    def test_valid_python_link_chain_and_bad_links(self):
        for name, link in [('ai-course/.venv/bin/python', 'python3'),
                           ('ai-course/.venv/bin/python3', '/usr/bin/python3'),
                           ('ai-course/.venv/bin/python3.10', 'python3')]:
            member = tarfile.TarInfo(name)
            member.linkname = link
            remote_install.validate_symlink(member)
        for link in ['/etc/shadow', '../../../../etc/shadow']:
            member = tarfile.TarInfo('ai-course/.venv/bin/example')
            member.linkname = link
            with self.assertRaises(ValueError):
                remote_install.validate_symlink(member)

    def test_regular_files_extract_without_owner_names(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive = root/'ok.tar.gz'
            with tarfile.open(archive, 'w:gz') as writer:
                member = tarfile.TarInfo('ai-course/code.py')
                member.size = 3
                writer.addfile(member, io.BytesIO(b'abc'))
            target = root/'out'
            target.mkdir()
            remote_install.extract_release(archive, target)
            self.assertEqual((target/'ai-course/code.py').read_bytes(), b'abc')

    def test_relocation_updates_text_but_preserves_binary(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            code = root/'code.py'
            binary = root/'lib.so'
            code.write_text(remote_install.OLD_ROOT+'/backend')
            binary.write_bytes(b'\x00'+remote_install.OLD_ROOT.encode())
            original = binary.read_bytes()
            final = Path('/home/example/ai-course')
            remote_install.relocate(root, final)
            self.assertIn(str(final)+'/backend', code.read_text())
            self.assertEqual(binary.read_bytes(), original)

    def test_service_identity_uses_uid_and_expected_ports(self):
        value = remote_install.unit_text('portal', Path('/home/example/ai-course'), 1234, ['video'])
        self.assertIn('User=1234', value)
        self.assertIn('--port 8778', value)
        self.assertIn('--lab-port-base 8921', value)
        self.assertIn('LD_LIBRARY_PATH=', value)
        self.assertIn('build-gpu/bin', value.replace('\\', '/'))


if __name__ == '__main__':
    unittest.main()
