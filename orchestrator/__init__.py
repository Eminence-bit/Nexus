"""
Nexus Orchestrator - Python-based command routing and workflow management.

This package provides the high-level decision logic and AI integration
for the Nexus personal assistant.
"""

__version__ = "0.1.0"

from .router import CommandRouter
from .workflows import WorkflowManager, WorkflowDAGBuilder, WorkflowValidationError

__all__ = ["CommandRouter", "WorkflowManager", "WorkflowDAGBuilder", "WorkflowValidationError"]
