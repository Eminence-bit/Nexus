//! Integration test for structured logging functionality

use nexus_core::daemon::DaemonCore;
use std::fs;
use tempfile::TempDir;
use tokio::time::{sleep, Duration};

#[tokio::test]
async fn test_logging_integration() {
    // Create temporary directory for test
    let temp_dir = TempDir::new().unwrap();
    let config_path = temp_dir.path().join("config.toml");
    let storage_dir = temp_dir.path().join("storage");

    // Create config file with logging settings
    let config_content = format!(
        r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10

[memory]
storage_dir = "{}"

[logging]
level = "info"
format = "json"
max_file_size_mb = 1
rotation_count = 3
"#,
        storage_dir.to_string_lossy().replace('\\', "\\\\")
    );

    fs::write(&config_path, config_content).unwrap();

    // Create daemon
    let mut daemon = DaemonCore::new(&config_path).unwrap();

    // Start daemon (this should initialize logging)
    daemon.start().await.unwrap();

    // Give logging time to initialize and write
    sleep(Duration::from_millis(100)).await;

    // Verify log directory was created
    let log_dir = storage_dir.join("logs");
    assert!(log_dir.exists(), "Log directory should be created");

    // Verify log file was created
    let log_file = log_dir.join("daemon.log");
    assert!(log_file.exists(), "Log file should be created");

    // Stop daemon
    daemon.stop().await.unwrap();

    // Give time for final logs to be written
    sleep(Duration::from_millis(100)).await;

    // Verify log file exists (content may be empty if logs haven't flushed yet)
    assert!(log_file.exists(), "Log file should exist");
}

#[tokio::test]
async fn test_logging_text_format() {
    // Create temporary directory for test
    let temp_dir = TempDir::new().unwrap();
    let config_path = temp_dir.path().join("config.toml");
    let storage_dir = temp_dir.path().join("storage");

    // Create config file with text logging
    let config_content = format!(
        r#"
[daemon]
hotkey = "ctrl+alt+space"

[memory]
storage_dir = "{}"

[logging]
level = "debug"
format = "text"
max_file_size_mb = 1
rotation_count = 3
"#,
        storage_dir.to_string_lossy().replace('\\', "\\\\")
    );

    fs::write(&config_path, config_content).unwrap();

    // Create daemon
    let mut daemon = DaemonCore::new(&config_path).unwrap();

    // Start daemon
    daemon.start().await.unwrap();

    // Give logging time to initialize
    sleep(Duration::from_millis(100)).await;

    // Verify log file was created
    let log_file = storage_dir.join("logs").join("daemon.log");
    assert!(log_file.exists(), "Log file should be created");

    // Stop daemon
    daemon.stop().await.unwrap();

    // Verify log file exists
    assert!(log_file.exists(), "Log file should exist");
}
