"""Task 1, 2, 3 and 4 chapter discovery and authenticated launch."""
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT/'task02_gpu/chapters.json'
PORTAL = 'http://127.0.0.1:8778'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


def reply(handler, data, status=200):
    raw = json.dumps(data, ensure_ascii=False).encode('utf-8')
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('Content-Length', str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def redirect(handler, location):
    handler.send_response(303)
    handler.send_header('Location', location)
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('Content-Length', '0')
    handler.end_headers()


def handle(handler, path):
    if handler.command != 'GET':
        return False
    course_match = re.match(r'^/api/v2/courses/(01|02|03|04|05|08|09|06|07)/chapters(?:/|$)', path)
    if not course_match:
        return False
    course = course_match[1]
    prefix = f'/api/v2/courses/{course}/chapters'
    manifest_path = ROOT/'course_content/task01-linux/小节清单.json' if course == '01' else MANIFEST
    if course in ('08', '09'):
        manifest_path = ROOT/f'course_content/task{course}-application/chapters.json'
    if course in ('06', '07'):
        manifest_path = ROOT/f'course_content/task{course}-industrial/chapters.json'
    if course == '04':
        manifest_path = ROOT/'course_content/task04-voice/chapters.json'
    if course == '03':
        manifest_path = ROOT/'task03_rgbd/chapters.json'
    if course == '05':
        manifest_path = ROOT/'course_content/task05-stepbuild/chapters.json'
    if not manifest_path.is_file():
        reply(handler, {'error': '章节清单尚未部署'}, 503)
        return True
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if course == '01':
        chapters = [dict(row, index=row['section'], id=str(row['section']),
                         launch_url=f"{prefix}/{row['section']:02d}/launch")
                    for row in manifest['sections']]
        manifest = dict(manifest, chapters=chapters, chapter_count=len(chapters))
    if path == prefix:
        reply(handler, manifest)
        return True
    match = re.fullmatch(re.escape(prefix)+r'/(\d{2})/launch', path)
    if not match:
        reply(handler, {'error': 'Chapter not found'}, 404)
        return True
    index = int(match[1])
    chapter = next((row for row in manifest['chapters'] if row['index']==index), None)
    if chapter is None:
        reply(handler, {'error': 'Chapter not found'}, 404)
        return True
    # Let the existing portal validate the browser session and start its owned lab.
    # Never expose a second unauthenticated Jupyter instance or a raw internal port.
    request = Request(PORTAL+f'/experiments/{course}', headers={'Cookie': handler.headers.get('Cookie', '')})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(request, timeout=30)
        response.close()
        reply(handler, {'error': '课程启动器未返回 Notebook 地址'}, 502)
    except HTTPError as response:
        target = urlsplit(response.headers.get('Location', ''))
        response.close()
        if response.code == 303 and target.path == '/courses':
            redirect(handler, '/courses')
        elif response.code == 302 and target.path.startswith(f'/student-labs/{course}/lab/tree/'):
            # Chapter filenames come only from the deployed allowlist, not query input.
            location = f'/student-labs/{course}/lab/tree/' + quote(chapter['notebook'], safe='')
            redirect(handler, location)
        else:
            reply(handler, {'error': '实验工作区暂不可用', 'portal_status': response.code}, 503)
    except (OSError, URLError) as error:
        reply(handler, {'error': '无法联系课程启动器', 'details': str(error)}, 503)
    return True
