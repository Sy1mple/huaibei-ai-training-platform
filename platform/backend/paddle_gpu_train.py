"""Train and validate on Paddle GPU; raises instead of falling back to CPU."""
from pathlib import Path
import json,time,sys,argparse
import numpy as np
import paddle

def run(output):
 if not paddle.is_compiled_with_cuda() or paddle.device.cuda.device_count()<1:raise RuntimeError('Paddle GPU is required; CPU fallback is disabled')
 paddle.set_device('gpu:0');paddle.seed(42)
 rng=np.random.default_rng(42)
 x=rng.normal(size=(640,2)).astype('float32');y=(x[:,0]+x[:,1]>0).astype('int64')
 train_x=paddle.to_tensor(x[:512]);train_y=paddle.to_tensor(y[:512])
 test_x=paddle.to_tensor(x[512:]);test_y=paddle.to_tensor(y[512:])
 assert 'gpu:0' in str(train_x.place)
 net=paddle.nn.Linear(2,2);optimizer=paddle.optimizer.Adam(.05,parameters=net.parameters())
 history=[];start=time.perf_counter()
 for epoch in range(80):
  net.train();loss=paddle.nn.functional.cross_entropy(net(train_x),train_y)
  loss.backward()
  assert all(p.grad is not None and bool(paddle.isfinite(p.grad).all().item()) for p in net.parameters())
  optimizer.step();optimizer.clear_grad()
  history.append(float(loss.item()))
 net.eval()
 with paddle.no_grad():
  predictions=net(test_x);accuracy=float((predictions.argmax(1)==test_y).astype('float32').mean().item())
 assert accuracy>=.90,accuracy
 assert history[-1]<history[0],history
 output=Path(output);output.mkdir(parents=True,exist_ok=True)
 weights=output/'linear-gpu.pdparams';paddle.save(net.state_dict(),str(weights))
 restored=paddle.nn.Linear(2,2);restored.set_state_dict(paddle.load(str(weights)));restored.eval()
 with paddle.no_grad():delta=float(paddle.abs(restored(test_x)-predictions).max().item())
 assert delta<=1e-6,delta
 # Real CUDA convolution + cuDNN backward, independent of the linear training example.
 cnn=paddle.nn.Sequential(paddle.nn.Conv2D(3,8,3,padding=1),paddle.nn.ReLU(),paddle.nn.AdaptiveAvgPool2D(1),paddle.nn.Flatten(),paddle.nn.Linear(8,2))
 images=paddle.randn([4,3,32,32]);labels=paddle.to_tensor([0,1,0,1],dtype='int64')
 logits=cnn(images);conv_loss=paddle.nn.functional.cross_entropy(logits,labels);conv_loss.backward()
 assert 'gpu:0' in str(logits.place)
 conv_gradient=float(paddle.abs(cnn[0].weight.grad).sum().item());assert conv_gradient>0
 report={'version':paddle.__version__,'python':sys.executable,'module':paddle.__file__,'cuda_compiled':True,'device_count':paddle.device.cuda.device_count(),'device':'gpu:0','cpu_fallback':False,'tensor_place':str(train_x.place),'parameters_place':[str(p.place) for p in net.parameters()],'epochs':80,'train_samples':512,'test_samples':128,'first_loss':history[0],'final_loss':history[-1],'accuracy':accuracy,'reload_max_error':delta,'convolution_backward':'passed','convolution_gradient_l1':conv_gradient,'elapsed_seconds':round(time.perf_counter()-start,3),'weights':str(weights),'history':history}
 (output/'training-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 return report
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args()
 print(json.dumps(run(args.output),ensure_ascii=False,indent=2))
