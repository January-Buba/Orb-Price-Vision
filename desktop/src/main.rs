#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]
use std::{fs, path::PathBuf};
use tauri::{WebviewWindow};

fn directory() -> PathBuf {
    PathBuf::from(std::env::var_os("OPV_BRIDGE").expect("Start OrbPriceVision.exe"))
}

#[tauri::command]
fn snapshot() -> Result<serde_json::Value, String> {
    let path = directory();
    let data = fs::read(path.join("status.json")).map_err(|e| e.to_string())?;
    serde_json::from_slice(&data).map_err(|e| e.to_string())
}

#[tauri::command]
fn action(name: String) -> Result<(), String> {
    match name.as_str() {
        "army" | "temple" | "market" | "classic" | "refresh" | "settings" | "diagnostics" | "maps" => {
            let path = directory();
            let temp = path.join("pending");
            fs::write(&temp, name).and_then(|_|fs::rename(temp, path.join("command"))).map_err(|e| e.to_string())
        }
        _ => Err("Invalid action".into()),
    }
}

#[tauri::command]
fn compact(window: WebviewWindow, enabled: bool) -> tauri::Result<()> {
    let size = if enabled { (460., 164.) } else { (1050., 700.) };
    window.set_min_size(Some(tauri::LogicalSize::new(if enabled {420.} else {850.}, if enabled {155.} else {590.})))?;
    window.set_always_on_top(enabled)?;
    window.set_size(tauri::LogicalSize::new(size.0,size.1))?;
    window.show()?;
    fs::write(directory().join("ready"), b"1")?;
    Ok(())
}

fn main() {
    if std::env::var_os("OPV_BRIDGE").is_none() { return; }
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![snapshot,action,compact])
        .setup(|app| {
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                while directory().join("status.json").exists() {
                    std::thread::sleep(std::time::Duration::from_secs(2));
                }
                handle.exit(0);
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("desktop runtime");
}
