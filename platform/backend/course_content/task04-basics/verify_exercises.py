"""Maintainer-only reference checks, never placed in the student workspace."""
from pathlib import Path
import json
import numpy as np

def device_state(enumerated,opened,valid_samples):
    if valid_samples<0:raise ValueError()
    return 'missing' if not enumerated else 'open_failed' if not opened else 'no_data' if not valid_samples else 'ready'
def crop_checked(frame,xyxy):
    x1,y1,x2,y2=xyxy;h,w=frame.shape[:2]
    if not 0<=x1<x2<=w or not 0<=y1<y2<=h:raise ValueError()
    return frame[y1:y2,x1:x2].copy()
def restore_xy(point,ratio,padding):
    if ratio<=0:raise ValueError()
    return (np.asarray(point)-padding)/ratio
def sampling_indices(total,stride,limit):
    if total<0 or stride<=0 or limit<=0:raise ValueError()
    return list(range(0,total,stride))[:limit]
def split_sessions(rows,test_ids):
    if len({r['sample_id'] for r in rows})!=len(rows):raise ValueError()
    return ([r for r in rows if r['session_id'] not in test_ids],[r for r in rows if r['session_id'] in test_ids])
def depth_stats(values,mm_per_unit,max_m):
    if mm_per_unit<=0 or max_m<=0:raise ValueError()
    meters=np.asarray(values,dtype=float)*mm_per_unit/1000;mask=(values>0)&(meters<=max_m)
    return {'valid_ratio':float(mask.mean()) if mask.size else 0.,'median_m':float(np.median(meters[mask])) if mask.any() else None}
def roi_distance(values,min_ratio):
    if not 0<=min_ratio<=1:raise ValueError()
    mask=np.isfinite(values)&(values>0)
    if not mask.size or not mask.any() or mask.mean()<min_ratio:return None
    return float(np.percentile(values[mask],10))
def deproject(u,v,z,fx,fy,cx,cy):
    if fx<=0 or fy<=0 or not np.isfinite(z) or z<=0:raise ValueError()
    return ((u-cx)*z/fx,(v-cy)*z/fy,z)
def pcm_metrics(samples):
    if not len(samples):raise ValueError()
    x=samples.astype(float)/32768;rms=float(np.sqrt(np.mean(x*x)))
    return {'rms':rms,'dbfs':20*np.log10(rms) if rms else None,'clip_ratio':float((np.abs(x)>=32767/32768).mean())}
def frame_rms(audio,window,hop):
    if not isinstance(window,int) or not isinstance(hop,int) or window<=0 or hop<=0:raise ValueError()
    return np.array([np.sqrt(np.mean(np.asarray(audio[s:s+window],dtype=float)**2)) for s in range(0,len(audio)-window+1,hop)])
def angle_difference(a,b):
    if not np.isfinite(a) or not np.isfinite(b):raise ValueError()
    return abs((a-b+180)%360-180)
def nearest_sample(times,target,max_gap):
    if max_gap<0:raise ValueError()
    if not len(times):return None
    differences=np.abs(np.asarray(times)-target);index=int(np.argmin(differences))
    return index if differences[index]<=max_gap else None
def filter_boxes(detections,threshold,width,height):
    if not 0<=threshold<=1 or min(width,height)<=0:raise ValueError()
    result=[]
    for row in detections:
        box=np.clip(row['box'],[0,0,0,0],[width,height,width,height]).tolist()
        if row['score']>=threshold and box[2]>box[0] and box[3]>box[1]:result.append(dict(row,box=box))
    return result
def acceptance(gates,required):
    if not required:raise ValueError()
    failed=[key for key in required if gates.get(key) is not True]
    return {'status':'failed' if failed else 'passed','failed':failed}

if __name__=='__main__':
    report=[]
    for path in sorted((Path(__file__).parent/'notebooks').glob('04_??_*.ipynb')):
        cells=json.loads(path.read_text(encoding='utf-8'))['cells'];environment=dict(globals());records={}
        def check(name,operation,checks):checks[name]={'status':'passed','details':operation()}
        environment.update(check=check,checks=records)
        for cell in cells:
            if cell['cell_type']=='code' and cell['source'].startswith('def verify_'):exec(cell['source'],environment)
        assert records and all(row['status']=='passed' for row in records.values())
        report.append({'chapter':int(path.name.split('_')[1]),'status':'passed','checks':records})
    (Path(__file__).parent/'exercise-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('exercise reference checks passed:',len(report))
