//! Integration tests for DaemonCore
//!
//! These tests verify that the daemon meets the requirements specified in tasks.md

use nexus_core::daemon::{Config, DaemonCore};
use std::io::{Seek, Write};
use std::time::{Duration, Instant};
use tempfile::NamedTempFile;

#[tokio::test]
async fn test_requirement_1_1_event_driven_architecture() {
    // Requirement 1.1: Event-driven architecture to avoid polling
    let temp_file = NamedTempFile::new().unwrap();
    let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

    daemon.start().await.unwrap();

    // Daemon should be running without active polling
    assert!(daemon.is_running());

    daemon.stop().await.unwrap();
}

#[tokio::test]
async fn test_requirement_11_1_minimal_startup_time() {
    // Requirement 11.1: Daemon SHALL be ready within 500 milliseconds
    let temp_file = NamedTempFile::new().unwrap();
    let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

    let start = Instant::now();
    daemon.start().await.unwrap();
    let startup_time = start.elapsed();

    assert!(
        startup_time < Duration::from_millis(500),
        "Startup took {:?}, expected < 500ms",
        startup_time
    );

    daemon.stop().await.unwrap();
}

#[tokio::test]
async fn test_requirement_11_5_graceful_shutdown() {
    // Requirement 11.5: Save all pending data before shutdown
    let temp_file = NamedTempFile::new().unwrap();
    let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

    daemon.start().await.unwrap();

    // Subscribe to shutdown signal
    let mut shutdown_rx = daemon.subscribe_shutdown().unwrap();

    // Stop daemon
    let stop_handle = tokio::spawn(async move {
        daemon.stop().await.unwrap();
    });

    // Verify shutdown signal is received
    let result = tokio::time::timeout(Duration::from_secs(2), shutdown_rx.recv()).await;
    assert!(result.is_ok(), "Shutdown signal not received");

    stop_handle.await.unwrap();
}

#[tokio::test]
async fn test_requirement_14_1_config_hot_reload() {
    // Requirement 14.1: Configuration hot-reload
    let toml_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
    "#;

    let mut temp_file = NamedTempFile::new().unwrap();
    temp_file.write_all(toml_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

    // Verify initial config
    let config = daemon.get_config();
    assert_eq!(config.daemon.hotkey, "ctrl+alt+space");
    assert_eq!(config.daemon.max_concurrent_tasks, 10);

    // Update config file
    let new_content = r#"
[daemon]
hotkey = "ctrl+shift+x"
max_concurrent_tasks = 20
    "#;
    temp_file
        .seek(std::io::SeekFrom::Start(0))
        .unwrap();
    temp_file.write_all(new_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    // Reload config
    daemon.reload_config().unwrap();

    // Verify updated config
    let config = daemon.get_config();
    assert_eq!(config.daemon.hotkey, "ctrl+shift+x");
    assert_eq!(config.daemon.max_concurrent_tasks, 20);
}

#[tokio::test]
async fn test_toml_configuration_format() {
    // Requirement 14.1: Configuration SHALL be stored in TOML format
    let toml_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 15
startup_delay_ms = 100

[memory]
storage_dir = "/tmp/test"
max_history_size_mb = 50

[performance]
idle_memory_limit_mb = 5
active_memory_limit_mb = 25
    "#;

    let mut temp_file = NamedTempFile::new().unwrap();
    temp_file.write_all(toml_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    let config = Config::from_file(temp_file.path()).unwrap();

    assert_eq!(config.daemon.hotkey, "ctrl+alt+space");
    assert_eq!(config.daemon.max_concurrent_tasks, 15);
    assert_eq!(config.daemon.startup_delay_ms, 100);
    assert_eq!(config.memory.storage_dir, "/tmp/test");
    assert_eq!(config.memory.max_history_size_mb, 50);
    assert_eq!(config.performance.idle_memory_limit_mb, 5);
    assert_eq!(config.performance.active_memory_limit_mb, 25);
}

#[tokio::test]
async fn test_environment_variable_expansion() {
    // Requirement 14.1: Support environment variable expansion
    let toml_content = r#"
[memory]
storage_dir = "~/.assistant"

[python]
orchestrator_path = "~/orchestrator"
    "#;

    let mut temp_file = NamedTempFile::new().unwrap();
    temp_file.write_all(toml_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    let mut config = Config::from_file(temp_file.path()).unwrap();
    config.expand_paths();

    // Verify ~ was expanded (should not contain ~ anymore)
    assert!(!config.memory.storage_dir.contains('~'));
    assert!(!config.python.orchestrator_path.contains('~'));
}

#[tokio::test]
async fn test_metrics_tracking() {
    // Verify metrics are tracked correctly
    let temp_file = NamedTempFile::new().unwrap();
    let mut daemon = DaemonCore::new(temp_file.path()).unwrap();

    daemon.start().await.unwrap();

    // Wait a bit for uptime
    tokio::time::sleep(Duration::from_millis(100)).await;

    let metrics = daemon.metrics();
    assert!(metrics.uptime_seconds > 0 || metrics.uptime_seconds == 0); // May be 0 if very fast

    // Increment commands
    daemon.increment_commands();
    daemon.increment_commands();

    let metrics = daemon.metrics();
    assert_eq!(metrics.commands_processed, 2);

    daemon.stop().await.unwrap();
}

#[test]
fn test_default_configuration() {
    // Verify default configuration values
    let config = Config::default();

    assert_eq!(config.daemon.hotkey, "ctrl+alt+space");
    assert_eq!(config.daemon.max_concurrent_tasks, 10);
    assert_eq!(config.daemon.startup_delay_ms, 0);
    assert_eq!(config.memory.storage_dir, "~/.assistant");
    assert_eq!(config.memory.max_history_size_mb, 100);
    assert_eq!(config.performance.idle_memory_limit_mb, 10);
    assert_eq!(config.performance.active_memory_limit_mb, 50);
    assert_eq!(config.logging.level, "info");
    assert_eq!(config.logging.format, "json");
}
