# Nexus Core - Rust Daemon

High-performance Rust daemon core for the Nexus personal assistant, providing ultra-low latency system integration with Python bindings via PyO3.

## Features

- **Ultra-low resource usage**: <10MB RAM idle, <0.1% CPU
- **Event-driven architecture**: Zero CPU when idle
- **Native Windows integration**: Direct Win32 API calls
- **Python bindings**: Zero-copy FFI via PyO3
- **Async runtime**: Tokio-based parallel execution

## Building

### Prerequisites

- Rust 1.70+ (install from https://rustup.rs)
- Python 3.8+ (for Python bindings)
- Maturin (install with `pip install maturin`)

### Build Rust Library

```bash
# Development build
cargo build

# Release build (optimized)
cargo build --release

# Run tests
cargo test
```

### Build Python Wheel

```bash
# Install maturin if not already installed
pip install maturin

# Development build (installs in current venv)
maturin develop

# Release build (creates wheel in target/wheels/)
maturin build --release

# Install the wheel
pip install target/wheels/nexus_core-*.whl
```

## Usage from Python

```python
from nexus_core import AssistantDaemon

# Create daemon instance
daemon = AssistantDaemon("config.toml")

# Start the daemon
daemon.start()

# Check status
print(f"Running: {daemon.is_running()}")

# Get metrics
metrics = daemon.get_metrics()
print(f"Memory: {metrics.memory_usage_bytes} bytes")

# Stop the daemon
daemon.stop()
```

## Project Structure

```
rust_core/
├── src/
│   └── lib.rs              # Main library with PyO3 bindings
├── python/
│   └── nexus_core/
│       └── __init__.py     # Python module wrapper
├── Cargo.toml              # Rust dependencies
├── pyproject.toml          # Python package metadata
├── build.rs                # Build script for PyO3
└── README.md               # This file
```

## Development

### Running Tests

```bash
# Run Rust tests
cargo test

# Run with output
cargo test -- --nocapture

# Run specific test
cargo test test_basic
```

### Building for Distribution

```bash
# Build optimized wheel for distribution
maturin build --release --strip

# Build for multiple Python versions (if needed)
maturin build --release --strip --interpreter python3.8 python3.9 python3.10 python3.11
```

## Performance Targets

- Idle RAM: <10 MB
- Idle CPU: <0.1%
- Active RAM: <50 MB
- Hotkey response: <10 ms
- Context capture: <5 ms
- FFI overhead: <100 μs

## License

MIT
