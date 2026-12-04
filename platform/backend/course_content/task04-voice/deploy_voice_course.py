"""Narrow deployment; preserve other courses and back up replaced task 4 assets."""
from pathlib import Path
import json,shutil,time,ast,hashlib,re
BASE=Path('/home/nvidia/ai-course');ROOT=BASE/'backend/course_content/task04-voice'
stamp=time.strftime('%Y%m%d-%H%M%S');BACKUP=BASE/'backups'/('task04-voice-'+stamp);BACKUP.mkdir(parents=True)
changed=[]
def replace(path,text):
    path=Path(path)
    relative=path.relative_to(BASE);save=BACKUP/relative;save.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():shutil.copy2(path,save)
    temp=path.with_name(path.name+'.voice-tmp');temp.write_text(text,encoding='utf-8');temp.replace(path)
    changed.append(str(relative))
validation=json.loads((ROOT/'validation.json').read_text());assert validation['status']=='passed' and validation['chapters_executed']==14
manifest=json.loads((ROOT/'chapters.json').read_text());manifest['validation']=validation
replace(ROOT/'chapters.json',json.dumps(manifest,ensure_ascii=False,indent=2))
old=json.loads((BASE/'backend/course_content/task04-basics/chapters.json').read_text())
newnames={c['notebook'] for c in manifest['chapters']}|{manifest['index_notebook']}
for target in [BASE/'实验工作区/实验04',BASE/'backend/notebooks']:
    target.mkdir(parents=True,exist_ok=True)
    for name in [c['notebook'] for c in old['chapters']]:
        src=target/name
        if src.exists() and name not in newnames:
            saved=BACKUP/src.relative_to(BASE);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,saved);src.unlink()
    for name in newnames:replace(target/name,(ROOT/'notebooks'/name).read_text())
path=BASE/'backend/chapter_routes.py';text=path.read_text();assert text.count('course_content/task04-basics/chapters.json')==1
text=text.replace('course_content/task04-basics/chapters.json','course_content/task04-voice/chapters.json');ast.parse(text);replace(path,text)
path=BASE/'backend/courses.json';courses=json.loads(path.read_text());course=next(c for c in courses if c['id']==4)
course.update(category='USB语音应用',objectives='独立使用USB语音设备，完成语音识别、唤醒、降噪、增强、远程监听与知识对话实训。',
    skills=['USB录音与PCM','语音降噪与增强','硬件唤醒与声源角度','离线GPU语音识别','远程监听与离线知识对话'],
    chapters=[c['title'] for c in manifest['chapters']],deliverable='原始及处理音频、识别文本、唤醒事件、参数图表、对话历史与验收报告',version='4.0',implementation='independent_usb_voice_practicals')
replace(path,json.dumps(courses,ensure_ascii=False,indent=2))
path=BASE/'task01-app/web/training.js';text=path.read_text();start=text.index(" 4: {title:");end=text.index(" 5: {title:",start)
block=""" 4: {title: '智能边缘设备基础应用', cat: 'USB语音应用', saveDir: 'task04-voice-小节号-学号-时间',
  results: ['原始、带噪、降噪与增强WAV，波形、频谱和指标', 'GPU识别文本、真实唤醒事件、远程任务、对话历史和实验报告'],
  limits: '上方14节独立Notebook围绕USB语音设备设计。默认公开音频，支持上传WAV和手动USB录音；远程唤醒指远程发起开发板限时监听，唤醒词为小微小微。对话使用离线知识库，尚未部署生成式大模型；现场唤醒与声源角度需真实事件验收。',
  tabs: [
   {name: '录音、降噪与增强', intro: '每节包含原理、可运行示例、参数对比、独立编程和结果报告。切换输入方式会清除入口旧输出。', items: [NB(['00 USB语音设备与SDK通道认识', '01 USB录音与PCM音频格式', '02 语音质量检查与活动分段', '03 语音降噪与谱减算法', '04 语音增强与有界自动增益', '05 降噪增强的效果评估与失败分析'])]},
   {name: '唤醒、识别与远程监听', intro: '区分协议教学帧、真实硬件事件、远程请求完成和设备实际唤醒。', items: [NB(['06 语音唤醒协议与串口拆包', '07 真实语音唤醒与声源角度', '08 离线GPU语音识别与文本校验', '09 语音远程唤醒与任务状态查询'])]},
   {name: '语音对话与综合验收', intro: '支持公开文件、上传语音及手动现场录音。保留原始识别错误，未知问题转交教师。', items: [NB(['10 语音智能对话与上下文管理', '11 语音合成与USB音频播报', '12 语音输入到对话回答的完整实验', '13 语音功能综合验收与故障排查'])]}
  ]},
"""
replace(path,text[:start]+block+text[end:])
path=BASE/'task01-app/web/training.html';text=path.read_text();text=re.sub(r'(/training.js\?v=)[^"\s]+',r'\g<1>task04-voice-'+stamp,text);replace(path,text)
deployment={'backup':str(BACKUP),'changed':changed,'chapters':14,'cells':sum(c['cells'] for c in manifest['chapters'])}
(ROOT/'deployment.json').write_text(json.dumps(deployment,ensure_ascii=False,indent=2));print(json.dumps(deployment,ensure_ascii=False))
