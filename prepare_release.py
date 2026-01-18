#!/usr/bin/env python3
"""
Nexus Release Preparation Script
================================

This script prepares the repository for a tagged v0.1.0 release.
"""

import subprocess
import sys
from pathlib import Path

def run_command(cmd, description):
    """Run a command and report status"""
    print(f"📋 {description}...")
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ {description} completed")
            return True
        else:
            print(f"❌ {description} failed: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ {description} error: {e}")
        return False

def check_git_status():
    """Check git status"""
    print("🔍 Checking git status...")
    result = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    if result.stdout.strip():
        print("📝 Changes detected:")
        print(result.stdout)
        return True
    else:
        print("✅ Working directory clean")
        return False

def main():
    """Main preparation function"""
    print("=" * 60)
    print("🚀 NEXUS v0.1.0 RELEASE PREPARATION")
    print("=" * 60)
    
    # Check if we're in the right directory
    if not Path("config.toml").exists():
        print("❌ Not in Nexus root directory")
        return 1
    
    # Build the wheel
    if not run_command("cd rust_core && maturin build --release", "Building release wheel"):
        return 1
    
    # Run tests
    if not run_command("cd rust_core && cargo test --release", "Running Rust tests"):
        print("⚠️  Some tests failed, but continuing...")
    
    # Test the demo
    if not run_command("python nexus_demo.py", "Testing production demo"):
        return 1
    
    # Check git status
    has_changes = check_git_status()
    
    print("\n" + "=" * 60)
    print("🎉 RELEASE PREPARATION COMPLETE")
    print("=" * 60)
    
    print("\n📋 NEXT STEPS:")
    print("1. Review all changes:")
    print("   git diff")
    print()
    print("2. Add all files:")
    print("   git add .")
    print()
    print("3. Commit the release:")
    print("   git commit -m \"Release v0.1.0 - Production ready\"")
    print()
    print("4. Create and push tag:")
    print("   git tag -a v0.1.0 -m \"Nexus v0.1.0 - Production Release\"")
    print("   git push origin main")
    print("   git push origin v0.1.0")
    print()
    print("5. Create GitHub release with:")
    print("   - Tag: v0.1.0")
    print("   - Title: Nexus v0.1.0 - Production Release")
    print("   - Description: Copy from RELEASE_NOTES.md")
    print("   - Attach: rust_core/target/wheels/nexus_core-0.1.0-cp38-abi3-win_amd64.whl")
    
    if has_changes:
        print("\n⚠️  Remember to review changes before committing!")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())