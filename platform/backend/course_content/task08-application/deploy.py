from pathlib import Path
import json,shutil,time,re,ast
BASE=Path('/home/nvidia/ai-course');BACKUP=BASE/'backups'/('task08-09-'+time.strftime('%Y%m%d-%H%M%S'))
def write(p,data):
    if isinstance(data,str):data=data.encode()
    if p.exists():
        dest=BACKUP/p.relative_to(BASE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.application-tmp');tmp.write_bytes(data);tmp.replace(p)
manifests={}
for task in [8,9]:
    root=BASE/f'backend/course_content/task{task:02d}-application';m=json.loads((root/'chapters.json').read_text());validation=json.loads((root/'validation.json').read_text());assert validation['status']=='passed'
    m['validation']=validation;write(root/'chapters.json',json.dumps(m,ensure_ascii=False,indent=2));manifests[task]=m
    for file in (root/'notebooks').glob('*.ipynb'):
        for folder in [BASE/f'实验工作区/实验{task:02d}',BASE/'backend/notebooks']:write(folder/file.name,file.read_bytes())
path=BASE/'backend/chapter_routes.py';s=path.read_text()
s,n=re.subn(r'\(01(?:\|0[1-9])+\)',lambda m:'('+ '|'.join(dict.fromkeys(m[0][1:-1].split('|')+['08','09']))+')',s);assert n==1
anchor="    if course == '04':"
assert anchor in s
s=s.replace(anchor,"    if course in ('08', '09'):\n        manifest_path = ROOT/f'course_content/task{course}-application/chapters.json'\n"+anchor,1)
ast.parse(s);write(path,s)
path=BASE/'task01-app/web/chapter-catalog.js';s=path.read_text()
s=re.sub(r"\[(?:'0[1-9]'\s*,?\s*)+\]",lambda m:'['+', '.join(dict.fromkeys(re.findall("'0[1-9]'",m[0])+["'08'","'09'"]))+']',s)
write(path,s)
path=BASE/'backend/courses.json';courses=json.loads(path.read_text())
for task,m in manifests.items():
    c=next(c for c in courses if c['id']==task)
    c.update(chapters=[c['title'] for c in m['chapters']],version='4.0',implementation='sdk_application_notebooks',objectives=('通过修改过的摄像头SDK输入完成扫码，使用数据库事务完成票券校验、核销、作废及统计。' if task==8 else '通过USB麦克风适配通道完成语音识别、唤醒，结合知识库检索、上下文和播报搭建离线客服。'),skills=(['摄像头SDK扫码','票券状态校验','SQLite事务与并发核销','票务统计'] if task==8 else ['麦克风SDK录音与唤醒','GPU语音识别','知识检索与上下文','降噪增强与播报']),deliverable=('二维码、票务数据库、操作日志、并发测试与实验报告' if task==8 else '音频、原始转写、知识库、对话记录、评估及实验报告'))
write(path,json.dumps(courses,ensure_ascii=False,indent=2))
path=BASE/'task01-app/web/training.js';s=path.read_text();a=s.index(' 8: {title:');b=s.index('\n};',s.index(' 9: {title:',a))
blocks=[]
for task,m in manifests.items():
    label='摄像头SDK与票务应用' if task==8 else '麦克风SDK与语音客服'
    limits=('扫码采集走修改过的摄像头SDK；默认教学二维码，支持上传图片。核销使用SQLite事务；作废不涉及真实资金退款。' if task==8 else '录音与硬件唤醒走USB设备适配通道，默认公开音频。识别复用Whisper CUDA，知识对话为离线FAQ检索，尚未部署生成式大模型。现场监听与扬声器播放需明确开启。')
    points=json.dumps([f"{c['index']:02d} {c['title']}" for c in m['chapters']],ensure_ascii=False)
    blocks.append(f" {task}: {{title: {json.dumps(m['title'],ensure_ascii=False)}, cat: {json.dumps(label,ensure_ascii=False)}, saveDir: 'task{task:02d}-小节号-时间', results: ['输入、参数、操作记录及实验报告'], limits: {json.dumps(limits,ensure_ascii=False)}, tabs: [{{name: '分小节应用实训', intro: '每节独立Notebook，包含示例、参数对比、异常案例、独立编程与报告。', items: [NB({points})]}}]}}")
write(path,s[:a]+',\n'.join(blocks)+s[b:])
path=BASE/'task01-app/web/training.html';s=path.read_text();s=re.sub(r'(/(?:training|chapter-catalog).js\?v=)[^"\s]+',lambda m:m[1]+'task08-09-'+time.strftime('%Y%m%d%H%M%S'),s);write(path,s)
result={'status':'deployed','backup':str(BACKUP),'tasks':{t:len(m['chapters']) for t,m in manifests.items()}}
(BASE/'backend/course_content/task08-application/deployment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
