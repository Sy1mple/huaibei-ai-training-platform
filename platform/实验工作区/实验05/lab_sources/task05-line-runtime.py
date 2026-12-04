"""Offline instructional conveyor; this complete source is embedded in every notebook."""
from dataclasses import dataclass, asdict
from pathlib import Path
import json, math, html, hashlib
import numpy as np
import cv2

@dataclass
class LineConfig:
    length: float=10.
    speed: float=.8
    sensor_x: float=4.
    gate_x: float=8.
    spawn_interval: float=1.6
    duration: float=22.
    dt: float=.1
    def validate(self):
        values=list(asdict(self).values())
        if not all(math.isfinite(x) for x in values):raise ValueError('配置必须是有限数值')
        if not 0<self.sensor_x<self.gate_x<self.length<=30:raise ValueError('工位顺序应为0<sensor<gate<length<=30')
        if not .05<=self.speed<=3 or not .02<=self.dt<=.5 or not 0<self.duration<=120:raise ValueError('速度、步长或时长超出教学范围')
        if self.spawn_interval*self.speed<.65:raise ValueError('产品间距不足0.65m，请减慢上料或提高带速')
        if self.duration/self.dt>6000:raise ValueError('仿真帧数过多')
        return self

def make_products(config, count=8, seed=5):
    config.validate()
    if not isinstance(count,int) or not 1<=count<=40:raise ValueError('产品数量应为1～40')
    rng=np.random.default_rng(seed)
    return [{'id':f'P{i:03d}','born':round(i*config.spawn_interval,6),'truth':str(rng.choice(['red','green','blue'])),
             'size':[.45,.45,float(rng.uniform(.35,.6))]} for i in range(count)]

def validate_prediction(value, product_id):
    if not isinstance(value,dict):raise ValueError('预测必须为dict')
    if value.get('product_id')!=product_id:raise ValueError('预测产品ID不匹配')
    if value.get('status')=='not_connected':return dict(value)
    if value.get('status') not in ['ok','error']:raise ValueError('预测状态无效')
    if value['status']=='ok':
        if not isinstance(value.get('label'),str) or not value['label']:raise ValueError('类别不能为空')
        score=value.get('score')
        if isinstance(score,bool) or not isinstance(score,(float,int)) or not math.isfinite(score) or not 0<=score<=1:raise ValueError('置信度无效')
        if value.get('source') not in ['model','manual_debug']:raise ValueError('必须注明模型或手工调试来源')
    return dict(value)

class ReservedModel:
    """Future task 3 adapter: predict(frame_bgr, context) -> prediction dict."""
    name='task03_reserved_not_connected'
    def predict(self, frame_bgr, context):
        assert frame_bgr.ndim==3 and frame_bgr.shape[2]==3
        return {'product_id':context['product_id'],'status':'not_connected','label':None,'score':None,
                'source':'not_connected','reason':'实训3模型接口预留，尚未接入'}

class ManualDebugModel:
    """Explicit handwritten observations, never derives predictions from hidden truth."""
    name='manual_debug_not_ai'
    def __init__(self, observations):self.observations=dict(observations)
    def predict(self, frame_bgr, context):
        label=self.observations.get(context['product_id'])
        if label is None:return {'product_id':context['product_id'],'status':'not_connected','source':'manual_debug','reason':'未提供手工观察'}
        return {'product_id':context['product_id'],'status':'ok','label':label,'score':1.,'source':'manual_debug'}

def route_prediction(prediction, threshold=.65):
    if not 0<=threshold<=1:raise ValueError('阈值应在0～1')
    if prediction.get('status')!='ok' or prediction.get('score',0)<threshold:return 'review'
    return {'red':'A','green':'B','blue':'C'}.get(prediction.get('label'),'review')

def camera_frame(product, size=256):
    """Synthetic virtual top-view image, independent of the model contract."""
    frame=np.full((size,size,3),45,np.uint8)
    colors={'red':(55,55,220),'green':(65,190,70),'blue':(220,90,40)}
    cv2.rectangle(frame,(size//3,size//3),(2*size//3,2*size//3),colors[product['truth']],-1)
    cv2.putText(frame,product['id'],(8,26),cv2.FONT_HERSHEY_SIMPLEX,.6,(240,240,240),1)
    return frame

def simulate(config, products, model=None, threshold=.65):
    config.validate();model=model or ReservedModel()
    if len({p['id'] for p in products})!=len(products):raise ValueError('产品ID重复')
    if len(products)>40:raise ValueError('产品过多')
    for p in products:
        if not math.isfinite(p['born']) or p['born']<0:raise ValueError('上料时间无效')
        if p['truth'] not in ['red','green','blue']:raise ValueError('未知教学外观')
        if len(p['size'])!=3 or not all(math.isfinite(v) and .1<=v<=.6 for v in p['size']):raise ValueError('产品尺寸无效')
    states={p['id']:{'seen':False,'gated':False,'done':False,'route':'review','prediction':None} for p in products}
    frames=[];events=[]
    for step in range(int(math.ceil(config.duration/config.dt))+1):
        t=min(step*config.dt,config.duration);items=[]
        for p in products:
            if t<p['born']:continue
            state=states[p['id']];x=(t-p['born'])*config.speed
            if x>=config.sensor_x and not state['seen']:
                state['seen']=True
                try:
                    prediction=validate_prediction(model.predict(camera_frame(p),{'product_id':p['id'],'captured_at':t,'source':'synthetic_virtual_camera'}),p['id'])
                except Exception as error:prediction={'product_id':p['id'],'status':'error','source':'adapter_error','reason':str(error)}
                state['prediction']=prediction;state['route']=route_prediction(prediction,threshold)
                events.append({'time':round(t,4),'type':'inspection','product_id':p['id'],'prediction':prediction,'route':state['route']})
            if x>=config.gate_x and not state['gated']:
                state['gated']=True
                events.append({'time':round(t,4),'type':'gate','product_id':p['id'],'route':state['route'],'actuator':'simulated_only'})
            if x>=config.length+.5 and not state['done']:
                state['done']=True;events.append({'time':round(t,4),'type':'complete','product_id':p['id'],'route':state['route']})
            if not state['done']:
                side={'A':-1.8,'B':1.8,'C':3.2,'review':0}[state['route']]
                y=side*min(1,max(0,(x-config.gate_x)/1.5))
                items.append({'id':p['id'],'x':min(x,config.length+.4),'y':y,'z':1.,'size':p['size'],'color':p['truth'],
                              'route':state['route'] if state['gated'] else 'pending'})
        frames.append({'t':round(t,4),'products':items})
    counts={key:sum(s['done'] and s['route']==key for s in states.values()) for key in ['A','B','C','review']}
    return {'version':1,'source':'offline_synthetic_simulation','model':model.name,'config':asdict(config),
            'products':products,'frames':frames,'events':events,'counts':counts,
            'unfinished':[pid for pid,s in states.items() if not s['done']],
            'scope':'虚拟相机与模拟执行器；未接实训3模型或实体PLC'}

VIEWER = r'''<!doctype html><html lang="zh"><meta charset="utf-8"><style>
body{margin:0;background:#101b2c;color:#e5edf8;font:14px system-ui}header{padding:14px 18px;background:#192943}b{font-size:17px}small{color:#99b4d2}button,input{margin:8px;accent-color:#52cbec}button{background:#356caa;border:0;color:white;border-radius:5px;padding:8px 13px;cursor:pointer}canvas{width:100%;height:390px;display:block}#status{padding:10px 18px;background:#192943}#log{padding:8px 18px;max-height:105px;overflow:auto;font:12px monospace}label{white-space:nowrap}.control{display:flex;align-items:center;flex-wrap:wrap}#seek{width:230px}
</style><header><b>Notebook · 三维分拣流水线</b><br><small id="scope"></small></header>
<div class="control"><button id="play">暂停</button><button id="reset">重置</button><label>时间<input id="seek" type="range" min="0" value="0" step="1"></label><label>倍速<input id="speed" type="range" min=".25" max="3" step=".25" value="1"></label><label>视角<input id="angle" type="range" min="-55" max="55" value="-24"></label></div>
<canvas id="view"></canvas><div id="status"></div><div id="log"></div>
<script id="scene" type="application/json">__SCENE__</script><script>
'use strict';const data=JSON.parse(document.getElementById('scene').textContent),canvas=document.getElementById('view'),ctx=canvas.getContext('2d');
const control=id=>document.getElementById(id),frames=data.frames;let running=true,index=0,clock=0,last=null;
control('scope').textContent=data.model+' · 模拟产线 / 模型接口预留 / 非实体执行器';control('seek').max=frames.length-1;
control('play').onclick=()=>{running=!running;control('play').textContent=running?'暂停':'播放'};
control('reset').onclick=()=>{index=0;clock=0;last=null;render()};control('seek').oninput=()=>{index=Number(control('seek').value);clock=frames[index].t;render()};control('angle').oninput=render;
const colors={red:'#e55252',green:'#49bf87',blue:'#528dea'};
function project(x,y,z){const a=Number(control('angle').value)*Math.PI/180,s=Math.min(canvas.width/15,52),dx=x-data.config.length/2;return [canvas.width/2+(dx*Math.cos(a)-y*Math.sin(a))*s,canvas.height*.6+(dx*Math.sin(a)+y*Math.cos(a))*s*.47-z*s]}
function face(vertices,color){ctx.beginPath();vertices.forEach((p,i)=>{let q=project(...p);i?ctx.lineTo(...q):ctx.moveTo(...q)});ctx.closePath();ctx.fillStyle=color;ctx.fill();ctx.strokeStyle='#0c152780';ctx.lineWidth=1;ctx.stroke()}
function box(x,y,z,w,d,h,color){const p=[[x-w/2,y-d/2,z],[x+w/2,y-d/2,z],[x+w/2,y+d/2,z],[x-w/2,y+d/2,z],[x-w/2,y-d/2,z+h],[x+w/2,y-d/2,z+h],[x+w/2,y+d/2,z+h],[x-w/2,y+d/2,z+h]];face([p[0],p[1],p[5],p[4]],color);face([p[1],p[2],p[6],p[5]],color);face([p[3],p[2],p[6],p[7]],color);face([p[4],p[5],p[6],p[7]],color)}
function text(label,x,y,z,color='#d6e6fa'){const p=project(x,y,z);ctx.fillStyle=color;ctx.font='12px system-ui';ctx.fillText(label,p[0],p[1])}
function render(){canvas.width=Math.max(500,canvas.clientWidth);canvas.height=390;ctx.clearRect(0,0,canvas.width,canvas.height);const c=data.config,f=frames[index];
for(let x=0;x<=c.length;x+=1)face([[x,-4,0],[x+.01,-4,0],[x+.01,4,0],[x,4,0]],'#24354e');
box(c.length/2,0,.65,c.length,1.5,.25,'#526579');
for(let x=.4;x<c.length;x+=1){box(x,-.55,0,.12,.12,.7,'#566984');box(x,.55,0,.12,.12,.7,'#566984')}
const offset=f.t*c.speed% .5;for(let x=offset;x<c.length;x+=.5)box(x,0,.91,.025,1.3,.02,'#8396a7');
box(c.sensor_x,-1,0,.12,.12,2,'#e9bb5b');box(c.sensor_x,1,0,.12,.12,2,'#e9bb5b');box(c.sensor_x,0,2,.2,2.1,.12,'#e9bb5b');text('检测工位',c.sensor_x,-1,2.4);
for(const [label,y,color]of [['A',-1.8,'#9d555c'],['B',1.8,'#4c9579'],['C',3.2,'#526ca1'],['review',0,'#b18d3f']]){box(c.length+.3,y,.1,1,1,.5,color);text(label,c.length-.1,y,.8)}
box(c.gate_x,-.9,.95,.25,.6,.15,'#d99737');text('分拣闸门',c.gate_x,-1.5,1.4);
for(const p of [...f.products].sort((a,b)=>a.y-b.y)){box(p.x,p.y,p.z,...p.size,colors[p.color]);text(p.id,p.x-.2,p.y,p.z+p.size[2]+.18)}
control('seek').value=index;const events=data.events.filter(e=>e.time<=f.t);const done=events.filter(e=>e.type==='complete');control('status').textContent=`仿真时间 ${f.t.toFixed(1)} s | 场上产品 ${f.products.length} | 完成 ${done.length} | 模型 ${data.model}`;
control('log').textContent=events.slice(-5).map(e=>`${e.time.toFixed(1)}s ${e.product_id} ${e.type} → ${e.route}`).join('\n');control('log').style.whiteSpace='pre';}
function tick(now){if(last!==null&&running){clock+=(now-last)/1000*Number(control('speed').value);clock=Math.min(clock,frames[frames.length-1].t);index=Math.min(frames.length-1,Math.floor(clock/data.config.dt))}last=now;render();requestAnimationFrame(tick)}render();requestAnimationFrame(tick);
</script></html>'''

def write_scene(run, directory):
    folder=Path(directory);folder.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(run,ensure_ascii=False,allow_nan=False)
    (folder/'line-scene.json').write_text(raw,encoding='utf-8')
    # Escape script termination even if a later adapter inserts untrusted label text.
    page=VIEWER.replace('__SCENE__',raw.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026'))
    (folder/'line-3d.html').write_text(page,encoding='utf-8')
    return page

def show_scene(run,directory):
    from IPython.display import HTML,display
    page=write_scene(run,directory)
    # A sandboxed self-contained iframe runs offline without a notebook extension.
    display(HTML('<iframe title="三维分拣产线" sandbox="allow-scripts" style="width:100%;height:650px;border:0" srcdoc="'+html.escape(page,quote=True)+'"></iframe>'))
    return str(Path(directory)/'line-3d.html')

def save_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');return str(path)
