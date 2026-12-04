from pathlib import Path
import numpy as np
import cv2
from trt_runtime import TRTNet
class GPUFace:
 def __init__(self,path):
  self.net=TRTNet(path);self.size=int(self.net.engine.get_tensor_shape(self.net.inputs[0])[-1])
 def setInputSize(self,size):pass
 def infer(self,image):
  h,w=image.shape[:2];frame=cv2.resize(image,(self.size,self.size));self.net.setInput(cv2.dnn.blobFromImage(frame))
  names=self.net.getUnconnectedOutLayersNames();outputs=self.net.forward(names);raw=dict(zip(names,outputs));faces=[]
  for stride in [8,16,32]:
   cls=raw['cls_'+str(stride)].reshape(-1);obj=raw['obj_'+str(stride)].reshape(-1)
   box=raw['bbox_'+str(stride)].reshape(-1,4);kps=raw['kps_'+str(stride)].reshape(-1,10)
   scores=np.sqrt(cls.clip(0,1)*obj.clip(0,1))
   for index in np.flatnonzero(scores>=.6):
    y,x=divmod(int(index),self.size//stride);b=box[index];bw,bh=np.exp(b[2:])*stride;cx,cy=(b[:2]+[x,y])*stride
    points=(kps[index].reshape(5,2)+[x,y])*stride
    row=np.concatenate([[cx-bw/2,cy-bh/2,bw,bh],points.ravel(),[scores[index]]]).astype('float32')
    row[:14:2]*=w/self.size;row[1:14:2]*=h/self.size;faces.append(row)
  if not faces:return np.empty((0,15),dtype='float32')
  faces=np.array(faces);keep=cv2.dnn.NMSBoxes(faces[:,:4].tolist(),faces[:,-1].tolist(),.6,.3)
  return faces[np.array(keep).reshape(-1)] if len(keep) else np.empty((0,15),dtype='float32')
def make(kind,module,path):
 engine=Path(path).with_suffix('.engine')
 if not engine.is_file():raise RuntimeError('GPU engine missing: '+str(engine))
 if kind=='face':return GPUFace(engine)
 if kind=='classification':obj=module.MobileNet(path,topK=5);field='model'
 elif kind=='detection':obj=module.YoloX(path);field='net'
 elif kind=='segmentation':obj=module.PPHumanSeg(path);field='_model'
 elif kind=='person':obj=module.MPPersonDet(path);field='model'
 elif kind=='pose':obj=module.MPPose(path);field='model'
 else:raise ValueError(kind)
 cpu=getattr(obj,field);names=list(cpu.getUnconnectedOutLayersNames());setattr(obj,field,TRTNet(engine,names));return obj
