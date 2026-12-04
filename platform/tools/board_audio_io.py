"""Explicit board USB audio routing, compatible with ALSA and board PulseAudio."""
from pathlib import Path
import subprocess,shutil,wave,os,select,time,re
SPEAKER='plughw:CARD=Device,DEV=0'
MICROPHONE='plughw:CARD=L6Microphone,DEV=0'
def pulse_endpoint(kind):
    if not shutil.which('pactl'):return None
    r=subprocess.run(['pactl','list','short',kind],capture_output=True,text=True,timeout=4)
    if r.returncode:return None
    needle='C-Media_Electronics_Inc._USB_Audio_Device' if kind=='sinks' else 'ListenGo_Circular_6-Microphone'
    matches=[line.split()[1] for line in r.stdout.splitlines() if needle in line and len(line.split())>=2 and '.monitor' not in line]
    return matches[0] if len(matches)==1 else None
def set_volume(percent=100):
    if isinstance(percent,bool) or not isinstance(percent,(int,float)) or not 0<=percent<=100:raise ValueError('音量必须为0～100')
    value=int(percent);sink=pulse_endpoint('sinks')
    if sink:
        subprocess.run(['pactl','set-sink-mute',sink,'0'],check=True,capture_output=True,text=True,timeout=4)
        subprocess.run(['pactl','set-sink-volume',sink,str(value)+'%'],check=True,capture_output=True,text=True,timeout=4)
    else:subprocess.run(['amixer','-q','-c','Device','sset','PCM',str(value)+'%','unmute'],check=True,capture_output=True,text=True,timeout=5)
    return dict(device='board_usb_speaker',volume_percent=value,backend='board_pulseaudio' if sink else 'board_alsa',endpoint=sink or SPEAKER)
def volume():
    sink=pulse_endpoint('sinks')
    args=['pactl','get-sink-volume',sink] if sink else ['amixer','-c','Device','sget','PCM']
    r=subprocess.run(args,check=True,capture_output=True,text=True,timeout=5)
    return [int(v) for v in re.findall(r'(\d+)%',r.stdout)]
def play(path,percent=100):
    path=Path(path)
    with wave.open(str(path)) as f:seconds=f.getnframes()/f.getframerate()
    if not 0<seconds<=120:raise ValueError('播放音频须为0～120秒WAV')
    info=set_volume(percent)
    args=['paplay','--device='+info['endpoint'],str(path)] if info['backend']=='board_pulseaudio' else ['aplay','-q','-D',SPEAKER,str(path)]
    subprocess.run(args,check=True,capture_output=True,text=True,timeout=seconds+8)
    return dict(info,status='playback_command_completed',seconds=seconds)
def record(path,seconds=5,device=MICROPHONE):
    if isinstance(seconds,bool) or not isinstance(seconds,(int,float)) or not 1<=seconds<=30:raise ValueError('录音须为1～30秒')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    source=pulse_endpoint('sources') if device==MICROPHONE else None
    if not source:
        subprocess.run(['arecord','-q','-D',device,'-f','S16_LE','-r','16000','-c','1','-d',str(seconds),str(path)],check=True,timeout=seconds+5)
        return {'backend':'board_alsa','endpoint':device}
    process=subprocess.Popen(['parec','--device='+source,'--format=s16le','--rate=16000','--channels=1','--raw'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    data=bytearray();expected=int(seconds*16000)*2;deadline=time.monotonic()+seconds+8
    try:
        while len(data)<expected and time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError('开发板USB麦克风录音进程提前结束')
            ready,_,_=select.select([process.stdout],[],[],min(1,max(0,deadline-time.monotonic())))
            if ready:
                block=os.read(process.stdout.fileno(),min(8192,expected-len(data)))
                if not block:break
                data.extend(block)
        if len(data)!=expected:raise TimeoutError('开发板USB麦克风未返回足量录音数据')
    finally:
        process.terminate()
        try:process.communicate(timeout=2)
        except subprocess.TimeoutExpired:process.kill();process.communicate()
    with wave.open(str(path),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes(data)
    return {'backend':'board_pulseaudio','endpoint':source}
