#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod autoit;
mod farm;
mod landmarks;
mod screen;
mod sight;

// Resolve OCR availability without touching the screen or starting a session.
#[tauri::command]
async fn prepare_reader() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| {
        use windows::Win32::System::WinRT::{RoInitialize, RoUninitialize, RO_INIT_MULTITHREADED};
        unsafe { RoInitialize(RO_INIT_MULTITHREADED) }.map_err(|e| e.to_string())?;
        let result = sight::engine().map(drop);
        unsafe { RoUninitialize() };
        result
    })
    .await
    .map_err(|e| e.to_string())?
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            prepare_reader,
            autoit::has_autoit,
            farm::pick_point,
            farm::start_farm,
            farm::stop_farm,
            farm::farm_status
        ])
        .on_window_event(|_, e| {
            if matches!(e, tauri::WindowEvent::CloseRequested { .. }) {
                farm::stop_farm()
            }
        })
        .run(tauri::generate_context!())
        .expect("PSXC startup failed");
}
