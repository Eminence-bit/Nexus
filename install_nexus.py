#!/usr/bin/env python3
"""
Nexus Installation Script
=========================

This script installs Nexus v0.1.0 for production use.

Usage:
    python install_nexus.py

Requirements:
    - Python 3.8+
    - Windows 10/11
    - Internet connection (for dependencies)
"""

import sys
import subprocess
import os
from pathlib import Path

def print_banner():
    """Print installation banner"""
    print("=" * 60)
    print("🚀 NEXUS INSTALLATION")
    print("   Version: 0.1.0 (Production)")
    print("   Installing for production use...")
    print("=" * 60)

def check_requirements():
    """Check if all requirements are met"""
    print("\n🔍 CHECKING REQUIREMENTS")
    print("-" * 40)
    
    # Check Python version
    if sys.version_info < (3, 8):
        print("❌ Python 3.8+ required")
        return False
    print(f"✅ Python {sys.version_info.major}.{sys.version_info.minor}")
    
    # Check Windows
    if os.name != 'nt':
        print("❌ Windows required")
        return False
    print("✅ Windows detected")
    
    return True

def install_from_wheel():
    """Install from pre-built wheel"""
    print("\n📦 INSTALLING FROM WHEEL")
    print("-" * 40)
    
    wheel_path = Path("rust_core/target/wheels/nexus_core-0.1.0-cp38-abi3-win_amd64.whl")
    
    if not wheel_path.exists():
        print("❌ Pre-built wheel not found")
        print("   Please build first: cd rust_core && maturin build --release")
        return False
    
    print("1. Installing nexus_core wheel...")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", str(wheel_path), "--force-reinstall"],
            capture_output=True,
            text=True
        )
        if result.returncode != 0:
            print(f"❌ Installation failed: {result.stderr}")
            return False
        print("✅ nexus_core installed successfully")
    except Exception as e:
        print(f"❌ Installation error: {e}")
        return False
    
    return True

def install_python_dependencies():
    """Install Python dependencies"""
    print("\n📦 INSTALLING PYTHON DEPENDENCIES")
    print("-" * 40)
    
    # Optional dependencies for LLM providers
    optional_deps = [
        ("openai", "OpenAI integration"),
        ("anthropic", "Anthropic integration"), 
        ("requests", "HTTP requests for local models")
    ]
    
    for dep, desc in optional_deps:
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", dep],
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                print(f"✅ {dep} installed ({desc})")
            else:
                print(f"⚠️  {dep} installation failed - {desc} will not be available")
        except Exception as e:
            print(f"⚠️  {dep} installation error: {e}")
    
    return True

def run_installation_test():
    """Run basic installation test"""
    print("\n🧪 RUNNING INSTALLATION TEST")
    print("-" * 40)
    
    # Test Rust core import
    print("1. Testing nexus_core import...")
    try:
        import nexus_core
        print("✅ nexus_core import successful")
    except ImportError as e:
        print(f"❌ nexus_core import failed: {e}")
        return False
    
    # Test Python orchestrator import
    print("2. Testing orchestrator import...")
    try:
        from orchestrator.router import CommandRouter
        from orchestrator.workflows import WorkflowManager
        from orchestrator.llm import LLMManager
        print("✅ Orchestrator import successful")
    except ImportError as e:
        print(f"❌ Orchestrator import failed: {e}")
        return False
    
    # Test basic functionality
    print("3. Testing basic functionality...")
    try:
        daemon = nexus_core.AssistantDaemon("config.toml")
        daemon.start()
        metrics = daemon.get_metrics()
        daemon.stop()
        print(f"✅ Basic functionality test passed (Memory: {metrics.memory_usage_bytes // 1024 // 1024}MB)")
    except Exception as e:
        print(f"❌ Basic functionality test failed: {e}")
        return False
    
    return True

def create_shortcuts():
    """Create convenient shortcuts"""
    print("\n🔗 CREATING SHORTCUTS")
    print("-" * 40)
    
    # Create demo shortcut
    demo_script = Path("nexus_demo.py")
    if demo_script.exists():
        print("✅ Demo available: python nexus_demo.py")
    
    # Create config shortcut
    config_file = Path("config.toml")
    if config_file.exists():
        print("✅ Configuration: edit config.toml")
    
    return True

def show_next_steps():
    """Show next steps for the user"""
    print("\n📋 NEXT STEPS")
    print("-" * 40)
    
    steps = [
        "1. Run demo: python nexus_demo.py",
        "2. Configure LLM provider in config.toml:",
        "   - OpenAI: Add your API key for gpt-4",
        "   - Anthropic: Add your API key for claude-3",
        "   - Local: Install Ollama and configure endpoint",
        "3. Start using Nexus with Ctrl+Alt+Space hotkey",
        "4. Check documentation for advanced features"
    ]
    
    for step in steps:
        print(f"   {step}")
    
    print("\n💡 Configuration Examples:")
    print("   OpenAI: https://platform.openai.com/api-keys")
    print("   Anthropic: https://console.anthropic.com/")
    print("   Ollama: https://ollama.ai/")

def main():
    """Main installation function"""
    print_banner()
    
    try:
        # Check requirements
        if not check_requirements():
            print("\n❌ Requirements check failed")
            return 1
        
        # Install from wheel
        if not install_from_wheel():
            print("\n❌ Wheel installation failed")
            return 1
        
        # Install Python dependencies
        if not install_python_dependencies():
            print("\n❌ Python dependencies installation failed")
            return 1
        
        # Run installation test
        if not run_installation_test():
            print("\n❌ Installation test failed")
            return 1
        
        # Create shortcuts
        if not create_shortcuts():
            print("\n❌ Shortcut creation failed")
            return 1
        
        # Show next steps
        show_next_steps()
        
        print("\n" + "=" * 60)
        print("🎉 NEXUS v0.1.0 INSTALLED SUCCESSFULLY!")
        print("   Ready for production use")
        print("   Configure your LLM provider and start automating!")
        print("=" * 60)
        
        return 0
        
    except KeyboardInterrupt:
        print("\n❌ Installation cancelled by user")
        return 1
    except Exception as e:
        print(f"\n❌ Installation failed: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())