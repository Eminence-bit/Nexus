//! Nexus Core - High-Performance Personal Assistant Daemon
//!
//! This crate provides the Rust-based daemon core for the Nexus personal assistant,
//! optimized for minimal resource usage and maximum performance.

use pyo3::prelude::*;
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use tokio::sync::mpsc;
use uuid::Uuid;

// Core modules
pub mod daemon;
pub mod hotkey;
pub mod context;
pub mod input;
pub mod storage;
pub mod executor;
pub mod logging;
pub mod zero_copy;

use daemon::DaemonCore;
use zero_copy::{ZeroCopyBuffer, ZeroCopyContext, EnhancedSystemContext, FFIMetrics, FFIBenchmark};

/// Main daemon interface exposed to Python
#[pyclass]
pub struct AssistantDaemon {
    config_path: PathBuf,
    core: Arc<Mutex<Option<DaemonCore>>>,
    command_callbacks: Arc<Mutex<HashMap<String, PyObject>>>,
    command_tx: Arc<Mutex<Option<mpsc::UnboundedSender<CommandRequest>>>>,
    runtime: Arc<Mutex<Option<tokio::runtime::Runtime>>>,
    command_task_handle: Arc<Mutex<Option<tokio::task::JoinHandle<()>>>>,
}

/// Command request structure for async processing
#[derive(Debug)]
pub struct CommandRequest {
    pub id: String,
    pub command: String,
    pub context: SystemContext,
    pub response_tx: tokio::sync::oneshot::Sender<CommandResult>,
}

#[pymethods]
impl AssistantDaemon {
    /// Create a new AssistantDaemon instance
    #[new]
    #[pyo3(signature = (config_path))]
    pub fn new(config_path: String) -> PyResult<Self> {
        Ok(Self {
            config_path: PathBuf::from(config_path),
            core: Arc::new(Mutex::new(None)),
            command_callbacks: Arc::new(Mutex::new(HashMap::new())),
            command_tx: Arc::new(Mutex::new(None)),
            runtime: Arc::new(Mutex::new(None)),
            command_task_handle: Arc::new(Mutex::new(None)),
        })
    }

    /// Start the daemon
    pub fn start(&self, _py: Python) -> PyResult<()> {
        let config_path = self.config_path.clone();
        let core_arc = self.core.clone();
        let command_tx_arc = self.command_tx.clone();
        let runtime_arc = self.runtime.clone();
        let task_handle_arc = self.command_task_handle.clone();

        // Create Tokio runtime
        let rt = tokio::runtime::Runtime::new()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Failed to create runtime: {}", e)))?;

        // Store runtime reference
        {
            let mut runtime_guard = runtime_arc.lock().unwrap();
            *runtime_guard = Some(rt);
        }

        // Create and start daemon core
        let mut daemon_core = DaemonCore::new(&config_path)
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Failed to create daemon: {}", e)))?;

        // Get runtime handle for async operations
        let runtime_guard = runtime_arc.lock().unwrap();
        let rt = runtime_guard.as_ref().unwrap();

        // Start daemon using spawn instead of block_on to avoid deadlock
        let start_result = rt.block_on(async {
            daemon_core.start().await
        });

        start_result.map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Failed to start daemon: {}", e)))?;

        // Store daemon core
        {
            let mut core = core_arc.lock().unwrap();
            *core = Some(daemon_core);
        }

        // Create command processing channel and spawn task
        let (tx, mut rx) = mpsc::unbounded_channel::<CommandRequest>();
        
        // Store command sender
        {
            let mut command_tx_guard = command_tx_arc.lock().unwrap();
            *command_tx_guard = Some(tx);
        }

        // Spawn command processing task on the runtime
        let callbacks_arc = self.command_callbacks.clone();
        
        let task_handle = rt.spawn(async move {
            while let Some(request) = rx.recv().await {
                // Process command asynchronously
                let result = Self::process_command_async(request.command, request.context, callbacks_arc.clone()).await;
                
                // Send response back
                if let Err(_) = request.response_tx.send(result) {
                    eprintln!("Failed to send command response");
                }
            }
        });

        // Store task handle for proper cleanup
        {
            let mut task_handle_guard = task_handle_arc.lock().unwrap();
            *task_handle_guard = Some(task_handle);
        }

        Ok(())
    }

    /// Stop the daemon
    pub fn stop(&self, _py: Python) -> PyResult<()> {
        // First, clear the command sender to stop accepting new commands
        {
            let mut command_tx_guard = self.command_tx.lock().unwrap();
            *command_tx_guard = None;
        }

        // Abort the command processing task if it exists
        {
            let mut task_handle_guard = self.command_task_handle.lock().unwrap();
            if let Some(task_handle) = task_handle_guard.take() {
                task_handle.abort();
            }
        }

        // Stop the daemon core without using block_on to avoid deadlocks
        {
            let mut core_guard = self.core.lock().unwrap();
            if let Some(daemon_core) = core_guard.as_mut() {
                // Create a new runtime specifically for shutdown to avoid deadlock
                match tokio::runtime::Runtime::new() {
                    Ok(shutdown_rt) => {
                        if let Err(e) = shutdown_rt.block_on(async {
                            daemon_core.stop().await
                        }) {
                            eprintln!("Warning: Failed to stop daemon cleanly: {}", e);
                        }
                    }
                    Err(e) => {
                        eprintln!("Warning: Failed to create shutdown runtime: {}", e);
                        // Continue with cleanup even if we can't stop cleanly
                    }
                }
            }
            *core_guard = None;
        }

        // Clear runtime (this will shut down the runtime and any remaining tasks)
        {
            let mut runtime_guard = self.runtime.lock().unwrap();
            *runtime_guard = None;
        }

        Ok(())
    }

    /// Check if daemon is running
    pub fn is_running(&self) -> PyResult<bool> {
        let core = self.core.lock().unwrap();
        Ok(core.as_ref().map(|d| d.is_running()).unwrap_or(false))
    }

    /// Get daemon metrics
    pub fn get_metrics(&self) -> PyResult<DaemonMetrics> {
        let core = self.core.lock().unwrap();
        if let Some(daemon_core) = core.as_ref() {
            let metrics = daemon_core.metrics();
            Ok(DaemonMetrics {
                uptime_seconds: metrics.uptime_seconds,
                memory_usage_bytes: metrics.memory_usage_bytes,
                cpu_usage_percent: metrics.cpu_usage_percent,
                commands_processed: metrics.commands_processed,
            })
        } else {
            Ok(DaemonMetrics {
                uptime_seconds: 0,
                memory_usage_bytes: 0,
                cpu_usage_percent: 0.0,
                commands_processed: 0,
            })
        }
    }

    /// Reload configuration
    pub fn reload_config(&self) -> PyResult<()> {
        let mut core = self.core.lock().unwrap();
        if let Some(daemon_core) = core.as_mut() {
            daemon_core.reload_config()
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Failed to reload config: {}", e)))?;
        }
        Ok(())
    }

    /// Register a command callback function
    #[pyo3(signature = (callback_name, callback_func))]
    pub fn register_command_callback(&self, callback_name: String, callback_func: PyObject) -> PyResult<()> {
        let mut callbacks = self.command_callbacks.lock().unwrap();
        callbacks.insert(callback_name, callback_func);
        Ok(())
    }

    /// Unregister a command callback function
    pub fn unregister_command_callback(&self, callback_name: String) -> PyResult<()> {
        let mut callbacks = self.command_callbacks.lock().unwrap();
        callbacks.remove(&callback_name);
        Ok(())
    }

    /// Execute a command asynchronously and return a future-like object
    #[pyo3(signature = (command, context=None))]
    pub fn execute_command_async<'a>(&self, py: Python<'a>, command: String, context: Option<SystemContext>) -> PyResult<&'a PyAny> {
        let command_tx_guard = self.command_tx.lock().unwrap();
        let tx = command_tx_guard.as_ref()
            .ok_or_else(|| pyo3::exceptions::PyRuntimeError::new_err("Daemon not started"))?;

        // Use provided context or create a default one
        let ctx = context.unwrap_or_else(|| SystemContext::new(
            "Unknown".to_string(),
            "Unknown".to_string(),
            "".to_string(),
            None,
        ));

        // Create response channel
        let (response_tx, response_rx) = tokio::sync::oneshot::channel();

        // Create command request
        let request = CommandRequest {
            id: Uuid::new_v4().to_string(),
            command: command.clone(),
            context: ctx,
            response_tx,
        };

        // Send command for processing
        tx.send(request)
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Failed to send command: {}", e)))?;

        // Return a Python awaitable that will resolve when the command completes
        pyo3_asyncio::tokio::future_into_py(py, async move {
            let result = response_rx.await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Command execution failed: {}", e)))?;
            Ok(result)
        })
    }

    /// Execute a command synchronously (blocking)
    #[pyo3(signature = (command, context=None))]
    pub fn execute_command_sync(&self, command: String, context: Option<SystemContext>) -> PyResult<CommandResult> {
        let command_tx_guard = self.command_tx.lock().unwrap();
        let tx = command_tx_guard.as_ref()
            .ok_or_else(|| pyo3::exceptions::PyRuntimeError::new_err("Daemon not started"))?;

        // Use provided context or create a default one
        let ctx = context.unwrap_or_else(|| SystemContext::new(
            "Unknown".to_string(),
            "Unknown".to_string(),
            "".to_string(),
            None,
        ));

        // Create response channel
        let (response_tx, response_rx) = tokio::sync::oneshot::channel();

        // Create command request
        let request = CommandRequest {
            id: Uuid::new_v4().to_string(),
            command: command.clone(),
            context: ctx,
            response_tx,
        };

        // Send command for processing
        tx.send(request)
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Failed to send command: {}", e)))?;

        // Block until response is received
        let runtime_guard = self.runtime.lock().unwrap();
        if let Some(rt) = runtime_guard.as_ref() {
            rt.block_on(async {
                response_rx.await
                    .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Command execution failed: {}", e)))
            })
        } else {
            Err(pyo3::exceptions::PyRuntimeError::new_err("Runtime not available"))
        }
    }

    /// Capture system context with zero-copy optimization
    pub fn capture_context_zero_copy(&self, py: Python) -> PyResult<EnhancedSystemContext> {
        let core = self.core.lock().unwrap();
        if let Some(daemon_core) = core.as_ref() {
            // Get runtime to execute async context capture
            let runtime_guard = self.runtime.lock().unwrap();
            if let Some(rt) = runtime_guard.as_ref() {
                rt.block_on(async {
                    let context = daemon_core.capture_context().await
                        .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Context capture failed: {}", e)))?;
                    
                    // Convert to enhanced context with zero-copy data
                    let mut enhanced_context = EnhancedSystemContext::new();
                    
                    let window_title = context.active_window
                        .as_ref()
                        .map(|w| w.title.as_str())
                        .unwrap_or("");
                    
                    let process_name = context.process
                        .as_ref()
                        .map(|p| p.name.as_str())
                        .unwrap_or("");
                    
                    let clipboard_data = context.clipboard.as_deref().unwrap_or("");
                    
                    let working_dir = context.working_dir
                        .as_ref()
                        .and_then(|p| p.to_str())
                        .unwrap_or("");
                    
                    enhanced_context.set_context_data(
                        py,
                        window_title,
                        process_name,
                        clipboard_data,
                        working_dir,
                    )?;
                    
                    Ok(enhanced_context)
                })
            } else {
                Err(pyo3::exceptions::PyRuntimeError::new_err("Runtime not available"))
            }
        } else {
            Err(pyo3::exceptions::PyRuntimeError::new_err("Daemon not started"))
        }
    }

    /// Benchmark FFI overhead for zero-copy operations
    pub fn benchmark_ffi_overhead(&self, _py: Python, iterations: usize) -> PyResult<FFIMetrics> {
        FFIBenchmark::measure_ffi_overhead(iterations)
    }

    /// Benchmark context transfer performance
    pub fn benchmark_context_transfer(&self, py: Python, iterations: usize) -> PyResult<(FFIMetrics, FFIMetrics)> {
        FFIBenchmark::benchmark_context_transfer(py, iterations)
    }
}

impl AssistantDaemon {
    /// Process a command asynchronously using registered callbacks
    async fn process_command_async(
        command: String,
        context: SystemContext,
        callbacks_arc: Arc<Mutex<HashMap<String, PyObject>>>,
    ) -> CommandResult {
        let start_time = std::time::Instant::now();

        // Try to find a matching callback
        let callbacks = callbacks_arc.lock().unwrap();
        
        // For now, use a simple "default" callback if available
        // In a real implementation, this would use pattern matching or routing logic
        if let Some(callback) = callbacks.get("default") {
            let callback = callback.clone();
            drop(callbacks); // Release lock

            // Execute callback in Python
            match Python::with_gil(|py| {
                let args = (command.clone(), context.clone());
                callback.call1(py, args)
            }) {
                Ok(result) => {
                    let execution_time = start_time.elapsed().as_micros() as u64;
                    
                    // Try to extract result from Python return value
                    Python::with_gil(|py| {
                        if let Ok(result_str) = result.extract::<String>(py) {
                            CommandResult::new(true, result_str, execution_time)
                        } else {
                            CommandResult::new(true, "Command executed successfully".to_string(), execution_time)
                        }
                    })
                }
                Err(e) => {
                    let execution_time = start_time.elapsed().as_micros() as u64;
                    CommandResult::new(false, format!("Callback execution failed: {}", e), execution_time)
                }
            }
        } else {
            let execution_time = start_time.elapsed().as_micros() as u64;
            CommandResult::new(false, "No callback registered for command".to_string(), execution_time)
        }
    }
}

/// System context captured from Windows
#[pyclass]
#[derive(Debug, Clone)]
pub struct SystemContext {
    #[pyo3(get)]
    pub active_window: String,
    #[pyo3(get)]
    pub process_name: String,
    #[pyo3(get)]
    pub clipboard: String,
    #[pyo3(get)]
    pub working_dir: Option<String>,
}

#[pymethods]
impl SystemContext {
    #[new]
    #[pyo3(signature = (active_window, process_name, clipboard, working_dir=None))]
    pub fn new(
        active_window: String,
        process_name: String,
        clipboard: String,
        working_dir: Option<String>,
    ) -> Self {
        Self {
            active_window,
            process_name,
            clipboard,
            working_dir,
        }
    }
}

/// Command execution result
#[pyclass]
#[derive(Debug, Clone)]
pub struct CommandResult {
    #[pyo3(get)]
    pub success: bool,
    #[pyo3(get)]
    pub message: String,
    #[pyo3(get)]
    pub execution_time_us: u64,
}

#[pymethods]
impl CommandResult {
    #[new]
    pub fn new(success: bool, message: String, execution_time_us: u64) -> Self {
        Self {
            success,
            message,
            execution_time_us,
        }
    }
}

/// Daemon performance metrics
#[pyclass]
#[derive(Clone)]
pub struct DaemonMetrics {
    #[pyo3(get)]
    pub uptime_seconds: u64,
    #[pyo3(get)]
    pub memory_usage_bytes: u64,
    #[pyo3(get)]
    pub cpu_usage_percent: f64,
    #[pyo3(get)]
    pub commands_processed: u64,
}

#[pymethods]
impl DaemonMetrics {
    #[new]
    pub fn new(
        uptime_seconds: u64,
        memory_usage_bytes: u64,
        cpu_usage_percent: f64,
        commands_processed: u64,
    ) -> Self {
        Self {
            uptime_seconds,
            memory_usage_bytes,
            cpu_usage_percent,
            commands_processed,
        }
    }
}

/// Python module initialization
#[pymodule]
fn _nexus_core(_py: Python, m: &PyModule) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add_class::<AssistantDaemon>()?;
    m.add_class::<SystemContext>()?;
    m.add_class::<CommandResult>()?;
    m.add_class::<DaemonMetrics>()?;
    
    // Zero-copy data transfer classes
    m.add_class::<ZeroCopyBuffer>()?;
    m.add_class::<ZeroCopyContext>()?;
    m.add_class::<EnhancedSystemContext>()?;
    m.add_class::<FFIMetrics>()?;
    m.add_class::<FFIBenchmark>()?;
    
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    fn test_basic() {
        assert_eq!(2 + 2, 4);
    }
}
