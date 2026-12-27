#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod farm;
mod landmarks;
mod screen;
mod sight;

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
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
