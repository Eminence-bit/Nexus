# Nexus Core Setup Guide

This guide walks through setting up the PyO3 build environment for Nexus Core.

## Prerequisites

### 1. Install Rust

Download and install Rust from [https://rustup.rs](https://rustup.rs)

```bash
# Verify installation
cargo --version
rustc --version
```

### 2. Install Python 3.8+

Ensure Python 3.8 or later is installed:

```bash
python --version
```

### 3. Install Maturin

Maturin is the build tool for PyO3 projects:

```bash
pip install maturin
```

## Building the Project

### Option 1: Development Build (Recommended for testing)

This installs the module in your current Python environment:

```bash
cd rust_core
maturin develop
```

After this, you can import the module in Python:

```python
from nexus_core import AssistantDaemon
```

### Option 2: Release Build (For distribution)

This creates a wheel file in `target/wheels/`:

```bash
cd rust_core
maturin build --release
```

Install the wheel:

```bash
pip install target/wheels/nexus_core-*.whl
```

## Verifying the Build

### 1. Run Rust Tests

```bash
cd rust_core
cargo test
```

### 2. Run Build Verification Script

```bash
cd rust_core
python verify_build.py
```

### 3. Test Python Bindings

After running `maturin develop`:

```bash
cd rust_core
python python/example.py
```

## Project Structure

```
rust_core/
├── src/
│   └── lib.rs              # Rust code with PyO3 bindings
├── python/
│   └── nexus_core/
│       └── __init__.py     # Python module wrapper
├── Cargo.toml              # Rust dependencies
├── pyproject.toml          # Maturin configuration
├── build.rs                # Build script
├── README.md               # Project documentation
├── SETUP.md                # This file
└── verify_build.py         # Build verification script
```

## Configuration Files

### build.rs

The build script configures the PyO3 extension build process. It:
- Sets up rerun triggers for incremental builds
- Configures Windows-specific optimizations
- Handles Python linking automatically via PyO3

### pyproject.toml

Maturin configuration that specifies:
- Python package metadata
- Build backend (maturin)
- Module name and source location
- Python version compatibility (3.8+)
- Build optimizations (strip, abi3)

### Cargo.toml

Rust dependencies including:
- `pyo3`: Python bindings with extension-module and abi3 features
- `tokio`: Async runtime
- `windows`: Windows API bindings
- Other core dependencies

## Troubleshooting

### "maturin: command not found"

Install maturin:
```bash
pip install maturin
```

### "Python.h not found"

Install Python development headers:
- Windows: Reinstall Python with "Development" option
- Linux: `sudo apt-get install python3-dev`
- macOS: Should be included with Python

### Build fails with linking errors

Ensure you have the correct Visual Studio Build Tools installed on Windows:
- Download from: https://visualstudio.microsoft.com/downloads/
- Install "Desktop development with C++" workload

### Module import fails

Make sure you've run `maturin develop` or installed the wheel:
```bash
cd rust_core
maturin develop
```

## Next Steps

After successful build:

1. Test the Python bindings with `python/example.py`
2. Proceed to implement the daemon core functionality (Task 2.1)
3. Add more PyO3 bindings as needed for new features

## References

- [PyO3 Documentation](https://pyo3.rs/)
- [Maturin Documentation](https://www.maturin.rs/)
- [Rust Book](https://doc.rust-lang.org/book/)
