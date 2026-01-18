"""
Example usage of Nexus Core Python bindings

This script demonstrates how to use the Rust-based daemon from Python.
"""

import sys
import time

try:
    # Import directly from the installed module
    import nexus_core
    from nexus_core import (
        AssistantDaemon,
        SystemContext,
        CommandResult,
        DaemonMetrics,
    )
    print(f"✓ Successfully imported nexus_core v{nexus_core.__version__}")
except ImportError as e:
    print(f"✗ Failed to import nexus_core: {e}")
    print("\nTo build and install:")
    print("  cd rust_core")
    print("  maturin build --release")
    print("  pip install target/wheels/nexus_core-*.whl")
    sys.exit(1)


def main():
    print("\n=== Nexus Core Python Bindings Demo ===\n")

    # Create daemon instance
    print("1. Creating daemon instance...")
    daemon = AssistantDaemon("config.toml")
    print("   ✓ Daemon created")

    # Start daemon
    print("\n2. Starting daemon...")
    daemon.start()
    print(f"   ✓ Daemon started (running: {daemon.is_running()})")

    # Get metrics
    print("\n3. Getting metrics...")
    metrics = daemon.get_metrics()
    print(f"   Uptime: {metrics.uptime_seconds}s")
    print(f"   Memory: {metrics.memory_usage_bytes} bytes")
    print(f"   CPU: {metrics.cpu_usage_percent}%")
    print(f"   Commands: {metrics.commands_processed}")

    # Create sample context
    print("\n4. Creating system context...")
    context = SystemContext(
        active_window="Visual Studio Code",
        process_name="Code.exe",
        clipboard="Hello, World!",
        working_dir="C:\\Users\\user\\projects",
    )
    print(f"   Active window: {context.active_window}")
    print(f"   Process: {context.process_name}")
    print(f"   Clipboard: {context.clipboard}")
    print(f"   Working dir: {context.working_dir}")

    # Create sample result
    print("\n5. Creating command result...")
    result = CommandResult(
        success=True,
        message="Command executed successfully",
        execution_time_us=1500,
    )
    print(f"   Success: {result.success}")
    print(f"   Message: {result.message}")
    print(f"   Execution time: {result.execution_time_us}μs")

    # Stop daemon
    print("\n6. Stopping daemon...")
    daemon.stop()
    print(f"   ✓ Daemon stopped (running: {daemon.is_running()})")

    print("\n=== Demo Complete ===\n")


if __name__ == "__main__":
    main()
