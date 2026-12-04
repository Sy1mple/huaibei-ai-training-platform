"""Bounded real SDK checks, with no fabricated QR or acoustic wake success."""
from pathlib import Path
import sys,json,time,subprocess,wave
ROOT=Path('/home/nvidia/ai-course/backend/course_content/task08-application')
sys.path.insert(0,str(ROOT))
from application_sdk import TicketSDK,ServiceSDK,voice,save
DEST=ROOT/'hardware-acceptance'/time.strftime('%Y%m%d-%H%M%S');DEST.mkdir(parents=True)
if len(sys.argv)>1 and sys.argv[1]=='camera':
    folder=Path(sys.argv[2]);sdk=TicketSDK(folder)
    path=sdk.capture();result=sdk.scan(path)
    save(folder/'camera.json',{'capture':'passed','source':'modified_camera_sdk','image':str(path),'scan':result})
    sys.exit(0)
report={'time':time.strftime('%Y-%m-%d %H:%M:%S'),'directory':str(DEST)}
try:
    p=subprocess.run([sys.executable,__file__,'camera',str(DEST/'camera')],capture_output=True,text=True,timeout=50)
    if p.returncode:raise RuntimeError((p.stdout+'\n'+p.stderr)[-1500:])
    report['camera']=json.loads((DEST/'camera/camera.json').read_text())
except Exception as e:report['camera']={'capture':'failed','error':str(e)}
print('CAMERA',json.dumps(report['camera'],ensure_ascii=False),flush=True)
sdk=ServiceSDK(DEST/'voice')
try:
    path=sdk.record(3);rate,audio=voice.read_audio(path);stats=voice.stats(audio,rate)
    report['recording']={'channel':'passed','signal_quality':'near_silence' if stats['rms']<.001 else 'signal_present','stats':stats,'file':str(path)}
    if stats['rms']>=.001:report['live_asr']=sdk.recognize(path)
    else:report['live_asr']={'status':'not_scored','reason':'录音接近静音，不能作为识别正确性验收'}
except Exception as e:report['recording']={'channel':'failed','error':str(e)}
print('RECORDING',json.dumps(report.get('recording'),ensure_ascii=False),flush=True)
try:
    result=sdk.wake(5)
    report['wake']={'status':'passed' if result.get('detected') else 'not_observed','result':result}
except Exception as e:report['wake']={'status':'failed','error':str(e)}
try:
    audio=sdk.synthesize('实训八和实训九测试完成。')
    with wave.open(str(audio)) as f:assert f.getnframes()>0
    report['tts']={'synthesis':'passed','file':str(audio),'speaker_playback':'not_run'}
except Exception as e:report['tts']={'synthesis':'failed','error':str(e)}
save(DEST/'hardware-validation.json',report);save(ROOT/'hardware-validation.json',report)
print('HARDWARE_REPORT',json.dumps(report,ensure_ascii=False),flush=True)
