"""Course adapters to installed camera, microphone and application modules."""
from pathlib import Path
import sys,json,time,csv
import numpy as np
BASE=Path('/home/nvidia/ai-course')
for p in [BASE/'backend',BASE/'task01-app',BASE/'tools',BASE/'backend/task03_rgbd',BASE/'backend/course_content/task04-voice']:sys.path.insert(0,str(p))
import ticket_runner as tickets
import service_runner as service
import voice_lab as voice

def save(path,value):return voice.save(path,value)

def play_on_board(path):
    import subprocess,wave
    with wave.open(str(path)) as f:duration=f.getnframes()/f.getframerate()
    if not 0<duration<=60:raise ValueError('开发板播放音频须为0～60秒WAV')
    subprocess.run(['aplay','-q','-D','plughw:CARD=Device,DEV=0',str(path)],check=True,timeout=duration+5)
    return {'device':'board_usb_speaker','status':'playback_command_completed','duration_s':duration}

def audio_output(data=None,rate=16000,filename=None,normalize=False):
    """Explicit board playback only; never embed browser-local audio players."""
    import ipywidgets as w
    import tempfile,wave
    if filename is None:
        folder=Path(tempfile.mkdtemp(prefix='course-audio-'))
        path=voice.write_audio(folder/'audio.wav',data,rate)
    else:path=Path(filename)
    with wave.open(str(path)) as f:description=f'{f.getframerate()} Hz · {f.getnchannels()} 声道 · {f.getnframes()/f.getframerate():.2f} 秒'
    button=w.Button(description='开发板播放',button_style='info');status=w.HTML('未播放。点击后声音从开发板USB扬声器输出。')
    def play(_):
        button.disabled=True
        try:
            status.value='正在从开发板USB扬声器播放…'
            play_on_board(path);status.value='开发板播放命令已完成，请在设备旁确认声音。'
        except Exception as e:status.value='开发板播放未完成，请检查USB声卡或扬声器。'
        finally:button.disabled=False
    button.on_click(play)
    return w.VBox([w.HTML(description),button,status])

class TicketSDK:
    """Teaching ticket ledger, with camera acquisition through modified RGB-D SDK."""
    def __init__(self,folder):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.db=self.folder/'tickets.sqlite3';tickets.setup(self.db)
        with tickets.connection(self.db) as c:c.execute('CREATE TABLE IF NOT EXISTS cancellations(code TEXT PRIMARY KEY,reason TEXT,time TEXT)')
    def issue(self,code,session='教学场次',expires=None):return tickets.issue(self.db,code,'产品体验票',session,expires)
    def lookup(self,code,session=''):
        result=tickets.lookup(self.db,code,session)
        with tickets.connection(self.db) as c:
            if c.execute('SELECT 1 FROM cancellations WHERE code=?',(code,)).fetchone():result['status']='cancelled'
        return result
    def redeem(self,code,session=''):
        code=tickets.ticket_code(code);when=tickets.timestamp()
        with tickets.connection(self.db) as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('''UPDATE tickets SET used_at=? WHERE code=? AND used_at IS NULL
                AND (expires_at IS NULL OR expires_at>?) AND (?='' OR session_name=?)
                AND NOT EXISTS(SELECT 1 FROM cancellations WHERE code=?)''',(when,code,when,session,session,code))
            ticket=tickets.fetch_ticket(c,code)
            cancelled=c.execute('SELECT 1 FROM cancellations WHERE code=?',(code,)).fetchone()
            status='accepted' if row.rowcount==1 else 'cancelled' if cancelled else tickets.ticket_status(ticket,when,session)
            event=tickets.log(c,'redeem',status,code,'course_sdk',when,session)
        return dict(status=status,ticket=ticket,event=event)
    def cancel(self,code,reason='教学作废'):
        code=tickets.ticket_code(code)
        with tickets.connection(self.db) as c:
            c.execute('BEGIN IMMEDIATE');ticket=tickets.fetch_ticket(c,code)
            status='unknown' if not ticket else 'already_used' if ticket['used_at'] else 'cancelled'
            if status=='cancelled':c.execute('INSERT OR IGNORE INTO cancellations VALUES(?,?,?)',(code,reason,tickets.timestamp()))
            tickets.log(c,'cancel',status,code,'course_sdk',tickets.timestamp())
        return dict(status=status,financial_refund=False)
    def qr(self,code):
        import cv2
        code=tickets.ticket_code(code)
        img=cv2.QRCodeEncoder_create().encode(code)
        img=cv2.copyMakeBorder(img,4,4,4,4,cv2.BORDER_CONSTANT,value=255)
        img=cv2.resize(img,None,fx=10,fy=10,interpolation=cv2.INTER_NEAREST)
        path=self.folder/(code+'.png');assert cv2.imwrite(str(path),img);return path
    def scan(self,path):
        import cv2
        image=cv2.imread(str(path))
        if image is None:raise ValueError('无法读取图片')
        content,_,_=cv2.QRCodeDetector().detectAndDecode(image)
        return tickets.scan(self.db,content or None,'image')
    def capture(self,mode='640x480@30'):
        import rgbd_lab
        target=self.folder/('sdk-camera-'+str(time.time_ns()))
        rgbd_lab.capture_sequence(target,count=1,mode=mode)
        frame=rgbd_lab.load_sequence(target)[0]
        import cv2
        path=target/'qr-input.png';assert cv2.imwrite(str(path),frame['bgr']);return path
    def ledger(self):return tickets.ledger(self.db,full=True)

class ServiceSDK:
    """FAQ retrieval + installed speech engine and USB microphone SDK adapter."""
    def __init__(self,folder):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.rows=service.validate_knowledge(json.loads((service.RESOURCES/'faq.json').read_text()))
        self.history=[];self.last=None
    def query(self,text,threshold=.35):
        if text.strip()=='退出':self.last=None;result=dict(status='ended',answer='本次服务已结束。',faq_id=None)
        elif text.strip() in ('再说一遍','继续') and self.last:result=dict(self.last,context_used=True)
        else:result=service.rank(self.rows,text,threshold)
        if result['status']=='answer':self.last=result
        elif result['status']=='handoff':self.last=None
        result=dict(result,engine='offline_faq_retrieval',generative_llm=False)
        self.history.append(dict(input=text,**result));return result
    def recognize(self,path):return voice.asr(path)
    def record(self,seconds=5):
        from microphone_smoke import record_audio
        p=self.folder/('usb-'+str(time.time_ns())+'.wav');record_audio(p,seconds);return p
    def wake(self,seconds=10):
        import speech
        return speech.wake(seconds)
    def synthesize(self,text):
        import speech
        return Path(speech.synthesize(text,self.folder/('reply-'+str(time.time_ns())+'.wav')))
    def dialogue(self,path):
        transcript=self.recognize(path);reply=self.query(transcript['text'])
        return dict(transcript=transcript,reply=reply,audio=str(self.synthesize(reply['answer'])))

def panel(ns,task):
    import ipywidgets as w
    from IPython.display import display,Image
    old=ns.get('INPUT_PANEL')
    if isinstance(old,dict):old['panel'].close()
    source=w.ToggleButtons(options=[('配套示例','sample'),('上传文件','upload'),('开发板SDK采集','device')],description='输入方式：')
    upload=w.FileUpload(accept='.png,.jpg,.jpeg' if task==8 else '.wav',multiple=False)
    button=w.Button(description='加载并预览',button_style='primary');out=w.Output()
    def clear(*args):
        out.outputs=();out.send_state('outputs')
        upload.layout.display='' if source.value=='upload' else 'none'
        if args:ns['INPUT_READY']=False
    def load(_):
        clear();ns['INPUT_READY']=False;source.disabled=True;button.disabled=True
        with out:
            try:
                if source.value=='sample':p=ns['SAMPLE']
                elif source.value=='device':p=ns['sdk'].capture() if task==8 else ns['sdk'].record(5)
                else:
                    if not upload.value:raise ValueError('请先选择文件')
                    item=next(iter(upload.value.values())) if isinstance(upload.value,dict) else upload.value[0]
                    raw=bytes(item['content'])
                    if len(raw)>12*1024*1024:raise ValueError('文件超过12MiB')
                    p=ns['RESULTS']/('upload-'+str(time.time_ns())+('.png' if task==8 else '.wav'));p.write_bytes(raw)
                    if task==9:
                        r,x=voice.read_audio(p);p=voice.write_audio(ns['RESULTS']/'normalized.wav',x,r)
                ns['INPUT_FILE']=p;ns['INPUT_READY']=True
                print('输入来源：',source.value,'文件：',p)
                if task==8:display(Image(filename=str(p)))
                else:
                    if source.value=='sample':print('这是开发板上已保存的公开语音文件，不调用电脑麦克风。')
                    display(audio_output(filename=str(p)))
            except Exception as e:print('输入提示：',e)
            finally:source.disabled=False;button.disabled=False
    source.observe(clear,names='value');button.on_click(load);clear()
    ui=w.VBox([source,upload,button,out]);display(ui)
    return dict(panel=ui,source=source,button=button,output=out,upload=upload)
