#![forbid(unsafe_code)]
use std::{
    io::{self, Read},
    process::ExitCode,
};
fn stdin() -> Result<String, String> {
    let mut bytes = vec![];
    io::stdin()
        .lock()
        .take(128_004)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    Ok(String::from_utf8_lossy(&bytes)
        .chars()
        .take(32001)
        .collect())
}
fn main() -> ExitCode {
    let args = std::env::args_os()
        .skip(1)
        .map(|a| a.into_string())
        .collect::<Result<Vec<_>, _>>();
    match args
        .map_err(|_| "vea-rs: UTF-8 arguments required".to_string())
        .and_then(|args| vea_discovery::run(&args, stdin))
    {
        Ok(s) => {
            println!("{s}");
            ExitCode::SUCCESS
        }
        Err(s) => {
            eprintln!("{s}");
            ExitCode::from(2)
        }
    }
}
