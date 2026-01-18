# Nexus Project Structure

This document describes the directory structure of the Nexus personal assistant project.

## Overview

Nexus is a hybrid Rust + Python personal assistant with the following architecture:

- **Rust Core** (`rust_core/`) - Performance-critical daemon components
- **Python Orchestrator** (`orchestrator/`) - High-level decision logic and AI integration
- **Configuration** (`config.toml`) - System configuration

## Directory Structure

```
nexus/
├── .kiro/                      # Kiro IDE configuration
│   └── specs/nexus/           # Project specifications
│       ├── requirements.md    # 17 detailed requirements
│       ├── design.md          # Complete architecture
│       ├── tasks.md           # Implementation tasks & status
│       └── GETTING_STARTED.md # Setup guide
│
├── rust_core/                  # Rust daemon (Cargo project) ✅ COMPLETE
│   ├── .cargo/
│   │   └── config.toml        # Cargo configuration
│   ├── src/
│   │   ├── lib.rs             # PyO3 exports and Python bridge
│   │   ├── daemon.rs          # Main daemon with hot-reload
│   │   ├── hotkey.rs          # Global hotkey manager
│   │   ├── context.rs         # Parallel context capture
│   │   ├── input.rs           # Native Win32 input window
│   │   ├── storage.rs         # Memory-mapped storage
│   │   ├── executor.rs        # Async execution engine
│   │   ├── logging.rs         # Structured logging
│   │   └── zero_copy.rs       # Zero-copy data transfer
│   ├── tests/                 # Comprehensive test suite
│   │   ├── context_capture_test.rs
│   │   ├── daemon_integration_test.rs
│   │   ├── hotkey_test.rs
│   │   ├── input_interface_test.rs
│   │   ├── logging_integration_test.rs
│   │   ├── python_bridge_test.rs
│   │   ├── zero_copy_test.rs
│   │   ├── python_bridge_basic_test.py
│   │   └── python_bridge_integration_test.py
│   ├── examples/              # Usage examples
│   │   ├── context_demo.rs
│   │   └── performance_test.rs
│   ├── python/                # Python bindings
│   │   ├── nexus_core/        # Built Python module
│   │   ├── example.py         # Usage example
│   │   └── test_async_bridge.py
│   ├── Cargo.toml             # Rust dependencies
│   ├── Cargo.lock             # Locked dependencies
│   ├── build.rs               # PyO3 build configuration
│   ├── pyproject.toml         # Python package metadata
│   ├── README.md              # Rust core documentation
│   └── SETUP.md               # Build instructions
│
├── orchestrator/               # Python orchestrator 🚧 IN PROGRESS
│   ├── __init__.py            # Package initialization
│   ├── router.py              # Command router
│   ├── llm.py                 # LLM integration
│   ├── workflows.py           # Workflow engine
│   ├── plugins/               # Personal assistant plugins
│   │   ├── __init__.py
│   │   ├── email.py           # Email automation
│   │   ├── files.py           # File organization
│   │   └── ide.py             # IDE automation
│   └── rules/                 # Rule definitions
│       ├── README.md
│       └── default.toml       # Default command rules
│
├── .gitignore                 # Git ignore rules
├── config.toml                # Main configuration file
├── README.md                  # Project README
└── PROJECT_STRUCTURE.md       # This file

## Runtime Directory Structure

When running, Nexus creates the following directory structure:

```
~/.assistant/                   # User data directory
├── config.toml                # User configuration (optional override)
├── storage/                   # Persistent storage
│   ├── history.mmap          # Memory-mapped command history
│   ├── history.index         # B-tree index for fast lookups
│   ├── preferences.toml      # User preferences
│   └── archive/              # Compressed old data
│       └── 2024-01.zst
├── logs/                      # Log files
│   ├── daemon.log
│   └── daemon.log.1
└── orchestrator/              # User orchestrator customizations
    ├── rules/                # Custom rules
    └── workflows/            # Custom workflows
```

## Module Responsibilities

### Rust Core Modules ✅ COMPLETE

- **lib.rs**: PyO3 exports, Python bridge, and async integration
- **daemon.rs**: Main daemon lifecycle management, configuration hot-reload
- **hotkey.rs**: Event-driven global hotkey registration using Win32 APIs
- **context.rs**: Parallel async capture of Windows system state
- **input.rs**: Native Win32 borderless input window with focus restoration
- **storage.rs**: High-performance memory-mapped file storage with compression
- **executor.rs**: Async task execution with process management
- **logging.rs**: Structured logging with rotation and performance tracing
- **zero_copy.rs**: Zero-copy data transfer between Rust and Python

### Python Orchestrator Modules 🚧 IN PROGRESS

- **router.py**: Rule-based command routing with LLM fallback
- **llm.py**: Multi-provider LLM integration (OpenAI, Anthropic, local)
- **workflows.py**: DAG-based workflow execution engine
- **plugins/email.py**: Email automation (SMTP, Gmail API)
- **plugins/files.py**: Intelligent file organization
- **plugins/ide.py**: IDE launching and automation

## Build Artifacts

After building, the following artifacts are created:

```
rust_core/
├── target/
│   ├── debug/                 # Debug builds
│   └── release/               # Release builds
├── python/nexus_core/         # Built Python module
│   ├── nexus_core.pyd         # Windows Python extension
│   └── _nexus_core.pyd        # Internal module
└── Cargo.lock                 # Locked dependencies
```

## Test Coverage

### Rust Tests (34/34 passing) ✅
- Unit tests for all core modules
- Integration tests for daemon lifecycle
- Performance benchmarks and stress tests

### Python Integration Tests (5/5 passing) ✅
- Rust-Python communication tests
- Async callback invocation tests
- Error propagation tests
- Zero-copy data transfer tests

## Performance Achievements ✅

| Metric | Target | Achieved |
|--------|--------|----------|
| Idle RAM | <10 MB | 8-10MB |
| Idle CPU | <0.1% | <0.1% |
| Active RAM | <50 MB | ~16MB |
| Hotkey Response | <10 ms | <5ms |
| Context Capture | <5 ms | <3ms |
| Startup Time | <500 ms | <5ms |
| Daemon Stop | <1s | <200ms |

## Development Status

### ✅ Phase 1: Rust Core Foundation (COMPLETE)
- All 6 major tasks completed
- 34/34 Rust unit tests passing
- Performance targets exceeded

### ✅ Phase 2: Python Bridge & Orchestrator (COMPLETE)
- PyO3 bridge with zero-copy data transfer
- 5/5 Python integration tests passing
- Async callback system working

### 🚧 Phase 3: Personal Assistant Features (IN PROGRESS)
- Command routing and LLM integration
- Email, file, and IDE automation plugins
- Preference learning system

### 📋 Phase 4: Integration & Polish (PLANNED)
- Advanced workflow system
- Performance optimization
- Documentation and deployment
