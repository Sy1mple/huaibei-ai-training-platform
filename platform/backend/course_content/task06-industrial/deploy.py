from pathlib import Path
import json,shutil,time,re,ast,hashlib
BASE=Path('/home/nvidia/ai-course');BACKUP=BASE/'backups'/('task06-07-'+time.strftime('%Y%m%d-%H%M%S'));manifests={}
def write(p,data):
    if isinstance(data,str):data=data.encode()
    if p.exists():
        dest=BACKUP/p.relative_to(BASE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.industrial-tmp');tmp.write_bytes(data);tmp.replace(p)
for task in [6,7]:
    root=BASE/f'backend/course_content/task{task:02d}-industrial';m=json.loads((root/'chapters.json').read_text());v=json.loads((root/'validation.json').read_text());assert v['status']=='passed'
    m['validation']=v
    for c in m['chapters']:c['sha256']=hashlib.sha256((root/'notebooks'/c['notebook']).read_bytes()).hexdigest()
    m['capabilities']=(['product_roi','defect_segmentation_classical_baseline','quality_decision','evaluation','voice_query','board_tts'] if task==6 else ['gpu_person_detection','gpu_pose','rgbd_distance','danger_zone','temporal_alarm','event_video','voice_query','board_tts'])
    m['limitations']=(['质检算法为传统参考残差基线，并非已训练工业缺陷DNN','现场产品需重新采集合格参考并验证','像素面积未标定为实际物理面积'] if task==6 else ['距离为摄像头近似轴向Z，并非人员到任意机器的欧氏距离','姿态分析不等于经过训练验证的跌倒识别','默认短序列，不代表长时间生产验收'])
    write(root/'chapters.json',json.dumps(m,ensure_ascii=False,indent=2));manifests[task]=m
    for file in (root/'notebooks').glob('*.ipynb'):
        for folder in [BASE/f'实验工作区/实验{task:02d}',BASE/'backend/notebooks']:write(folder/file.name,file.read_bytes())
p=BASE/'backend/chapter_routes.py';s=p.read_text()
s,n=re.subn(r'\(01(?:\|0[1-9])+\)',lambda m:'('+ '|'.join(dict.fromkeys(m[0][1:-1].split('|')+['06','07']))+')',s);assert n==1
anchor="    if course == '04':";assert anchor in s
s=s.replace(anchor,"    if course in ('06', '07'):\n        manifest_path = ROOT/f'course_content/task{course}-industrial/chapters.json'\n"+anchor,1);ast.parse(s);write(p,s)
p=BASE/'task01-app/web/chapter-catalog.js';s=p.read_text();s=re.sub(r"\[(?:'0[1-9]'\s*,?\s*)+\]",lambda m:'['+', '.join(dict.fromkeys(re.findall("'0[1-9]'",m[0])+["'06'","'07'"]))+']',s);write(p,s)
p=BASE/'backend/courses.json';courses=json.loads(p.read_text())
for task,m in manifests.items():
    c=next(c for c in courses if c['id']==task);c.update(chapters=[r['title'] for r in m['chapters']],version='4.0',implementation='industrial_application_notebooks',objectives=('从公开缺陷数据、产品定位、异常分割、OK/NG到误漏检评估与语音反馈，搭建可复查质检教学系统。' if task==6 else '复用GPU人员和姿态模型，结合RGB-D距离、危险区域、连续帧确认、事件留档与语音查询搭建监控教学系统。'),skills=(['产品定位','缺陷分割基线','合格判定','误漏检评估','SDK输入与语音查询'] if task==6 else ['GPU人员与姿态检测','深度距离','危险区域','告警状态机','事件视频与语音查询']),deliverable=('缺陷掩码、产品结果、误检漏检清单和实验报告' if task==6 else '人员距离、区域及告警记录、叠加视频和实验报告'))
write(p,json.dumps(courses,ensure_ascii=False,indent=2))
p=BASE/'task01-app/web/training.js';s=p.read_text();a=s.index(' 6: {title:');b=s.index(' 8: {title:',a);blocks=[]
for task,m in manifests.items():
    label='视觉质检与语音应用' if task==6 else 'RGB-D安全监控与语音应用'
    limits=('公开缺陷数据、参考残差基线、缺陷掩码、OK/NG与独立测试。基线不是工业缺陷深度模型；现场产品需要重建参考与验证。' if task==6 else '复用实训3 GPU人员与姿态模型。距离为相机轴向Z；姿态规则不是已验证的跌倒识别。提供区域告警、连续帧确认、事件视频及语音查询。')
    intro='默认公开文件，不自动采集；支持上传图片和修改版摄像头SDK。语音复用实训4、9，播放明确从开发板USB扬声器输出。'
    points=json.dumps([f"{c['index']:02d} {c['title']}" for c in m['chapters']],ensure_ascii=False)
    blocks.append(f" {task}: {{title: {json.dumps(m['title'],ensure_ascii=False)}, cat: {json.dumps(label,ensure_ascii=False)}, saveDir: 'task{task:02d}-小节号-时间', results: ['输入、参数、图像、事件、评估与实验报告'], limits: {json.dumps(limits,ensure_ascii=False)}, tabs: [{{name: '分小节应用实训', intro: {json.dumps(intro,ensure_ascii=False)}, items: [NB({points})]}}]}},\n")
write(p,s[:a]+''.join(blocks)+s[b:])
p=BASE/'task01-app/web/training.html';s=p.read_text();s=re.sub(r'(/(?:training|chapter-catalog).js\?v=)[^"\s]+',lambda m:m[1]+'task06-07-'+time.strftime('%Y%m%d%H%M%S'),s);write(p,s)
result={'status':'deployed','backup':str(BACKUP),'tasks':{t:len(m['chapters']) for t,m in manifests.items()},'cells':sum(c['cells'] for m in manifests.values() for c in m['chapters'])}
(BASE/'backend/course_content/task06-industrial/deployment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
