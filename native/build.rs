//! Generate data at build time only. Neither the CLI nor the library spawns Python.
use std::{env, process::Command};

fn main() {
    for path in ["build.rs", "catalogue.py", "source-pins.json"] {
        println!("cargo:rerun-if-changed={path}");
    }
    println!("cargo:rerun-if-env-changed=VEA_BUILD_PYTHON");
    let python = env::var_os("VEA_BUILD_PYTHON").unwrap_or_else(|| "python3.12".into());
    let status = Command::new(python)
        .args(["-I", "-B", "catalogue.py"])
        .arg(env::var_os("OUT_DIR").unwrap())
        .env("COLUMNS", "80")
        .status()
        .expect("Install CPython 3.12 or set VEA_BUILD_PYTHON to its executable");
    assert!(status.success(), "VEA catalogue generation failed");
}
