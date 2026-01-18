//! Main daemon core module
//!
//! This module contains the DaemonCore struct which manages the lifecycle
//! of the Nexus assistant daemon.

use notify::{Config as NotifyConfig, Event, RecommendedWatcher, RecursiveMode, Watcher};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{Arc, RwLock};
use std::time::{Duration, Instant};
use tokio::sync::{broadcast, mpsc};
use tracing::{error, info, warn, instrument};

/// Configuration for the daemon
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Config {
    #[serde(default)]
    pub daemon: DaemonConfig,
    #[serde(default)]
    pub memory: MemoryConfig,
    #[serde(default)]
    pub performance: PerformanceConfig,
    #[serde(default)]
    pub logging: LoggingConfig,
    #[serde(default)]
    pub python: PythonConfig,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DaemonConfig {
    #[serde(default = "default_hotkey")]
    pub hotkey: String,
    #[serde(default = "default_max_concurrent_tasks")]
    pub max_concurrent_tasks: usize,
    #[serde(default)]
    pub startup_delay_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MemoryConfig {
    #[serde(default = "default_storage_dir")]
    pub storage_dir: String,
    #[serde(default = "default_max_history_size_mb")]
    pub max_history_size_mb: usize,
    #[serde(default = "default_compression_age_days")]
    pub compression_age_days: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PerformanceConfig {
    #[serde(default = "default_idle_memory_limit_mb")]
    pub idle_memory_limit_mb: usize,
    #[serde(default = "default_active_memory_limit_mb")]
    pub active_memory_limit_mb: usize,
    #[serde(default = "default_context_capture_timeout_ms")]
    pub context_capture_timeout_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LoggingConfig {
    #[serde(default = "default_log_level")]
    pub level: String,
    #[serde(default = "default_log_format")]
    pub format: String,
    #[serde(default = "default_max_file_size_mb")]
    pub max_file_size_mb: usize,
    #[serde(default = "default_rotation_count")]
    pub rotation_count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PythonConfig {
    #[serde(default = "default_orchestrator_path")]
    pub orchestrator_path: String,
    #[serde(default = "default_lazy_load")]
    pub lazy_load: bool,
}

// Default value functions
fn default_hotkey() -> String {
    "ctrl+alt+space".to_string()
}
fn default_max_concurrent_tasks() -> usize {
    10
}
fn default_storage_dir() -> String {
    "~/.assistant".to_string()
}
fn default_max_history_size_mb() -> usize {
    100
}
fn default_compression_age_days() -> u32 {
    30
}
fn default_idle_memory_limit_mb() -> usize {
    10
}
fn default_active_memory_limit_mb() -> usize {
    50
}
fn default_context_capture_timeout_ms() -> u64 {
    5
}
fn default_log_level() -> String {
    "info".to_string()
}
fn default_log_format() -> String {
    "json".to_string()
}
fn default_max_file_size_mb() -> usize {
    10
}
fn default_rotation_count() -> usize {
    7
}
fn default_orchestrator_path() -> String {
    "./orchestrator".to_string()
}
fn default_lazy_load() -> bool {
    true
}

impl Default for DaemonConfig {
    fn default() -> Self {
        Self {
            hotkey: default_hotkey(),
            max_concurrent_tasks: default_max_concurrent_tasks(),
            startup_delay_ms: 0,
        }
    }
}

impl Default for MemoryConfig {
    fn default() -> Self {
        Self {
            storage_dir: default_storage_dir(),
            max_history_size_mb: default_max_history_size_mb(),
            compression_age_days: default_compression_age_days(),
        }
    }
}

impl Default for PerformanceConfig {
    fn default() -> Self {
        Self {
            idle_memory_limit_mb: default_idle_memory_limit_mb(),
            active_memory_limit_mb: default_active_memory_limit_mb(),
            context_capture_timeout_ms: default_context_capture_timeout_ms(),
        }
    }
}

impl Default for LoggingConfig {
    fn default() -> Self {
        Self {
            level: default_log_level(),
            format: default_log_format(),
            max_file_size_mb: default_max_file_size_mb(),
            rotation_count: default_rotation_count(),
        }
    }
}

impl Default for PythonConfig {
    fn default() -> Self {
        Self {
            orchestrator_path: default_orchestrator_path(),
            lazy_load: default_lazy_load(),
        }
    }
}

impl Default for Config {
    fn default() -> Self {
        Self {
            daemon: DaemonConfig::default(),
            memory: MemoryConfig::default(),
            performance: PerformanceConfig::default(),
            logging: LoggingConfig::default(),
            python: PythonConfig::default(),
        }
    }
}

impl Config {
    /// Load configuration from a TOML file
    pub fn from_file(path: &Path) -> Result<Self, DaemonError> {
        let content = fs::read_to_string(path).map_err(|e| {
            DaemonError::ConfigError(format!("Failed to read config file: {}", e))
        })?;

        let config: Config = toml::from_str(&content).map_err(|e| {
            DaemonError::ConfigError(format!("Failed to parse config file: {}", e))
        })?;

        Ok(config)
    }

    /// Validate configuration
    pub fn validate(&self) -> Result<(), DaemonError> {
        // Validate daemon config
        if self.daemon.max_concurrent_tasks == 0 {
            return Err(DaemonError::ConfigError(
                "max_concurrent_tasks must be greater than 0".to_string(),
            ));
        }

        // Validate memory config
        if self.memory.max_history_size_mb == 0 {
            return Err(DaemonError::ConfigError(
                "max_history_size_mb must be greater than 0".to_string(),
            ));
        }

        // Validate performance config
        if self.performance.idle_memory_limit_mb == 0 {
            return Err(DaemonError::ConfigError(
                "idle_memory_limit_mb must be greater than 0".to_string(),
            ));
        }

        if self.performance.active_memory_limit_mb < self.performance.idle_memory_limit_mb {
            return Err(DaemonError::ConfigError(
                "active_memory_limit_mb must be >= idle_memory_limit_mb".to_string(),
            ));
        }

        // Validate logging config
        if self.logging.max_file_size_mb == 0 {
            return Err(DaemonError::ConfigError(
                "max_file_size_mb must be greater than 0".to_string(),
            ));
        }

        Ok(())
    }

    /// Expand environment variables in paths
    pub fn expand_paths(&mut self) {
        // Expand ~ in storage_dir
        if self.memory.storage_dir.starts_with('~') {
            if let Some(home) = dirs::home_dir() {
                self.memory.storage_dir = self
                    .memory
                    .storage_dir
                    .replacen("~", &home.to_string_lossy(), 1);
            }
        }

        // Expand ~ in orchestrator_path
        if self.python.orchestrator_path.starts_with('~') {
            if let Some(home) = dirs::home_dir() {
                self.python.orchestrator_path = self
                    .python
                    .orchestrator_path
                    .replacen("~", &home.to_string_lossy(), 1);
            }
        }
    }
}

/// Custom error type for daemon operations
#[derive(Debug)]
pub enum DaemonError {
    ConfigError(String),
    RuntimeError(String),
    ShutdownError(String),
}

impl std::fmt::Display for DaemonError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            DaemonError::ConfigError(msg) => write!(f, "Configuration error: {}", msg),
            DaemonError::RuntimeError(msg) => write!(f, "Runtime error: {}", msg),
            DaemonError::ShutdownError(msg) => write!(f, "Shutdown error: {}", msg),
        }
    }
}

impl std::error::Error for DaemonError {}

/// Main daemon core structure
pub struct DaemonCore {
    config: Arc<RwLock<Config>>,
    config_path: PathBuf,
    shutdown_tx: Option<broadcast::Sender<()>>,
    start_time: Option<Instant>,
    commands_processed: Arc<RwLock<u64>>,
    config_watcher: Option<RecommendedWatcher>,
    config_reload_tx: Option<mpsc::UnboundedSender<()>>,
}

impl DaemonCore {
    /// Create a new DaemonCore instance
    #[instrument(skip(config_path))]
    pub fn new(config_path: &Path) -> Result<Self, DaemonError> {
        info!("Creating DaemonCore with config: {:?}", config_path);

        // Load configuration
        let mut config = if config_path.exists() {
            Config::from_file(config_path)?
        } else {
            warn!(
                "Config file not found at {:?}, using defaults",
                config_path
            );
            Config::default()
        };

        // Expand environment variables in paths
        config.expand_paths();

        // Validate configuration
        config.validate()?;

        info!("Configuration loaded successfully");

        Ok(Self {
            config: Arc::new(RwLock::new(config)),
            config_path: config_path.to_path_buf(),
            shutdown_tx: None,
            start_time: None,
            commands_processed: Arc::new(RwLock::new(0)),
            config_watcher: None,
            config_reload_tx: None,
        })
    }

    /// Start the daemon
    #[instrument(skip(self))]
    pub async fn start(&mut self) -> Result<(), DaemonError> {
        info!("Starting DaemonCore...");

        // Record start time
        self.start_time = Some(Instant::now());

        // Create shutdown channel
        let (shutdown_tx, _) = broadcast::channel(1);
        self.shutdown_tx = Some(shutdown_tx.clone());

        // Start config file watcher for hot-reload (only if config file exists)
        if self.config_path.exists() {
            if let Err(e) = self.start_config_watcher() {
                warn!("Failed to start config watcher: {}", e);
            }
        } else {
            info!("Config file does not exist, skipping config watcher");
        }

        // Apply startup delay if configured
        let startup_delay = {
            let config = self.config.read().unwrap();
            config.daemon.startup_delay_ms
        };

        if startup_delay > 0 {
            info!("Applying startup delay: {}ms", startup_delay);
            tokio::time::sleep(Duration::from_millis(startup_delay)).await;
        }

        info!("DaemonCore started successfully");
        Ok(())
    }

    /// Stop the daemon gracefully
    #[instrument(skip(self))]
    pub async fn stop(&mut self) -> Result<(), DaemonError> {
        info!("Stopping DaemonCore...");

        // Send shutdown signal
        if let Some(shutdown_tx) = &self.shutdown_tx {
            if let Err(e) = shutdown_tx.send(()) {
                warn!("Failed to send shutdown signal: {}", e);
            }
        }

        // Stop config watcher
        self.stop_config_watcher();

        // Give subsystems time to shut down gracefully
        tokio::time::sleep(Duration::from_millis(100)).await;

        // Clear shutdown channel
        self.shutdown_tx = None;

        info!("DaemonCore stopped successfully");
        Ok(())
    }

    /// Reload configuration from file
    #[instrument(skip(self))]
    pub fn reload_config(&mut self) -> Result<(), DaemonError> {
        info!("Reloading configuration from {:?}", self.config_path);

        // Load new config
        let mut new_config = Config::from_file(&self.config_path)?;
        new_config.expand_paths();

        // Validate new config
        if let Err(e) = new_config.validate() {
            error!("Configuration validation failed: {}", e);
            return Err(e);
        }

        // Update config
        let mut config = self.config.write().unwrap();
        *config = new_config;

        info!("Configuration reloaded successfully");
        Ok(())
    }

    /// Start watching the config file for changes
    fn start_config_watcher(&mut self) -> Result<(), DaemonError> {
        info!("Starting config file watcher for {:?}", self.config_path);

        // Create channel for reload notifications
        let (reload_tx, mut reload_rx) = mpsc::unbounded_channel();
        self.config_reload_tx = Some(reload_tx.clone());

        // Clone config path for the watcher
        let config_path = self.config_path.clone();
        let config_arc = Arc::clone(&self.config);

        // Create file watcher
        let mut watcher = RecommendedWatcher::new(
            move |res: Result<Event, notify::Error>| {
                match res {
                    Ok(event) => {
                        // Check if the event is a modification or creation
                        if event.kind.is_modify() || event.kind.is_create() {
                            info!("Config file change detected: {:?}", event);
                            // Send reload signal
                            if let Err(e) = reload_tx.send(()) {
                                error!("Failed to send reload signal: {}", e);
                            }
                        }
                    }
                    Err(e) => error!("Config watcher error: {}", e),
                }
            },
            NotifyConfig::default(),
        )
        .map_err(|e| DaemonError::RuntimeError(format!("Failed to create watcher: {}", e)))?;

        // Watch the config file's parent directory (watching files directly can be unreliable)
        let watch_path = if let Some(parent) = config_path.parent() {
            parent
        } else {
            config_path.as_path()
        };

        watcher
            .watch(watch_path, RecursiveMode::NonRecursive)
            .map_err(|e| DaemonError::RuntimeError(format!("Failed to watch config: {}", e)))?;

        self.config_watcher = Some(watcher);

        // Spawn task to handle reload notifications
        let config_path_clone = self.config_path.clone();
        tokio::spawn(async move {
            while reload_rx.recv().await.is_some() {
                // Debounce: wait a bit to avoid multiple rapid reloads
                tokio::time::sleep(Duration::from_millis(100)).await;

                // Drain any additional reload signals
                while reload_rx.try_recv().is_ok() {}

                // Reload config
                match Config::from_file(&config_path_clone) {
                    Ok(mut new_config) => {
                        new_config.expand_paths();

                        // Validate new config
                        if let Err(e) = new_config.validate() {
                            error!("Configuration validation failed, keeping current config: {}", e);
                            continue;
                        }

                        // Update config
                        let mut config = config_arc.write().unwrap();
                        *config = new_config;
                        info!("Configuration reloaded successfully");
                    }
                    Err(e) => {
                        error!("Failed to reload config, keeping current config: {}", e);
                    }
                }
            }
        });

        info!("Config file watcher started successfully");
        Ok(())
    }

    /// Stop watching the config file
    fn stop_config_watcher(&mut self) {
        if self.config_watcher.is_some() {
            info!("Stopping config file watcher");
            self.config_watcher = None;
            self.config_reload_tx = None;
        }
    }

    /// Get a clone of the current configuration
    pub fn get_config(&self) -> Config {
        self.config.read().unwrap().clone()
    }

    /// Get shutdown receiver for subsystems
    pub fn subscribe_shutdown(&self) -> Option<broadcast::Receiver<()>> {
        self.shutdown_tx.as_ref().map(|tx| tx.subscribe())
    }

    /// Increment commands processed counter
    pub fn increment_commands(&self) {
        let mut count = self.commands_processed.write().unwrap();
        *count += 1;
    }

    /// Get daemon metrics
    #[instrument(skip(self))]
    pub fn metrics(&self) -> DaemonMetrics {
        let uptime_seconds = self
            .start_time
            .map(|start| start.elapsed().as_secs())
            .unwrap_or(0);

        let commands_processed = *self.commands_processed.read().unwrap();

        // Get current process memory usage (Windows-specific)
        let memory_usage_bytes = get_process_memory_usage();

        DaemonMetrics {
            uptime_seconds,
            memory_usage_bytes,
            cpu_usage_percent: 0.0, // TODO: Implement CPU usage tracking
            commands_processed,
        }
    }

    /// Check if daemon is running
    pub fn is_running(&self) -> bool {
        self.start_time.is_some() && self.shutdown_tx.is_some()
    }

    /// Capture system context using the context capture module
    pub async fn capture_context(&self) -> Result<crate::context::SystemContext, DaemonError> {
        use crate::context::ContextCapture;
        
        let context = ContextCapture::capture().await;
        Ok(context)
    }
}

/// Get current process memory usage in bytes
#[cfg(target_os = "windows")]
fn get_process_memory_usage() -> u64 {
    use windows::Win32::System::ProcessStatus::{
        GetProcessMemoryInfo, PROCESS_MEMORY_COUNTERS_EX,
    };
    use windows::Win32::System::Threading::GetCurrentProcess;

    unsafe {
        let process = GetCurrentProcess();
        let mut pmc: PROCESS_MEMORY_COUNTERS_EX = std::mem::zeroed();
        pmc.cb = std::mem::size_of::<PROCESS_MEMORY_COUNTERS_EX>() as u32;

        if GetProcessMemoryInfo(
            process,
            &mut pmc as *mut _ as *mut _,
            std::mem::size_of::<PROCESS_MEMORY_COUNTERS_EX>() as u32,
        )
        .is_ok()
        {
            pmc.WorkingSetSize as u64
        } else {
            0
        }
    }
}

#[cfg(not(target_os = "windows"))]
fn get_process_memory_usage() -> u64 {
    0 // Placeholder for non-Windows platforms
}

/// Daemon performance metrics
#[derive(Debug, Clone)]
pub struct DaemonMetrics {
    pub uptime_seconds: u64,
    pub memory_usage_bytes: u64,
    pub cpu_usage_percent: f64,
    pub commands_processed: u64,
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Seek, Write};
    use tempfile::NamedTempFile;

    #[test]
    fn test_config_default() {
        let config = Config::default();
        assert_eq!(config.daemon.hotkey, "ctrl+alt+space");
        assert_eq!(config.daemon.max_concurrent_tasks, 10);
        assert_eq!(config.memory.storage_dir, "~/.assistant");
    }

    #[test]
    fn test_config_from_toml() {
        let toml_content = r#"
[daemon]
hotkey = "ctrl+shift+a"
max_concurrent_tasks = 20

[memory]
storage_dir = "/tmp/assistant"
        "#;

        let mut temp_file = NamedTempFile::new().unwrap();
        temp_file.write_all(toml_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let config = Config::from_file(temp_file.path()).unwrap();
        assert_eq!(config.daemon.hotkey, "ctrl+shift+a");
        assert_eq!(config.daemon.max_concurrent_tasks, 20);
        assert_eq!(config.memory.storage_dir, "/tmp/assistant");
    }

    #[test]
    fn test_config_validation_valid() {
        let config = Config::default();
        assert!(config.validate().is_ok());
    }

    #[test]
    fn test_config_validation_invalid_max_concurrent_tasks() {
        let mut config = Config::default();
        config.daemon.max_concurrent_tasks = 0;
        assert!(config.validate().is_err());
    }

    #[test]
    fn test_config_validation_invalid_memory_limits() {
        let mut config = Config::default();
        config.performance.active_memory_limit_mb = 5;
        config.performance.idle_memory_limit_mb = 10;
        assert!(config.validate().is_err());
    }

    #[test]
    fn test_daemon_core_creation() {
        let temp_file = NamedTempFile::new().unwrap();
        let daemon = DaemonCore::new(temp_file.path());
        assert!(daemon.is_ok());
    }

    #[test]
    fn test_daemon_core_creation_with_invalid_config() {
        let toml_content = r#"
[daemon]
max_concurrent_tasks = 0
        "#;

        let mut temp_file = NamedTempFile::new().unwrap();
        temp_file.write_all(toml_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let daemon = DaemonCore::new(temp_file.path());
        assert!(daemon.is_err());
    }

    #[tokio::test]
    async fn test_daemon_lifecycle() {
        let temp_file = NamedTempFile::new().unwrap();
        let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

        // Start daemon
        assert!(daemon.start().await.is_ok());
        assert!(daemon.is_running());

        // Check metrics
        let metrics = daemon.metrics();
        assert_eq!(metrics.commands_processed, 0);

        // Increment commands
        daemon.increment_commands();
        let metrics = daemon.metrics();
        assert_eq!(metrics.commands_processed, 1);

        // Stop daemon
        assert!(daemon.stop().await.is_ok());
    }

    #[test]
    fn test_config_reload() {
        let toml_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
        "#;

        let mut temp_file = NamedTempFile::new().unwrap();
        temp_file.write_all(toml_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

        // Update config file
        let new_content = r#"
[daemon]
hotkey = "ctrl+shift+x"
max_concurrent_tasks = 15
        "#;
        temp_file.seek(std::io::SeekFrom::Start(0)).unwrap();
        temp_file.as_file_mut().set_len(0).unwrap();
        temp_file.write_all(new_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        // Reload config
        assert!(daemon.reload_config().is_ok());
        let config = daemon.get_config();
        assert_eq!(config.daemon.hotkey, "ctrl+shift+x");
        assert_eq!(config.daemon.max_concurrent_tasks, 15);
    }

    #[test]
    fn test_config_reload_with_invalid_config() {
        let toml_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
        "#;

        let mut temp_file = NamedTempFile::new().unwrap();
        temp_file.write_all(toml_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let mut daemon = DaemonCore::new(temp_file.path()).unwrap();
        let original_config = daemon.get_config();

        // Update config file with invalid config
        let invalid_content = r#"
[daemon]
max_concurrent_tasks = 0
        "#;
        temp_file.seek(std::io::SeekFrom::Start(0)).unwrap();
        temp_file.as_file_mut().set_len(0).unwrap();
        temp_file.write_all(invalid_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        // Reload should fail and keep original config
        assert!(daemon.reload_config().is_err());
        let config = daemon.get_config();
        assert_eq!(config.daemon.max_concurrent_tasks, original_config.daemon.max_concurrent_tasks);
    }

    #[tokio::test]
    async fn test_config_hot_reload() {
        let toml_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
        "#;

        let mut temp_file = NamedTempFile::new().unwrap();
        temp_file.write_all(toml_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let mut daemon = DaemonCore::new(temp_file.path()).unwrap();
        daemon.start().await.unwrap();

        // Give watcher time to initialize
        tokio::time::sleep(Duration::from_millis(100)).await;

        // Update config file
        let new_content = r#"
[daemon]
hotkey = "ctrl+shift+z"
max_concurrent_tasks = 25
        "#;
        temp_file.seek(std::io::SeekFrom::Start(0)).unwrap();
        temp_file.as_file_mut().set_len(0).unwrap();
        temp_file.write_all(new_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        // Wait for file watcher to detect change and reload (requirement: within 1 second)
        tokio::time::sleep(Duration::from_millis(500)).await;

        // Check that config was reloaded
        let config = daemon.get_config();
        assert_eq!(config.daemon.hotkey, "ctrl+shift+z");
        assert_eq!(config.daemon.max_concurrent_tasks, 25);

        daemon.stop().await.unwrap();
    }

    #[tokio::test]
    async fn test_config_hot_reload_with_invalid_config() {
        let toml_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
        "#;

        let mut temp_file = NamedTempFile::new().unwrap();
        temp_file.write_all(toml_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let mut daemon = DaemonCore::new(temp_file.path()).unwrap();
        daemon.start().await.unwrap();

        let original_config = daemon.get_config();

        // Give watcher time to initialize
        tokio::time::sleep(Duration::from_millis(100)).await;

        // Update config file with invalid config
        let invalid_content = r#"
[daemon]
max_concurrent_tasks = 0
        "#;
        temp_file.seek(std::io::SeekFrom::Start(0)).unwrap();
        temp_file.as_file_mut().set_len(0).unwrap();
        temp_file.write_all(invalid_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        // Wait for file watcher to detect change
        tokio::time::sleep(Duration::from_millis(500)).await;

        // Check that config was NOT reloaded (kept original)
        let config = daemon.get_config();
        assert_eq!(config.daemon.max_concurrent_tasks, original_config.daemon.max_concurrent_tasks);

        daemon.stop().await.unwrap();
    }

    #[tokio::test]
    async fn test_graceful_shutdown() {
        let temp_file = NamedTempFile::new().unwrap();
        let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

        daemon.start().await.unwrap();

        // Subscribe to shutdown signal
        let mut shutdown_rx = daemon.subscribe_shutdown().unwrap();

        // Stop daemon in background
        let stop_handle = tokio::spawn(async move {
            daemon.stop().await.unwrap();
        });

        // Wait for shutdown signal
        let result = tokio::time::timeout(Duration::from_secs(2), shutdown_rx.recv()).await;
        assert!(result.is_ok());

        stop_handle.await.unwrap();
    }
}
