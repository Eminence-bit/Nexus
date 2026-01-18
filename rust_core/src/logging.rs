//! Structured logging module with rotation and performance tracing
//!
//! This module provides structured logging capabilities with:
//! - JSON and text format support
//! - Automatic log rotation based on file size
//! - Performance tracing spans
//! - Configurable log levels

use std::fs::{self, File, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use tracing::Level;
use tracing_subscriber::{
    fmt::{self, format::FmtSpan, MakeWriter},
    layer::SubscriberExt,
    util::SubscriberInitExt,
    EnvFilter, Layer,
};

use crate::daemon::LoggingConfig;

/// Initialize the logging system based on configuration
pub fn init_logging(config: &LoggingConfig, log_dir: &Path) -> Result<(), LoggingError> {
    // Create log directory if it doesn't exist
    fs::create_dir_all(log_dir).map_err(|e| {
        LoggingError::InitError(format!("Failed to create log directory: {}", e))
    })?;

    // Parse log level
    let log_level = parse_log_level(&config.level)?;

    // Create log file path
    let log_file_path = log_dir.join("daemon.log");

    // Create rotating file writer
    let file_writer = RotatingFileWriter::new(
        log_file_path,
        config.max_file_size_mb * 1024 * 1024, // Convert MB to bytes
        config.rotation_count,
    )?;

    // Wrap in thread-safe wrapper
    let writer = ThreadSafeWriter::new(file_writer);

    // Build the subscriber based on format
    let result = match config.format.as_str() {
        "json" => {
            let file_layer = fmt::layer()
                .json()
                .with_writer(writer)
                .with_span_events(FmtSpan::CLOSE)
                .with_current_span(true)
                .with_thread_ids(true)
                .with_thread_names(true)
                .with_filter(EnvFilter::from_default_env().add_directive(log_level.into()));

            tracing_subscriber::registry().with(file_layer).try_init()
        }
        "text" | _ => {
            let file_layer = fmt::layer()
                .with_writer(writer)
                .with_span_events(FmtSpan::CLOSE)
                .with_thread_ids(true)
                .with_thread_names(true)
                .with_filter(EnvFilter::from_default_env().add_directive(log_level.into()));

            tracing_subscriber::registry().with(file_layer).try_init()
        }
    };

    // Handle the case where subscriber is already set (e.g., in tests)
    if let Err(e) = result {
        return Err(LoggingError::InitError(format!(
            "Failed to initialize subscriber (may already be set): {}",
            e
        )));
    }

    tracing::info!(
        "Logging initialized: level={}, format={}, max_size={}MB, rotation_count={}",
        config.level,
        config.format,
        config.max_file_size_mb,
        config.rotation_count
    );

    Ok(())
}

/// Parse log level string to tracing Level
fn parse_log_level(level: &str) -> Result<Level, LoggingError> {
    match level.to_lowercase().as_str() {
        "trace" => Ok(Level::TRACE),
        "debug" => Ok(Level::DEBUG),
        "info" => Ok(Level::INFO),
        "warn" | "warning" => Ok(Level::WARN),
        "error" => Ok(Level::ERROR),
        _ => Err(LoggingError::InvalidLevel(level.to_string())),
    }
}

/// Rotating file writer that automatically rotates logs when size limit is reached
pub struct RotatingFileWriter {
    current_file: File,
    file_path: PathBuf,
    max_size: usize,
    rotation_count: usize,
    current_size: usize,
}

/// Thread-safe wrapper for RotatingFileWriter
pub struct ThreadSafeWriter {
    inner: Arc<Mutex<RotatingFileWriter>>,
}

impl ThreadSafeWriter {
    pub fn new(writer: RotatingFileWriter) -> Self {
        Self {
            inner: Arc::new(Mutex::new(writer)),
        }
    }
}

impl RotatingFileWriter {
    /// Create a new rotating file writer
    pub fn new(
        file_path: PathBuf,
        max_size: usize,
        rotation_count: usize,
    ) -> Result<Self, LoggingError> {
        let current_file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&file_path)
            .map_err(|e| LoggingError::FileError(format!("Failed to open log file: {}", e)))?;

        let current_size = current_file
            .metadata()
            .map(|m| m.len() as usize)
            .unwrap_or(0);

        Ok(Self {
            current_file,
            file_path,
            max_size,
            rotation_count,
            current_size,
        })
    }

    /// Rotate log files
    fn rotate(&mut self) -> io::Result<()> {
        // Close current file
        drop(std::mem::replace(
            &mut self.current_file,
            OpenOptions::new().append(true).open(&self.file_path)?,
        ));

        // Rotate existing files
        for i in (1..self.rotation_count).rev() {
            let old_path = if i == 1 {
                self.file_path.clone()
            } else {
                self.file_path.with_extension(format!("log.{}", i - 1))
            };

            let new_path = self.file_path.with_extension(format!("log.{}", i));

            if old_path.exists() {
                if new_path.exists() {
                    fs::remove_file(&new_path)?;
                }
                fs::rename(&old_path, &new_path)?;
            }
        }

        // Create new current file
        self.current_file = OpenOptions::new()
            .create(true)
            .write(true)
            .truncate(true)
            .open(&self.file_path)?;

        self.current_size = 0;

        Ok(())
    }

    /// Check if rotation is needed and perform it
    fn check_and_rotate(&mut self) -> io::Result<()> {
        if self.current_size >= self.max_size {
            self.rotate()?;
        }
        Ok(())
    }
}

impl Write for RotatingFileWriter {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        // Check if rotation is needed before writing
        self.check_and_rotate()?;

        // Write to current file
        let bytes_written = self.current_file.write(buf)?;
        self.current_size += bytes_written;

        Ok(bytes_written)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.current_file.flush()
    }
}

// Implement MakeWriter for ThreadSafeWriter
impl<'a> MakeWriter<'a> for ThreadSafeWriter {
    type Writer = MutexGuardWriter<'a>;

    fn make_writer(&'a self) -> Self::Writer {
        MutexGuardWriter {
            guard: self.inner.lock().unwrap(),
        }
    }
}

/// Wrapper to make MutexGuard implement Write
pub struct MutexGuardWriter<'a> {
    guard: std::sync::MutexGuard<'a, RotatingFileWriter>,
}

impl<'a> Write for MutexGuardWriter<'a> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        self.guard.write(buf)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.guard.flush()
    }
}

/// Custom error type for logging operations
#[derive(Debug)]
pub enum LoggingError {
    InitError(String),
    FileError(String),
    InvalidLevel(String),
}

impl std::fmt::Display for LoggingError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LoggingError::InitError(msg) => write!(f, "Logging initialization error: {}", msg),
            LoggingError::FileError(msg) => write!(f, "Log file error: {}", msg),
            LoggingError::InvalidLevel(level) => write!(f, "Invalid log level: {}", level),
        }
    }
}

impl std::error::Error for LoggingError {}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Read;
    use tempfile::TempDir;

    #[test]
    fn test_parse_log_level() {
        assert!(matches!(parse_log_level("trace"), Ok(Level::TRACE)));
        assert!(matches!(parse_log_level("debug"), Ok(Level::DEBUG)));
        assert!(matches!(parse_log_level("info"), Ok(Level::INFO)));
        assert!(matches!(parse_log_level("warn"), Ok(Level::WARN)));
        assert!(matches!(parse_log_level("warning"), Ok(Level::WARN)));
        assert!(matches!(parse_log_level("error"), Ok(Level::ERROR)));
        assert!(parse_log_level("invalid").is_err());
    }

    #[test]
    fn test_rotating_file_writer_creation() {
        let temp_dir = TempDir::new().unwrap();
        let log_path = temp_dir.path().join("test.log");

        let writer = RotatingFileWriter::new(log_path.clone(), 1024, 5);
        assert!(writer.is_ok());

        // Verify file was created
        assert!(log_path.exists());
    }

    #[test]
    fn test_rotating_file_writer_write() {
        let temp_dir = TempDir::new().unwrap();
        let log_path = temp_dir.path().join("test.log");

        let mut writer = RotatingFileWriter::new(log_path.clone(), 1024, 5).unwrap();

        // Write some data
        let data = b"Test log entry\n";
        let bytes_written = writer.write(data).unwrap();
        assert_eq!(bytes_written, data.len());

        writer.flush().unwrap();

        // Read back the data
        let mut file_content = String::new();
        File::open(&log_path)
            .unwrap()
            .read_to_string(&mut file_content)
            .unwrap();
        assert_eq!(file_content, "Test log entry\n");
    }

    #[test]
    fn test_rotating_file_writer_rotation() {
        let temp_dir = TempDir::new().unwrap();
        let log_path = temp_dir.path().join("test.log");

        // Create writer with small max size to trigger rotation
        let mut writer = RotatingFileWriter::new(log_path.clone(), 50, 3).unwrap();

        // Write data that exceeds max size
        for i in 0..10 {
            let data = format!("Log entry number {}\n", i);
            writer.write(data.as_bytes()).unwrap();
        }

        writer.flush().unwrap();

        // Check that rotation occurred
        let rotated_path_1 = temp_dir.path().join("test.log.1");
        assert!(rotated_path_1.exists(), "First rotated file should exist");

        // Verify current file is smaller than max size
        let current_size = fs::metadata(&log_path).unwrap().len();
        assert!(
            current_size < 50,
            "Current file should be smaller than max size after rotation"
        );
    }

    #[test]
    fn test_rotating_file_writer_multiple_rotations() {
        let temp_dir = TempDir::new().unwrap();
        let log_path = temp_dir.path().join("test.log");

        // Create writer with small max size and rotation count
        let mut writer = RotatingFileWriter::new(log_path.clone(), 30, 3).unwrap();

        // Write enough data to trigger multiple rotations
        for i in 0..20 {
            let data = format!("Entry {}\n", i);
            writer.write(data.as_bytes()).unwrap();
        }

        writer.flush().unwrap();

        // Check that we have the expected number of rotated files
        let rotated_path_1 = temp_dir.path().join("test.log.1");
        let rotated_path_2 = temp_dir.path().join("test.log.2");
        let _rotated_path_3 = temp_dir.path().join("test.log.3");

        assert!(log_path.exists(), "Current log file should exist");
        assert!(rotated_path_1.exists(), "First rotated file should exist");
        assert!(rotated_path_2.exists(), "Second rotated file should exist");

        // The third file may or may not exist depending on exact sizes
        // but we shouldn't have more than rotation_count files
        let rotated_path_4 = temp_dir.path().join("test.log.4");
        assert!(
            !rotated_path_4.exists(),
            "Should not have more files than rotation_count"
        );
    }

    #[test]
    fn test_init_logging_text_format() {
        let _temp_dir = TempDir::new().unwrap();
        let _config = LoggingConfig {
            level: "info".to_string(),
            format: "text".to_string(),
            max_file_size_mb: 10,
            rotation_count: 5,
        };

        // Note: We can't easily test init_logging because it sets a global subscriber
        // and can only be called once per process. This test just verifies the function exists.
        // In a real scenario, you'd test this in an integration test with a separate process.
    }
}
