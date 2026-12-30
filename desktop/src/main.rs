#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]
use std::{fs, path::PathBuf, sync::Mutex};
use tauri::{WebviewWindow,WebviewWindowBuilder};
use windows::Win32::Foundation::HWND;

fn directory() -> PathBuf {
    PathBuf::from(std::env::var_os("OPV_BRIDGE").expect("Start OrbPriceVision.exe"))
}

#[tauri::command]
fn snapshot() -> Result<serde_json::Value, String> {
    let data = fs::read(directory().join("status.json")).map_err(|e| e.to_string())?;
    serde_json::from_slice(&data).map_err(|e| e.to_string())
}

#[tauri::command]
fn action(name: String) -> Result<(), String> {
    static SEQ: Mutex<u64> = Mutex::new(0);
    match name.as_str() {
        "army" | "temple" | "market" | "home" | "connect" | "refresh" | "settings" | "diagnostics" | "maps"
        | "modules" | "labels" | "theme" | "welcome" | "appraisal" | "deals" | "hotkeys"
        | "pause" | "clipboard" | "trade" | "exchange" | "compact" | "expand" | "tray"
        | "commands" | "version" | "panels" | "nextmap" => {
            let path = directory();
            let mut seq = SEQ.lock().map_err(|_| "Queue unavailable")?;
            *seq += 1;
            let temp = path.join("pending");
            fs::write(&temp,name).and_then(|_|fs::rename(temp,path.join(format!("{:016}.cmd",*seq)))).map_err(|e|e.to_string())
        }
        _ => Err("Invalid action".into()),
    }
}

#[tauri::command]
fn ready(window: WebviewWindow) -> tauri::Result<()> {
    window.show()?;
    fs::write(directory().join("ready"), (window.hwnd()?.0 as usize).to_string())?;
    Ok(())
}

fn main() {
    let Some(parent) = std::env::var("OPV_PARENT").ok().and_then(|s|s.parse::<usize>().ok()) else {return};
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![snapshot,action,ready])
        .setup(move |app| {
            let cfg=&app.config().app.windows[0];
            WebviewWindowBuilder::from_config(app,cfg)?
                .parent_raw(HWND(parent as _)).build()?;
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                while directory().join("status.json").exists()
                    && unsafe { windows::Win32::UI::WindowsAndMessaging::IsWindow(Some(HWND(parent as _))) }.as_bool() {
                    std::thread::sleep(std::time::Duration::from_millis(300));
                }
                handle.exit(0);
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("desktop runtime");
}
