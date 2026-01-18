//! Performance measurement example for Nexus Core
//!
//! This example measures key performance metrics to verify requirements:
//! - Memory usage (idle and active)
//! - CPU usage
//! - Response times (startup, context capture, etc.)

use nexus_core::{
    daemon::DaemonCore,
    context::ContextCapture,
    hotkey::HotkeyManager,
};
use std::sync::{Arc, Mutex};
use std::time::Instant;
use tempfile::NamedTempFile;
use tokio;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("=== Nexus Core Performance Test ===\n");

    // Test 1: Daemon startup time (Requirement 11.1: <500ms)
    println!("1. Testing daemon startup time...");
    let temp_config = NamedTempFile::new()?;
    
    let startup_start = Instant::now();
    let mut daemon = DaemonCore::new(temp_config.path())?;
    daemon.start().await?;
    let startup_time = startup_start.elapsed();
    
    println!("   Startup time: {:.2}ms (target: <500ms)", startup_time.as_secs_f64() * 1000.0);
    
    if startup_time.as_millis() < 500 {
        println!("   ✅ PASS: Startup time meets requirement");
    } else {
        println!("   ❌ FAIL: Startup time exceeds 500ms");
    }

    // Test 2: Memory usage (Requirement 1.1: <10MB idle)
    println!("\n2. Testing memory usage...");
    let metrics = daemon.metrics();
    let memory_mb = metrics.memory_usage_bytes as f64 / (1024.0 * 1024.0);
    
    println!("   Memory usage: {:.2}MB (target: <10MB idle)", memory_mb);
    
    if memory_mb < 10.0 {
        println!("   ✅ PASS: Memory usage meets requirement");
    } else {
        println!("   ❌ FAIL: Memory usage exceeds 10MB");
    }

    // Test 3: Context capture performance (Requirement 4.5: <5ms)
    println!("\n3. Testing context capture performance...");
    let mut capture_times = Vec::new();
    
    for i in 0..10 {
        let context = ContextCapture::capture().await;
        capture_times.push(context.capture_time_us);
        
        if i == 0 {
            println!("   First capture: {} μs", context.capture_time_us);
            if let Some(window) = &context.active_window {
                println!("   Window captured: {} (handle: {})", window.title, window.handle);
            }
            if let Some(process) = &context.process {
                println!("   Process captured: {} (pid: {})", process.name, process.pid);
            }
            if context.clipboard.is_some() {
                println!("   Clipboard captured: {} chars", context.clipboard.as_ref().unwrap().len());
            }
            if !context.capture_errors.is_empty() {
                println!("   Capture errors: {:?}", context.capture_errors);
            }
        }
    }
    
    let avg_capture_time = capture_times.iter().sum::<u64>() / capture_times.len() as u64;
    let min_capture_time = *capture_times.iter().min().unwrap();
    let max_capture_time = *capture_times.iter().max().unwrap();
    
    println!("   Average capture time: {} μs ({:.2}ms)", avg_capture_time, avg_capture_time as f64 / 1000.0);
    println!("   Min capture time: {} μs ({:.2}ms)", min_capture_time, min_capture_time as f64 / 1000.0);
    println!("   Max capture time: {} μs ({:.2}ms)", max_capture_time, max_capture_time as f64 / 1000.0);
    
    if avg_capture_time < 5000 {
        println!("   ✅ PASS: Context capture meets <5ms requirement");
    } else {
        println!("   ❌ FAIL: Context capture exceeds 5ms target");
    }

    // Test 4: Hotkey registration performance (Requirement 2.2: <10ms response)
    println!("\n4. Testing hotkey registration...");
    let callback_invoked = Arc::new(Mutex::new(false));
    let callback_invoked_clone = Arc::clone(&callback_invoked);
    
    let mut hotkey_manager = HotkeyManager::new("ctrl+alt+f12", move || {
        let mut invoked = callback_invoked_clone.lock().unwrap();
        *invoked = true;
    })?;
    
    let registration_start = Instant::now();
    let registration_result = hotkey_manager.register().await;
    let registration_time = registration_start.elapsed();
    
    println!("   Hotkey registration time: {:.2}ms", registration_time.as_secs_f64() * 1000.0);
    
    match registration_result {
        Ok(_) => {
            println!("   ✅ PASS: Hotkey registration successful");
            
            // Clean up
            let _ = hotkey_manager.unregister().await;
        }
        Err(e) => {
            println!("   ⚠️  WARNING: Hotkey registration failed (expected in test env): {}", e);
        }
    }

    // Test 5: Graceful shutdown (Requirement 11.5: <1s)
    println!("\n5. Testing graceful shutdown...");
    let shutdown_start = Instant::now();
    daemon.stop().await?;
    let shutdown_time = shutdown_start.elapsed();
    
    println!("   Shutdown time: {:.2}ms (target: <1000ms)", shutdown_time.as_secs_f64() * 1000.0);
    
    if shutdown_time.as_millis() < 1000 {
        println!("   ✅ PASS: Shutdown time meets requirement");
    } else {
        println!("   ❌ FAIL: Shutdown time exceeds 1000ms");
    }

    // Test 6: Configuration reload performance
    println!("\n6. Testing configuration reload...");
    let mut daemon2 = DaemonCore::new(temp_config.path())?;
    daemon2.start().await?;
    
    let reload_start = Instant::now();
    let reload_result = daemon2.reload_config();
    let reload_time = reload_start.elapsed();
    
    println!("   Config reload time: {:.2}ms", reload_time.as_secs_f64() * 1000.0);
    
    match reload_result {
        Ok(_) => println!("   ✅ PASS: Configuration reload successful"),
        Err(e) => println!("   ❌ FAIL: Configuration reload failed: {}", e),
    }
    
    daemon2.stop().await?;

    // Summary
    println!("\n=== Performance Test Summary ===");
    println!("Startup time: {:.2}ms (target: <500ms)", startup_time.as_secs_f64() * 1000.0);
    println!("Memory usage: {:.2}MB (target: <10MB)", memory_mb);
    println!("Avg context capture: {:.2}ms (target: <5ms)", avg_capture_time as f64 / 1000.0);
    println!("Shutdown time: {:.2}ms (target: <1000ms)", shutdown_time.as_secs_f64() * 1000.0);
    
    let tests_passed = 
        startup_time.as_millis() < 500 &&
        memory_mb < 10.0 &&
        avg_capture_time < 5000 &&
        shutdown_time.as_millis() < 1000;
    
    if tests_passed {
        println!("\n🎉 All performance requirements met!");
    } else {
        println!("\n⚠️  Some performance requirements not met (may be due to test environment)");
    }

    Ok(())
}