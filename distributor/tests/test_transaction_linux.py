"""Run on Linux with fake services and a temporary filesystem, never real units."""
from pathlib import Path as RealPath
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(RealPath(__file__).resolve().parents[1]))
import remote_install


@unittest.skipUnless(sys.platform.startswith('linux'), 'transaction filesystem test runs on Linux')
class TransactionTests(unittest.TestCase):
    def run_case(self, fail_health):
        with tempfile.TemporaryDirectory(prefix='diantuo-transaction-') as directory:
            root = RealPath(directory)
            home = root/'home/runtime_user'
            old = home/'ai-course'
            old.mkdir(parents=True)
            (old/'old.txt').write_text('original app')
            web = root/'var/www/ai-course'
            web.mkdir(parents=True)
            (web/'index.html').write_text('original frontend')
            config = root/'etc/systemd/system/ai-course.service'
            config.parent.mkdir(parents=True)
            config.write_text('original service')
            payload = root/'payload.tar.gz'
            files = {'ai-course/new.py': 'new app', 'frontend/index.html': 'new frontend',
                     'config/ai-course.conf': 'server {}', 'config/ai-course-microcourses.conf': '# videos',
                     'config/ai-course-training-materials.conf': '# materials'}
            with tarfile.open(payload, 'w:gz') as archive:
                for name, content in files.items():
                    member = tarfile.TarInfo(name)
                    data = content.encode()
                    member.size = len(data)
                    member.mode = 0o644
                    archive.addfile(member, io.BytesIO(data))
            manifest = root/'manifest.json'
            manifest.write_text(json.dumps({'sha256': hashlib.sha256(payload.read_bytes()).hexdigest(), 'release': 'test-release'}))
            identity = SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid(), pw_name='runtime_user', pw_dir=str(home))
            def mapped(value):
                value = str(value)
                if any(value == prefix or value.startswith(prefix+'/') for prefix in ['/etc', '/opt', '/var/www']):
                    return root/value.lstrip('/')
                return RealPath(value)
            commands = []
            def run(command, **kwargs):
                commands.append(tuple(command))
                return subprocess.CompletedProcess(command, 0)
            health = RuntimeError('simulated failed health check') if fail_health else None
            import pwd
            with patch.object(remote_install, 'Path', side_effect=mapped), \
                 patch.object(remote_install, 'preflight', return_value={'compatible': True, 'errors': [], 'missing_packages': [], 'free_bytes': 30*1024**3}), \
                 patch.object(remote_install, 'runtime_check'), \
                 patch.object(remote_install, 'verified_addons', return_value={'sdk': root/'sdk.sh', 'command_display': root/'display.run'}), \
                 patch.object(remote_install, 'integrate_sdk') as sdk_install, \
                 patch.object(remote_install, 'integrate_display') as display_install, \
                 patch.object(remote_install, 'health_check', side_effect=health), \
                 patch.object(remote_install.subprocess, 'run', side_effect=run), \
                 patch.object(remote_install.os, 'geteuid', return_value=0), \
                 patch.object(remote_install.os, 'chown'), \
                 patch.object(pwd, 'getpwuid', return_value=identity), \
                 patch.dict(os.environ, {'SUDO_UID': str(identity.pw_uid)}):
                args = SimpleNamespace(payload=str(payload), manifest=str(manifest), install_prerequisites=False)
                if fail_health:
                    with self.assertRaisesRegex(RuntimeError, 'simulated'):
                        remote_install.install(args)
                else:
                    remote_install.install(args)
            sdk_install.assert_called_once()
            display_install.assert_called_once()
            if fail_health:
                self.assertEqual((old/'old.txt').read_text(), 'original app')
                self.assertEqual((web/'index.html').read_text(), 'original frontend')
                self.assertEqual(config.read_text(), 'original service')
                self.assertFalse((old/'new.py').exists())
            else:
                self.assertEqual((old/'new.py').read_text(), 'new app')
                self.assertEqual((web/'index.html').read_text(), 'new frontend')
                self.assertTrue(list(home.glob('ai-course.before-*')))
                self.assertTrue((root/'opt/diantuo/platform-deploy/last-release.json').exists())
            self.assertIn(('systemctl', 'stop', 'ai-course.service', 'ai-course-backend.service'), commands)

    def test_successful_switch_keeps_original(self):
        self.run_case(False)

    def test_failed_health_check_restores_application_frontend_and_units(self):
        self.run_case(True)


if __name__ == '__main__':
    unittest.main()
