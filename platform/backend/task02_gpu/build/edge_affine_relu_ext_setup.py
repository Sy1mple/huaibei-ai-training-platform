import os
from paddle.utils.cpp_extension import CppExtension, CUDAExtension, BuildExtension, setup
from paddle.utils.cpp_extension import get_build_directory


setup(
    name='edge_affine_relu_ext',
    ext_modules=[
        CUDAExtension(
            sources=['/home/nvidia/ai-course/backend/task02_gpu/affine_relu.cc', '/home/nvidia/ai-course/backend/task02_gpu/affine_relu.cu'],
            include_dirs=[],
            library_dirs=[],
            extra_compile_args={'cxx':['-O2'], 'nvcc':['-O2', '-gencode=arch=compute_87,code=sm_87']},
            extra_link_args=[])],
    cmdclass={"build_ext" : BuildExtension.with_options(
        output_dir=r'/home/nvidia/ai-course/backend/task02_gpu/build/edge_affine_relu_ext',
        no_python_abi_suffix=True)
    })