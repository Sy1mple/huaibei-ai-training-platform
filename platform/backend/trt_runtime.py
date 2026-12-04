"""TensorRT 10 CUDA inference. A failed GPU execution raises; no CPU fallback."""
import sys,ctypes as C
from pathlib import Path
import numpy as np
sys.path.append('/usr/lib/python3.10/dist-packages')
import tensorrt as trt
CUDA=C.CDLL('/usr/local/cuda/lib64/libcudart.so')
for name,args in [('cudaMalloc',[C.POINTER(C.c_void_p),C.c_size_t]),('cudaFree',[C.c_void_p]),('cudaMemcpyAsync',[C.c_void_p,C.c_void_p,C.c_size_t,C.c_int,C.c_void_p]),('cudaStreamCreate',[C.POINTER(C.c_void_p)]),('cudaStreamSynchronize',[C.c_void_p]),('cudaStreamDestroy',[C.c_void_p])]:
 f=getattr(CUDA,name);f.argtypes=args;f.restype=C.c_int
def check(code):
 if code:raise RuntimeError('CUDA error '+str(code))
class TRTNet:
 def __init__(self,path,outputs=None):
  self.logger=trt.Logger(trt.Logger.WARNING);self.runtime=trt.Runtime(self.logger)
  self.engine=self.runtime.deserialize_cuda_engine(Path(path).read_bytes())
  if self.engine is None:raise RuntimeError('Cannot load TensorRT engine')
  self.context=self.engine.create_execution_context();self.names=[self.engine.get_tensor_name(i) for i in range(self.engine.num_io_tensors)]
  self.inputs=[n for n in self.names if self.engine.get_tensor_mode(n)==trt.TensorIOMode.INPUT]
  self.outputs=outputs or [n for n in self.names if n not in self.inputs]
  self.stream=C.c_void_p();check(CUDA.cudaStreamCreate(C.byref(self.stream)));self.buffers={};self.blob=None
 def setInput(self,blob,name=''):self.blob=np.ascontiguousarray(blob,dtype=trt.nptype(self.engine.get_tensor_dtype(self.inputs[0])))
 def getUnconnectedOutLayersNames(self):return self.outputs
 def forward(self,names=None):
  if self.blob is None:raise RuntimeError('Missing input')
  name=self.inputs[0]
  if not self.context.set_input_shape(name,self.blob.shape):raise RuntimeError('Input shape rejected: '+str(self.blob.shape))
  host={name:self.blob}
  for n in self.names:
   if n!=name:
    shape=tuple(self.context.get_tensor_shape(n))
    if min(shape)<0:raise RuntimeError('Unresolved output shape')
    host[n]=np.empty(shape,dtype=trt.nptype(self.engine.get_tensor_dtype(n)))
   size=host[n].nbytes
   if n not in self.buffers or self.buffers[n][1]<size:
    if n in self.buffers:check(CUDA.cudaFree(self.buffers[n][0]))
    ptr=C.c_void_p();check(CUDA.cudaMalloc(C.byref(ptr),size));self.buffers[n]=(ptr,size)
   if not self.context.set_tensor_address(n,self.buffers[n][0].value):raise RuntimeError('Tensor binding rejected')
  check(CUDA.cudaMemcpyAsync(self.buffers[name][0],C.c_void_p(host[name].ctypes.data),host[name].nbytes,1,self.stream))
  if not self.context.execute_async_v3(self.stream.value):raise RuntimeError('TensorRT GPU execution failed')
  requested=self.outputs if names is None or names=='' else list(names) if not isinstance(names,str) else [names]
  for n in requested:check(CUDA.cudaMemcpyAsync(C.c_void_p(host[n].ctypes.data),self.buffers[n][0],host[n].nbytes,2,self.stream))
  check(CUDA.cudaStreamSynchronize(self.stream))
  result=[host[n] for n in requested]
  return result if isinstance(names,(list,tuple)) else result[0]
 def close(self):
  for ptr,_ in self.buffers.values():CUDA.cudaFree(ptr)
  self.buffers.clear()
  if self.stream:CUDA.cudaStreamDestroy(self.stream);self.stream=None
 def __del__(self):
  try:self.close()
  except Exception:pass
