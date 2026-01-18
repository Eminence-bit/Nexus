"""
Nexus Core - High-Performance Personal Assistant

This package provides Python bindings for the Rust-based Nexus daemon core,
optimized for minimal resource usage and maximum performance on Windows.
"""

from .nexus_core import (
    AssistantDaemon,
    SystemContext,
    CommandResult,
    DaemonMetrics,
    ZeroCopyBuffer,
    ZeroCopyContext,
    EnhancedSystemContext,
    FFIMetrics,
    FFIBenchmark,
    __version__,
)

__all__ = [
    "AssistantDaemon",
    "SystemContext", 
    "CommandResult",
    "DaemonMetrics",
    "ZeroCopyBuffer",
    "ZeroCopyContext",
    "EnhancedSystemContext",
    "FFIMetrics",
    "FFIBenchmark",
    "__version__",
]