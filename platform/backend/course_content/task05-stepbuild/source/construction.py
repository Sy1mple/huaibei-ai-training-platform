"""Notebook teaching source, split into one real construction function per lesson."""
import math,json,uuid
from pathlib import Path
from urllib.parse import quote

STAGES=['场地与三维坐标','机架与支腿','带面滚筒与护栏','工件与上料位置','时间驱动的输送','光电传感器','检测龙门与相机','气缸与推料板','滑槽料箱与出料台','教学规则与分拣路径','急停堵料与指示灯','完整产线联动']
COLORS={'steel':[.48,.55,.63],'dark':[.1,.15,.2],'yellow':[1.,.72,.08],'cyan':[.1,.8,.9],'red':[.92,.22,.15],'floor':[.23,.29,.36]}

def add_part(parts,name,position,size,color='steel',group='',shape='box',pitch=0,yaw=0):
    if any(p['id']==name for p in parts):raise ValueError('部件名称重复：'+name)
    if len(position)!=3 or len(size)!=3 or not all(math.isfinite(v) for v in [*position,*size]) or min(size)<=0:raise ValueError('三维坐标和尺寸必须有效')
    parts.append({'id':name,'shape':shape,'group':group,'position':list(position),'size':list(size),'color':COLORS[color] if isinstance(color,str) else color,'pitch':pitch,'yaw':yaw})
    return parts[-1]

def build_00_world(parts):
    add_part(parts,'工厂地面',[0,-.08,0],[15,.12,8],'floor',STAGES[0])
    for x in range(-7,8):add_part(parts,f'地面网格纵{x}',[x,-.012,0],[.012,.006,8],[.34,.42,.5],STAGES[0])
    for z in range(-4,5):add_part(parts,f'地面网格横{z}',[0,-.01,z],[15,.006,.012],[.34,.42,.5],STAGES[0])
    add_part(parts,'红色X轴',[1,.02,0],[2,.03,.04],'red',STAGES[0])
    add_part(parts,'蓝色Z轴',[0,.02,1],[.04,.03,2],[.2,.5,1],STAGES[0])

def build_01_frame(parts):
    # Translation of CreateConveyorLeg and Conveyor_MainBed in DigitalTwinUnity.
    group=STAGES[1]
    add_part(parts,'主机架床身',[0,.58,0],[11.2,.18,1.4],'steel',group)
    for i in range(6):
        x=-5+i*2
        for side in [-1,1]:
            add_part(parts,f'支腿{i}-{side}',[x,.28,side*.65],[.1,.58,.1],'steel',group)
            add_part(parts,f'调平脚{i}-{side}',[x,.03,side*.65],[.2,.06,.2],'dark',group)
        add_part(parts,f'横撑{i}',[x,.22,0],[.08,.08,1.25],'steel',group)

def build_02_belt(parts):
    group=STAGES[2]
    add_part(parts,'输送带面',[0,.69,0],[11.1,.04,1.1],'dark',group)
    for i,x in enumerate([-5.6,5.6]):add_part(parts,f'端部滚筒{i}',[x,.68,0],[.16,.58,.16],'steel',group,'cylinder')
    add_part(parts,'前护栏',[0,.84,.62],[11.2,.28,.06],'yellow',group)
    # Rear opening at the pneumatic transfer station remains unobstructed.
    add_part(parts,'后护栏进料段',[-2,.84,-.62],[6.8,.28,.06],'yellow',group)
    add_part(parts,'后护栏出料段',[3.8,.84,-.62],[2.8,.28,.06],'yellow',group)
    add_part(parts,'驱动电机',[5.8,.55,.8],[.55,.45,.45],'steel',group)
    for i in range(22):add_part(parts,f'带面纹理{i}',[-5.25+i*.5,.715,0],[.018,.008,1.05],[.3,.37,.43],group)

def build_03_products(parts):
    # Product cubes are in timeline items, not hidden in the engine's scene.
    add_part(parts,'上料定位标记',[-5.15,.73,0],[.75,.015,1.05],'cyan',STAGES[3])

def build_04_transport(parts):
    for i in range(4):
        x=-3+i*2
        add_part(parts,f'输送方向箭头{i}',[x,.735,.3],[.4,.02,.06],'cyan',STAGES[4],yaw=-25)

def build_05_sensor(parts):
    group=STAGES[5]
    for side in [-1,1]:add_part(parts,f'光电支架{side}',[-3.2,.95,side*.8],[.12,.7,.12],'steel',group)
    add_part(parts,'光电对射光束',[-3.2,1.04,0],[.025,.025,1.6],'red',group)

def build_06_gantry(parts):
    group=STAGES[6]
    for side in [-1,1]:add_part(parts,f'龙门立柱{side}',[-.6,1.32,side*.9],[.12,1.5,.12],'yellow',group)
    add_part(parts,'龙门横梁',[-.6,2.07,0],[.18,.14,1.95],'yellow',group)
    add_part(parts,'工业相机',[-.6,1.88,0],[.3,.24,.3],'dark',group)
    add_part(parts,'检测扫描线',[-.6,.74,0],[.04,.02,1.1],'cyan',group)

def build_07_pusher(parts):
    group=STAGES[7]
    add_part(parts,'气缸支撑台',[1.8,.7,1.12],[.7,.2,.6],'steel',group)
    add_part(parts,'气缸缸体',[1.8,.96,1.02],[.45,.25,.65],'yellow',group)
    add_part(parts,'活塞杆',[1.8,.96,.62],[.09,.09,.5],'steel',group)
    add_part(parts,'推料板',[1.8,.92,.48],[.55,.35,.1],'cyan',group)

def build_08_collection(parts):
    group=STAGES[8]
    add_part(parts,'剔除滑槽',[1.8,.51,-1.35],[.85,.06,1.6],'steel',group,pitch=-16)
    for side in [-1,1]:add_part(parts,f'滑槽护边{side}',[1.8+side*.44,.62,-1.35],[.05,.22,1.6],'yellow',group,pitch=-16)
    add_part(parts,'料箱底板',[1.8,.08,-2.05],[1.4,.12,1.3],'red',group)
    for side in [-1,1]:
        add_part(parts,f'料箱侧壁{side}',[1.8+side*.65,.35,-2.05],[.1,.55,1.3],'red',group)
        add_part(parts,f'料箱端壁{side}',[1.8,.35,-2.05+side*.6],[1.4,.55,.1],'red',group)
    add_part(parts,'放行出料台',[6.25,.65,0],[1.5,.12,1.4],'steel',group)

def build_09_sorting(parts):
    add_part(parts,'剔除方向标识',[1.8,.77,-.82],[.08,.02,.5],'red',STAGES[9])

def build_10_safety(parts):
    group=STAGES[10]
    add_part(parts,'信号灯立杆',[-.6,1.2,1.2],[.08,2.4,.08],'steel',group)
    for i,color in enumerate(['red','yellow',[.1,.9,.35]]):add_part(parts,f'信号灯{i}',[-.6,2.25-i*.2,1.2],[.2,.16,.2],color,group)
    add_part(parts,'急停操作台立柱',[3,.45,1.1],[.12,.9,.12],'steel',group)
    add_part(parts,'急停操作台面',[3,.83,1.1],[.5,.12,.4],'yellow',group)
    add_part(parts,'急停按钮',[3,.92,1.1],[.25,.18,.25],'red',group)

BUILDERS=[build_00_world,build_01_frame,build_02_belt,build_03_products,build_04_transport,build_05_sensor,build_06_gantry,build_07_pusher,build_08_collection,build_09_sorting,build_10_safety]

def classify_workpiece(record):
    # Explicit programmed rule on simulated dimensions, not an image model.
    return 'reject' if record['height']>.30 or record['scratched'] else 'pass'

def simulate_lesson(stage,speed=1.2,interval=2.4,duration=24,decision_function=classify_workpiece):
    if not .4<=speed<=4 or not 1<=interval<=20:raise ValueError('带速或上料周期无效')
    records=[{'id':f'工件{i+1:02d}','height':.35 if i%3==1 else .22,'scratched':i%5==4,'born':i*interval} for i in range(8)]
    decisions={r['id']:decision_function(r) for r in records};events=[];frames=[];seen=set();pushed=set();finished=set()
    for n in range(int(duration*10)+1):
        t=n/10;stopped=stage==10 and 8<=t<11
        moving_t=t-(min(max(t-8,0),3) if stage==10 else 0)
        items=[];motions=[];passed=rejected=0
        for i,r in enumerate(records):
            if stage<3:continue
            if stage==9:
                if i<4:
                    decision=decisions[r['id']]
                    items.append({'id':r['id'],'position':[1.8 if decision=='reject' else 6.1,.85,-1.9 if decision=='reject' else 0],'color':[.95,.3,.15] if decision=='reject' else [.12,.65,.95]})
                continue
            if stage==3:
                if i<3:items.append({'id':r['id'],'position':[-4+i*1.5,.9,0],'color':[.15,.65,.95]})
                continue
            age=moving_t-r['born']
            if age<0:continue
            x=-5.8+age*speed;y=.9;z=0
            if stage>=5 and x>=-3.2 and r['id'] not in seen:seen.add(r['id']);events.append({'time':t,'product':r['id'],'type':'光电触发','detail':'工件通过光电对射位置'})
            decision=decisions[r['id']] if stage==11 else 'pass'
            if stage==11 and decision=='reject' and x>=1.8:
                if r['id'] not in pushed:pushed.add(r['id']);events.append({'time':t,'product':r['id'],'type':'推料动作','detail':'尺寸或表面教学规则判为剔除'})
                after=age-7.6/speed;x=1.8;z=-min(after*1.8,2.05);y=max(.42,.9-after*.45)
                motions=[{'id':'推料板','position':[1.8,.92,.48-min(after*2,1.1)]}]
                if after>=1.4:
                    rejected+=1
                    if r['id'] not in finished:finished.add(r['id']);events.append({'time':t,'product':r['id'],'type':'剔除收料','detail':'到达剔除料箱'})
                    continue
            elif x>=6.4:
                passed+=1
                if r['id'] not in finished:finished.add(r['id']);events.append({'time':t,'product':r['id'],'type':'放行收料','detail':'到达出料台'})
                continue
            items.append({'id':r['id'],'position':[x,y,z],'color':[.95,.3,.15] if decision=='reject' else [.12,.65,.95]})
        if stage in [7,8]:
            stroke=(1-math.cos(t*math.pi))* .55
            motions=[{'id':'推料板','position':[1.8,.92,.48-stroke]},{'id':'活塞杆','position':[1.8,.96,.62-stroke/2]}]
        frames.append({'t':t,'items':items,'motions':motions,'passed':passed,'rejected':rejected,'stopped':stopped})
    if stage==10:events.extend([{'time':8,'product':'整线','type':'急停','detail':'输送冻结3秒'},{'time':11,'product':'整线','type':'恢复','detail':'输送恢复'}]);events.sort(key=lambda e:e['time'])
    return frames,events,records

def make_spec(parts,stage,frames,events,records,training_plan=None):
    focus=[0,.6,0];distance=16
    if stage==5:focus=[-3.2,.8,0];distance=9
    if stage==6:focus=[-.6,1,0];distance=8
    if stage in [7,8,9]:focus=[1.3,.6,-.5];distance=10
    if stage==11:focus=[0,.8,-.3];distance=13
    return {'session':uuid.uuid4().hex,'stage':stage,'title':f'{stage:02d} '+STAGES[stage],'highlight':STAGES[min(stage,10)],'parts':parts,'frames':frames,'events':events,'focus':focus,'distance':distance,
            'speed':1.2,'spawnInterval':2.4,'trainingPlan':training_plan or ['pass','reject','pass','pass','reject','pass']}

def preview(spec,results):
    from IPython.display import IFrame,display
    results=Path(results);results.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(spec,ensure_ascii=False,allow_nan=False)
    if len(raw.encode())>4_000_000:raise ValueError('场景过大，请缩短时长或减少工件')
    local=results/'scene.json';local.write_text(raw,encoding='utf-8')
    publish=Path('/var/www/ai-course/task05-stepbuild/scenes');publish.mkdir(parents=True,exist_ok=True)
    (publish/(spec['session']+'.json')).write_text(raw,encoding='utf-8')
    url='/course-assets/task05-stepbuild/lesson.html?scene='+spec['session']
    display(IFrame(url,width='100%',height=830))
    print('当前阶段：',spec['title'],' 部件数：',len(spec['parts']),' 新增高亮：',spec['highlight'])
    return url
