fn main() {
    // PyO3 build script
    // This ensures proper linking with Python interpreter
    
    // Set rerun triggers for build script
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=Cargo.toml");
    
    // PyO3 automatically handles Python linking via its build script
    // No additional configuration needed for basic setup
    
    // For Windows-specific optimizations
    #[cfg(target_os = "windows")]
    {
        // Enable Windows subsystem for GUI (no console window)
        // Uncomment if building a GUI-only application
        // println!("cargo:rustc-link-arg=/SUBSYSTEM:WINDOWS");
        
        // Set optimization flags for release builds
        if std::env::var("PROFILE").unwrap_or_default() == "release" {
            println!("cargo:rustc-link-arg=/OPT:REF");
            println!("cargo:rustc-link-arg=/OPT:ICF");
        }
    }
}
