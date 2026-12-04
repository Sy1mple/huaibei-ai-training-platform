"""Paddle GPU course utilities. All timings synchronize CUDA and include launch overhead."""
import json,time,statistics
from pathlib import Path
import paddle

def require_gpu():
 if not paddle.is_compiled_with_cuda() or paddle.device.cuda.device_count()<1:raise RuntimeError('Use Python 3 (Paddle GPU); CPU fallback is disabled')
 paddle.set_device('gpu:0')
 return {'version':paddle.__version__,'device':paddle.device.get_device(),'gpu':str(paddle.device.cuda.get_device_properties())}

def bench(fn,warmup=3,repeats=9,inner=5):
 require_gpu()
 for _ in range(warmup):result=fn()
 paddle.device.cuda.synchronize();samples=[]
 for _ in range(repeats):
  paddle.device.cuda.synchronize();start=time.perf_counter()
  for _ in range(inner):result=fn()
  paddle.device.cuda.synchronize();samples.append((time.perf_counter()-start)*1000/inner)
 return {'median_ms':statistics.median(samples),'min_ms':min(samples),'max_ms':max(samples),'samples_ms':samples,'warmup':warmup,'inner':inner,'synchronized':True,'device':'gpu:0'}

def compare(actual,expected,atol=1e-5,rtol=1e-5):
 import numpy as np
 assert 'gpu:0' in str(actual.place),'Result must stay on GPU'
 np.testing.assert_allclose(actual.numpy(),expected.numpy(),atol=atol,rtol=rtol)
 return float(paddle.abs(actual.astype('float32')-expected.astype('float32')).max().item())

def save_report(path,data):
 Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
