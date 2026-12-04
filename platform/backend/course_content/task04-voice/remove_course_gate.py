"""Remove the retired course login workflow; keep per-course notebook roots."""
from pathlib import Path
import ast,shutil,time,json
BASE=Path('/home/nvidia/ai-course');APP=BASE/'task01-app'
BACKUP=BASE/'backups'/('remove-course-gate-'+time.strftime('%Y%m%d-%H%M%S'));BACKUP.mkdir(parents=True)
changed=[]
def write(name,text):
    ast.parse(text);p=APP/name;shutil.copy2(p,BACKUP/name)
    tmp=p.with_suffix('.gate-tmp');tmp.write_text(text,encoding='utf8');tmp.replace(p);changed.append(name)
s=(APP/'server.py').read_text()
s=s.replace('from course_access import CourseAccess, STUDENT_COOKIE, TEACHER_COOKIE, TEACHER_URL, cookie_header, cookie_value','from course_access import TEACHER_URL')
s=s.replace('ACCESS = None\n','')
a=s.index('    def course_secret(');b=s.index('    def do_GET(self):',a);s=s[:a]+s[b:]
a=s.index('        if ACCESS and self.headers.get',s.index('    def do_GET'))
b=s.index("        if route in ('/courses', '/courses/'):",a)
s=s[:a]+'''        route = urlparse(self.path).path
        if route == '/courses/session':
            self.send_response(204)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', '0')
            return self.end_headers()
        if route in ('/', '/courses/login', '/courses/logout') or route == TEACHER_URL or route.startswith(TEACHER_URL + '/'):
            return self.redirect('/courses')
'''+s[b:]
s=s.replace("            if ACCESS and not ACCESS.valid('student', self.course_secret('student')):\n                return self.login_page()\n",'')
s=s.replace('signed_in=bool(ACCESS)','signed_in=False')
s=s.replace("            if ACCESS and not ACCESS.valid('student', self.course_secret('student')):\n                return self.redirect('/courses')\n",'')
s=s.replace("        if ACCESS and self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':\n            return self.respond({'error': '请使用课程的本机地址。'}, 403)\n",'')
s=s.replace("        if ACCESS and route in ('/courses/login', '/courses/logout', TEACHER_URL + '/settings', TEACHER_URL + '/logout'):\n            return self.course_post(route)","        if route in ('/courses/login', '/courses/logout', TEACHER_URL + '/settings', TEACHER_URL + '/logout'):\n            return self.redirect('/courses')")
s=s.replace('global DATA, LABS, ACCESS','global DATA, LABS')
a=s.index("    answers = ROOT / 'teacher_answers.json'");b=s.index('    server = ThreadingHTTPServer',a)
s=s[:a]+'''    if args.lab_root.is_dir() and args.host != '127.0.0.1':
        parser.error('课程实训服务请绑定127.0.0.1，通过现有平台入口访问。')
'''+s[b:]
s=s.replace("portal_url = f'http://127.0.0.1:{server.server_port}' if ACCESS else None","portal_url = f'http://127.0.0.1:{server.server_port}'")
s=s.replace("        if not ACCESS:\n            print('Notebook token file:', LABS.token_file, flush=True)\n",'')
assert 'ACCESS' not in s and 'CourseAccess(' not in s
write('server.py',s)
s=(APP/'isolated_labs.py').read_text();a=s.index('        self.token_file = ');b=s.index('        self.processes = {}',a)
s=s[:a]+'''        # Open course mode requires no login token or persisted credential file.
        self.token_file = None
        self.token = '' if portal_url else secrets.token_hex(24)
'''+s[b:]
s=s.replace("headers={'Authorization': 'token ' + self.token}","headers=({'Authorization': 'token ' + self.token} if self.token else {})")
s=s.replace("        env.pop('JUPYTER_TOKEN', None)","        env.pop('JUPYTER_TOKEN_FILE', None)\n        env['JUPYTER_TOKEN'] = self.token")
s=s.replace("            'JUPYTER_TOKEN_FILE': str(self.token_file),\n",'')
s=s.replace("                '--ServerApp.identity_provider_class=lab_identity.CourseIdentity',","                '--ServerApp.identity_provider_class=lab_identity.CourseIdentity',\n                '--IdentityProvider.token=',")
write('isolated_labs.py',s)
s=(APP/'lab_identity.py').read_text();a=s.index('        session = handler.get_cookie(');b=s.index('        try:',a)
s=s[:a]+'''        request = HTTPRequest(
            os.environ['EDGE_LAB_PORTAL_URL'] + '/courses/session',
            connect_timeout=1, request_timeout=2, follow_redirects=False,
        )
'''+s[b:]
s=s.replace('from course_access import STUDENT_COOKIE\n','').replace('import re\n','')
s=s.replace('Use the course\'s browser session to authenticate course JupyterLab.','Use the open course portal for course JupyterLab identity.')
write('lab_identity.py',s)
s=(APP/'course_portal.py').read_text()
s=s.replace("('智能边缘设备基础应用', '处理深度图的兴趣区，统计有效距离。', '多模态采集')","('智能边缘设备基础应用', '独立进行语音识别、唤醒、降噪、增强与语音对话实验。', 'USB语音应用')")
# Remove password-form rendering and settings from the active portal module.
a=s.index('def login_page(');b=s.index('def teacher_answer',a)
s=s[:a]+s[b:]
write('course_portal.py',s)
result={'status':'deployed','backup':str(BACKUP),'changed':changed,'course_password_enabled':False}
(BASE/'backend/course_content/task04-voice/gate-removal.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
