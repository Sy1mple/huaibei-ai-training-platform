"""Board-side deployment; add only isolated assets and shared-page includes."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import zipfile

ROOT=Path(__file__).parent
BASE=Path('/home/nvidia/ai-course')
WEB=BASE/'task01-app/web'
ASSETS=Path('/var/www/ai-course/microcourses/v1')
NGINX=Path('/etc/nginx/conf.d/ai-course.conf')
SNIPPET=Path('/etc/nginx/snippets/ai-course-microcourses.conf')
ASSET_URL='/course-assets/microcourses/v1/'


def main():
    archive=ROOT/'media-payload.zip'
    backup=BASE/'.course-backups'/('microcourses-'+time.strftime('%Y%m%d-%H%M%S'))
    backup.mkdir(parents=True,exist_ok=False)
    changes=[]
    def save(path,raw):
        old=path.read_bytes() if path.exists() else None
        if old==raw:return
        if old is not None:
            target=backup/path.relative_to('/')
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(old)
        else:
            changes.append({'created':str(path)})
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_name(path.name+'.microcourse-tmp');temp.write_bytes(raw)
        os.chmod(temp,0o644)
        if old is not None:
            stat=path.stat();os.chown(temp,stat.st_uid,stat.st_gid)
        os.replace(temp,path)
        changes.append({'updated':str(path)})
    with zipfile.ZipFile(archive) as source:
        manifest=json.loads(source.read('manifest.json'))
        assert len(manifest['videos'])==9
        for info in source.infolist():
            assert info.filename==Path(info.filename).name and not info.is_dir()
            raw=source.read(info.filename)
            if info.filename.endswith('.mp4'):
                row=next(r for r in manifest['videos'] if r['src'].endswith('/'+info.filename))
                assert hashlib.sha256(raw).hexdigest()==row['sha256']
            save(ASSETS/info.filename,raw)
    # Read current pages at commit time, preserving other concurrent UI edits.
    for name in ['training.html','courses.html']:
        path=WEB/name;text=path.read_text()
        if 'microcourses.css' not in text:
            text=text.replace('</head>',f'<link rel="stylesheet" href="{ASSET_URL}microcourses.css?v=20261201-2"></head>',1)
        if 'microcourses.js' not in text:
            text=text.replace('</body>',f'<script defer src="{ASSET_URL}microcourses.js?v=20261201-2"></script>\n</body>',1)
        text=re.sub(r'(/course-assets/microcourses/v1/microcourses\.(?:css|js))\?v=[^"\s]+',r'\1?v=20261201-2',text)
        save(path,text.encode('utf-8'))
    snippet='''# Local course videos, served directly with HTTP byte-range support.
location ^~ /course-assets/microcourses/v1/ {
    alias /var/www/ai-course/microcourses/v1/;
    types { video/mp4 mp4; image/jpeg jpg; application/json json; application/javascript js; text/css css; }
    default_type application/octet-stream;
    autoindex off;
    add_header X-Content-Type-Options nosniff;
    add_header Cache-Control "public, max-age=3600";
}
'''
    save(SNIPPET,snippet.encode())
    config=NGINX.read_text()
    include='    include /etc/nginx/snippets/ai-course-microcourses.conf;'
    if include not in config:
        assert config.count('    client_max_body_size 32m;')==1
        config=config.replace('    client_max_body_size 32m;','    client_max_body_size 32m;\n'+include,1)
        save(NGINX,config.encode())
    subprocess.run(['nginx','-t'],check=True,capture_output=True,text=True)
    subprocess.run(['systemctl','reload','nginx'],check=True)
    report={'status':'deployed','backup':str(backup),'asset_directory':str(ASSETS),
            'videos':len(manifest['videos']),'changed_files':changes,
            'pages':['/courses']+[f'/training/{i:02d}' for i in range(1,10)],
            'service_action':'nginx reload only; existing notebook sessions retained'}
    (ROOT/'deployment.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k not in ('changed_files','pages')},ensure_ascii=False))


if __name__=='__main__':main()
