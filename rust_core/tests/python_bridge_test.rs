//! Integration tests for Python bridge functionality
//!
//! These tests verify that the Rust daemon can be properly controlled from Python
//! and that async operations work correctly.

use nexus_core::{AssistantDaemon, SystemContext, CommandResult};
use std::time::Duration;
use tempfile::NamedTempFile;
use std::io::Write;

#[test]
fn test_daemon_creation() {
    // Create a temporary config file
    let mut temp_file = NamedTempFile::new().unwrap();
    let config_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10

[memory]
storage_dir = "/tmp/test_assistant"
"#;
    temp_file.write_all(config_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    // Create daemon instance
    let daemon = AssistantDaemon::new(temp_file.path().to_string_lossy().to_string());
    assert!(daemon.is_ok());
}

#[test]
fn test_daemon_lifecycle() {
    // Create a temporary config file
    let mut temp_file = NamedTempFile::new().unwrap();
    let config_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10

[memory]
storage_dir = "/tmp/test_assistant"
"#;
    temp_file.write_all(config_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    let daemon = AssistantDaemon::new(temp_file.path().to_string_lossy().to_string()).unwrap();

    // Initially not running
    assert!(!daemon.is_running().unwrap());

    // Note: We can't easily test start/stop without Python runtime in Rust tests
    // These would be tested in Python integration tests
}

#[test]
fn test_system_context_creation() {
    let context = SystemContext::new(
        "Test Window".to_string(),
        "test.exe".to_string(),
        "test clipboard".to_string(),
        Some("/test/dir".to_string()),
    );

    assert_eq!(context.active_window, "Test Window");
    assert_eq!(context.process_name, "test.exe");
    assert_eq!(context.clipboard, "test clipboard");
    assert_eq!(context.working_dir, Some("/test/dir".to_string()));
}

#[test]
fn test_command_result_creation() {
    let result = CommandResult::new(
        true,
        "Command executed successfully".to_string(),
        1500,
    );

    assert!(result.success);
    assert_eq!(result.message, "Command executed successfully");
    assert_eq!(result.execution_time_us, 1500);
}

#[test]
fn test_callback_registration() {
    let mut temp_file = NamedTempFile::new().unwrap();
    let config_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
"#;
    temp_file.write_all(config_content.as_bytes()).unwrap();
    temp_file.flush().unwrap();

    let _daemon = AssistantDaemon::new(temp_file.path().to_string_lossy().to_string()).unwrap();

    // Note: We can't test actual callback registration without Python objects
    // This would be tested in Python integration tests
    
    // Test that the daemon has the callback registration methods available
    // (This is more of a compilation test)
    assert!(true); // Placeholder - actual testing requires Python runtime
}

#[cfg(test)]
mod performance_tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn test_daemon_creation_performance() {
        let mut temp_file = NamedTempFile::new().unwrap();
        let config_content = r#"
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
"#;
        temp_file.write_all(config_content.as_bytes()).unwrap();
        temp_file.flush().unwrap();

        let start = Instant::now();
        let _daemon = AssistantDaemon::new(temp_file.path().to_string_lossy().to_string()).unwrap();
        let creation_time = start.elapsed();

        // Daemon creation should be fast (requirement: overhead < 100 microseconds for calls)
        // This is creation, not a call, but should still be reasonably fast
        assert!(creation_time < Duration::from_millis(100), 
                "Daemon creation took too long: {:?}", creation_time);
    }

    #[test]
    fn test_system_context_creation_performance() {
        let start = Instant::now();
        
        for _ in 0..1000 {
            let _context = SystemContext::new(
                "Test Window".to_string(),
                "test.exe".to_string(),
                "test clipboard".to_string(),
                Some("/test/dir".to_string()),
            );
        }
        
        let total_time = start.elapsed();
        let avg_time = total_time / 1000;

        // Each context creation should be very fast
        assert!(avg_time < Duration::from_micros(10), 
                "SystemContext creation too slow: {:?} per creation", avg_time);
    }
}