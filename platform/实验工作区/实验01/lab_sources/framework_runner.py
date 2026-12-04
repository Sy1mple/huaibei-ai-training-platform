"""Task 2 framework probe and exercise runner, also usable without the web app."""
import argparse
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import platform
import runpy
import socket
import sys
import time
import traceback


FRAMEWORKS = {'paddle': 'PaddlePaddle', 'torch': 'PyTorch', 'tensorflow': 'TensorFlow'}
EXPECTED = {'tensor': [[7.0, 10.0], [15.0, 22.0]], 'linear': [[-1.25], [-2.25]]}
SAMPLES = {
    'paddle': {
        'tensor': '''import paddle

# 平台将 LAB_DEVICE 设为 cpu 或 gpu，独立运行时默认使用 CPU。
LAB_DEVICE = globals().get("LAB_DEVICE", "cpu")
paddle.set_device("gpu:0" if LAB_DEVICE == "gpu" else "cpu")

x = paddle.to_tensor([[1.0, 2.0], [3.0, 4.0]], dtype="float32")
result = paddle.matmul(x, x)
print("输入张量", x)
print("矩阵乘法结果", result)
''',
        'linear': '''import paddle

LAB_DEVICE = globals().get("LAB_DEVICE", "cpu")
paddle.set_device("gpu:0" if LAB_DEVICE == "gpu" else "cpu")

# y = 0.5 * x1 - x2 + 0.25
x = paddle.to_tensor([[1.0, 2.0], [3.0, 4.0]], dtype="float32")
model = paddle.nn.Linear(2, 1)
with paddle.no_grad():
    model.weight.set_value(paddle.to_tensor([[0.5], [-1.0]]))
    model.bias.set_value(paddle.to_tensor([0.25]))
model.eval()
with paddle.no_grad():
    result = model(x)
print("线性模型推理结果", result)
''',
    },
    'torch': {
        'tensor': '''import torch

LAB_DEVICE = globals().get("LAB_DEVICE", "cpu")
device = "cuda:0" if LAB_DEVICE == "gpu" else "cpu"
x = torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.float32, device=device)
result = torch.matmul(x, x)
print("输入张量", x)
print("矩阵乘法结果", result)
''',
        'linear': '''import torch

LAB_DEVICE = globals().get("LAB_DEVICE", "cpu")
device = "cuda:0" if LAB_DEVICE == "gpu" else "cpu"
x = torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.float32, device=device)
model = torch.nn.Linear(2, 1).to(device)
with torch.no_grad():
    model.weight.copy_(torch.tensor([[0.5, -1.0]], device=device))
    model.bias.copy_(torch.tensor([0.25], device=device))
model.eval()
with torch.no_grad():
    result = model(x)
print("线性模型推理结果", result)
''',
    },
    'tensorflow': {
        'tensor': '''import tensorflow as tf

LAB_DEVICE = globals().get("LAB_DEVICE", "cpu")
device = "/GPU:0" if LAB_DEVICE == "gpu" else "/CPU:0"
with tf.device(device):
    x = tf.constant([[1.0, 2.0], [3.0, 4.0]], dtype=tf.float32)
    result = tf.matmul(x, x)
print("输入张量", x)
print("矩阵乘法结果", result)
''',
        'linear': '''import numpy as np
import tensorflow as tf

LAB_DEVICE = globals().get("LAB_DEVICE", "cpu")
device = "/GPU:0" if LAB_DEVICE == "gpu" else "/CPU:0"
with tf.device(device):
    x = tf.constant([[1.0, 2.0], [3.0, 4.0]], dtype=tf.float32)
    model = tf.keras.Sequential([
        tf.keras.layers.Input(shape=(2,)),
        tf.keras.layers.Dense(1),
    ])
    model.layers[0].set_weights([
        np.asarray([[0.5], [-1.0]], dtype="float32"),
        np.asarray([0.25], dtype="float32"),
    ])
    result = model(x, training=False)
print("线性模型推理结果", result)
''',
    },
}


def device_info(module, framework):
    if framework == 'paddle':
        cuda_build = bool(module.is_compiled_with_cuda())
        count = module.device.cuda.device_count() if cuda_build else 0
        return {'cuda_build': cuda_build, 'gpu_count': count}
    if framework == 'torch':
        return {'cuda_build': module.version.cuda is not None,
                'gpu_count': module.cuda.device_count() if module.cuda.is_available() else 0}
    gpus = module.config.list_physical_devices('GPU')
    return {'cuda_build': bool(module.test.is_built_with_cuda()), 'gpu_count': len(gpus)}


def run(args):
    report = {'schema_version': 1, 'kind': 'environment' if args.probe else 'execution',
              'collected_at': datetime.now(timezone.utc).isoformat(), 'framework': args.framework,
              'python': sys.version, 'executable': sys.executable, 'hostname': socket.gethostname(),
              'platform': platform.platform(), 'architecture': platform.machine(),
              'requested_device': args.device, 'case': args.case, 'status': 'failed',
              'stage': 'import', 'error_code': '', 'error': ''}
    if not args.probe:
        report['code'] = Path(args.code).read_text(encoding='utf-8') if args.code else SAMPLES[args.framework][args.case]
    try:
        module = importlib.import_module(args.framework)
        report['version'] = module.__version__
        report['stage'] = 'device'
        report.update(device_info(module, args.framework))
        if args.probe:
            report['status'] = 'available'
            return report
        if args.device == 'gpu' and report['gpu_count'] < 1:
            report['error_code'] = 'gpu_unavailable'
            report['error'] = '当前框架环境未发现可用 GPU。'
            return report
        if args.framework == 'tensorflow':
            module.config.set_soft_device_placement(False)
        report['stage'] = 'execution'
        start = time.perf_counter()
        if args.code:
            values = runpy.run_path(args.code, init_globals={'LAB_DEVICE': args.device})
        else:
            values = {'LAB_DEVICE': args.device}
            exec(compile(SAMPLES[args.framework][args.case], '<course-example>', 'exec'), values)
        result = values.get('result')
        if result is None:
            raise ValueError('请将最终输出张量命名为 result。')
        if args.framework == 'paddle':
            if not isinstance(result, module.Tensor):
                raise ValueError('result 应为 Paddle Tensor。')
            report['actual_device'] = str(result.place)
            output = result.numpy().tolist()
        elif args.framework == 'torch':
            if not isinstance(result, module.Tensor):
                raise ValueError('result 应为 PyTorch Tensor。')
            report['actual_device'] = str(result.device)
            output = result.detach().cpu().numpy().tolist()
        else:
            if not module.is_tensor(result):
                raise ValueError('result 应为 TensorFlow Tensor。')
            report['actual_device'] = result.device
            output = result.numpy().tolist()
        report.update({'result': output, 'shape': list(result.shape), 'dtype': str(result.dtype),
                       'elapsed_ms': round((time.perf_counter() - start) * 1000, 3),
                       'status': 'executed', 'stage': 'complete'})
    except ModuleNotFoundError as error:
        report['status'] = 'missing' if error.name == args.framework else 'failed'
        report['error_code'] = 'framework_missing' if report['status'] == 'missing' else 'dependency_missing'
        report['error'] = str(error)
    except Exception as error:
        report['error_code'] = 'execution_failed'
        report['error'] = f'{type(error).__name__}: {error}'
        traceback.print_exc()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--framework', choices=FRAMEWORKS, required=True)
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--device', choices=['cpu', 'gpu'], default='cpu')
    parser.add_argument('--case', choices=EXPECTED, default='tensor')
    parser.add_argument('--code', help='Student Python file with a final tensor named result')
    parser.add_argument('--output', default='framework_result.json')
    args = parser.parse_args()
    result = run(args)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    print('Report saved:', path.resolve())


if __name__ == '__main__':
    main()
