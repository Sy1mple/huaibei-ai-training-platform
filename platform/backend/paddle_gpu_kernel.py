import os
_tf32=os.environ.get('NVIDIA_TF32_OVERRIDE')
import paddle
if not paddle.is_compiled_with_cuda() or paddle.device.cuda.device_count()<1:raise RuntimeError('Paddle CUDA GPU is required; CPU fallback disabled')
paddle.set_device('gpu:0')
# Paddle sets this process-wide flag at import; restore the engine-build environment for TensorRT interoperability.
if _tf32 is None:os.environ.pop('NVIDIA_TF32_OVERRIDE',None)
else:os.environ['NVIDIA_TF32_OVERRIDE']=_tf32
from ipykernel.kernelapp import IPKernelApp
IPKernelApp.launch_instance()
