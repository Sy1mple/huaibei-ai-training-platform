"""Regression checks for distance messages, individual object ranges and label clipping."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import json
import cv2
import numpy as np
import rgbd_lab as lab
from capture_rgbd import report_distance_quality

root=Path(__file__).resolve().parent
bad=root/'acceptance/20261130-190120/1280x1024-7'
sequence=json.loads((bad/'sequence.json').read_text())
captured=StringIO()
with redirect_stdout(captured):
    quality=report_distance_quality(sequence['frames'],bad)
assert quality['status']=='captured_distance_unavailable'
assert '距离不可用' in captured.getvalue() and '采集失败' not in captured.getvalue()
assert len(lab.load_sequence(bad))==sequence['count']

frame={'bgr':np.zeros((80,120,3),np.uint8),'mm':np.zeros((80,120),np.float32),
       'meta':{'distance_allowed':True,'temporal_status':'host_approximate'}}
for z,word in [(0,'有效深度不足'),(100,'过近'),(6000,'上限'),(1000,'1.00米')]:
    frame['mm'][:]=z
    stats=lab.measure(frame)
    assert word in stats['message'],stats
    if z!=1000:assert stats['z_m'] is None and lab.distance_text(stats)=='Z=N/A'
    else:assert stats['z_m']==1.
frame['meta']['distance_allowed']=False
assert '时间配对' in lab.measure(frame)['message']
frame['meta']['distance_allowed']=True
frame['mm'][:]=0
frame['mm'][:40,:40]=1000
frame['mm'][40:,80:]=2000
pred={'detections':[{'class_id':0,'score':.9,'box':[0,0,40,40]},
                    {'class_id':41,'score':.8,'box':[80,40,120,80]},
                    {'class_id':39,'score':.9,'box':[40,0,80,40]}]}
with patch.object(lab,'infer',return_value=pred):
    objects,image=lab.detection_distance(frame)
assert [o['distance']['z_m'] for o in objects]==[1.,2.,None]
assert [o['label'] for o in objects]==['person','cup','bottle']

real_put_text=cv2.putText
placements=[]
def inspect_text(image,text,origin,font,scale,color,thickness,*args):
    (width,height),baseline=cv2.getTextSize(text,font,scale,thickness)
    x,y=origin
    assert x>=0 and y-height>=0 and x+width<image.shape[1] and y+baseline<image.shape[0], (text,origin,width,height)
    placements.append(dict(text=text,origin=origin))
    return real_put_text(image,text,origin,font,scale,color,thickness,*args)
with patch.object(cv2,'putText',side_effect=inspect_text):
    canvas=np.zeros((480,640,3),np.uint8)
    for box in [[600,0,639,30],[600,450,639,479],[0,0,20,20]]:
        lab.draw_box(canvas,box,'person 0.95 Z~1.23m')
    lab.draw_label(canvas,'15 Z~0.42m',(639,479),scale=.35)
    lab.draw_box(canvas,[600,0,639,30],'long class label '*12+'Z~1.23m')
    points=[{'index':i,'distance':{'z_m':1.2 if i%2 else None}} for i in range(33)]
    combined=lab.keypoint_distance_panel(canvas,points)
    assert combined.shape==(480,1120,3)
print(json.dumps({'status':'passed','recorded_zero_depth':'distance_message_without_exception',
                  'range_cases':['no_depth','too_near','too_far','valid','timing'],
                  'object_distances':[1.,2.,None],'label_placements_checked':len(placements)},ensure_ascii=False))
