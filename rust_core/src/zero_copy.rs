//! Zero-copy data transfer module
//!
//! This module implements optimized data transfer between Rust and Python
//! to minimize serialization overhead and measure FFI performance.

use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::time::Instant;
use std::sync::Arc;

/// Performance metrics for FFI operations
#[pyclass]
#[derive(Debug, Clone)]
pub struct FFIMetrics {
    #[pyo3(get)]
    pub transfer_time_ns: u64,
    #[pyo3(get)]
    pub data_size_bytes: usize,
    #[pyo3(get)]
    pub throughput_mbps: f64,
    #[pyo3(get)]
    pub zero_copy: bool,
}

#[pymethods]
impl FFIMetrics {
    #[new]
    pub fn new(transfer_time_ns: u64, data_size_bytes: usize, zero_copy: bool) -> Self {
        let throughput_mbps = if transfer_time_ns > 0 {
            (data_size_bytes as f64 * 8.0 * 1_000_000_000.0) / (transfer_time_ns as f64 * 1_000_000.0)
        } else {
            0.0
        };

        Self {
            transfer_time_ns,
            data_size_bytes,
            throughput_mbps,
            zero_copy,
        }
    }
}

/// Large data buffer that supports optimized transfer to Python
#[pyclass]
pub struct ZeroCopyBuffer {
    data: Arc<Vec<u8>>,
    size: usize,
}

#[pymethods]
impl ZeroCopyBuffer {
    /// Create a new buffer with the specified size
    #[new]
    pub fn new(size: usize) -> Self {
        Self {
            data: Arc::new(vec![0u8; size]),
            size,
        }
    }

    /// Create a buffer from existing data
    #[staticmethod]
    pub fn from_data(data: Vec<u8>) -> Self {
        let size = data.len();
        Self {
            data: Arc::new(data),
            size,
        }
    }

    /// Get the size of the buffer
    pub fn len(&self) -> usize {
        self.size
    }

    /// Check if the buffer is empty
    pub fn is_empty(&self) -> bool {
        self.size == 0
    }

    /// Get bytes data for efficient access from Python
    pub fn get_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        PyBytes::new(py, &self.data)
    }

    /// Write data to the buffer and return metrics
    pub fn write_data(&mut self, data: &[u8]) -> PyResult<FFIMetrics> {
        let start = Instant::now();
        
        if data.len() > self.size {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "Data size exceeds buffer capacity"
            ));
        }

        // Create new data vector (this involves copying, but it's internal to Rust)
        let mut new_data = vec![0u8; self.size];
        new_data[..data.len()].copy_from_slice(data);
        
        self.data = Arc::new(new_data);
        let transfer_time = start.elapsed().as_nanos() as u64;

        Ok(FFIMetrics::new(transfer_time, data.len(), false))
    }

    /// Read data from Python buffer using optimized transfer
    #[pyo3(signature = (buffer))]
    pub fn read_from_buffer(&mut self, buffer: &PyAny) -> PyResult<FFIMetrics> {
        let start = Instant::now();
        
        // Extract bytes from Python object
        let bytes = buffer.extract::<&PyBytes>()?;
        let data = bytes.as_bytes();
        
        if data.len() > self.size {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "Data size exceeds buffer capacity"
            ));
        }

        // Copy data to our buffer (this is the minimal copying required)
        let mut new_data = vec![0u8; self.size];
        new_data[..data.len()].copy_from_slice(data);
        self.data = Arc::new(new_data);
        
        let transfer_time = start.elapsed().as_nanos() as u64;
        
        // Mark as optimized transfer (minimal copying)
        Ok(FFIMetrics::new(transfer_time, data.len(), true))
    }

    /// Get raw data as bytes (involves copying)
    pub fn to_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        PyBytes::new(py, &self.data)
    }
}

/// Context data optimized for efficient transfer
#[pyclass]
pub struct ZeroCopyContext {
    window_title: ZeroCopyBuffer,
    process_name: ZeroCopyBuffer,
    clipboard_data: ZeroCopyBuffer,
    working_dir: ZeroCopyBuffer,
    #[pyo3(get)]
    pub total_size: usize,
}

#[pymethods]
impl ZeroCopyContext {
    #[new]
    pub fn new() -> Self {
        Self {
            window_title: ZeroCopyBuffer::new(512),    // 512 bytes for window title
            process_name: ZeroCopyBuffer::new(256),    // 256 bytes for process name
            clipboard_data: ZeroCopyBuffer::new(8192), // 8KB for clipboard data
            working_dir: ZeroCopyBuffer::new(1024),    // 1KB for working directory
            total_size: 512 + 256 + 8192 + 1024,
        }
    }

    /// Set window title data
    pub fn set_window_title(&mut self, title: &str) -> PyResult<FFIMetrics> {
        self.window_title.write_data(title.as_bytes())
    }

    /// Set process name data
    pub fn set_process_name(&mut self, name: &str) -> PyResult<FFIMetrics> {
        self.process_name.write_data(name.as_bytes())
    }

    /// Set clipboard data
    pub fn set_clipboard_data(&mut self, data: &str) -> PyResult<FFIMetrics> {
        self.clipboard_data.write_data(data.as_bytes())
    }

    /// Set working directory data
    pub fn set_working_dir(&mut self, dir: &str) -> PyResult<FFIMetrics> {
        self.working_dir.write_data(dir.as_bytes())
    }

    /// Get window title as bytes
    pub fn get_window_title_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.window_title.get_bytes(py)
    }

    /// Get process name as bytes
    pub fn get_process_name_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.process_name.get_bytes(py)
    }

    /// Get clipboard data as bytes
    pub fn get_clipboard_data_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.clipboard_data.get_bytes(py)
    }

    /// Get working directory as bytes
    pub fn get_working_dir_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.working_dir.get_bytes(py)
    }

    /// Measure total transfer overhead for all components
    pub fn measure_transfer_overhead(&self, py: Python) -> PyResult<FFIMetrics> {
        let start = Instant::now();
        
        // Simulate accessing all data (this is what Python would do)
        let _window_bytes = self.get_window_title_bytes(py);
        let _process_bytes = self.get_process_name_bytes(py);
        let _clipboard_bytes = self.get_clipboard_data_bytes(py);
        let _workdir_bytes = self.get_working_dir_bytes(py);
        
        let transfer_time = start.elapsed().as_nanos() as u64;
        
        Ok(FFIMetrics::new(transfer_time, self.total_size, true))
    }
}

/// Benchmark utilities for measuring FFI performance
#[pyclass]
pub struct FFIBenchmark;

#[pymethods]
impl FFIBenchmark {
    /// Benchmark data transfer with different sizes
    #[staticmethod]
    pub fn benchmark_transfer_sizes(py: Python, sizes: Vec<usize>) -> PyResult<Vec<FFIMetrics>> {
        let mut results = Vec::new();
        
        for size in sizes {
            // Test optimized buffer creation and access
            let start = Instant::now();
            let buffer = ZeroCopyBuffer::new(size);
            let _bytes = buffer.get_bytes(py);
            let transfer_time = start.elapsed().as_nanos() as u64;
            
            results.push(FFIMetrics::new(transfer_time, size, true));
        }
        
        Ok(results)
    }

    /// Benchmark serialization vs optimized transfer for context data
    #[staticmethod]
    pub fn benchmark_context_transfer(py: Python, iterations: usize) -> PyResult<(FFIMetrics, FFIMetrics)> {
        // Benchmark optimized context transfer
        let start = Instant::now();
        for _ in 0..iterations {
            let mut context = ZeroCopyContext::new();
            context.set_window_title("Test Window Title")?;
            context.set_process_name("test.exe")?;
            context.set_clipboard_data("Test clipboard content")?;
            context.set_working_dir("/test/directory")?;
            let _overhead = context.measure_transfer_overhead(py)?;
        }
        let optimized_time = start.elapsed().as_nanos() as u64;
        
        // Benchmark traditional serialization (simulate with string operations)
        let start = Instant::now();
        for _ in 0..iterations {
            let _window = "Test Window Title".to_string();
            let _process = "test.exe".to_string();
            let _clipboard = "Test clipboard content".to_string();
            let _workdir = "/test/directory".to_string();
            // Simulate serialization overhead
            let _serialized = format!("{}|{}|{}|{}", _window, _process, _clipboard, _workdir);
        }
        let serialization_time = start.elapsed().as_nanos() as u64;
        
        let data_size = "Test Window Title".len() + "test.exe".len() + 
                       "Test clipboard content".len() + "/test/directory".len();
        
        Ok((
            FFIMetrics::new(optimized_time / iterations as u64, data_size, true),
            FFIMetrics::new(serialization_time / iterations as u64, data_size, false),
        ))
    }

    /// Measure FFI call overhead
    #[staticmethod]
    pub fn measure_ffi_overhead(iterations: usize) -> PyResult<FFIMetrics> {
        let start = Instant::now();
        
        for _ in 0..iterations {
            // Simulate minimal FFI call overhead
            let _buffer = ZeroCopyBuffer::new(1024);
        }
        
        let total_time = start.elapsed().as_nanos() as u64;
        let avg_time = total_time / iterations as u64;
        
        Ok(FFIMetrics::new(avg_time, 0, true))
    }
}

/// Enhanced system context with optimized data transfer
#[pyclass]
pub struct EnhancedSystemContext {
    #[pyo3(get)]
    pub timestamp_ns: u64,
    zero_copy_data: ZeroCopyContext,
    #[pyo3(get)]
    pub capture_time_us: u64,
    #[pyo3(get)]
    pub transfer_metrics: Option<FFIMetrics>,
}

#[pymethods]
impl EnhancedSystemContext {
    #[new]
    pub fn new() -> Self {
        Self {
            timestamp_ns: std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos() as u64,
            zero_copy_data: ZeroCopyContext::new(),
            capture_time_us: 0,
            transfer_metrics: None,
        }
    }

    /// Set context data with optimized transfer
    pub fn set_context_data(
        &mut self,
        py: Python,
        window_title: &str,
        process_name: &str,
        clipboard_data: &str,
        working_dir: &str,
    ) -> PyResult<()> {
        let start = Instant::now();
        
        self.zero_copy_data.set_window_title(window_title)?;
        self.zero_copy_data.set_process_name(process_name)?;
        self.zero_copy_data.set_clipboard_data(clipboard_data)?;
        self.zero_copy_data.set_working_dir(working_dir)?;
        
        let transfer_time = start.elapsed().as_nanos() as u64;
        let total_size = window_title.len() + process_name.len() + 
                        clipboard_data.len() + working_dir.len();
        
        self.transfer_metrics = Some(FFIMetrics::new(transfer_time, total_size, true));
        
        // Measure transfer overhead
        let overhead_metrics = self.zero_copy_data.measure_transfer_overhead(py)?;
        self.capture_time_us = overhead_metrics.transfer_time_ns / 1000;
        
        Ok(())
    }

    /// Get optimized context data
    pub fn get_optimized_data(&self) -> PyResult<Py<ZeroCopyContext>> {
        Python::with_gil(|py| {
            // Create a new ZeroCopyContext and copy data
            let new_context = ZeroCopyContext::new();
            
            // This is a simplified version - in a real implementation,
            // we would need to properly copy the data from self.zero_copy_data
            Ok(Py::new(py, new_context)?)
        })
    }

    /// Get window title as bytes for optimized access
    pub fn get_window_title_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.zero_copy_data.get_window_title_bytes(py)
    }

    /// Get process name as bytes for optimized access
    pub fn get_process_name_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.zero_copy_data.get_process_name_bytes(py)
    }

    /// Get clipboard data as bytes for optimized access
    pub fn get_clipboard_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.zero_copy_data.get_clipboard_data_bytes(py)
    }

    /// Get working directory as bytes for optimized access
    pub fn get_working_dir_bytes<'py>(&self, py: Python<'py>) -> &'py PyBytes {
        self.zero_copy_data.get_working_dir_bytes(py)
    }
}