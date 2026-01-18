# Implementation Plan: High-Performance Hybrid Assistant

## Overview

This implementation plan builds a **Rust + Python hybrid personal assistant** optimized for minimal resource usage (<10MB RAM idle), fast response times (<10ms), and intelligent LLM-powered automation. The architecture splits performance-critical operations (Rust) from intelligent decision-making (Python).

**Timeline: 2-3 weeks to working MVP**

## Project Structure

```
assistant/
├── rust_core/              # Rust daemon (Cargo project)
│   ├── src/
│   │   ├── lib.rs         # PyO3 exports
│   │   ├── daemon.rs      # Main daemon
│   │   ├── hotkey.rs      # Global hotkey
│   │   ├── context.rs     # Context capture
│   │   ├── input.rs       # Win32 input window
│   │   ├── storage.rs     # Memory store
│   │   └── executor.rs    # Process execution
│   ├── Cargo.toml
│   └── build.rs
├── orchestrator/           # Python orchestrator
│   ├── __init__.py
│   ├── router.py          # Command router
│   ├── llm.py             # LLM integration
│   ├── workflows.py       # Workflow engine
│   ├── plugins/           # Personal assistant plugins
│   │   ├── email.py
│   │   ├── files.py
│   │   └── ide.py
│   └── rules/             # Rule definitions
├── config.toml            # Configuration
├── pyproject.toml         # Python package
└── README.md
```

## Tasks

### Phase 1: Rust Core Foundation (Week 1)

- [x] 1. Set up Rust project with Tokio and PyO3
  - [x] 1.1 Initialize Cargo workspace
    - Create `rust_core/Cargo.toml` with dependencies
    - Add tokio (async runtime)
    - Add windows-rs (Windows APIs)
    - Add pyo3 (Python bridge)
    - Add serde, toml (configuration)
    - Add tracing (logging)
    - _Requirements: All_

  - [x] 1.2 Set up PyO3 build configuration
    - Configure `build.rs` for Python extension
    - Set up maturin for building Python wheels
    - Create basic Python module structure
    - _Requirements: 9.1, 9.2_

  - [x] 1.3 Create project directory structure
    - Set up Rust source modules
    - Set up Python orchestrator structure
    - Create config directory
    - _Requirements: All_

- [x] 2. Implement Rust daemon core
  - [x] 2.1 Create main daemon struct and lifecycle
    - Implement `DaemonCore` with Tokio runtime
    - Add start/stop methods
    - Add graceful shutdown handling
    - Implement configuration loading (TOML)
    - _Requirements: 1.1, 11.1, 11.5, 14.1_

  - [x] 2.2 Implement configuration hot-reload
    - Watch config file for changes
    - Reload configuration without restart
    - Validate configuration on reload
    - _Requirements: 14.1, 14.2, 14.3_

  - [x] 2.3 Set up structured logging
    - Configure tracing subscriber
    - Implement log rotation
    - Add performance tracing spans
    - _Requirements: 12.1, 12.2, 12.3_

- [x] 3. Implement global hotkey manager
  - [x] 3.1 Create event-driven hotkey listener
    - Use `RegisterHotKey` Win32 API
    - Implement message pump in dedicated thread
    - Add hotkey callback mechanism
    - _Requirements: 2.1, 2.2, 2.3_

  - [x] 3.2 Add hotkey registration with retry logic
    - Implement exponential backoff
    - Handle registration failures gracefully
    - Log registration status
    - _Requirements: 2.5, 10.1, 10.2_

  - [x] 3.3 Write unit tests for hotkey manager
    - Test registration success/failure
    - Test callback invocation
    - Test cleanup on shutdown
    - _Requirements: 2.1, 2.5_

- [x] 4. Implement native Win32 input interface
  - [x] 4.1 Create borderless Win32 window
    - Use CreateWindowEx with WS_POPUP style
    - Set always-on-top attribute
    - Position at screen center
    - Implement dark theme styling
    - _Requirements: 3.1, 3.2_

  - [x] 4.2 Implement input handling
    - Capture keyboard input (Unicode support)
    - Handle Enter key (submit)
    - Handle Escape key (cancel)
    - Auto-focus on show
    - _Requirements: 3.3, 3.4, 3.6_

  - [x] 4.3 Implement focus restoration
    - Store previous foreground window
    - Restore focus on hide
    - Measure focus restoration time
    - _Requirements: 3.5, 3.6_

  - [x] 4.4 Write unit tests for input interface
    - Test window creation
    - Test input capture
    - Test focus restoration
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.6_

- [x] 5. Implement parallel context capture
  - [x] 5.1 Create async context capture functions
    - Implement `capture_window()` using GetForegroundWindow
    - Implement `capture_process()` using process APIs
    - Implement `capture_clipboard()` using clipboard APIs
    - Implement `capture_workdir()` from window title
    - _Requirements: 4.1, 4.2, 4.3, 4.4_

  - [x] 5.2 Implement parallel capture with tokio::join!
    - Run all captures concurrently
    - Handle individual failures gracefully
    - Return partial context on errors
    - Measure total capture time
    - _Requirements: 4.5, 4.6_

  - [x] 5.3 Write unit tests for context capture
    - Test each capture function
    - Test parallel execution
    - Test error handling
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

- [x] 6. Checkpoint - Rust core functional
  - Verify all Rust components compile
  - Run unit tests
  - Measure performance metrics (RAM, CPU, latency)
  - Ask user if questions arise

### Phase 2: Python Bridge & Orchestrator (Week 2)

- [x] 7. Implement PyO3 bridge



  - [x] 7.1 Expose Rust daemon to Python
    - Create `#[pyclass]` for AssistantDaemon
    - Expose start/stop methods
    - Expose command callback registration
    - Implement async Python integration
    - _Requirements: 9.1, 9.2, 9.3, 9.4_

  - [x] 7.2 Implement zero-copy data transfer
    - Use PyO3 buffer protocol for large data
    - Avoid unnecessary serialization
    - Measure FFI overhead
    - _Requirements: 9.2, 9.5_

  - [x] 7.3 Build Python wheel with maturin
    - Configure maturin build
    - Test installation in virtual environment
    - Verify Python can import Rust module
    - _Requirements: 9.1_

  - [x] 7.4 Write integration tests
    - Test Rust-Python communication
    - Test async callback invocation
    - Test error propagation
    - _Requirements: 9.1, 9.2, 9.3_

- [-] 8. Implement Python command router
  - [x] 8.1 Create rule-based matching engine
    - Implement regex pattern matching
    - Implement exact string matching
    - Implement fuzzy matching
    - Add rule priority system
    - _Requirements: 7.1, 7.2, 7.7_

  - [x] 8.2 Implement LRU cache for command interpretations
    - Cache recent command → action mappings
    - Set cache size limit (1000 entries)
    - Implement cache invalidation
    - _Requirements: 7.7_

  - [x] 8.3 Add command routing logic
    - Try rule matching first (fast path)
    - Fall back to LLM on no match (slow path)
    - Log routing decisions
    - _Requirements: 7.1, 7.2, 7.3_

  - [x] 8.4 Write unit tests for router
    - Test rule matching
    - Test cache hits/misses
    - Test routing logic
    - _Requirements: 7.1, 7.2_

- [x] 9. Implement LLM integration
  - [x] 9.1 Create LLM client abstraction
    - Define common LLM interface
    - Support multiple providers (OpenAI, Anthropic, local)
    - Implement provider fallback
    - _Requirements: 17.1, 17.2, 17.3, 17.5_

  - [x] 9.2 Implement OpenAI integration
    - Use OpenAI Python SDK
    - Support GPT-4 and GPT-3.5-turbo
    - Handle API errors gracefully
    - _Requirements: 17.1_

  - [x] 9.3 Implement Anthropic integration
    - Use Anthropic Python SDK
    - Support Claude models
    - Handle API errors gracefully
    - _Requirements: 17.2_

  - [x] 9.4 Implement local model support
    - Support Ollama API
    - Support LM Studio API
    - Add model selection logic
    - _Requirements: 17.3_

  - [x] 9.5 Add LLM response caching
    - Cache responses by (command, context) hash
    - Set TTL for cache entries
    - Track cost savings from caching
    - _Requirements: 17.7_

  - [x] 9.6 Implement context injection
    - Include system context in prompts
    - Include command history
    - Include user preferences
    - _Requirements: 7.6_

  - [x] 9.7 Add usage tracking
    - Track API calls per provider
    - Track token consumption
    - Estimate costs
    - _Requirements: 17.6_

  - [x] 9.8 Write unit tests for LLM integration
    - Test each provider (mocked)
    - Test fallback logic
    - Test caching
    - Test context injection
    - _Requirements: 17.1, 17.2, 17.3, 17.5, 17.7_

- [x] 10. Implement workflow engine
  - [x] 10.1 Create workflow DAG builder
    - Parse workflow definitions
    - Build dependency graph
    - Validate workflow structure
    - _Requirements: 8.1, 8.2_

  - [x] 10.2 Implement parallel workflow execution
    - Execute independent steps concurrently
    - Wait for dependencies
    - Handle step failures
    - _Requirements: 8.1, 8.2, 8.4_

  - [x] 10.3 Add workflow cancellation
    - Support cancelling running workflows
    - Clean up resources
    - _Requirements: 8.3_

  - [x] 10.4 Implement error recovery
    - Execute error handlers on failure
    - Support retry logic
    - Log workflow execution
    - _Requirements: 8.4, 8.5_

  - [x] 10.5 Write unit tests for workflow engine
    - Test DAG construction
    - Test parallel execution
    - Test error handling
    - _Requirements: 8.1, 8.2, 8.3, 8.4_

- [x] 11. Checkpoint - Python orchestrator functional
  - ✅ Verified Python can control Rust daemon
  - ✅ Tested command routing (rules + LLM)
  - ✅ Tested workflow execution
  - ✅ All integration tests passing
  - ✅ Production-ready codebase with real LLM integration

### Phase 3: Personal Assistant Features (Week 3)

- [ ] 12. Implement email automation plugin
  - [ ] 12.1 Create email sender module
    - Implement SMTP client
    - Implement Gmail API integration
    - Support attachments
    - _Requirements: 16.1_

  - [ ] 12.2 Add LLM email generation
    - Generate email content from context
    - Support different tones (professional, casual)
    - Include relevant context
    - _Requirements: 16.7_

  - [ ] 12.3 Write unit tests for email plugin
    - Test SMTP sending (mocked)
    - Test Gmail API (mocked)
    - Test LLM generation (mocked)
    - _Requirements: 16.1, 16.7_

- [ ] 13. Implement file organization plugin
  - [ ] 13.1 Create file analyzer
    - Detect file types
    - Extract file metadata
    - Analyze file content (text files)
    - _Requirements: 16.2_

  - [ ] 13.2 Add LLM-powered organization
    - Use LLM to categorize files
    - Generate folder structure
    - Suggest file moves
    - _Requirements: 16.2, 16.6_

  - [ ] 13.3 Implement file operations
    - Move files safely
    - Create directories
    - Handle conflicts
    - _Requirements: 16.2_

  - [ ] 13.4 Write unit tests for file plugin
    - Test file analysis
    - Test LLM categorization (mocked)
    - Test file operations
    - _Requirements: 16.2, 16.6_

- [ ] 14. Implement IDE automation plugin
  - [ ] 14.1 Create IDE launcher
    - Detect installed IDEs (VS Code, Kiro, etc.)
    - Launch IDE with project
    - Focus IDE window
    - _Requirements: 16.3_

  - [ ] 14.2 Implement prompt automation
    - Send text to IDE input
    - Trigger AI coding assistant
    - Monitor completion
    - _Requirements: 16.3_

  - [ ] 14.3 Add coding style learning
    - Analyze user's code history
    - Extract coding patterns
    - Generate style guide
    - _Requirements: 16.4_

  - [ ] 14.4 Write unit tests for IDE plugin
    - Test IDE detection
    - Test launching
    - Test prompt sending
    - _Requirements: 16.3_

- [ ] 15. Implement preference learning
  - [ ] 15.1 Create preference tracker
    - Track command patterns
    - Track successful workflows
    - Track user corrections
    - _Requirements: 16.4_

  - [ ] 15.2 Implement pattern recognition
    - Identify repeated commands
    - Suggest rule creation
    - Learn from feedback
    - _Requirements: 16.4, 7.5_

  - [ ] 15.3 Add preference storage
    - Store learned preferences
    - Update preferences over time
    - Allow manual editing
    - _Requirements: 16.4_

  - [ ] 15.4 Write unit tests for preference learning
    - Test pattern detection
    - Test rule suggestion
    - Test preference storage
    - _Requirements: 16.4, 7.5_

- [ ] 16. Checkpoint - Personal assistant features working
  - Test email automation
  - Test file organization
  - Test IDE automation
  - Test preference learning
  - Ask user if questions arise

### Phase 4: Integration & Polish (Week 3)

- [ ] 17. Implement Rust memory store
  - [ ] 17.1 Create memory-mapped file storage
    - Use memmap2 for zero-copy access
    - Implement append-only history log
    - Create B-tree index for fast lookups
    - _Requirements: 6.1, 6.2, 6.3_

  - [ ] 17.2 Add automatic compression
    - Compress data older than 30 days
    - Use zstd compression
    - Maintain index after compression
    - _Requirements: 6.4, 6.5_

  - [ ] 17.3 Implement concurrent access
    - Support multiple readers
    - Support single writer
    - Use RwLock for synchronization
    - _Requirements: 6.6_

  - [ ] 17.4 Write unit tests for memory store
    - Test write performance (<10ms)
    - Test read performance (<5ms)
    - Test compression
    - Test concurrent access
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.6_

- [ ] 18. Implement Rust execution engine
  - [ ] 18.1 Create async process spawner
    - Spawn processes with tokio
    - Capture stdout/stderr
    - Monitor process status
    - _Requirements: 5.1, 13.1, 13.2_

  - [ ] 18.2 Add PowerShell integration
    - Execute PowerShell scripts
    - Stream output
    - Handle errors
    - _Requirements: 13.1, 13.2, 13.3_

  - [ ] 18.3 Implement process monitoring
    - Track active processes
    - Enforce timeouts
    - Kill hung processes
    - _Requirements: 5.2, 13.4_

  - [ ] 18.4 Add parallel execution
    - Support concurrent process execution
    - Limit max concurrent processes
    - Queue overflow requests
    - _Requirements: 5.3_

  - [ ] 18.5 Write unit tests for execution engine
    - Test process spawning
    - Test output capture
    - Test timeout enforcement
    - Test parallel execution
    - _Requirements: 5.1, 5.2, 5.3, 13.1, 13.2_

- [ ] 19. End-to-end integration testing
  - [ ] 19.1 Test complete command flow
    - Hotkey → Context → Input → Route → LLM → Execute
    - Measure end-to-end latency
    - Verify all components work together
    - _Requirements: All_

  - [ ] 19.2 Test real workflows
    - Email automation workflow
    - File organization workflow
    - IDE automation workflow
    - _Requirements: 16.1, 16.2, 16.3_

  - [ ] 19.3 Performance profiling
    - Measure RAM usage (idle and active)
    - Measure CPU usage (idle and active)
    - Measure response times
    - Identify bottlenecks
    - _Requirements: 1.1, 1.2, 1.3, 2.2_

- [ ] 20. Documentation and deployment
  - [ ] 20.1 Write user documentation
    - Installation guide
    - Configuration guide
    - Command examples
    - Workflow examples
    - _Requirements: All_

  - [ ] 20.2 Create Windows installer
    - Build release binaries
    - Create installer script
    - Add to Windows startup
    - _Requirements: 11.1_

  - [ ] 20.3 Write developer documentation
    - Architecture overview
    - Plugin development guide
    - Contributing guidelines
    - _Requirements: 16.5_

- [ ] 21. Final checkpoint - MVP complete
  - All tests passing
  - Performance targets met
  - Documentation complete
  - Ready for daily use

## Notes

- Tasks are organized by phase for incremental progress
- Each phase builds on the previous one
- Checkpoints ensure validation before proceeding
- Property-based tests will be added for critical components
- Performance targets: <10MB RAM idle, <10ms response, <5ms context capture
- LLM integration is core to the assistant's intelligence
- Python provides flexibility for AI features
- Rust provides performance for system integration

## Success Criteria

The MVP is complete when:
- ✅ Daemon starts in <500ms
- ✅ Hotkey responds in <10ms
- ✅ Context captured in <5ms
- ✅ Commands routed via rules or LLM
- ✅ At least 3 workflows automated (email, files, IDE)
- ✅ RAM usage <10MB idle, <50MB active
- ✅ CPU usage <0.1% idle
- ✅ User can execute daily tasks via assistant
