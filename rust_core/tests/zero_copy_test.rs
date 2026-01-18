//! Tests for zero-copy data transfer functionality
//!
//! These tests verify that the zero-copy buffer protocol implementation
//! works correctly and provides performance benefits over traditional serialization.

use nexus_core::zero_copy::{ZeroCopyBuffer, ZeroCopyContext, EnhancedSystemContext, FFIMetrics, FFIBenchmark};
use std::time::Duration;

#[test]
fn test_zero_copy_buffer_creation() {
    let buffer = ZeroCopyBuffer::new(1024);
    assert_eq!(buffer.len(), 1024);
    assert!(!buffer.is_empty());
}

#[test]
fn test_zero_copy_buffer_from_data() {
    let data = vec![1, 2, 3, 4, 5];
    let buffer = ZeroCopyBuffer::from_data(data.clone());
    assert_eq!(buffer.len(), 5);
    assert!(!buffer.is_empty());
}

#[test]
fn test_zero_copy_buffer_write_data() {
    let mut buffer = ZeroCopyBuffer::new(1024);
    let test_data = b"Hello, World!";
    
    let metrics = buffer.write_data(test_data).unwrap();
    assert_eq!(metrics.data_size_bytes, test_data.len());
    assert!(!metrics.zero_copy); // Internal write is not zero-copy
    assert!(metrics.transfer_time_ns > 0);
}

#[test]
fn test_zero_copy_buffer_write_data_overflow() {
    let mut buffer = ZeroCopyBuffer::new(10);
    let large_data = vec![0u8; 20]; // Larger than buffer capacity
    
    let result = buffer.write_data(&large_data);
    assert!(result.is_err());
}

#[test]
fn test_zero_copy_context_creation() {
    let context = ZeroCopyContext::new();
    assert_eq!(context.total_size, 512 + 256 + 8192 + 1024); // Sum of all buffer sizes
}

#[test]
fn test_zero_copy_context_set_data() {
    let mut context = ZeroCopyContext::new();
    
    let window_metrics = context.set_window_title("Test Window").unwrap();
    assert_eq!(window_metrics.data_size_bytes, "Test Window".len());
    
    let process_metrics = context.set_process_name("test.exe").unwrap();
    assert_eq!(process_metrics.data_size_bytes, "test.exe".len());
    
    let clipboard_metrics = context.set_clipboard_data("clipboard content").unwrap();
    assert_eq!(clipboard_metrics.data_size_bytes, "clipboard content".len());
    
    let workdir_metrics = context.set_working_dir("/test/dir").unwrap();
    assert_eq!(workdir_metrics.data_size_bytes, "/test/dir".len());
}

#[test]
fn test_enhanced_system_context_creation() {
    let context = EnhancedSystemContext::new();
    assert!(context.timestamp_ns > 0);
    assert_eq!(context.capture_time_us, 0); // Initially zero
    assert!(context.transfer_metrics.is_none()); // Initially None
}

#[test]
fn test_ffi_metrics_creation() {
    let metrics = FFIMetrics::new(1000, 512, true);
    assert_eq!(metrics.transfer_time_ns, 1000);
    assert_eq!(metrics.data_size_bytes, 512);
    assert!(metrics.zero_copy);
    assert!(metrics.throughput_mbps > 0.0);
}

#[test]
fn test_ffi_metrics_throughput_calculation() {
    // Test with 1MB transferred in 1 second (1 billion nanoseconds)
    let metrics = FFIMetrics::new(1_000_000_000, 1_000_000, true);
    // Expected: (1MB * 8 bits) / 1 second = 8 Mbps
    assert!((metrics.throughput_mbps - 8.0).abs() < 0.1);
}

#[test]
fn test_ffi_benchmark_measure_overhead() {
    let metrics = FFIBenchmark::measure_ffi_overhead(100).unwrap();
    assert!(metrics.transfer_time_ns > 0);
    assert_eq!(metrics.data_size_bytes, 0);
    assert!(metrics.zero_copy);
    
    // FFI overhead should be less than 100 microseconds (requirement 9.4)
    assert!(metrics.transfer_time_ns < 100_000, 
            "FFI overhead too high: {} ns", metrics.transfer_time_ns);
}

#[cfg(test)]
mod performance_tests {
    use super::*;

    #[test]
    fn test_zero_copy_buffer_performance() {
        let sizes = vec![1024, 4096, 16384, 65536]; // 1KB to 64KB
        
        for size in sizes {
            let start = std::time::Instant::now();
            let _buffer = ZeroCopyBuffer::new(size);
            let creation_time = start.elapsed();
            
            // Buffer creation should be very fast
            assert!(creation_time < Duration::from_micros(100), 
                    "Buffer creation too slow for size {}: {:?}", size, creation_time);
        }
    }

    #[test]
    fn test_zero_copy_context_performance() {
        let iterations = 1000;
        let start = std::time::Instant::now();
        
        for _ in 0..iterations {
            let mut context = ZeroCopyContext::new();
            context.set_window_title("Test Window").unwrap();
            context.set_process_name("test.exe").unwrap();
            context.set_clipboard_data("Test clipboard").unwrap();
            context.set_working_dir("/test/dir").unwrap();
        }
        
        let total_time = start.elapsed();
        let avg_time = total_time / iterations;
        
        // Each context setup should be fast
        assert!(avg_time < Duration::from_micros(50), 
                "Context setup too slow: {:?} per operation", avg_time);
    }

    #[test]
    fn test_enhanced_context_performance() {
        let iterations = 100;
        let start = std::time::Instant::now();
        
        for _ in 0..iterations {
            let _context = EnhancedSystemContext::new();
        }
        
        let total_time = start.elapsed();
        let avg_time = total_time / iterations;
        
        // Enhanced context creation should be fast
        assert!(avg_time < Duration::from_micros(10), 
                "Enhanced context creation too slow: {:?} per operation", avg_time);
    }

    #[test]
    fn test_ffi_overhead_requirement() {
        // Test requirement 9.4: FFI overhead < 100 microseconds
        let iterations = 1000;
        let metrics = FFIBenchmark::measure_ffi_overhead(iterations).unwrap();
        
        // Average overhead per call should be less than 100 microseconds
        assert!(metrics.transfer_time_ns < 100_000, 
                "FFI overhead exceeds requirement: {} ns > 100,000 ns", 
                metrics.transfer_time_ns);
    }

    #[test]
    fn test_zero_copy_vs_serialization_performance() {
        // This test would require Python runtime to fully test
        // For now, we test the Rust side performance
        
        let iterations = 1000;
        
        // Test zero-copy context setup time
        let start = std::time::Instant::now();
        for _ in 0..iterations {
            let mut context = ZeroCopyContext::new();
            context.set_window_title("Test Window Title").unwrap();
            context.set_process_name("test_process.exe").unwrap();
            context.set_clipboard_data("Some clipboard content here").unwrap();
            context.set_working_dir("/some/working/directory").unwrap();
        }
        let zero_copy_time = start.elapsed();
        
        // Test traditional string concatenation (simulating serialization)
        let start = std::time::Instant::now();
        for _ in 0..iterations {
            let _serialized = format!("{}|{}|{}|{}", 
                "Test Window Title",
                "test_process.exe", 
                "Some clipboard content here",
                "/some/working/directory"
            );
        }
        let serialization_time = start.elapsed();
        
        println!("Zero-copy time: {:?}", zero_copy_time);
        println!("Serialization time: {:?}", serialization_time);
        
        // Zero-copy should be competitive with simple serialization
        // (The real benefit comes in the Python FFI boundary)
        assert!(zero_copy_time < Duration::from_millis(100));
        assert!(serialization_time < Duration::from_millis(100));
    }
}

#[cfg(test)]
mod property_tests {
    use super::*;
    use proptest::prelude::*;

    proptest! {
        #[test]
        fn test_zero_copy_buffer_with_arbitrary_data(
            data in prop::collection::vec(any::<u8>(), 0..1024)
        ) {
            let buffer = ZeroCopyBuffer::from_data(data.clone());
            assert_eq!(buffer.len(), data.len());
            assert_eq!(buffer.is_empty(), data.is_empty());
        }

        #[test]
        fn test_zero_copy_buffer_write_within_capacity(
            buffer_size in 1usize..10240,
            data in prop::collection::vec(any::<u8>(), 0..1024)
        ) {
            let mut buffer = ZeroCopyBuffer::new(buffer_size);
            
            if data.len() <= buffer_size {
                let result = buffer.write_data(&data);
                prop_assert!(result.is_ok());
                
                let metrics = result.unwrap();
                prop_assert_eq!(metrics.data_size_bytes, data.len());
                prop_assert!(metrics.transfer_time_ns > 0);
            } else {
                let result = buffer.write_data(&data);
                prop_assert!(result.is_err());
            }
        }

        #[test]
        fn test_ffi_metrics_throughput_calculation(
            time_ns in 1u64..1_000_000_000,
            size_bytes in 1usize..1_000_000
        ) {
            let metrics = FFIMetrics::new(time_ns, size_bytes, true);
            
            // Verify throughput calculation
            let expected_mbps = (size_bytes as f64 * 8.0 * 1_000_000_000.0) / (time_ns as f64 * 1_000_000.0);
            prop_assert!((metrics.throughput_mbps - expected_mbps).abs() < 0.001);
        }

        #[test]
        fn test_zero_copy_context_string_data(
            window_title in ".*",
            process_name in ".*",
            clipboard_data in ".*",
            working_dir in ".*"
        ) {
            // Limit string lengths to reasonable sizes
            let window_title = if window_title.len() > 500 { &window_title[..500] } else { &window_title };
            let process_name = if process_name.len() > 250 { &process_name[..250] } else { &process_name };
            let clipboard_data = if clipboard_data.len() > 8000 { &clipboard_data[..8000] } else { &clipboard_data };
            let working_dir = if working_dir.len() > 1000 { &working_dir[..1000] } else { &working_dir };
            
            let mut context = ZeroCopyContext::new();
            
            let window_result = context.set_window_title(window_title);
            prop_assert!(window_result.is_ok());
            
            let process_result = context.set_process_name(process_name);
            prop_assert!(process_result.is_ok());
            
            let clipboard_result = context.set_clipboard_data(clipboard_data);
            prop_assert!(clipboard_result.is_ok());
            
            let workdir_result = context.set_working_dir(working_dir);
            prop_assert!(workdir_result.is_ok());
        }
    }
}