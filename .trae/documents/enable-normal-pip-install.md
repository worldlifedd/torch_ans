# Plan: Enable Normal `pip install torch_ans` Without `--no-build-isolation`

## Summary

Remove `torch` and `pybind11` from `[build-system].requires` in `pyproject.toml` to enable normal `pip install torch_ans` installation. The setup.py already has lazy imports that handle torch/pybind11 at build time.

## Current State Analysis

### Problem
- `pyproject.toml` lists `torch>=1.10` and `pybind11` in `[build-system].requires`
- PEP 517 isolated build environment installs these packages during build
- This causes issues because:
  - Torch installed in isolated env may be CPU-only (even if user has CUDA)
  - No way to specify custom PyTorch index URLs (CUDA variants)
  - Forces users to use `--no-build-isolation` flag

### Existing Solution in setup.py
The `setup.py` already implements the correct pattern:
- **Lazy imports**: torch and pybind11 are only imported inside `get_extension_config()` which is called at build time
- **Conditional build**: Extensions are only built when specific build commands are detected via `sys.argv`
- **Comments**: Explain this pattern to avoid importing torch at setup.py import time

## Proposed Changes

### 1. Modify `pyproject.toml`

**File**: `/workspace/pyproject.toml`

**Change**: Remove `torch>=1.10` and `pybind11` from `[build-system].requires`

**Before**:
```toml
[build-system]
requires = ["setuptools>=42", "wheel", "pybind11", "torch>=1.10"]
build-backend = "setuptools.build_meta"
```

**After**:
```toml
[build-system]
requires = ["setuptools>=42", "wheel"]
build-backend = "setuptools.build_meta"
```

**Rationale**: setup.py already handles lazy loading of torch and pybind11 at build time. These don't need to be in pyproject.toml's build-system.requires.

### 2. Update `README.md`

**File**: `/workspace/README.md`

**Changes**:
1. Update Installation section to remove `--no-build-isolation` from all examples
2. Add instruction to install PyTorch first
3. Keep CUDA-specific installation instructions with `WITH_CUDA=1`

**Before (lines 21-58)**:
```markdown
## Installation
It is highly recommended to install a specific version of [PyTorch](https://pytorch.org/get-started/locally/) first, then install torch_ans with `--no-build-isolation`. This is important for PyTorch version compability!


### From PyPI

```bash
pip install torch_ans --no-build-isolation
```

To build with CUDA support:

```bash
WITH_CUDA=1 pip install torch_ans --no-build-isolation
```
...
```

**After**:
```markdown
## Installation

### Prerequisites
- Install PyTorch first: [https://pytorch.org/get-started/locally/](https://pytorch.org/get-started/locally/)
- For CUDA support, install PyTorch with CUDA: `pip install torch --index-url https://download.pytorch.org/whl/cuXXX`

### From PyPI

```bash
pip install torch_ans
```

To build with CUDA support (requires CUDA-enabled PyTorch):

```bash
WITH_CUDA=1 pip install torch_ans
```

...
```

### 3. Update CI Workflow Files (Optional)

**Files**: 
- `.github/workflows/full_matrix_test.yml`
- `.github/workflows/cibuildwheel.yml`

**Change**: Remove `--no-build-isolation` from pip install commands in CI scripts

**Rationale**: These workflows should still work without `--no-build-isolation` since:
- CI already pre-installs the correct PyTorch version
- The isolated build environment won't have torch (good!)
- Extension builds will use the pre-installed PyTorch

## Verification Steps

1. **Test CPU build**:
   ```bash
   pip install torch
   pip install torch_ans
   python -c "import torch_ans; print(torch_ans.__version__)"
   ```

2. **Test CUDA build**:
   ```bash
   pip install torch --index-url https://download.pytorch.org/whl/cu124
   WITH_CUDA=1 pip install torch_ans
   python -c "import torch_ans; import torch; print('CUDA:', torch.cuda.is_available())"
   ```

3. **Test from source**:
   ```bash
   pip install torch
   pip install .
   ```

4. **Run tests**:
   ```bash
   pytest -q tests/
   ```

## Assumptions

1. User will have PyTorch installed before installing torch_ans
2. User can choose their PyTorch variant (CPU/CUDA) independently
3. The lazy import pattern in setup.py handles all build scenarios correctly
4. CI workflows have proper PyTorch pre-installation

## Compatibility

- **Backward compatible for `--no-build-isolation` users**: Will still work
- **No breaking changes**: Normal `pip install torch_ans` now just works
- **CI/CD**: Should continue to work without modifications (optional cleanup)
