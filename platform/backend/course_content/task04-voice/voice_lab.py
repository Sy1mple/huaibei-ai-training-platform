"""Independent USB microphone and voice curriculum; no camera imports or actions."""
from pathlib import Path
import base64
import hashlib
import json
import sys
import time
import wave
import urllib.request
import numpy as np

ROOT=Path('/home/nvidia/ai-course/backend/course_content/task04-voice')
BACKEND=ROOT.parent.parent
sys.path.insert(0,str(BACKEND))
sys.path.insert(0,str(BACKEND.parent/'tools'))


def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False,
        default=lambda x:x.item() if isinstance(x,np.generic) else x.tolist()),encoding='utf-8')
    return path


def read_audio(path):
    with wave.open(str(path)) as f:
        if f.getcomptype()!='NONE' or f.getsampwidth()!=2:
            raise ValueError('请上传未压缩PCM16 WAV')
        rate=f.getframerate();channels=f.getnchannels()
        x=np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(np.float32)/32768
    if not len(x) or not 8000<=rate<=96000 or len(x)/channels/rate>30:
        raise ValueError('音频必须非空、8～96kHz且不超过30秒')
    x=x.reshape(-1,channels).mean(axis=1)
    if rate!=16000:
        x=np.interp(np.arange(round(len(x)*16000/rate))/16000,np.arange(len(x))/rate,x).astype(np.float32)
    return 16000,x


def write_audio(path,x,rate=16000):
    x=np.asarray(x,float)
    if x.ndim!=1 or not np.isfinite(x).all():raise ValueError('音频必须是一维有限数值数组')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with wave.open(str(path),'wb') as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate)
        f.writeframes((np.clip(x,-1,32767/32768)*32768).astype('<i2').tobytes())
    return path


def stats(x,rate=16000):
    x=np.asarray(x,float)
    if not x.size:return dict(samples=0,duration_s=0.,rms=0.,peak=0.,dbfs=None,clipped_ratio=0.)
    rms=float(np.sqrt(np.mean(x*x)))
    return dict(samples=len(x),duration_s=len(x)/rate,rms=rms,peak=float(np.abs(x).max()),
                dbfs=20*np.log10(rms) if rms>0 else None,clipped_ratio=float((np.abs(x)>=32767/32768).mean()))


def sample():
    meta=json.loads((ROOT/'assets/sources.json').read_text(encoding='utf-8'))
    rate,x=read_audio(ROOT/'assets/mandarin.wav')
    return rate,x,dict(source='public_audio',file=str(ROOT/'assets/mandarin.wav'),**meta['mandarin'])


def plot_audio(x,rate=16000,title='Audio',path=None):
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(10,2.8))
    axes[0].plot(np.arange(len(x))/rate,x,lw=.5);axes[0].set(xlabel='Time (s)',ylabel='Amplitude',title=title)
    n=min(len(x),16000);freq=np.fft.rfftfreq(n,1/rate)
    axes[1].plot(freq,20*np.log10(np.abs(np.fft.rfft(x[:n]*np.hanning(n)))+1e-8));axes[1].set(xlabel='Hz',ylabel='Magnitude (dB)',xlim=(0,8000))
    fig.tight_layout()
    if path:fig.savefig(path)
    plt.show();plt.close(fig)


def frames(x,size=320,hop=160):
    if size<=0 or hop<=0:raise ValueError('帧长与步长必须为正数')
    x=np.asarray(x);padded=np.pad(x,(0,max(0,size-len(x))))
    return np.stack([padded[i:i+size] for i in range(0,len(padded)-size+1,hop)])


def add_noise(clean,snr_db=5,seed=42):
    clean=np.asarray(clean,float)
    rng=np.random.default_rng(seed);noise=rng.normal(size=clean.shape)
    power=np.mean(clean**2)
    noise*=np.sqrt(power/(10**(snr_db/10)*max(np.mean(noise**2),1e-12)))
    return clean+noise,noise


def snr(clean,test):
    clean,test=np.asarray(clean,float),np.asarray(test,float)
    if clean.shape!=test.shape:raise ValueError('SNR需同长度配对参考')
    signal=np.mean(clean**2);error=np.mean((test-clean)**2)
    return None if signal==0 or error==0 else float(10*np.log10(signal/error))


def spectral_denoise(x,noise_reference,strength=1.,floor=.1):
    """Educational spectral subtraction, not a claim about the vendor's built-in DSP."""
    x=np.asarray(x,float);noise_reference=np.asarray(noise_reference,float)
    if not x.size or not noise_reference.size:raise ValueError('音频和噪声参考不能为空')
    if not 0<=strength<=4 or not 0<=floor<=1:raise ValueError('降噪参数超出范围')
    n,hop=512,256;window=np.hanning(n)
    noise_frames=frames(noise_reference,n,hop)
    noise_mag=np.abs(np.fft.rfft(noise_frames*window,axis=1)).mean(axis=0)
    padded=np.pad(x,(n,n));out=np.zeros_like(padded);norm=np.zeros_like(padded)
    for i in range(0,len(padded)-n+1,hop):
        spectrum=np.fft.rfft(padded[i:i+n]*window);mag=np.abs(spectrum)
        gain=np.maximum(floor,1-strength*noise_mag/np.maximum(mag,1e-9))
        out[i:i+n]+=np.fft.irfft(spectrum*gain,n)*window;norm[i:i+n]+=window**2
    out/=np.maximum(norm,1e-9)
    return out[n:n+len(x)].astype(np.float32)


def enhance(x,target_rms=.1,max_gain=4.):
    """DC removal, bounded RMS gain and a soft limiter; no speech recovery claims."""
    x=np.asarray(x,float)
    if not x.size or not np.isfinite(x).all():raise ValueError('无效音频')
    centered=x-x.mean();rms=np.sqrt(np.mean(centered**2))
    gain=min(max_gain,target_rms/max(rms,1e-8))
    return np.tanh(centered*gain/.95)*.95,dict(gain=float(gain),input_rms=float(rms),target_rms=target_rms)


def asr(path):
    import speech
    return speech.transcribe(path)


def api(endpoint,body=None,base='http://127.0.0.1:8780/api/v2'):
    raw=json.dumps(body).encode() if body is not None else None
    req=urllib.request.Request(base.rstrip('/')+'/'+endpoint.lstrip('/'),raw,{'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=15) as r:return json.load(r)


def remote_job(task,body=None,base='http://127.0.0.1:8780/api/v2',timeout=60):
    job=api('speech',dict(body or {},task=task),base);deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        job=api('jobs/'+job['id'],base=base)
        if job['status']=='completed':return job
        if job['status']=='failed':raise RuntimeError(job.get('error','语音任务失败'))
        time.sleep(.2)
    raise TimeoutError('任务仍未结束，请按任务ID查询，避免重复启动监听')


def decode(data):
    from microphone_smoke import decode_frames
    return decode_frames(data)


def teaching_wake(angle=90,message_id=7):
    """Explicit protocol fixture, never presented as a real wake event."""
    payload=json.dumps({'content':{'info':{'ivw':{'angle':angle}}}}).encode()
    header=b'\xa5\x01\x04'+len(payload).to_bytes(2,'little')+message_id.to_bytes(2,'little')
    data=header+payload
    return data+bytes([(-sum(data))&255])


class StreamDecoder:
    def __init__(self):self.buffer=bytearray()
    def feed(self,chunk):
        self.buffer.extend(chunk);out=[]
        while True:
            start=self.buffer.find(b'\xa5\x01')
            if start<0:
                self.buffer[:]=self.buffer[-1:] if self.buffer[-1:]==b'\xa5' else b'';break
            del self.buffer[:start]
            if len(self.buffer)<7:break
            length=int.from_bytes(self.buffer[3:5],'little')
            if length>8192:del self.buffer[0];continue
            end=length+8
            if len(self.buffer)<end:break
            packet=bytes(self.buffer[:end]);parsed=decode(packet)
            if parsed:out.extend(parsed);del self.buffer[:end]
            else:del self.buffer[0]
        return out


def cer(reference,hypothesis):
    reference=''.join(str(reference).split());hypothesis=''.join(str(hypothesis).split())
    if not reference:raise ValueError('没有人工参考文本不能计算CER')
    row=list(range(len(hypothesis)+1))
    for i,a in enumerate(reference,1):
        nxt=[i]
        for j,b in enumerate(hypothesis,1):nxt.append(min(nxt[-1]+1,row[j]+1,row[j-1]+(a!=b)))
        row=nxt
    return row[-1]/len(reference)


class Dialogue:
    """Offline, explainable knowledge dialogue; not a generative LLM."""
    def __init__(self):self.topic=None;self.turns=[]
    def answer(self,text):
        text=str(text).strip()
        if '退出' in text or text.lower()=='exit':self.topic=None;result={'status':'ended','answer':'本次对话已结束。'}
        elif '唤醒' in text:self.topic='wake';result={'status':'answered','answer':'设备唤醒词是小微小微。真实唤醒需读取麦克风硬件事件。'}
        elif '降噪' in text:self.topic='denoise';result={'status':'answered','answer':'本课程提供谱减降噪实验，请对比原音频、带噪音频和处理结果。'}
        elif '增强' in text:self.topic='enhance';result={'status':'answered','answer':'增强实验包含去直流、有界增益和限幅，不能恢复已削波的信息。'}
        elif ''.join(c for c in text if c.isalnum()) in {'怎么做','具体怎么做','如何操作','继续','继续说怎么做'} and self.topic:
            result={'status':'answered','answer':{'wake':'在真实唤醒小节开启限时监听，再说小微小微，检查事件和角度。','denoise':'先选择噪声参考，再调整强度，比较SNR、试听和转写，不能只看能量降低。','enhance':'调整目标RMS和最大增益，试听并检查峰值及削波比例。'}[self.topic]}
        else:result={'status':'handoff','answer':'当前离线知识库不能回答该问题，请换一种问法或联系教师。'}
        result.update(engine='offline_knowledge_dialogue',generative_llm=False,topic=self.topic)
        self.turns.append(dict(question=text,**result));return result


def set_playback_volume(percent=100):
    import board_audio_io
    return board_audio_io.set_volume(percent)


def board_audio(data=None,rate=None,filename=None,normalize=False):
    """Manual playback on the board's USB speaker; never create browser audio."""
    import ipywidgets as w
    import subprocess,tempfile
    if filename is not None:
        sample_rate,samples=read_audio(filename)
    else:
        sample_rate=int(rate or 16000)
        samples=np.asarray(data,dtype=np.float32).copy()
    if samples.ndim!=1 or not samples.size or not np.isfinite(samples).all():
        raise ValueError('播放音频必须为非空、单声道、有限数值数组')
    duration=len(samples)/sample_rate
    if not 8000<=sample_rate<=96000 or duration>30:
        raise ValueError('开发板播放支持8～96kHz、不超过30秒的音频')
    device='plughw:CARD=Device,DEV=0'
    play=w.Button(description='开发板播放',icon='play',button_style='info')
    volume=w.IntSlider(value=100,min=0,max=100,step=1,description='音量(%)：',continuous_update=False)
    status=w.Output()
    heading=w.HTML(f'开发板 USB 扬声器 · {duration:.2f} 秒')
    def clicked(_):
        play.disabled=True;status.outputs=();status.send_state('outputs')
        with status:
            try:
                with tempfile.TemporaryDirectory(prefix='voice-board-play-') as folder:
                    wav=write_audio(Path(folder)/'playback.wav',samples,sample_rate)
                    set_playback_volume(volume.value)
                    print('开发板 USB 音量：'+str(volume.value)+'%',flush=True)
                    print('正在从开发板 USB 扬声器播放…',flush=True)
                    import board_audio_io
                    board_audio_io.play(wav,volume.value)
                print('开发板播放完成。')
            except subprocess.CalledProcessError as error:
                print('开发板播放未完成：'+error.stderr[-500:])
            except Exception as error:
                print('开发板播放未完成：'+str(error))
            finally:play.disabled=False
    play.on_click(clicked)
    return w.VBox([heading,w.HBox([volume,play]),status])


def input_panel(namespace):
    import ipywidgets as w
    from IPython.display import display
    old=namespace.get('VOICE_INPUT')
    if isinstance(old,dict) and old.get('panel'):old['panel'].close()
    mode=w.ToggleButtons(options=[('公开音频','public'),('上传WAV','upload'),('USB麦克风录音','mic')],description='输入：')
    upload=w.FileUpload(accept='.wav',multiple=False,description='选择WAV')
    seconds=w.IntSlider(value=5,min=1,max=15,description='录音秒数')
    button=w.Button(description='加载音频',button_style='primary');output=w.Output()
    def clear(*_):
        with output:output.clear_output(wait=False)
        output.outputs=();upload.layout.display='' if mode.value=='upload' else 'none';seconds.layout.display='' if mode.value=='mic' else 'none'
        if _:namespace['INPUT_READY']=False
    def load(_):
        button.disabled=True;mode.disabled=True
        namespace['INPUT_READY']=False
        with output:
            output.clear_output(wait=False);output.outputs=()
            try:
                if mode.value=='public':rate,x,source=sample()
                elif mode.value=='upload':
                    if not upload.value:raise ValueError('请先选择WAV文件')
                    item=next(iter(upload.value.values())) if isinstance(upload.value,dict) else upload.value[0]
                    data=bytes(item['content'])
                    if len(data)>12*1024*1024:raise ValueError('WAV文件请小于12MiB且不超过30秒')
                    p=namespace['RESULTS']/('upload-'+str(time.time_ns())+'.wav');p.write_bytes(data)
                    rate,x=read_audio(p);source={'source':'uploaded_audio','file':str(p)}
                else:
                    from microphone_smoke import record_audio
                    p=namespace['RESULTS']/('microphone-'+str(time.time_ns())+'.wav')
                    print('正在录制开发板USB麦克风，不是电脑麦克风…',flush=True)
                    record_audio(p,seconds.value);rate,x=read_audio(p);source={'source':'live_usb_microphone','file':str(p)}
                namespace.update(rate=rate,audio=x,provenance=source)
                namespace['AUDIO_FILE']=write_audio(namespace['RESULTS']/'current-input.wav',x,rate)
                namespace['INPUT_READY']=True
                print(source);print(stats(x,rate));display(board_audio(x,rate=rate,normalize=False))
                print('输入已更新，请运行后面的实验单元。')
            except Exception as e:print('输入提示：',str(e))
            finally:button.disabled=False;mode.disabled=False
    mode.observe(clear,names='value');button.on_click(load);clear()
    panel=w.VBox([mode,upload,seconds,button,output]);display(panel)
    return dict(panel=panel,mode=mode,upload=upload,button=button,output=output)


def finish(results,chapter,evidence,exercise,notes):
    status='complete' if exercise=='passed' and len(notes.strip())>=40 else 'incomplete'
    report=dict(task=4,chapter=chapter,version='4.0',status=status,student_exercise=exercise,
                notes=notes,evidence=evidence,files=[p.name for p in Path(results).iterdir() if p.is_file()])
    save(Path(results)/'learning-report.json',report);return report
