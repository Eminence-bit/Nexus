"""
Plugin system for personal assistant features.

This package contains plugins for email automation, file organization,
IDE automation, and other personal assistant capabilities.
"""

from .email import EmailPlugin
from .files import FilePlugin
from .ide import IDEPlugin

__all__ = ["EmailPlugin", "FilePlugin", "IDEPlugin"]
