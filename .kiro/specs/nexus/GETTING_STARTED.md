# Getting Started: High-Performance Hybrid Assistant

## 🎯 What You're Building

A **personal AI assistant** that:
- Responds to hotkeys in <10ms
- Uses <10MB RAM when idle
- Integrates LLM for intelligent decisions
- Automates emails, files, IDE tasks
- Learns your preferences over time

## 📋 Prerequisites

### Required Tools
```bash
# Rust (for daemon core)
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# Python 3.10+ (for orchestrator)
# Download from python.org (NOT Windows Store)

# Maturin (for building Rust-Python bridge)
pip install maturin

# Development tools
cargo install cargo-watch  # Auto-rebuild on changes
```

### Optional Tools
```bash
# For profiling
cargo install flamegraph

# For testing
cargo install cargo-nextest
```

## 🚀 Quick Start

### Step 1: Create Project Structure

```bash
# Create project directory
mkdir assistant
cd assistant

# Initialize Rust workspace
cargo init --lib rust_core
cd rust_core

# Add dependencies to Cargo.toml
```

**rust_core/Cargo.toml:**
```toml
[package]
name = "assistant_core"
version = "0.1.0"
edition = "2021"

[lib]
name = "assistant_core"
crate-type = ["cdylib"]

[dependencies]
tokio = { version = "1", features = ["full"] }
windows = { version = "0.52", features = [
    "Win32_Foundation",
    "Win32_UI_WindowsAndMessaging",
    "Win32_UI_Input_KeyboardAndMouse",
    "Win32_System_Threading",
] }
pyo3 = { version = "0.20", features = ["extension-module"] }
serde = { version = "1", features = ["derive"] }
toml = "0.8"
tracing = "0.1"
tracing-subscriber = "0.3"
memmap2 = "0.9"

[build-dependencies]
pyo3-build-config = "0.20"
```

### Step 2: Set Up Python Orchestrator

```bash
cd ..
mkdir orchestrator
cd orchestrator

# Create pyproject.toml
```

**pyproject.toml:**
```toml
[build-system]
requires = ["maturin>=1.0,<2.0"]
build-backend = "maturin"

[project]
name = "personal-assistant"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "openai>=1.0",
    "anthropic>=0.7",
    "aiohttp>=3.9",
    "pydantic>=2.0",
]

[tool.maturin]
python-source = "orchestrator"
module-name = "assistant_core"
```

### Step 3: Create Configuration

**config.toml:**
```toml
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10

[memory]
storage_dir = "~/.assistant"
max_history_size_mb = 100

[llm]
default_provider = "openai"
openai_api_key = "sk-..."  # Your API key
model = "gpt-4-turbo-preview"

[logging]
level = "info"
```

### Step 4: First Task - Set Up Rust Project

Follow **Task 1.1** from tasks.md:

```bash
cd rust_core

# Create src/lib.rs
```

**src/lib.rs:**
```rust
use pyo3::prelude::*;

#[pyclass]
struct AssistantDaemon {
    // Will be implemented
}

#[pymethods]
impl AssistantDaemon {
    #[new]
    fn new() -> Self {
        Self {}
    }
}

#[pymodule]
fn assistant_core(_py: Python, m: &PyModule) -> PyResult<()> {
    m.add_class::<AssistantDaemon>()?;
    Ok(())
}
```

### Step 5: Build and Test

```bash
# Build Rust extension
maturin develop

# Test in Python
python -c "import assistant_core; print('Success!')"
```

## 📚 Development Workflow

### Daily Development

```bash
# Terminal 1: Auto-rebuild Rust on changes
cd rust_core
cargo watch -x build

# Terminal 2: Run Python orchestrator
cd orchestrator
python -m orchestrator

# Terminal 3: Run tests
cargo test
pytest
```

### Testing

```bash
# Rust unit tests
cargo test

# Rust integration tests
cargo test --test '*'

# Python tests
pytest orchestrator/tests/

# Performance tests
cargo bench
```

### Debugging

```bash
# Rust with debug symbols
cargo build

# Python with Rust debug
RUST_BACKTRACE=1 python your_script.py

# Profiling
cargo flamegraph --bin assistant_daemon
```

## 🎓 Learning Resources

### Rust + Tokio
- [Tokio Tutorial](https://tokio.rs/tokio/tutorial)
- [Async Book](https://rust-lang.github.io/async-book/)

### PyO3
- [PyO3 Guide](https://pyo3.rs/)
- [Maturin Guide](https://www.maturin.rs/)

### Windows APIs
- [windows-rs Examples](https://github.com/microsoft/windows-rs)

## 🐛 Common Issues

### Issue: "Cannot find Python"
```bash
# Solution: Set Python path
export PYTHON_SYS_EXECUTABLE=/path/to/python
```

### Issue: "Linking error on Windows"
```bash
# Solution: Install Visual Studio Build Tools
# Download from: https://visualstudio.microsoft.com/downloads/
```

### Issue: "Tokio runtime error"
```rust
// Solution: Create runtime properly
let rt = tokio::runtime::Runtime::new()?;
rt.block_on(async {
    // Your async code
});
```

## 📖 Next Steps

1. **Read the design document** - Understand the architecture
2. **Start with Task 1** - Set up the Rust project
3. **Build incrementally** - Complete one task at a time
4. **Test frequently** - Run tests after each task
5. **Ask questions** - Use the checkpoint tasks to clarify

## 🎯 Milestones

- **Week 1**: Rust core functional (hotkey, context, input)
- **Week 2**: Python orchestrator with LLM integration
- **Week 3**: Personal assistant features (email, files, IDE)

## 💡 Tips

1. **Start simple** - Get basic hotkey working first
2. **Test early** - Don't wait to test integration
3. **Profile often** - Measure performance regularly
4. **Iterate fast** - Python allows quick experimentation
5. **Document decisions** - Note why you made choices

Ready to start? Open `tasks.md` and begin with **Task 1.1**!
