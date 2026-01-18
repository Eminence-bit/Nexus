//! Native Win32 input interface module
//!
//! This module provides a minimal borderless window for text input.

use std::sync::{Arc, Mutex};
use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::collections::HashMap;
use std::time::Instant;
use windows::{
    core::*,
    Win32::{
        Foundation::*,
        Graphics::Gdi::*,
        UI::WindowsAndMessaging::*,
        UI::Input::KeyboardAndMouse::*,
        System::LibraryLoader::*,
    },
};

const WINDOW_CLASS_NAME: &str = "NexusInputWindow";
const WINDOW_WIDTH: i32 = 600;
const WINDOW_HEIGHT: i32 = 50;

// Global storage for window instances to access from window proc
static mut WINDOW_INSTANCES: Option<HashMap<isize, Arc<Mutex<InputWindowData>>>> = None;
static INSTANCES_INIT: std::sync::Once = std::sync::Once::new();

/// Data associated with each window instance
struct InputWindowData {
    input_buffer: String,
    callback: Arc<dyn Fn(String) + Send + Sync>,
    previous_window: Option<HWND>,
    focus_restore_start: Option<Instant>,
}

/// Native Win32 input window
pub struct InputInterface {
    hwnd: Option<HWND>,
    window_data: Arc<Mutex<InputWindowData>>,
}

impl InputInterface {
    /// Create a new InputInterface
    pub fn new<F>(callback: F) -> std::result::Result<Self, Box<dyn std::error::Error>>
    where
        F: Fn(String) + Send + Sync + 'static,
    {
        // Initialize global instances map
        INSTANCES_INIT.call_once(|| {
            unsafe {
                WINDOW_INSTANCES = Some(HashMap::new());
            }
        });

        let window_data = Arc::new(Mutex::new(InputWindowData {
            input_buffer: String::new(),
            callback: Arc::new(callback),
            previous_window: None,
            focus_restore_start: None,
        }));

        Ok(Self {
            hwnd: None,
            window_data,
        })
    }

    /// Get the last focus restoration time in milliseconds
    /// Returns None if no focus restoration has been performed yet
    pub fn last_focus_restore_time_ms(&self) -> Option<f64> {
        let data = self.window_data.lock().unwrap();
        data.focus_restore_start.map(|start| start.elapsed().as_secs_f64() * 1000.0)
    }

    /// Show the input window
    pub async fn show(&mut self) -> std::result::Result<(), Box<dyn std::error::Error>> {
        // Store the currently active window to restore focus later
        unsafe {
            let prev_window = GetForegroundWindow();
            self.window_data.lock().unwrap().previous_window = Some(prev_window);
        }

        // Create the window if it doesn't exist
        if self.hwnd.is_none() {
            self.hwnd = Some(self.create_window()?);
        }

        // Show and position the window
        if let Some(hwnd) = self.hwnd {
            unsafe {
                // Center the window on screen
                let screen_width = GetSystemMetrics(SM_CXSCREEN);
                let screen_height = GetSystemMetrics(SM_CYSCREEN);
                let x = (screen_width - WINDOW_WIDTH) / 2;
                let y = (screen_height - WINDOW_HEIGHT) / 2;

                // Position and show the window
                SetWindowPos(
                    hwnd,
                    HWND_TOPMOST,
                    x,
                    y,
                    WINDOW_WIDTH,
                    WINDOW_HEIGHT,
                    SWP_SHOWWINDOW,
                )?;

                // Auto-focus on show (Requirement 3.6)
                let _ = SetForegroundWindow(hwnd);
                let _ = SetFocus(hwnd);

                // Clear input buffer
                self.window_data.lock().unwrap().input_buffer.clear();
            }
        }

        Ok(())
    }

    /// Hide the input window
    pub async fn hide(&mut self) -> std::result::Result<(), Box<dyn std::error::Error>> {
        if let Some(hwnd) = self.hwnd {
            unsafe {
                // Hide the window
                let _ = ShowWindow(hwnd, SW_HIDE);

                // Start timing focus restoration (Requirement 3.5 - within 10ms)
                let restore_start = Instant::now();
                self.window_data.lock().unwrap().focus_restore_start = Some(restore_start);

                // Restore focus to previous window (Requirement 3.5)
                if let Some(prev_hwnd) = self.window_data.lock().unwrap().previous_window {
                    SetForegroundWindow(prev_hwnd);
                    
                    // Measure focus restoration time
                    let restore_time = restore_start.elapsed();
                    tracing::debug!(
                        "Focus restoration completed in {:.2}ms (target: <10ms)",
                        restore_time.as_secs_f64() * 1000.0
                    );
                    
                    // Log warning if restoration takes too long
                    if restore_time.as_millis() > 10 {
                        tracing::warn!(
                            "Focus restoration took {:.2}ms, exceeding 10ms target",
                            restore_time.as_secs_f64() * 1000.0
                        );
                    }
                }
            }
        }
        Ok(())
    }

    /// Create the Win32 window
    fn create_window(&self) -> std::result::Result<HWND, Box<dyn std::error::Error>> {
        unsafe {
            // Register window class
            let class_name = to_wide_string(WINDOW_CLASS_NAME);
            
            let wc = WNDCLASSEXW {
                cbSize: std::mem::size_of::<WNDCLASSEXW>() as u32,
                style: CS_HREDRAW | CS_VREDRAW,
                lpfnWndProc: Some(Self::window_proc),
                cbClsExtra: 0,
                cbWndExtra: 0,
                hInstance: HINSTANCE(GetModuleHandleW(None)?.0),
                hIcon: HICON::default(),
                hCursor: LoadCursorW(None, IDC_IBEAM)?,
                hbrBackground: CreateSolidBrush(COLORREF(0x2b2b2b)), // Dark theme background
                lpszMenuName: PCWSTR::null(),
                lpszClassName: PCWSTR::from_raw(class_name.as_ptr()),
                hIconSm: HICON::default(),
            };

            RegisterClassExW(&wc);

            // Create the window
            let hwnd = CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW, // Always on top, no taskbar button
                PCWSTR::from_raw(class_name.as_ptr()),
                w!("Nexus Input"),
                WS_POPUP, // Borderless window
                0, 0, // Position (will be set in show())
                WINDOW_WIDTH,
                WINDOW_HEIGHT,
                None, // No parent
                None, // No menu
                HINSTANCE(GetModuleHandleW(None)?.0),
                None,
            )?;

            if hwnd == HWND(std::ptr::null_mut()) {
                return Err("Failed to create window".into());
            }

            // Store window data in global map for access from window proc
            if let Some(ref mut instances) = WINDOW_INSTANCES {
                instances.insert(hwnd.0 as isize, self.window_data.clone());
            }

            Ok(hwnd)
        }
    }

    /// Window procedure for handling messages
    unsafe extern "system" fn window_proc(
        hwnd: HWND,
        msg: u32,
        wparam: WPARAM,
        lparam: LPARAM,
    ) -> LRESULT {
        match msg {
            WM_PAINT => {
                let mut ps = PAINTSTRUCT::default();
                let hdc = BeginPaint(hwnd, &mut ps);
                
                // Set dark theme colors
                SetBkColor(hdc, COLORREF(0x2b2b2b)); // Dark background
                SetTextColor(hdc, COLORREF(0xffffff)); // White text
                
                // Get current input text
                let input_text = if let Some(ref instances) = WINDOW_INSTANCES {
                    if let Some(window_data) = instances.get(&(hwnd.0 as isize)) {
                        window_data.lock().unwrap().input_buffer.clone()
                    } else {
                        String::new()
                    }
                } else {
                    String::new()
                };
                
                // Draw the input interface
                let mut rect = RECT::default();
                GetClientRect(hwnd, &mut rect);
                
                // Fill background
                let brush = CreateSolidBrush(COLORREF(0x2b2b2b));
                FillRect(hdc, &rect, brush);
                DeleteObject(brush);
                
                // Draw border
                let border_brush = CreateSolidBrush(COLORREF(0x404040));
                FrameRect(hdc, &rect, border_brush);
                DeleteObject(border_brush);
                
                // Draw input text with padding
                if !input_text.is_empty() {
                    let mut text_wide = to_wide_string(&input_text);
                    let mut text_rect = rect;
                    text_rect.left += 10; // Left padding
                    text_rect.top += 15;  // Top padding
                    
                    DrawTextW(
                        hdc,
                        &mut text_wide,
                        &mut text_rect,
                        DT_LEFT | DT_VCENTER | DT_SINGLELINE,
                    );
                }
                
                // Draw cursor (simple vertical line)
                let cursor_x = 10 + (input_text.len() as i32 * 8); // Approximate character width
                let cursor_y1 = 10;
                let cursor_y2 = WINDOW_HEIGHT - 10;
                
                let pen = CreatePen(PS_SOLID, 1, COLORREF(0xffffff));
                let old_pen = SelectObject(hdc, pen);
                MoveToEx(hdc, cursor_x, cursor_y1, None);
                LineTo(hdc, cursor_x, cursor_y2);
                SelectObject(hdc, old_pen);
                DeleteObject(pen);
                
                EndPaint(hwnd, &ps);
                LRESULT(0)
            }
            WM_CHAR => {
                let char_code = wparam.0 as u32;
                
                // Get window data
                if let Some(ref instances) = WINDOW_INSTANCES {
                    if let Some(window_data) = instances.get(&(hwnd.0 as isize)) {
                        let mut data = window_data.lock().unwrap();
                        
                        match char_code {
                            13 => {
                                // Enter key - submit command (Requirement 3.4)
                                let input = data.input_buffer.clone();
                                if !input.is_empty() {
                                    (data.callback)(input);
                                }
                                PostMessageW(hwnd, WM_CLOSE, WPARAM(0), LPARAM(0));
                            }
                            27 => {
                                // Escape key - cancel
                                PostMessageW(hwnd, WM_CLOSE, WPARAM(0), LPARAM(0));
                            }
                            8 => {
                                // Backspace - remove last character
                                if !data.input_buffer.is_empty() {
                                    data.input_buffer.pop();
                                    InvalidateRect(hwnd, None, TRUE);
                                }
                            }
                            _ => {
                                // Regular character input with Unicode support (Requirement 3.6)
                                if let Some(ch) = char::from_u32(char_code) {
                                    // Filter out control characters except printable ones
                                    if ch.is_control() && ch != '\t' {
                                        return LRESULT(0);
                                    }
                                    
                                    data.input_buffer.push(ch);
                                    InvalidateRect(hwnd, None, TRUE);
                                }
                            }
                        }
                    }
                }
                LRESULT(0)
            }
            WM_KEYDOWN => {
                let vk_code = wparam.0 as u32;
                match vk_code {
                    27 => { // VK_ESCAPE - cancel
                        PostMessageW(hwnd, WM_CLOSE, WPARAM(0), LPARAM(0));
                    }
                    13 => { // VK_RETURN - submit
                        if let Some(ref instances) = WINDOW_INSTANCES {
                            if let Some(window_data) = instances.get(&(hwnd.0 as isize)) {
                                let data = window_data.lock().unwrap();
                                let input = data.input_buffer.clone();
                                if !input.is_empty() {
                                    (data.callback)(input);
                                }
                            }
                        }
                        PostMessageW(hwnd, WM_CLOSE, WPARAM(0), LPARAM(0));
                    }
                    8 => { // VK_BACK - backspace
                        if let Some(ref instances) = WINDOW_INSTANCES {
                            if let Some(window_data) = instances.get(&(hwnd.0 as isize)) {
                                let mut data = window_data.lock().unwrap();
                                if !data.input_buffer.is_empty() {
                                    data.input_buffer.pop();
                                    InvalidateRect(hwnd, None, TRUE);
                                }
                            }
                        }
                    }
                    _ => {}
                }
                LRESULT(0)
            }
            WM_CLOSE => {
                ShowWindow(hwnd, SW_HIDE);
                
                // Start timing focus restoration (Requirement 3.5 - within 10ms)
                let restore_start = Instant::now();
                
                // Restore focus to previous window
                if let Some(ref instances) = WINDOW_INSTANCES {
                    if let Some(window_data) = instances.get(&(hwnd.0 as isize)) {
                        let mut data = window_data.lock().unwrap();
                        data.focus_restore_start = Some(restore_start);
                        
                        if let Some(prev_hwnd) = data.previous_window {
                            SetForegroundWindow(prev_hwnd);
                            
                            // Measure focus restoration time
                            let restore_time = restore_start.elapsed();
                            
                            // Use println! since we can't use tracing in unsafe extern "system" fn
                            println!(
                                "[INPUT] Focus restoration completed in {:.2}ms (target: <10ms)",
                                restore_time.as_secs_f64() * 1000.0
                            );
                            
                            // Log warning if restoration takes too long
                            if restore_time.as_millis() > 10 {
                                println!(
                                    "[INPUT] WARNING: Focus restoration took {:.2}ms, exceeding 10ms target",
                                    restore_time.as_secs_f64() * 1000.0
                                );
                            }
                        }
                    }
                }
                LRESULT(0)
            }
            WM_DESTROY => {
                // Clean up window data from global map
                if let Some(ref mut instances) = WINDOW_INSTANCES {
                    instances.remove(&(hwnd.0 as isize));
                }
                PostQuitMessage(0);
                LRESULT(0)
            }
            _ => DefWindowProcW(hwnd, msg, wparam, lparam),
        }
    }
}

impl Drop for InputInterface {
    fn drop(&mut self) {
        if let Some(hwnd) = self.hwnd {
            unsafe {
                // Clean up window data from global map
                if let Some(ref mut instances) = WINDOW_INSTANCES {
                    instances.remove(&(hwnd.0 as isize));
                }
                DestroyWindow(hwnd);
            }
        }
    }
}

/// Convert a Rust string to a wide string for Windows APIs
fn to_wide_string(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}
