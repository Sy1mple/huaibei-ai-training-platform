"""Independent geometric cases and failure handling for the RGB-D teaching pipeline."""
import numpy as np
from capture_rgbd import project_depth
from rgbd_lab import CameraParam, measure, region

p=CameraParam()
for k in [p.depth,p.rgb]:
    k.fx=k.fy=1.;k.cx=k.cy=0.;k.width=k.height=3
for i in [0,4,8]:p.transform.rot[i]=1
raw=np.full((3,3),1000,np.uint16)
identity=project_depth(raw,1.,p,(3,3))
assert np.allclose(identity,1000),identity
# A 1m displacement on the optical axis must increase RGB-axis Z by 1m.
p.transform.trans[2]=1000
translated=project_depth(raw,1.,p,(3,3))
assert np.all(translated[translated>0]==2000)
p.transform.trans[2]=0
# Collision at a single RGB pixel must retain the nearer surface, not average surfaces.
p.rgb.fx=p.rgb.fy=.01
raw=np.full((3,3),2000,np.uint16);raw[0,0]=1000
collided=project_depth(raw,1.,p,(3,3))
assert collided[0,0]==1000 and np.count_nonzero(collided)==1
frame={'mm':np.full((10,10),1200,np.float32),'meta':{'temporal_status':'host_approximate','distance_allowed':True}}
assert abs(measure(frame)['z_m']-1.2)<1e-6
frame['mm'][:]=0
assert measure(frame)['status']=='invalid_depth' and measure(frame)['z_m'] is None
frame['mm'][:]=1200;frame['meta']['distance_allowed']=False
assert measure(frame)['status']=='unverified_timing'
assert not region((10,10),[-20,-20,-10,-10]).any()
assert not region((10,10),[12,12,20,20]).any()
try:
    region((10,10),mask=np.ones((5,5),bool))
except ValueError:pass
else:raise AssertionError('mismatched masks must be rejected')
print('PASS: identity, Z translation, occlusion Z-buffer, invalid depth, timing rejection, out-of-bounds and mask shapes')
