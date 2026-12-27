use crate::farm::Result;
use sha2::{Digest, Sha256};
use std::{os::windows::ffi::OsStrExt, path::PathBuf, sync::OnceLock};
use windows_sys::Win32::{Foundation::FreeLibrary, System::LibraryLoader::*};

const HASH: &str = "5330debd46771f496f32d951dc933edda75498d7a929d3ca57494d8646e8db8e";
type Button = unsafe extern "system" fn(*const u16);
struct Api {
    init: unsafe extern "system" fn(),
    down: Button,
    up: Button,
}
static API: OnceLock<Api> = OnceLock::new();

fn library() -> Option<PathBuf> {
    let path = PathBuf::from(std::env::var_os("LOCALAPPDATA")?).join("PSXC/AutoItX3_x64.dll");
    if !path.is_absolute() || std::fs::metadata(&path).ok()?.len() > 8_000_000 {
        return None;
    }
    let hash = Sha256::digest(std::fs::read(&path).ok()?);
    (hash.iter().map(|b| format!("{b:02x}")).collect::<String>() == HASH).then_some(path)
}
#[tauri::command]
pub fn has_autoit() -> bool {
    library().is_some()
}

fn load() -> Option<Api> {
    let path: Vec<u16> = library()?.as_os_str().encode_wide().chain([0]).collect();
    // Keep the verified module loaded for the lifetime of the function pointers.
    unsafe {
        let handle = LoadLibraryExW(
            path.as_ptr(),
            std::ptr::null_mut(),
            LOAD_LIBRARY_SEARCH_SYSTEM32,
        );
        if handle.is_null() {
            return None;
        }
        match (
            GetProcAddress(handle, c"AU3_Init".as_ptr().cast()),
            GetProcAddress(handle, c"AU3_MouseDown".as_ptr().cast()),
            GetProcAddress(handle, c"AU3_MouseUp".as_ptr().cast()),
        ) {
            (Some(init), Some(down), Some(up)) => Some(Api {
                init: std::mem::transmute(init),
                down: std::mem::transmute(down),
                up: std::mem::transmute(up),
            }),
            _ => {
                FreeLibrary(handle);
                None
            }
        }
    }
}
pub fn prepare(mode: &str) -> Result<bool> {
    if mode == "native" {
        return Ok(false);
    }
    if API.get().is_none() {
        if let Some(api) = load() {
            let _ = API.set(api);
        }
    }
    if let Some(api) = API.get() {
        unsafe { (api.init)() }
        Ok(true)
    } else if mode == "auto" {
        Ok(false)
    } else {
        Err("AutoItX 3.3.18.0 unavailable. Choose Windows or see README for installation.".into())
    }
}
pub fn button(pressed: bool) {
    let api = API.get().expect("AutoIt initialized before clicking");
    let action = if pressed { api.down } else { api.up };
    unsafe { action(windows_sys::w!("left")) }
}
