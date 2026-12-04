from pathlib import Path
import os
from functools import lru_cache
import paddle
ROOT=Path(__file__).resolve().parent
@lru_cache(maxsize=1)
def load_op():
 if not paddle.is_compiled_with_cuda():raise RuntimeError('Paddle CUDA is required')
 os.environ.setdefault('CUDA_HOME','/usr/local/cuda')
 os.environ.setdefault('MAX_JOBS','1')
 from paddle.utils.cpp_extension import load
 build=ROOT/'build';build.mkdir(exist_ok=True)
 return load(name='edge_affine_relu_ext',sources=[str(ROOT/'affine_relu.cc'),str(ROOT/'affine_relu.cu')],extra_cxx_cflags=['-O2'],extra_cuda_cflags=['-O2','-gencode=arch=compute_87,code=sm_87'],build_directory=str(build),verbose=True)
def fused_affine_relu(x,alpha=1.25,beta=.15):
 if not x.is_contiguous():raise ValueError('Use contiguous() before the CUDA operator')
 return load_op().edge_affine_relu(x,float(alpha),float(beta))
