//! System context capture module
//!
//! This module provides parallel async capture of Windows system state.

use std::path::PathBuf;
use std::time::{SystemTime, Instant};
use std::ffi::OsString;
use std::os::windows::ffi::OsStringExt;
use windows::{
    Win32::{
        Foundation::{HWND, HMODULE},
        System::{
            DataExchange::{OpenClipboard, GetClipboardData, CloseClipboard},
            ProcessStatus::{GetModuleBaseNameW},
            Threading::{OpenProcess, PROCESS_QUERY_INFORMATION, PROCESS_VM_READ},
        },
        UI::WindowsAndMessaging::{GetForegroundWindow, GetWindowTextW, GetWindowThreadProcessId},
    },
};

/// Custom error type that implements Send
#[derive(Debug)]
pub struct ContextError {
    pub message: String,
}

impl std::fmt::Display for ContextError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.message)
    }
}

impl std::error::Error for ContextError {}

impl From<&str> for ContextError {
    fn from(msg: &str) -> Self {
        ContextError {
            message: msg.to_string(),
        }
    }
}

impl From<String> for ContextError {
    fn from(message: String) -> Self {
        ContextError { message }
    }
}

impl From<windows::core::Error> for ContextError {
    fn from(err: windows::core::Error) -> Self {
        ContextError {
            message: format!("Windows API error: {}", err),
        }
    }
}

/// Information about a window
#[derive(Debug, Clone)]
pub struct WindowInfo {
    pub title: String,
    pub handle: u64,
}

/// Information about a process
#[derive(Debug, Clone)]
pub struct ProcessInfo {
    pub name: String,
    pub pid: u32,
}

/// Complete system context with capture timing
#[derive(Debug, Clone)]
pub struct SystemContext {
    pub timestamp: SystemTime,
    pub active_window: Option<WindowInfo>,
    pub process: Option<ProcessInfo>,
    pub clipboard: Option<String>,
    pub working_dir: Option<PathBuf>,
    pub capture_time_us: u64,
    pub capture_errors: Vec<String>,
}

/// Statistics about context capture performance
#[derive(Debug, Clone)]
pub struct CaptureStats {
    pub total_time_us: u64,
    pub components_captured: [bool; 4], // [window, process, clipboard, workdir]
    pub error_count: usize,
    pub success_rate: f32,
}

/// Context capture implementation
pub struct ContextCapture;

impl ContextCapture {
    /// Capture all system context in parallel with graceful error handling
    /// Returns partial context even if some captures fail
    /// Measures total capture time for performance monitoring
    pub async fn capture() -> SystemContext {
        let start_time = Instant::now();
        let mut errors = Vec::new();

        // Parallel async capture using tokio::join!
        // Each capture returns a Result, we handle failures gracefully
        let (window_result, process_result, clipboard_result, workdir_result) = tokio::join!(
            Self::capture_window(),
            Self::capture_process(),
            Self::capture_clipboard(),
            Self::capture_workdir(),
        );

        // Handle window capture result
        let active_window = match window_result {
            Ok(window) => Some(window),
            Err(e) => {
                errors.push(format!("Window capture failed: {}", e));
                None
            }
        };

        // Handle process capture result
        let process = match process_result {
            Ok(proc) => Some(proc),
            Err(e) => {
                errors.push(format!("Process capture failed: {}", e));
                None
            }
        };

        // Handle clipboard capture result
        let clipboard = match clipboard_result {
            Ok(clip) => Some(clip),
            Err(e) => {
                errors.push(format!("Clipboard capture failed: {}", e));
                None
            }
        };

        // Handle working directory capture result
        let working_dir = match workdir_result {
            Ok(dir) => dir, // This is already Option<PathBuf>
            Err(e) => {
                errors.push(format!("Working directory capture failed: {}", e));
                None
            }
        };

        let capture_time_us = start_time.elapsed().as_micros() as u64;

        SystemContext {
            timestamp: SystemTime::now(),
            active_window,
            process,
            clipboard,
            working_dir,
            capture_time_us,
            capture_errors: errors,
        }
    }

    /// Get capture statistics for monitoring
    pub fn get_capture_stats(context: &SystemContext) -> CaptureStats {
        CaptureStats {
            total_time_us: context.capture_time_us,
            components_captured: [
                context.active_window.is_some(),
                context.process.is_some(),
                context.clipboard.is_some(),
                context.working_dir.is_some(),
            ],
            error_count: context.capture_errors.len(),
            success_rate: Self::calculate_success_rate(context),
        }
    }

    /// Calculate success rate based on captured components
    fn calculate_success_rate(context: &SystemContext) -> f32 {
        let total_components = 4.0; // window, process, clipboard, workdir
        let successful_components = [
            context.active_window.is_some(),
            context.process.is_some(),
            context.clipboard.is_some(),
            context.working_dir.is_some(),
        ].iter().filter(|&&x| x).count() as f32;
        
        successful_components / total_components
    }

    /// Capture active window information using GetForegroundWindow
    async fn capture_window() -> Result<WindowInfo, ContextError> {
        tokio::task::spawn_blocking(|| {
            unsafe {
                let hwnd = GetForegroundWindow();
                if hwnd.0.is_null() {
                    return Err(ContextError::from("No foreground window found"));
                }

                // Get window title
                let mut title_buffer = [0u16; 256];
                let title_len = GetWindowTextW(hwnd, &mut title_buffer);
                
                let title = if title_len > 0 {
                    OsString::from_wide(&title_buffer[..title_len as usize])
                        .to_string_lossy()
                        .to_string()
                } else {
                    String::new()
                };

                Ok(WindowInfo {
                    title,
                    handle: hwnd.0 as u64,
                })
            }
        }).await.map_err(|e| ContextError::from(format!("Task join error: {}", e)))?
    }

    /// Capture process information using process APIs
    async fn capture_process() -> Result<ProcessInfo, ContextError> {
        tokio::task::spawn_blocking(|| {
            unsafe {
                let hwnd = GetForegroundWindow();
                if hwnd.0.is_null() {
                    return Err(ContextError::from("No foreground window found"));
                }

                // Get process ID from window
                let mut process_id = 0u32;
                GetWindowThreadProcessId(hwnd, Some(&mut process_id));
                
                if process_id == 0 {
                    return Err(ContextError::from("Could not get process ID"));
                }

                // Open process handle
                let process_handle = OpenProcess(
                    PROCESS_QUERY_INFORMATION | PROCESS_VM_READ,
                    false,
                    process_id,
                ).map_err(ContextError::from)?;

                // Get process name
                let mut name_buffer = [0u16; 256];
                let name_len = GetModuleBaseNameW(
                    process_handle,
                    HMODULE::default(),
                    &mut name_buffer,
                );

                let name = if name_len > 0 {
                    OsString::from_wide(&name_buffer[..name_len as usize])
                        .to_string_lossy()
                        .to_string()
                } else {
                    String::new()
                };

                Ok(ProcessInfo {
                    name,
                    pid: process_id,
                })
            }
        }).await.map_err(|e| ContextError::from(format!("Task join error: {}", e)))?
    }

    /// Capture clipboard contents using clipboard APIs
    async fn capture_clipboard() -> Result<String, ContextError> {
        tokio::task::spawn_blocking(|| {
            unsafe {
                // Open clipboard
                if OpenClipboard(HWND::default()).is_err() {
                    return Ok(String::new()); // Return empty string if clipboard unavailable
                }

                let result = (|| -> Result<String, ContextError> {
                    // Get clipboard data (CF_UNICODETEXT = 13)
                    let clipboard_data = GetClipboardData(13u32);
                    
                    if clipboard_data.is_err() || clipboard_data.as_ref().unwrap().0.is_null() {
                        return Ok(String::new());
                    }

                    let clipboard_data = clipboard_data.unwrap();
                    
                    // Convert to string
                    let data_ptr = clipboard_data.0 as *const u16;
                    if data_ptr.is_null() {
                        return Ok(String::new());
                    }

                    // Find length by looking for null terminator
                    let mut len = 0;
                    while *data_ptr.add(len) != 0 {
                        len += 1;
                        if len > 10000 { // Safety limit
                            break;
                        }
                    }

                    if len > 0 {
                        let slice = std::slice::from_raw_parts(data_ptr, len);
                        Ok(OsString::from_wide(slice).to_string_lossy().to_string())
                    } else {
                        Ok(String::new())
                    }
                })();

                // Always close clipboard
                let _ = CloseClipboard();
                result
            }
        }).await.map_err(|e| ContextError::from(format!("Task join error: {}", e)))?
    }

    /// Capture working directory from window title
    async fn capture_workdir() -> Result<Option<PathBuf>, ContextError> {
        tokio::task::spawn_blocking(|| {
            unsafe {
                let hwnd = GetForegroundWindow();
                if hwnd.0.is_null() {
                    return Ok(None);
                }

                // Get window title
                let mut title_buffer = [0u16; 512];
                let title_len = GetWindowTextW(hwnd, &mut title_buffer);
                
                if title_len == 0 {
                    return Ok(None);
                }

                let title = OsString::from_wide(&title_buffer[..title_len as usize])
                    .to_string_lossy()
                    .to_string();

                // Try to extract working directory from common patterns
                // Pattern 1: "Command Prompt - C:\path\to\dir"
                if let Some(dash_pos) = title.rfind(" - ") {
                    let potential_path = &title[dash_pos + 3..];
                    let path = PathBuf::from(potential_path);
                    if path.exists() && path.is_dir() {
                        return Ok(Some(path));
                    }
                }

                // Pattern 2: "PowerShell 7.x.x - C:\path\to\dir"
                if title.contains("PowerShell") {
                    if let Some(dash_pos) = title.rfind(" - ") {
                        let potential_path = &title[dash_pos + 3..];
                        let path = PathBuf::from(potential_path);
                        if path.exists() && path.is_dir() {
                            return Ok(Some(path));
                        }
                    }
                }

                // Pattern 3: VS Code with folder - "folder_name - Visual Studio Code"
                if title.contains("Visual Studio Code") {
                    if let Some(dash_pos) = title.find(" - Visual Studio Code") {
                        let _folder_name = &title[..dash_pos];
                        // This is just the folder name, we'd need more context to get full path
                        // For now, return None as we can't determine the full path
                    }
                }

                // Pattern 4: Windows Explorer - shows current directory in title
                if title.contains("File Explorer") || title.ends_with(" - File Explorer") {
                    // Extract path from explorer title
                    let path_part = title.replace(" - File Explorer", "");
                    let path = PathBuf::from(&path_part);
                    if path.exists() && path.is_dir() {
                        return Ok(Some(path));
                    }
                }

                Ok(None)
            }
        }).await.map_err(|e| ContextError::from(format!("Task join error: {}", e)))?
    }
}
