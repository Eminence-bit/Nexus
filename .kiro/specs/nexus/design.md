# Design Document: High-Performance Personal Assistant

## Overview

This design specifies a **hybrid Rust + Python architecture** optimized for minimal resource usage, maximum parallel execution, and sub-10ms response times. The system is split into two layers:

1. **Rust Daemon Core** - Performance-critical system integration (~5MB RAM idle, <0.1% CPU)
2. **Python Orchestrator** - High-level decision logic and workflow management

The architecture prioritizes:
- **Event-driven design** over polling
- **Async/parallel execution** over sequential blocking
- **Zero-copy data transfer** between Rust and Python
- **Native Windows APIs** over abstraction layers
- **Memory-mapped I/O** over traditional file operations

## Architecture

### System Layers

```
┌─────────────────────────────────────────────────────────────────┐
│                        User Interface                            │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Native Win32 Input Window (Rust)                        │  │
│  │  - Direct Win32 API calls                                │  │
│  │  - Zero framework overhead                               │  │
│  │  - <10ms response time                                   │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              ▲
                              │ Events
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Rust Daemon Core (5-10MB RAM)                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Event Loop (Tokio Async Runtime)                        │  │
│  │  - Global hotkey listener (event-driven)                 │  │
│  │  - Context capture (parallel async)                      │  │
│  │  - Input window management                               │  │
│  │  - Memory store (memory-mapped files)                    │  │
│  └──────────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Execution Engine (Tokio Tasks)                          │  │
│  │  - Process spawning & monitoring                         │  │
│  │  - Async I/O operations                                  │  │
│  │  - Parallel task execution                               │  │
│  └──────────────────────────────────────────────────────────┘  │
└───────────────────────────┬─────────────────────────────────────┘
                            │ PyO3 Bridge (zero-copy)
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│              Python Orchestrator (Lazy-loaded)                   │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Command Router                                          │  │
│  │  - Rule engine (regex, patterns)                         │  │
│  │  - Intent classification                                 │  │
│  │  - LLM fallback (optional)                               │  │
│  └──────────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Workflow Manager                                        │  │
│  │  - Multi-step orchestration                              │  │
│  │  - Dependency resolution                                 │  │
│  │  - Error recovery                                        │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Execution Targets                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│  │  PowerShell  │  │  AutoHotkey  │  │  WSL/Linux Tools     │ │
│  └──────────────┘  └──────────────┘  └──────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### Technology Stack

**Rust Components:**
- **Runtime**: Tokio (async/await, multi-threaded)
- **Windows APIs**: windows-rs (official Microsoft bindings)
- **Python Bridge**: PyO3 (zero-copy FFI)
- **Serialization**: bincode (fast binary format)
- **Logging**: tracing (structured, async-friendly)
- **Memory Store**: memmap2 (memory-mapped files)
- **Config**: serde + toml (hot-reload support)

**Python Components:**
- **Async**: asyncio (native async/await)
- **Rule Engine**: Custom regex + pattern matching
- **LLM**: OpenAI API / Local models (optional)
- **Workflow**: DAG-based execution graph

## Components and Interfaces

### 1. Rust Daemon Core

The main entry point and performance-critical subsystems.

**Module: `daemon_core`**

```rust
pub struct DaemonCore {
    runtime: tokio::runtime::Runtime,
    hotkey_manager: HotkeyManager,
    context_capture: ContextCapture,
    input_interface: InputInterface,
    memory_store: MemoryStore,
    execution_engine: ExecutionEngine,
    config: Arc<RwLock<Config>>,
}

impl DaemonCore {
    pub fn new(config_path: &Path) -> Result<Self>;
    pub async fn start(&mut self) -> Result<()>;
    pub async fn stop(&mut self) -> Result<()>;
    pub fn metrics(&self) -> DaemonMetrics;
}
```

**Responsibilities:**
- Initialize all subsystems
- Manage Tokio runtime
- Coordinate between components
- Expose Python API via PyO3
- Handle graceful shutdown

### 2. Global Hotkey Manager

Event-driven hotkey registration using Windows APIs.

**Module: `hotkey_manager`**

```rust
pub struct HotkeyManager {
    hotkey_id: u32,
    callback: Arc<dyn Fn(SystemContext) + Send + Sync>,
}

impl HotkeyManager {
    pub fn new(hotkey: &str, callback: impl Fn(SystemContext) + Send + Sync + 'static) -> Result<Self>;
    pub async fn register(&self) -> Result<()>;
    pub async fn unregister(&self) -> Result<()>;
    pub async fn listen(&self) -> Result<()>;  // Event loop
}
```

**Implementation Details:**
- Uses `RegisterHotKey` Win32 API
- Runs message pump in dedicated thread
- Triggers callback on hotkey press
- Zero CPU when idle (event-driven)
- Automatic re-registration on failure

### 3. Native Input Interface

Minimal Win32 window for text input.

**Module: `input_interface`**

```rust
pub struct InputInterface {
    hwnd: HWND,
    previous_window: HWND,
    callback: Arc<dyn Fn(String) + Send + Sync>,
}

impl InputInterface {
    pub fn new(callback: impl Fn(String) + Send + Sync + 'static) -> Result<Self>;
    pub async fn show(&mut self) -> Result<()>;
    pub async fn hide(&mut self) -> Result<()>;
    fn create_window(&self) -> Result<HWND>;
    fn window_proc(&self, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT;
}
```

**Window Specifications:**
- Direct Win32 API (no framework)
- Borderless, always-on-top
- 600x50px, centered
- Dark theme (#2b2b2b background)
- Unicode support
- <10ms show/hide time

### 4. Context Capture

Parallel async capture of system state.

**Module: `context_capture`**

```rust
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SystemContext {
    pub timestamp: SystemTime,
    pub active_window: WindowInfo,
    pub process: ProcessInfo,
    pub clipboard: String,
    pub working_dir: Option<PathBuf>,
}

pub struct ContextCapture;

impl ContextCapture {
    pub async fn capture() -> Result<SystemContext> {
        // Parallel async capture
        let (window, process, clipboard, workdir) = tokio::join!(
            Self::capture_window(),
            Self::capture_process(),
            Self::capture_clipboard(),
            Self::capture_workdir(),
        );
        
        Ok(SystemContext { /* ... */ })
    }
    
    async fn capture_window() -> Result<WindowInfo>;
    async fn capture_process() -> Result<ProcessInfo>;
    async fn capture_clipboard() -> Result<String>;
    async fn capture_workdir() -> Result<Option<PathBuf>>;
}
```

**Performance:**
- All captures run in parallel
- Total time: max(individual times), not sum
- Target: <5ms total

### 5. Memory Store

High-performance persistent storage using memory-mapped files.

**Module: `memory_store`**

```rust
pub struct MemoryStore {
    history_mmap: Mmap,
    preferences: Arc<RwLock<HashMap<String, Value>>>,
    index: Arc<RwLock<BTreeMap<SystemTime, u64>>>,  // timestamp -> offset
}

impl MemoryStore {
    pub fn new(storage_dir: &Path) -> Result<Self>;
    pub async fn save_command(&self, cmd: &CommandRecord) -> Result<()>;
    pub async fn get_history(&self, limit: usize) -> Result<Vec<CommandRecord>>;
    pub async fn save_preference(&self, key: &str, value: Value) -> Result<()>;
    pub async fn get_preference(&self, key: &str) -> Result<Option<Value>>;
    pub async fn compact(&self) -> Result<()>;  // Background compaction
}
```

**Storage Format:**
```
storage/
├── history.mmap        # Memory-mapped command history
├── history.index       # B-tree index for fast lookups
├── preferences.toml    # User preferences
└── archive/            # Compressed old data
    └── 2024-01.zst
```

**Performance:**
- Write: <10ms (append-only)
- Read: <5ms (memory-mapped, indexed)
- Zero-copy access
- Automatic compression of old data

### 6. Execution Engine

Async task execution with process management.

**Module: `execution_engine`**

```rust
pub struct ExecutionEngine {
    runtime: Handle,
    active_tasks: Arc<RwLock<HashMap<TaskId, JoinHandle<()>>>>,
    max_concurrent: usize,
}

impl ExecutionEngine {
    pub fn new(max_concurrent: usize) -> Self;
    
    pub async fn execute_command(&self, cmd: &str) -> Result<TaskId>;
    pub async fn execute_powershell(&self, script: &str) -> Result<Output>;
    pub async fn execute_workflow(&self, workflow: Workflow) -> Result<WorkflowResult>;
    pub async fn cancel_task(&self, task_id: TaskId) -> Result<()>;
    pub async fn wait_for_task(&self, task_id: TaskId) -> Result<TaskResult>;
    
    async fn spawn_process(&self, cmd: &str, args: &[&str]) -> Result<Child>;
    async fn monitor_process(&self, child: Child) -> Result<Output>;
}
```

**Features:**
- Parallel execution (up to `max_concurrent` tasks)
- Process monitoring without blocking
- Streaming output capture
- Timeout enforcement
- Automatic cleanup

### 7. Python Bridge (PyO3)

Zero-copy interface between Rust and Python.

**Module: `python_bridge`**

```rust
#[pyclass]
pub struct AssistantDaemon {
    core: Arc<Mutex<DaemonCore>>,
}

#[pymethods]
impl AssistantDaemon {
    #[new]
    pub fn new(config_path: String) -> PyResult<Self>;
    
    pub fn start(&self, py: Python) -> PyResult<()>;
    pub fn stop(&self) -> PyResult<()>;
    
    #[pyo3(signature = (callback))]
    pub fn on_command(&self, callback: PyObject) -> PyResult<()>;
    
    pub fn execute_async(&self, py: Python, cmd: String) -> PyResult<&PyAny>;
    pub fn get_metrics(&self) -> PyResult<PyDict>;
}
```

**Python Usage:**
```python
from assistant_core import AssistantDaemon

daemon = AssistantDaemon("config.toml")
daemon.start()

@daemon.on_command
async def handle_command(cmd: str, context: dict):
    # Your Python logic here
    result = await route_command(cmd, context)
    return result
```

### 8. Python Command Router

Rule-based command routing with LLM fallback.

**Module: `command_router.py`**

```python
class CommandRouter:
    def __init__(self):
        self.rules: List[CommandRule] = []
        self.cache: LRUCache = LRUCache(maxsize=1000)
        self.llm: Optional[LLMClient] = None
    
    async def route(self, cmd: str, context: SystemContext) -> CommandResult:
        # Try rule matching first (fast path)
        if rule := self.match_rule(cmd):
            return await self.execute_rule(rule, cmd, context)
        
        # Check cache
        if cached := self.cache.get(cmd):
            return await self.execute_cached(cached, context)
        
        # LLM fallback (slow path)
        if self.llm:
            result = await self.llm.interpret(cmd, context)
            self.cache.set(cmd, result)
            return result
        
        return CommandResult.unknown(cmd)
    
    def match_rule(self, cmd: str) -> Optional[CommandRule]:
        for rule in self.rules:
            if rule.matches(cmd):
                return rule
        return None
```

### 9. Python Workflow Manager

DAG-based workflow execution.

**Module: `workflow_manager.py`**

```python
class WorkflowManager:
    async def execute(self, workflow: Workflow, context: SystemContext) -> WorkflowResult:
        # Build dependency graph
        graph = self.build_dag(workflow)
        
        # Execute in topological order with parallelism
        results = {}
        for level in graph.levels():
            # Execute all tasks in this level in parallel
            tasks = [self.execute_step(step, results, context) for step in level]
            level_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Check for failures
            for step, result in zip(level, level_results):
                if isinstance(result, Exception):
                    return await self.handle_error(step, result, workflow)
                results[step.id] = result
        
        return WorkflowResult(success=True, results=results)
    
    async def execute_step(self, step: WorkflowStep, deps: Dict, context: SystemContext):
        # Resolve dependencies
        inputs = {k: deps[v] for k, v in step.dependencies.items()}
        
        # Execute via Rust execution engine
        return await daemon.execute_async(step.command, inputs, context)
```

## Data Models

### Command Record

```rust
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommandRecord {
    pub id: Uuid,
    pub timestamp: SystemTime,
    pub command: String,
    pub context: SystemContext,
    pub result: CommandResult,
    pub execution_time_us: u64,
}
```

### Workflow Definition

```python
@dataclass
class WorkflowStep:
    id: str
    command: str
    dependencies: Dict[str, str]  # input_name -> step_id
    timeout_ms: Optional[int] = None
    retry_count: int = 0

@dataclass
class Workflow:
    name: str
    steps: List[WorkflowStep]
    error_handler: Optional[str] = None
```

## Configuration

**Format: TOML**

```toml
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
startup_delay_ms = 0

[memory]
storage_dir = "~/.assistant"
max_history_size_mb = 100
compression_age_days = 30

[performance]
idle_memory_limit_mb = 10
active_memory_limit_mb = 50
context_capture_timeout_ms = 5

[logging]
level = "info"
format = "json"
max_file_size_mb = 10
rotation_count = 7

[python]
orchestrator_path = "./orchestrator"
lazy_load = true
```

## Performance Targets

| Metric | Target | Measurement |
|--------|--------|-------------|
| Idle RAM | <10 MB | Task Manager |
| Idle CPU | <0.1% | Task Manager |
| Active RAM | <50 MB | Task Manager |
| Hotkey Response | <10 ms | Timestamp diff |
| Context Capture | <5 ms | Tracing spans |
| Command Routing | <5 ms | Tracing spans |
| Memory Store Write | <10 ms | Tracing spans |
| Memory Store Read | <5 ms | Tracing spans |
| Startup Time | <500 ms | Process start to ready |
| Shutdown Time | <1 s | SIGTERM to exit |

## Error Handling

### Error Categories

1. **Recoverable** - Retry with exponential backoff
   - Hotkey registration failure
   - Context capture timeout
   - Memory store write failure

2. **Degraded Mode** - Continue with reduced functionality
   - Python orchestrator crash
   - LLM API unavailable
   - Clipboard access denied

3. **Fatal** - Log and restart daemon
   - Config file corrupted
   - Memory allocation failure
   - Windows API critical error

### Recovery Strategy

```rust
async fn handle_error(&self, error: Error) -> Result<()> {
    match error.category() {
        ErrorCategory::Recoverable => {
            for attempt in 1..=3 {
                tokio::time::sleep(Duration::from_millis(100 * 2_u64.pow(attempt))).await;
                if let Ok(()) = self.retry_operation().await {
                    return Ok(());
                }
            }
            self.enter_degraded_mode().await
        }
        ErrorCategory::Degraded => {
            self.disable_component(error.component()).await;
            Ok(())
        }
        ErrorCategory::Fatal => {
            self.save_state().await?;
            Err(error)
        }
    }
}
```

## Testing Strategy

### Rust Unit Tests
- Each module has comprehensive unit tests
- Mock Windows APIs for CI/CD
- Property-based testing with `proptest`
- Benchmark tests for performance regression

### Rust Integration Tests
- End-to-end daemon lifecycle
- Hotkey triggering and response
- Context capture accuracy
- Memory store persistence

### Python Unit Tests
- Command routing logic
- Workflow DAG construction
- Rule matching accuracy
- LLM integration (mocked)

### Performance Tests
- Memory usage profiling
- CPU usage monitoring
- Latency measurements
- Concurrent execution stress tests

### Property-Based Tests
- Context capture completeness
- Memory store round-trip
- Workflow execution order
- Error recovery behavior

## Deployment

### Build Process

```bash
# Build Rust daemon
cargo build --release

# Build Python wheel with Rust extension
maturin build --release

# Install
pip install target/wheels/assistant_core-*.whl
```

### Installation

```bash
# Install as Windows service
assistant-daemon install

# Start service
assistant-daemon start

# Check status
assistant-daemon status
```

### Directory Structure

```
C:\Users\<user>\.assistant\
├── config.toml
├── storage\
│   ├── history.mmap
│   ├── history.index
│   ├── preferences.toml
│   └── archive\
├── logs\
│   ├── daemon.log
│   └── daemon.log.1
└── orchestrator\
    ├── rules\
    ├── workflows\
    └── __pycache__\
```

## Monitoring and Observability

### Metrics Endpoint

```rust
// Expose metrics on localhost:9090
pub async fn metrics_server() -> Result<()> {
    let metrics = warp::path("metrics")
        .map(|| {
            let m = DAEMON_METRICS.lock().unwrap();
            warp::reply::json(&*m)
        });
    
    warp::serve(metrics).run(([127, 0, 0, 1], 9090)).await;
    Ok(())
}
```

### Metrics Format (JSON)

```json
{
  "uptime_seconds": 3600,
  "memory_usage_bytes": 8388608,
  "cpu_usage_percent": 0.05,
  "commands_processed": 42,
  "average_latency_us": 3500,
  "active_tasks": 2,
  "cache_hit_rate": 0.85
}
```

This design provides a foundation for an ultra-fast, resource-efficient personal assistant that can scale from simple commands to complex multi-step workflows while maintaining sub-10ms response times and minimal system impact.
