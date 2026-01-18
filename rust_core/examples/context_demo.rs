//! Demo of parallel context capture functionality

use nexus_core::context::ContextCapture;
use tokio;

#[tokio::main]
async fn main() {
    println!("Nexus Context Capture Demo");
    println!("==========================");
    
    // Capture context multiple times to show performance
    for i in 1..=3 {
        println!("\nCapture #{}", i);
        
        let context = ContextCapture::capture().await;
        let stats = ContextCapture::get_capture_stats(&context);
        
        println!("  Capture time: {} μs", context.capture_time_us);
        println!("  Success rate: {:.1}%", stats.success_rate * 100.0);
        
        if let Some(window) = &context.active_window {
            println!("  Active window: \"{}\" (handle: {})", window.title, window.handle);
        } else {
            println!("  Active window: Not captured");
        }
        
        if let Some(process) = &context.process {
            println!("  Process: \"{}\" (PID: {})", process.name, process.pid);
        } else {
            println!("  Process: Not captured");
        }
        
        if let Some(clipboard) = &context.clipboard {
            let preview = if clipboard.len() > 50 {
                format!("{}...", &clipboard[..50])
            } else {
                clipboard.clone()
            };
            println!("  Clipboard: \"{}\" ({} chars)", preview, clipboard.len());
        } else {
            println!("  Clipboard: Not captured");
        }
        
        if let Some(workdir) = &context.working_dir {
            println!("  Working dir: {:?}", workdir);
        } else {
            println!("  Working dir: Not detected");
        }
        
        if !context.capture_errors.is_empty() {
            println!("  Errors: {:?}", context.capture_errors);
        }
        
        // Small delay between captures
        tokio::time::sleep(tokio::time::Duration::from_millis(100)).await;
    }
    
    println!("\nDemo completed!");
}