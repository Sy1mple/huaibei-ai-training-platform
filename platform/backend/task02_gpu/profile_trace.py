import argparse
from pathlib import Path
import paddle
parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args()
paddle.set_device('gpu:0');a=paddle.randn([128,128]);b=paddle.randn([128,128])
with paddle.profiler.Profiler(targets=[paddle.profiler.ProfilerTarget.CPU,paddle.profiler.ProfilerTarget.GPU],record_shapes=True) as prof:
 for _ in range(5):c=a@b;prof.step()
prof.export(args.output,'json')
