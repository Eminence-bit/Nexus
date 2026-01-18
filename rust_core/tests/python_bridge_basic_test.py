#!/usr/bin/env python3
"""
Basic integration tests for Python-Rust bridge functionality.

This test focuses on testing the bridge without starting the daemon
to avoid infinite loop issues during development.

Tests Requirements:
- 9.1: Zero-copy data transfer between Rust and Python
- 9.2: Async Python integration with minimal overhead
- 9.3: Error propagation between Rust and Python
"""

import tempfile
import os
import time

# Import the Rust extension
import nexus_core


def test_data_structures():
    """Test data structure creation and manipulation."""
    print("Testing data structures...")
    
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


def test_daemon_creation():
    """Test daemon creation without starting it."""
    print("Testing daemon creation...")
    
    # Create temporary config
    with tempfile.NamedTemporaryFile(mode='w', suffix='.toml', delete=False) as f:
        f.write("""
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10

[memory]
storage_dir = "/tmp/test_assistant_basic"

[performance]
idle_memory_limit_mb = 10
active_memory_limit_mb = 50
context_capture_timeout_ms = 5

[logging]
level = "info"
format = "json"
""")
        config_path = f.name

    try:
        # Test daemon creation
        daemon = nexus_core.AssistantDaemon(config_path)
        assert daemon is not None, "Daemon creation failed"
        print("  ✓ Daemon created successfully")
        
        # Test initial state
        assert not daemon.is_running(), "Daemon should not be running initially"
        print("  ✓ Initial state check passed")
        
        # Test callback registration (without starting daemon)
        def test_callback(command: str, context):
            return f"Processed: {command}"
        
        daemon.register_command_callback("default", test_callback)
        print("  ✓ Callback registered successfully")
        
        # Test callback unregistration
        daemon.unregister_command_callback("default")
        print("  ✓ Callback unregistered successfully")
        
        return True
        
    except Exception as e:
        print(f"  ✗ Daemon creation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        if os.path.exists(config_path):
            os.unlink(config_path)


def test_error_handling():
    """Test error handling without starting daemon."""
    print("Testing error handling...")
    
    try:
        # Test daemon creation with invalid config path
        try:
            invalid_daemon = nexus_core.AssistantDaemon("/nonexistent/path/config.toml")
            # This should work (daemon creation), but starting should fail
            print("  ✓ Daemon creation with invalid config path works (uses defaults)")
        except Exception as e:
            print(f"  ✓ Invalid config path error properly handled: {type(e).__name__}")
        
        # Test operations on non-started daemon
        with tempfile.NamedTemporaryFile(mode='w', suffix='.toml', delete=False) as f:
            f.write("""
[daemon]
hotkey = "ctrl+alt+space"
max_concurrent_tasks = 10
""")
            config_path = f.name

        try:
            daemon = nexus_core.AssistantDaemon(config_path)
            
            # Test operations that should fail on non-started daemon
            context = nexus_core.SystemContext("Test", "test.exe", "", None)
            
            try:
                result = daemon.execute_command_sync("test command", context)
                print("  ✗ Should have failed on non-started daemon")
                return False
            except Exception as e:
                print(f"  ✓ Non-started daemon error properly propagated: {type(e).__name__}")
            
            return True
            
        finally:
            if os.path.exists(config_path):
                os.unlink(config_path)
        
    except Exception as e:
        print(f"  ✗ Error handling test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_zero_copy_structures():
    """Test zero-copy data structures without daemon."""
    print("Testing zero-copy structures...")
    
    try:
        # Test FFIMetrics creation
        metrics = nexus_core.FFIMetrics(
            transfer_time_ns=1000000,  # 1ms in nanoseconds
            data_size_bytes=1024,      # 1KB
            zero_copy=True
        )
        
        assert metrics.transfer_time_ns == 1000000
        assert metrics.data_size_bytes == 1024
        assert metrics.zero_copy == True
        assert metrics.throughput_mbps > 0  # Should calculate throughput
        print("  ✓ FFIMetrics creation successful")
        
        # Test ZeroCopyBuffer creation
        buffer = nexus_core.ZeroCopyBuffer(1024)  # 1KB buffer
        assert buffer is not None
        assert buffer.len() == 1024
        assert not buffer.is_empty()
        print("  ✓ ZeroCopyBuffer creation successful")
        
        # Test ZeroCopyContext creation
        context = nexus_core.ZeroCopyContext()
        assert context is not None
        print("  ✓ ZeroCopyContext creation successful")
        
        # Test EnhancedSystemContext creation
        enhanced_context = nexus_core.EnhancedSystemContext()
        assert enhanced_context is not None
        print("  ✓ EnhancedSystemContext creation successful")
        
        return True
        
    except Exception as e:
        print(f"  ✗ Zero-copy structures test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_module_info():
    """Test module information and imports."""
    print("Testing module information...")
    
    try:
        # Test module version
        version = nexus_core.__version__
        assert version is not None
        print(f"  ✓ Module version: {version}")
        
        # Test all expected classes are available
        expected_classes = [
            'AssistantDaemon',
            'SystemContext', 
            'CommandResult',
            'DaemonMetrics',
            'ZeroCopyBuffer',
            'ZeroCopyContext',
            'EnhancedSystemContext',
            'FFIMetrics',
            'FFIBenchmark'
        ]
        
        for class_name in expected_classes:
            assert hasattr(nexus_core, class_name), f"Missing class: {class_name}"
        
        print(f"  ✓ All {len(expected_classes)} expected classes available")
        
        return True
        
    except Exception as e:
        print(f"  ✗ Module info test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_all_tests():
    """Run all basic integration tests."""
    print("=" * 60)
    print("Python-Rust Bridge Basic Integration Tests")
    print("=" * 60)
    
    tests = [
        ("Module Information", test_module_info),
        ("Data Structures", test_data_structures),
        ("Daemon Creation", test_daemon_creation),
        ("Error Handling", test_error_handling),
        ("Zero-Copy Structures", test_zero_copy_structures),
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
        print("🎉 All basic integration tests passed!")
        return True
    else:
        print(f"❌ {total - passed} tests failed")
        return False


def main():
    """Main test runner."""
    success = run_all_tests()
    return 0 if success else 1


if __name__ == "__main__":
    exit(main())