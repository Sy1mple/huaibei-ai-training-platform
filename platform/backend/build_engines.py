from pathlib import Path
import sys,json,time,hashlib
sys.path.append('/usr/lib/python3.10/dist-packages')
import tensorrt as trt
root=Path(__file__).resolve().parent
logger=trt.Logger(trt.Logger.WARNING)
rows=[]
for m in json.loads((root/'models/manifest.json').read_text()):
 src=root/'models'/m['id']/m['filename'];dst=src.with_suffix('.engine')
 if dst.exists():print('CACHED',m['id'],flush=True);continue
 print('BUILDING',m['id'],flush=True);start=time.monotonic()
 builder=trt.Builder(logger);network=builder.create_network(1<<int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH));parser=trt.OnnxParser(network,logger)
 if not parser.parse(src.read_bytes()):raise RuntimeError('\n'.join(str(parser.get_error(i)) for i in range(parser.num_errors)))
 config=builder.create_builder_config();config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE,256<<20);config.builder_optimization_level=0
 if m['id'] in ['pose','person']:config.clear_flag(trt.BuilderFlag.TF32)
 if builder.platform_has_fast_fp16 and m['id'] not in ['pose','person']:config.set_flag(trt.BuilderFlag.FP16)
 for i in range(network.num_inputs):
  tensor=network.get_input(i);shape=tuple(tensor.shape);print('INPUT',tensor.name,shape,flush=True)
  if any(d<0 for d in shape):
   size=320 if m['id']=='face' else 224
   fixed=tuple(d if d>0 else 1 if j==0 else size for j,d in enumerate(shape))
   profile=builder.create_optimization_profile();profile.set_shape(tensor.name,fixed,fixed,fixed);config.add_optimization_profile(profile)
 serialized=builder.build_serialized_network(network,config)
 if serialized is None:raise RuntimeError('GPU engine build failed: '+m['id'])
 dst.write_bytes(bytes(serialized));print('BUILT',m['id'],round(time.monotonic()-start,1),'seconds',flush=True)
 rows.append({'id':m['id'],'engine':str(dst),'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'engine_sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),'runtime':'TensorRT '+trt.__version__,'device':'cuda:0'})
(root/'gpu-build.json').write_text(json.dumps(rows,indent=2))
