import paddle,numpy as np,json
from pathlib import Path
from ops import fused_affine_relu
paddle.set_device('gpu:0');paddle.seed(42)
x=paddle.randn([2,3,17],dtype='float32');x.stop_gradient=False
y=fused_affine_relu(x);y.sum().backward()
z=x.detach().clone();z.stop_gradient=False
reference=paddle.nn.functional.relu(z*1.25+.15);reference.sum().backward()
np.testing.assert_allclose(y.numpy(),reference.numpy(),atol=1e-5,rtol=1e-5)
np.testing.assert_allclose(x.grad.numpy(),z.grad.numpy(),atol=1e-6)
assert 'gpu:0' in str(y.place)
report={'forward_max_error':float(paddle.abs(y-reference).max().item()),'backward_max_error':float(paddle.abs(x.grad-z.grad).max().item()),'device':str(y.place),'status':'passed'}
Path(__file__).with_name('operator-validation.json').write_text(json.dumps(report,indent=2));print(report)
