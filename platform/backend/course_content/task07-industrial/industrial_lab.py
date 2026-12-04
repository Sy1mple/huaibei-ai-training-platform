"""Standalone quality/safety applications; installed vision and voice SDK adapters."""
from pathlib import Path
import sys,json,time,tempfile
import numpy as np
import cv2
ROOT=Path(__file__).resolve().parent
BASE=Path('/home/nvidia/ai-course');BACKEND=BASE/'backend'
for p in [BACKEND,BACKEND/'task03_rgbd',BACKEND/'course_content/task09-application',BACKEND/'course_content/task04-voice']:sys.path.insert(0,str(p))
def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else x.tolist()),encoding='utf8');return path
def show(image):
    from IPython.display import display,Image
    ok,data=cv2.imencode('.png',image);assert ok;display(Image(data=data.tobytes()))
def image(path,gray=False):
    bgr=cv2.imread(str(path),0 if gray else 1)
    if bgr is None:raise ValueError('无法解码图片')
    return bgr
def components(mask,min_area=5):
    n,labels,stats,centers=cv2.connectedComponentsWithStats((mask>0).astype('uint8'))
    out=np.zeros_like(mask,dtype='uint8');boxes=[]
    for i in range(1,n):
        x,y,w,h,area=map(int,stats[i])
        if area>=min_area:out[labels==i]=255;boxes.append(dict(box=[x,y,x+w,y+h],area_px=area,center=centers[i].tolist()))
    return out,boxes
def mask_metrics(pred,truth):
    if pred.shape!=truth.shape:raise ValueError('掩码尺寸不符')
    p,t=pred>0,truth>0;union=np.logical_or(p,t).sum();intersection=np.logical_and(p,t).sum()
    return dict(iou=float(intersection/union) if union else None,tp_px=int(intersection),fp_px=int(np.logical_and(p,~t).sum()),fn_px=int(np.logical_and(~p,t).sum()))
def confusion(truth,pred):
    a,b=np.asarray(truth,bool),np.asarray(pred,bool)
    if a.shape!=b.shape or a.ndim!=1:raise ValueError('标签须为同长度一维列表')
    tp=int((a&b).sum());fp=int((~a&b).sum());fn=int((a&~b).sum());tn=int((~a&~b).sum())
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)
class QualitySDK:
    def __init__(self,results):
        self.results=Path(results);self.data=json.loads((ROOT/'assets/dataset.json').read_text())
        self.rows=self.data['records'];self.reference=None
    def rows_for(self,split):return [r for r in self.rows if r['split']==split]
    def read(self,row):return image(ROOT/'assets'/row['image'],True),image(ROOT/'assets'/row['mask'],True)
    def fit(self):
        rows=[r for r in self.rows_for('train') if not r['defective']]
        if not rows:raise ValueError('训练集缺少合格参考')
        self.reference=np.median(np.stack([self.read(r)[0] for r in rows]),axis=0).astype('uint8')
        return dict(method='normal_reference_residual_baseline',training_normal_count=len(rows),groups=sorted({r['group'] for r in rows}))
    def score(self,gray):
        if self.reference is None:self.fit()
        gray=cv2.resize(gray,(256,640),interpolation=cv2.INTER_AREA)
        # Local contrast removes broad illumination shifts. This is a classical
        # baseline, not the task 3 person segmentation model or a trained DNN.
        def highpass(x):return x.astype('float32')-cv2.GaussianBlur(x.astype('float32'),(0,0),5)
        return np.abs(highpass(gray)-highpass(self.reference))
    def inspect(self,gray,threshold=20,min_area=12):
        score=self.score(gray);mask,regions=components((score>threshold).astype('uint8')*255,min_area)
        canvas=cv2.cvtColor(cv2.resize(gray,(256,640)),cv2.COLOR_GRAY2BGR)
        canvas[mask>0]=(canvas[mask>0]*.45+np.array([0,0,255])*.55).astype('uint8')
        for r in regions:
            x,y,x2,y2=r['box'];cv2.rectangle(canvas,(x,y),(x2,y2),(0,180,255),1)
        return dict(status='NG' if regions else 'OK',regions=regions,area_px=int((mask>0).sum()),area_ratio=float((mask>0).mean()),threshold=threshold,min_area=min_area,method='classical_reference_residual'),mask,canvas
    def evaluate(self,split='validation',threshold=20,min_area=12):
        rows=[]
        for r in self.rows_for(split):
            img,truth=self.read(r);result,mask,_=self.inspect(img,threshold,min_area)
            rows.append(dict(id=r['id'],group=r['group'],truth=r['defective'],predicted=result['status']=='NG',**mask_metrics(mask,truth)))
        return dict(split=split,threshold=threshold,min_area=min_area,classification=confusion([r['truth'] for r in rows],[r['predicted'] for r in rows]),rows=rows)
    def sample(self):
        row=next(r for r in self.rows_for('test') if r['defective']);return self.read(row)[0],dict(row,source='public_KolektorSDD')
    def capture(self,mode='640x480@30'):
        import rgbd_lab as lab
        folder=self.results/('sdk-'+str(time.time_ns()));lab.capture_sequence(folder,count=1,mode=mode)
        frame=lab.load_sequence(folder)[0];return cv2.cvtColor(frame['bgr'],cv2.COLOR_BGR2GRAY),{'source':'modified_camera_sdk','sequence':str(folder),'frame':frame}
class SafetySDK:
    def __init__(self,results):self.results=Path(results)
    def sample(self):
        import rgbd_lab as lab
        return lab.load_sequence(ROOT/'assets/tum')
    def capture(self,mode='640x480@30'):
        import rgbd_lab as lab
        folder=self.results/('sdk-'+str(time.time_ns()));lab.capture_sequence(folder,count=6,mode=mode);return lab.load_sequence(folder)
    def detect(self,frame,threshold=.45):
        import rgbd_lab as lab
        result=lab.infer(frame,'detection')
        if result.get('device')!='cuda:0' or result.get('cpu_fallback'):raise RuntimeError('要求实际GPU检测，不允许CPU回退')
        people=[dict(r,distance=lab.measure(frame,box=r['box'])) for r in result['detections'] if r['class_id']==0 and r['score']>=threshold]
        return people,result
    def pose(self,frame):
        import rgbd_lab as lab
        return lab.infer(frame,'pose')
    def overlay(self,frame,people,polygon=None):
        import rgbd_lab as lab
        out=frame['bgr'].copy()
        if polygon is not None:cv2.polylines(out,[np.asarray(polygon,np.int32)],True,(0,160,255),2)
        for p in people:
            box=p['box'];lab.draw_box(out,box,'person '+lab.distance_text(p['distance']))
        return out
def inside_zone(box,polygon):
    polygon=np.asarray(polygon,np.float32)
    if len(polygon)<3:raise ValueError('区域至少三个点')
    x1,y1,x2,y2=box;return cv2.pointPolygonTest(polygon,((x1+x2)/2,y2-1),False)>=0
def distance_rule(distance,limit=1.5):
    z=distance.get('z_m')
    if z is None or distance.get('status') not in ('ok_approximate','ok','valid','usable'):return 'unknown'
    return 'near' if z<limit else 'far'
class AlertState:
    """Zone-level confirmation; no claim of per-person identity tracking."""
    def __init__(self,on=2,off=3):
        if on<1 or off<1:raise ValueError('帧数必须为正数')
        self.on,self.off=on,off;self.hits=self.misses=0;self.active=False
    def update(self,risk):
        if risk is None:self.hits=self.misses=0;return {'status':'unknown','active':self.active,'event':None}
        self.hits=self.hits+1 if risk else 0;self.misses=0 if risk else self.misses+1
        event=None
        if not self.active and self.hits>=self.on:self.active=True;event='alarm_started'
        if self.active and self.misses>=self.off:self.active=False;event='alarm_cleared'
        return dict(status='alarm' if self.active else 'normal',active=self.active,event=event)
def voice_sdk(results):
    from application_sdk import ServiceSDK
    return ServiceSDK(Path(results)/'voice')
def playback(path):
    import voice_lab
    return voice_lab.board_audio(filename=str(path))
def command(text,context):
    text=text.strip()
    if text=='查询质检结果':return {'status':'answered','answer':'当前质检状态：'+str(context.get('quality','未知'))}
    if text=='查询告警':return {'status':'answered','answer':'当前告警状态：'+str(context.get('alarm','未知'))}
    if text=='查询区域人数':return {'status':'answered','answer':'当前区域人数：'+str(context.get('count','未知'))}
    return {'status':'handoff','answer':'未识别为支持的查询指令，请联系教师。'}
def inputs(ns,task):
    import ipywidgets as w
    from IPython.display import display
    old=ns.get('INPUT_PANEL')
    if isinstance(old,dict):old['panel'].close()
    source=w.ToggleButtons(options=[('公开配套示例','sample'),('上传图片','upload'),('开发板SDK采集','device')],description='输入方式：')
    upload=w.FileUpload(accept='.jpg,.png,.jpeg',multiple=False);mode=w.Dropdown(options=['640x480@30','1280x1024@7'],description='深度模式：')
    run=w.Button(description='加载并预览',button_style='primary');out=w.Output()
    def clear(*args):
        out.outputs=();out.send_state('outputs');upload.layout.display='' if source.value=='upload' else 'none';mode.layout.display='' if source.value=='device' else 'none'
        if args:ns['INPUT_READY']=False
    def load(_):
        clear();ns['INPUT_READY']=False;source.disabled=True;run.disabled=True
        with out:
            try:
                if source.value=='sample':
                    if task==6:ns['gray'],ns['provenance']=ns['sdk'].sample()
                    else:ns['frames']=ns['sdk'].sample();ns['frame']=ns['frames'][0];ns['provenance']={'source':'public_TUM_RGBD'}
                elif source.value=='device':
                    if task==6:ns['gray'],ns['provenance']=ns['sdk'].capture(mode.value)
                    else:ns['frames']=ns['sdk'].capture(mode.value);ns['frame']=ns['frames'][0];ns['provenance']={'source':'modified_camera_sdk'}
                else:
                    if not upload.value:raise ValueError('请先选择图片')
                    item=next(iter(upload.value.values())) if isinstance(upload.value,dict) else upload.value[0];raw=bytes(item['content'])
                    if len(raw)>12*1024*1024:raise ValueError('图片超过12MiB')
                    img=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
                    if img is None:raise ValueError('图片无法解码')
                    if task==6:ns['gray']=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
                    else:ns['frame']={'bgr':img,'mm':np.zeros(img.shape[:2]),'meta':{'has_depth':False}};ns['frames']=[ns['frame']]
                    ns['provenance']={'source':'uploaded_image','has_depth':False}
                ns['INPUT_READY']=True;print(ns['provenance']);show(ns['gray'] if task==6 else ns['frame']['bgr'])
            except Exception as e:print('输入提示：',e)
            finally:source.disabled=False;run.disabled=False
    source.observe(clear,names='value');run.on_click(load);clear();box=w.VBox([source,upload,mode,run,out]);display(box)
    return dict(panel=box,source=source,upload=upload,run=run,output=out)
