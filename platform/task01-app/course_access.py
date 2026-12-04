"""Classroom roles and sessions for the local course portal."""

from collections import deque
from hashlib import scrypt
from hmac import compare_digest
from http.cookies import SimpleCookie
import json
import re
import secrets
from threading import Lock
from time import monotonic


STUDENT_COOKIE = 'edge_course_student'
TEACHER_COOKIE = 'edge_course_teacher'
TEACHER_URL = '/courses/teacher'
SESSION_SECONDS = 12 * 60 * 60


def cookie_value(headers, name):
    jar = SimpleCookie()
    try:
        jar.load(headers.get('Cookie', ''))
    except ValueError:
        return ''
    return jar[name].value if name in jar else ''


def cookie_header(role, value):
    name, path = (TEACHER_COOKIE, TEACHER_URL) if role == 'teacher' else (STUDENT_COOKIE, '/')
    age = SESSION_SECONDS if value else 0
    return f'{name}={value}; Path={path}; Max-Age={age}; HttpOnly; SameSite=Strict'


def password_key(password, salt):
    return scrypt(password.encode('utf-8'), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


class CourseAccess:
    def __init__(self, settings, answers_file, teacher_profile=None):
        self.settings = settings
        self.answers = {int(key): code for key, code in json.loads(
            answers_file.read_text(encoding='utf-8')).items()}
        if set(self.answers) != set(range(1, 10)):
            raise ValueError('教师参考答案必须包含九项实验。')
        self.lock = Lock()
        self.sessions = {}
        self.failures = {'teacher': deque(), 'student': deque()}
        self.bootstrap = None
        provisioned = None
        if teacher_profile is not None:
            profile = json.loads(teacher_profile.read_text(encoding='utf-8'))
            salt, key = profile.get('teacher_salt'), profile.get('teacher_key')
            if (not isinstance(salt, str) or not re.fullmatch(r'[0-9a-f]{32}', salt)
                    or not isinstance(key, str) or not re.fullmatch(r'[0-9a-f]{128}', key)):
                raise ValueError('统一教师口令配置无效。')
            provisioned = {'teacher_salt': salt, 'teacher_key': key}
        if settings.exists():
            self.config = json.loads(settings.read_text(encoding='utf-8'))
            if provisioned and any(self.config.get(name) != value for name, value in provisioned.items()):
                self.config.update(provisioned)
                self.save(self.config)
        else:
            self.config = {
                'student_code': f'{secrets.randbelow(10000):04d}',
                'student_requires_code': True,
            }
            settings.parent.mkdir(parents=True, exist_ok=True)
            if provisioned:
                self.config.update(provisioned)
            else:
                teacher = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(8))
                salt = secrets.token_hex(16)
                self.config.update(teacher_salt=salt, teacher_key=password_key(teacher, salt))
                self.bootstrap = settings.with_name('教师首次登录口令.txt')
                self.bootstrap.write_text(teacher + '\n', encoding='ascii')
            self.save(self.config)

    def save(self, config):
        temporary = self.settings.with_suffix('.tmp')
        temporary.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
        temporary.replace(self.settings)

    def student_settings(self):
        with self.lock:
            return self.config['student_requires_code'], self.config['student_code']

    def set_student_settings(self, requires_code, code):
        if not re.fullmatch(r'[0-9]{4}', code):
            raise ValueError('学生口令须为 4 位数字。')
        with self.lock:
            config = dict(self.config, student_requires_code=requires_code, student_code=code)
            self.save(config)
            self.config = config

    def login(self, role, code, old_student='', old_teacher=''):
        if role not in ('student', 'teacher') or len(code) > 64:
            return '', 403
        with self.lock:
            now = monotonic()
            failures = self.failures[role]
            while failures and now - failures[0] >= 60:
                failures.popleft()
            if len(failures) >= 6:
                return '', 429
            if role == 'teacher':
                valid = compare_digest(password_key(code, self.config['teacher_salt']),
                                       self.config['teacher_key'])
            else:
                valid = (not self.config['student_requires_code'] or
                         (code.isascii() and compare_digest(code, self.config['student_code'])))
            if not valid:
                failures.append(now)
                return '', 403
            failures.clear()
            for expired in [key for key, (_, end) in self.sessions.items() if end <= now]:
                self.sessions.pop(expired, None)
            for previous in (old_student, old_teacher):
                self.sessions.pop(previous, None)
            secret = secrets.token_urlsafe(32)
            self.sessions[secret] = (role, now + SESSION_SECONDS)
            return secret, 303

    def valid(self, role, secret):
        if role == 'student':
            return True  # student password gate disabled
        with self.lock:
            record = self.sessions.get(secret)
            return bool(record and record[0] == role and record[1] > monotonic())

    def logout(self, secret):
        with self.lock:
            self.sessions.pop(secret, None)
