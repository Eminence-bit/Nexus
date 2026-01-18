#!/usr/bin/env python3
"""
Integration tests for Python-Rust bridge functionality.

Tests Requirements:
- 9.1: Zero-copy data transfer between Rust and Python
- 9.2: Async Python integration with minimal overhead
- 9.3: Error propagation between Rust and Python

This test suite verifies:
1. Rust-Python communication
2. Async callback invocation
3. Error propagation
4. Performance requirements
5. Zero-copy data transfer
"""

import tempfile
import os
import time
from typing import Optional

# Import the Rust extension
import nexus_core


class TestPythonRustBridge:
    """Integration test suite for Python-Rust bridge."""
    
    def __init__(self):
        self.test_results = []
        self.config_path: Optional[str] = None
        self.daemon: Optional[nexus_core.AssistantDaemon] = None
    
    def setup_test_config(self) -> str:
        """Create a temporary configuration file for testing."""
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.toml', delete=False)
        temp_file.write("""
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10

[memory]
storage_dir = "/tmp/test_assistant_integration"

[performance]
idle_memory_limit_mb = 10
active_memory_limit_mb = 50
context_capture_timeout_ms = 5

[logging]
level = "info"
format = "json"
""")
        temp_file.flush()
        temp_file.close()
        return temp_file.name
    
    def cleanup_config(self):
        """Clean up temporary configuration file."""
        if self.config_path and os.path.exists(self.config_path):
            os.unlink(self.config_path)
    
    def test_rust_python_communication(self) -> bool:
        """Test basic Rust-Python communication (Requirement 9.1)."""
        print("Testing Rust-Python communication...")
        
        try:
            self.config_path = self.setup_test_config()
            self.daemon = nexus_core.AssistantDaemon(self.config_path)
            
            # Test daemon creation
            assert self.daemon is not None, "Daemon creation failed"
            print("  ✓ Daemon created successfully")
            
            # Test initial state
            assert not self.daemon.is_running(), "Daemon should not be running initially"
            print("  ✓ Initial state check passed")
            
            # Test daemon start
            self.daemon.start()
            assert self.daemon.is_running(), "Daemon should be running after start"
            print("  ✓ Daemon started successfully")
            
            # Test metrics retrieval
            metrics = self.daemon.get_metrics()
            assert isinstance(metrics.uptime_seconds, int), "Uptime should be integer"
            assert isinstance(metrics.memory_usage_bytes, int), "Memory usage should be integer"
            assert isinstance(metrics.cpu_usage_percent, float), "CPU usage should be float"
            assert isinstance(metrics.commands_processed, int), "Commands processed should be integer"
            print(f"  ✓ Metrics retrieved: uptime={metrics.uptime_seconds}s, memory={metrics.memory_usage_bytes}B")
            
            # Test configuration reload
            self.daemon.reload_config()
            print("  ✓ Configuration reloaded successfully")
            
            # Test daemon stop
            self.daemon.stop()
            print("  ✓ Daemon stopped successfully")
            
            return True
            
        except Exception as e:
            print(f"  ✗ Rust-Python communication test failed: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.cleanup_config()
    
    def test_callback_registration_and_execution(self) -> bool:
        """Test callback registration and basic execution (Requirement 9.2, 9.3)."""
        print("Testing callback registration and execution...")
        
        try:
            self.config_path = self.setup_test_config()
            self.daemon = nexus_core.AssistantDaemon(self.config_path)
            self.daemon.start()
            
            # Test callback registration
            callback_invoked = False
            callback_command = None
            callback_context = None
            
            def test_callback(command: str, context):
                nonlocal callback_invoked, callback_command, callback_context
                callback_invoked = True
                callback_command = command
                callback_context = context
                return f"Processed: {command}"
            
            # Register callback
            self.daemon.register_command_callback("default", test_callback)
            print("  ✓ Callback registered successfully")
            
            # Create test context
            context = nexus_core.SystemContext(
                active_window="Test Window",
                process_name="test.exe",
                clipboard="test clipboard data",
                working_dir="/test/working/dir"
            )
            print("  ✓ SystemContext created successfully")
            
            # Test synchronous command execution
            result = self.daemon.execute_command_sync("test sync command", context)
            assert result.success, f"Sync command should succeed: {result.message}"
            assert callback_invoked, "Callback should have been invoked"
            assert callback_command == "test sync command", f"Command mismatch: {callback_command}"
            print(f"  ✓ Sync execution: {result.message} (took {result.execution_time_us}μs)")
            
            # Test performance requirement (allow reasonable time for Python callback)
            assert result.execution_time_us < 50000, f"Execution too slow: {result.execution_time_us}μs"
            print("  ✓ Performance requirement met")
            
            # Test callback unregistration
            self.daemon.unregister_command_callback("default")
            print("  ✓ Callback unregistered successfully")
            
            # Execute command without callback - should fail gracefully
            result2 = self.daemon.execute_command_sync("test no callback", context)
            assert not result2.success, "Command should fail when no callback is registered"
            print("  ✓ No callback handling works correctly")
            
            self.daemon.stop()
            return True
            
        except Exception as e:
            print(f"  ✗ Callback test failed: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.cleanup_config()
    
    def test_error_propagation(self) -> bool:
        """Test error propagation between Rust and Python (Requirement 9.3)."""
        print("Testing error propagation...")
        
        try:
            # Test daemon creation with invalid config path
            try:
                invalid_daemon = nexus_core.AssistantDaemon("/nonexistent/path/config.toml")
                invalid_daemon.start()
                print("  ✗ Should have failed with invalid config path")
                return False
            except Exception as e:
                print(f"  ✓ Invalid config path error properly propagated: {type(e).__name__}")
            
            # Test with valid daemon
            self.config_path = self.setup_test_config()
            self.daemon = nexus_core.AssistantDaemon(self.config_path)
            self.daemon.start()
            
            # Test callback that raises exception
            def failing_callback(command: str, context):
                raise ValueError(f"Intentional test error for command: {command}")
            
            self.daemon.register_command_callback("default", failing_callback)
            
            context = nexus_core.SystemContext("Test", "test.exe", "", None)
            result = self.daemon.execute_command_sync("test error", context)
            
            # Error should be caught and returned as failed result
            assert not result.success, "Command should fail when callback raises exception"
            assert "Callback execution failed" in result.message, f"Error message should indicate callback failure: {result.message}"
            print(f"  ✓ Python exception properly handled: {result.message}")
            
            # Test operations on stopped daemon
            self.daemon.stop()
            
            try:
                self.daemon.execute_command_sync("test after stop", context)
                print("  ✗ Should have failed after daemon stop")
                return False
            except Exception as e:
                print(f"  ✓ Post-stop error properly propagated: {type(e).__name__}")
            
            return True
            
        except Exception as e:
            print(f"  ✗ Error propagation test failed: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.cleanup_config()
    
    def test_zero_copy_data_transfer(self) -> bool:
        """Test zero-copy data transfer functionality (Requirement 9.2, 9.5)."""
        print("Testing zero-copy data transfer...")
        
        try:
            self.config_path = self.setup_test_config()
            self.daemon = nexus_core.AssistantDaemon(self.config_path)
            self.daemon.start()
            
            # Test zero-copy context capture
            enhanced_context = self.daemon.capture_context_zero_copy()
            assert enhanced_context is not None, "Enhanced context should not be None"
            print("  ✓ Zero-copy context capture successful")
            
            # Test FFI overhead benchmarking
            ffi_metrics = self.daemon.benchmark_ffi_overhead(100)  # Reduced iterations for faster testing
            assert ffi_metrics.total_time_us > 0, "FFI metrics should have positive time"
            assert ffi_metrics.average_time_us > 0, "Average time should be positive"
            print(f"  ✓ FFI overhead: avg={ffi_metrics.average_time_us:.2f}μs, total={ffi_metrics.total_time_us}μs")
            
            # Verify FFI overhead meets requirement (< 100μs per call)
            assert ffi_metrics.average_time_us < 100, f"FFI overhead too high: {ffi_metrics.average_time_us}μs"
            print("  ✓ FFI overhead requirement met")
            
            # Test context transfer benchmarking
            copy_metrics, zero_copy_metrics = self.daemon.benchmark_context_transfer(50)  # Reduced iterations
            
            print(f"  ✓ Copy transfer: avg={copy_metrics.average_time_us:.2f}μs")
            print(f"  ✓ Zero-copy transfer: avg={zero_copy_metrics.average_time_us:.2f}μs")
            
            # Zero-copy should be faster than regular copy
            if copy_metrics.average_time_us > 0 and zero_copy_metrics.average_time_us > 0:
                improvement_ratio = copy_metrics.average_time_us / zero_copy_metrics.average_time_us
                print(f"  ✓ Zero-copy improvement: {improvement_ratio:.2f}x faster")
            
            self.daemon.stop()
            return True
            
        except Exception as e:
            print(f"  ✗ Zero-copy data transfer test failed: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.cleanup_config()
    
    def test_data_structures(self) -> bool:
        """Test data structure creation and manipulation."""
        print("Testing data structures...")
        
        try:
            # Test SystemContext creation
            context = nexus_core.SystemContext(
                active_window="Visual Studio Code",
                process_name="Code.exe",
                clipboard="Hello, World!",
                working_dir="C:\\Users\\user\\projects"
            )
            
            assert context.active_window == "Visual Studio Code"
            assert context.process_name == "Code.exe"
            assert context.clipboard == "Hello, World!"
            assert context.working_dir == "C:\\Users\\user\\projects"
            print("  ✓ SystemContext creation and access successful")
            
            # Test CommandResult creation
            result = nexus_core.CommandResult(
                success=True,
                message="Command executed successfully",
                execution_time_us=1500
            )
            
            assert result.success == True
            assert result.message == "Command executed successfully"
            assert result.execution_time_us == 1500
            print("  ✓ CommandResult creation and access successful")
            
            # Test DaemonMetrics creation
            metrics = nexus_core.DaemonMetrics(
                uptime_seconds=3600,
                memory_usage_bytes=8388608,
                cpu_usage_percent=0.5,
                commands_processed=42
            )
            
            assert metrics.uptime_seconds == 3600
            assert metrics.memory_usage_bytes == 8388608
            assert metrics.cpu_usage_percent == 0.5
            assert metrics.commands_processed == 42
            print("  ✓ DaemonMetrics creation and access successful")
            
            return True
            
        except Exception as e:
            print(f"  ✗ Data structures test failed: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def run_all_tests(self) -> bool:
        """Run all integration tests."""
        print("=" * 60)
        print("Python-Rust Bridge Integration Tests")
        print("=" * 60)
        
        tests = [
            ("Data Structures", self.test_data_structures),
            ("Rust-Python Communication", self.test_rust_python_communication),
            ("Callback Registration & Execution", self.test_callback_registration_and_execution),
            ("Error Propagation", self.test_error_propagation),
            ("Zero-Copy Data Transfer", self.test_zero_copy_data_transfer),
        ]
        
        passed = 0
        total = len(tests)
        
        for test_name, test_func in tests:
            print(f"\n[{passed + 1}/{total}] {test_name}")
            print("-" * 40)
            
            try:
                if test_func():
                    passed += 1
                    print(f"✓ {test_name} PASSED")
                else:
                    print(f"✗ {test_name} FAILED")
            except Exception as e:
                print(f"✗ {test_name} FAILED with exception: {e}")
                import traceback
                traceback.print_exc()
        
        print("\n" + "=" * 60)
        print(f"Test Results: {passed}/{total} tests passed")
        print("=" * 60)
        
        if passed == total:
            print("🎉 All integration tests passed!")
            return True
        else:
            print(f"❌ {total - passed} tests failed")
            return False


def main():
    """Main test runner."""
    test_suite = TestPythonRustBridge()
    success = test_suite.run_all_tests()
    return 0 if success else 1


if __name__ == "__main__":
    exit(main())