from setuptools import setup
import os
import sys
import platform
from glob import glob


def _try_import_torch():
    """Try to import torch, first normally, then from user's site packages if in isolated build environment."""
    try:
        import torch
        from torch.utils.cpp_extension import BuildExtension, CppExtension, CUDAExtension
        try:
            from torch.utils.cpp_extension import ROCMExtension
        except ImportError:
            ROCMExtension = None
        return torch, BuildExtension, CppExtension, CUDAExtension, ROCMExtension
    except ImportError:
        # If not found, try to add user's site packages and other possible paths
        import site
        import sysconfig
        
        # Collect possible site package paths
        additional_paths = []
        
        # User site packages
        if hasattr(site, 'USER_SITE'):
            additional_paths.append(site.USER_SITE)
        
        # Try to find other site packages from sysconfig
        for scheme in sysconfig.get_scheme_names():
            try:
                paths = sysconfig.get_paths(scheme=scheme)
                if 'purelib' in paths:
                    additional_paths.append(paths['purelib'])
                if 'platlib' in paths:
                    additional_paths.append(paths['platlib'])
            except Exception:
                pass
        
        # Also check parent directories in case we're in a virtualenv
        # Look for site-packages in parent directories
        import os
        current_dir = os.path.abspath(os.curdir)
        for _ in range(5):
            candidate = os.path.join(current_dir, 'lib', 'site-packages')
            if os.path.exists(candidate):
                additional_paths.append(candidate)
            candidate = os.path.join(current_dir, 'lib64', 'site-packages')
            if os.path.exists(candidate):
                additional_paths.append(candidate)
            current_dir = os.path.dirname(current_dir)
        
        # Add paths to sys.path temporarily
        original_path = sys.path.copy()
        for path in additional_paths:
            if path and path not in sys.path:
                sys.path.insert(0, path)
        
        # Try importing again
        try:
            import torch
            from torch.utils.cpp_extension import BuildExtension, CppExtension, CUDAExtension
            try:
                from torch.utils.cpp_extension import ROCMExtension
            except ImportError:
                ROCMExtension = None
            return torch, BuildExtension, CppExtension, CUDAExtension, ROCMExtension
        except ImportError:
            # Restore original path
            sys.path = original_path
            raise


def get_extension_config():
    """Import torch and torch extension builders only when we are building extensions.

    This avoids importing torch at setup.py import time which otherwise forces
    pip to install torch into the PEP 517 isolated build environment when
    `pyproject.toml` lists torch in build-system.requires.
    """
    # Import here so an environment that already has torch can be used for local builds
    torch, BuildExtension, CppExtension, CUDAExtension, ROCMExtension = _try_import_torch()

    extension_dir = "torch_ans"
    sources = glob(f"{extension_dir}/*.cpp")
    include_dirs = [extension_dir]

    # extra_compile_args = {"cxx": ["-std=c++17", "-O3", '-fopenmp', '-march=native']}
    extra_compile_args = dict()
    extra_link_args = []

    if sys.platform == "win32":
        extra_compile_args["cxx"] = ["/std:c++17", "/O1", "/openmp"]
    elif sys.platform == "darwin":
        extra_compile_args["cxx"] = ["-std=c++17", "-O1", "-mmacosx-version-min=10.14"]
    else:
        extra_compile_args["cxx"] = ["-std=c++17", "-O1", "-fopenmp"]

    define_macros = []
    if (torch.cuda.is_available() and os.getenv("WITH_CUDA", "0") == "1") or os.getenv("FORCE_CUDA", "0") == "1":
        sources += glob(f"{extension_dir}/*.cu")
        ext_type = CUDAExtension
        define_macros += [("WITH_CUDA", None)]
        extra_compile_args["nvcc"] = ["-O3", "-std=c++17"]
    elif (getattr(torch.version, "hip", None) is not None and os.getenv("WITH_HIP", "0") == "1") or os.getenv("FORCE_ROCM", "0") == "1":
        sources += glob(f"{extension_dir}/*.cu")
        if ROCMExtension is not None:
            ext_type = ROCMExtension
            define_macros += [("WITH_HIP", None)]
            extra_compile_args["hipcc"] = ["-O3", "-std=c++17"]
        else:
            ext_type = CppExtension  # fallback if ROCMExtension not available
    else:
        ext_type = CppExtension

    if os.getenv("ENABLE_COVERAGE", "0") == "1":
        extra_compile_args["cxx"] += ["-fprofile-arcs", "-ftest-coverage"]
        extra_link_args += ["-fprofile-arcs", "-ftest-coverage"]
        if sys.platform != "darwin":
            extra_link_args += ["-lgcov"]
        if "nvcc" in extra_compile_args:
            extra_compile_args["nvcc"] += ["-Xcompiler", "-fprofile-arcs", "-Xcompiler", "-ftest-coverage"]

    ext_modules = [
        ext_type(
            "torch_ans._C",
            sources=sources,
            include_dirs=include_dirs,
            define_macros=define_macros,
            extra_compile_args=extra_compile_args,
            extra_link_args=extra_link_args,
        )
    ]
    # Use custom BuildExtension with ninja disabled and parallelism limited
    class CustomBuildExtension(BuildExtension):
        def __init__(self, *args, **kwargs):
            kwargs['use_ninja'] = False
            super().__init__(*args, **kwargs)
            self.parallel = 1
    cmdclass = {"build_ext": CustomBuildExtension}
    # Record the torch version used at build time so we can verify at runtime.
    try:
        build_ver_path = os.path.join(extension_dir, "_torch_build_version.py")
        with open(build_ver_path, "w") as _bv:
            _bv.write(f"BUILD_TORCH_VERSION = {repr(torch.__version__)}\n")
            _bv.write(f"BUILD_WITH_CUDA = {repr('nvcc' in extra_compile_args)}\n")
            _bv.write(f"BUILD_WITH_HIP = {repr('hipcc' in extra_compile_args)}\n")
    except Exception:
        # If writing fails for any reason, continue; the runtime check will be skipped.
        pass
    return ext_modules, cmdclass


# Only import/build extensions when building distributions or extensions.
# This prevents importing torch during metadata-only operations and allows
# local installs to use an existing torch in the environment.
ext_modules = []
cmdclass = {}
if any(arg in sys.argv for arg in ("build_ext", "bdist_wheel", "bdist_egg", "install", "develop")):
    ext_modules, cmdclass = get_extension_config()


setup(
    name="torch_ans",
    version="0.2.0",
    description="PyTorch extension for parallel-enabled ANS-based compression (C++/CUDA)",
    author="worldlife",
    author_email="worldlife@sjtu.edu.cn",
    url="https://github.com/worldlife123/torch_ans",
    packages=["torch_ans"],
    include_package_data=True,
    package_data={
        "torch_ans": [
            "*.hpp",
            "*.cpp",
            "*.h",
            # "*.hh",
            # "*.inl",
            # "*.ipp",
            "*.cu",
            "*.cuh",
        ]
    },
    ext_modules=ext_modules,
    cmdclass=cmdclass,
    install_requires=["torch>=1.10", "pybind11"],
    python_requires=">=3.7",
)