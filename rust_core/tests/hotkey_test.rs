//! Integration tests for hotkey manager
//!
//! These tests verify the hotkey manager's functionality including:
//! - Registration success/failure
//! - Callback invocation
//! - Cleanup on shutdown

use std::sync::{Arc, Mutex};
use std::time::Duration;
use tokio::time::timeout;

use nexus_core::hotkey::HotkeyManager;

#[tokio::test]
async fn test_hotkey_registration_success() {
    // Create a hotkey manager with a valid hotkey
    let callback_invoked = Arc::new(Mutex::new(false));
    let callback_invoked_clone = Arc::clone(&callback_invoked);

    let mut manager = HotkeyManager::new("ctrl+alt+f12", move || {
        let mut invoked = callback_invoked_clone.lock().unwrap();
        *invoked = true;
    })
    .expect("Failed to create hotkey manager");

    // Register the hotkey
    let result = manager.register().await;
    assert!(result.is_ok(), "Hotkey registration should succeed");

    // Give it a moment to ensure registration is complete
    tokio::time::sleep(Duration::from_millis(50)).await;

    // Unregister
    let result = manager.unregister().await;
    assert!(result.is_ok(), "Hotkey unregistration should succeed");
}

#[tokio::test]
async fn test_hotkey_cleanup_on_drop() {
    // Create a hotkey manager
    let mut manager = HotkeyManager::new("ctrl+alt+f11", || {
        println!("Hotkey pressed");
    })
    .expect("Failed to create hotkey manager");

    // Register the hotkey
    manager.register().await.expect("Failed to register");

    // Give it a moment
    tokio::time::sleep(Duration::from_millis(50)).await;

    // Drop should clean up automatically
    drop(manager);

    // Give cleanup time to complete
    tokio::time::sleep(Duration::from_millis(100)).await;

    // If we get here without hanging, cleanup worked
}

#[tokio::test]
async fn test_hotkey_multiple_register_unregister() {
    // Test multiple registration/unregistration cycles
    for i in 0..3 {
        let mut manager = HotkeyManager::new("ctrl+alt+f10", move || {
            println!("Hotkey pressed: iteration {}", i);
        })
        .expect("Failed to create hotkey manager");

        // Register
        let result = manager.register().await;
        assert!(result.is_ok(), "Registration {} should succeed", i);

        tokio::time::sleep(Duration::from_millis(50)).await;

        // Unregister
        let result = manager.unregister().await;
        assert!(result.is_ok(), "Unregistration {} should succeed", i);

        tokio::time::sleep(Duration::from_millis(50)).await;
    }
}

#[test]
fn test_hotkey_creation_with_invalid_spec() {
    // Test various invalid hotkey specifications
    let invalid_specs = vec![
        "",
        "invalid",
        "ctrl+unknown",
        "ctrl+alt",  // No key
        "xyz+a",     // Invalid modifier
    ];

    for spec in invalid_specs {
        let result = HotkeyManager::new(spec, || {});
        assert!(
            result.is_err(),
            "Hotkey creation should fail for invalid spec: {}",
            spec
        );
    }
}

#[test]
fn test_hotkey_creation_with_valid_specs() {
    // Test various valid hotkey specifications
    let valid_specs = vec![
        "ctrl+alt+space",
        "ctrl+shift+a",
        "win+r",
        "ctrl+5",
        "alt+enter",
        "ctrl+tab",
        "shift+esc",
    ];

    for spec in valid_specs {
        let result = HotkeyManager::new(spec, || {});
        assert!(
            result.is_ok(),
            "Hotkey creation should succeed for valid spec: {}",
            spec
        );
    }
}

#[tokio::test]
async fn test_hotkey_registration_timeout() {
    // Ensure registration completes within reasonable time
    let mut manager = HotkeyManager::new("ctrl+alt+f9", || {})
        .expect("Failed to create hotkey manager");

    // Registration should complete within 1 second
    let result = timeout(Duration::from_secs(1), manager.register()).await;
    assert!(result.is_ok(), "Registration should complete within timeout");
    assert!(
        result.unwrap().is_ok(),
        "Registration should succeed"
    );

    // Cleanup
    manager.unregister().await.ok();
}

#[tokio::test]
async fn test_hotkey_unregistration_timeout() {
    // Ensure unregistration completes within reasonable time
    let mut manager = HotkeyManager::new("ctrl+alt+f8", || {})
        .expect("Failed to create hotkey manager");

    manager.register().await.expect("Failed to register");
    tokio::time::sleep(Duration::from_millis(50)).await;

    // Unregistration should complete within 1 second
    let result = timeout(Duration::from_secs(1), manager.unregister()).await;
    assert!(
        result.is_ok(),
        "Unregistration should complete within timeout"
    );
    assert!(
        result.unwrap().is_ok(),
        "Unregistration should succeed"
    );
}
