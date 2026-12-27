use crate::farm::{check, Result};
use std::{
    mem::size_of,
    ptr::null_mut,
    thread::sleep,
    time::{Duration, Instant},
};
use windows_sys::Win32::{
    Foundation::*,
    Graphics::Gdi::*,
    System::Threading::*,
    UI::{Input::KeyboardAndMouse::*, WindowsAndMessaging::*},
};
pub type Pos = (i32, i32);
pub struct Frame {
    pub w: i32,
    pub h: i32,
    pixels: Vec<u8>,
}
impl Frame {
    pub fn rgb(&self, x: i32, y: i32) -> (i32, i32, i32) {
        if x < 0 || y < 0 || x >= self.w || y >= self.h {
            return (0, 0, 0);
        }
        let i = ((y * self.w + x) * 4) as usize;
        (
            self.pixels[i + 2] as i32,
            self.pixels[i + 1] as i32,
            self.pixels[i] as i32,
        )
    }
}
#[derive(PartialEq, Clone, Copy)]
pub struct Game {
    hwnd: HWND,
    pid: u32,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
}

impl Game {
    fn player(hwnd: HWND) -> Option<u32> {
        unsafe {
            let mut pid = 0;
            if hwnd.is_null() || GetWindowThreadProcessId(hwnd, &mut pid) == 0 {
                return None;
            }
            let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if process.is_null() {
                return None;
            }
            let mut path = [0u16; 1024];
            let mut n = path.len() as u32;
            let ok = QueryFullProcessImageNameW(process, 0, path.as_mut_ptr(), &mut n);
            CloseHandle(process);
            if ok == 0 {
                return None;
            }
            let exe = String::from_utf16_lossy(&path[..n as usize]).to_ascii_lowercase();
            if !exe.ends_with(r"\robloxplayerbeta.exe") {
                return None;
            }

            Some(pid)
        }
    }
    // Called from Start while the user still has PSXC in the foreground.
    pub fn activate() -> Result<(usize, u32)> {
        unsafe extern "system" fn visit(hwnd: HWND, data: LPARAM) -> i32 {
            if IsWindowVisible(hwnd) == 0 || GetWindow(hwnd, GW_OWNER) != null_mut() {
                return 1;
            }
            if let Some(pid) = Game::player(hwnd) {
                let matches = &mut *(data as *mut Vec<(usize, u32)>);
                matches.push((hwnd as usize, pid));
            }
            1
        }
        let mut players: Vec<(usize, u32)> = Vec::new();
        unsafe {
            EnumWindows(Some(visit), &mut players as *mut _ as LPARAM);
            let &(id, pid) = players
                .first()
                .ok_or("Open Roblox Player first. PSXC couldn't find a game window.")?;
            let hwnd = id as HWND;
            if IsIconic(hwnd) != 0 {
                ShowWindowAsync(hwnd, SW_RESTORE);
            }
            SetForegroundWindow(hwnd);
            Ok((id, pid))
        }
    }
    pub fn foreground(target: (usize, u32)) -> Option<Self> {
        unsafe {
            let hwnd = GetForegroundWindow();
            if hwnd as usize != target.0 || IsIconic(hwnd) != 0 {
                return None;
            }
            let pid = Self::player(hwnd)?;
            if pid != target.1 {
                return None;
            }
            let mut r = RECT::default();
            let mut p = POINT::default();
            if GetClientRect(hwnd, &mut r) == 0
                || ClientToScreen(hwnd, &mut p) == 0
                || r.right < 480
                || r.bottom < 360
            {
                return None;
            }
            Some(Self {
                hwnd,
                pid,
                x: p.x,
                y: p.y,
                w: r.right,
                h: r.bottom,
            })
        }
    }
    pub fn guard(&self) -> Result<()> {
        check()?;
        unsafe {
            let mut p = POINT::default();
            let mut r = RECT::default();
            let mut pid = 0;
            if GetForegroundWindow() != self.hwnd
                || GetWindowThreadProcessId(self.hwnd, &mut pid) == 0
                || pid != self.pid
                || GetClientRect(self.hwnd, &mut r) == 0
                || ClientToScreen(self.hwnd, &mut p) == 0
                || (p.x, p.y, r.right, r.bottom) != (self.x, self.y, self.w, self.h)
            {
                return Err("Roblox lost focus or moved. Start again when ready.".into());
            }
        }
        Ok(())
    }
    pub fn wait(&self, ms: u64) -> Result<()> {
        let end = Instant::now() + Duration::from_millis(ms);
        while Instant::now() < end {
            self.guard()?;
            sleep(Duration::from_millis(10))
        }
        self.guard()
    }
    pub fn capture(&self, chat: bool) -> Result<Frame> {
        self.guard()?;
        let (w, h) = if chat {
            (
                (self.w * 2 / 3).clamp(540, 1100).min(self.w),
                (self.h * 2 / 3).clamp(400, 900).min(self.h),
            )
        } else {
            (self.w, self.h)
        };
        if w as i64 * h as i64 > 40_000_000 {
            return Err("Window too large.".into());
        }
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        unsafe {
            let dc = GetDC(null_mut());
            if dc.is_null() {
                return Err("Cannot read the display.".into());
            }
            let mem = CreateCompatibleDC(dc);
            let bmp = CreateCompatibleBitmap(dc, w, h);
            let mut ok = false;
            if !mem.is_null() && !bmp.is_null() {
                let old = SelectObject(mem, bmp);
                let copied = BitBlt(mem, 0, 0, w, h, dc, self.x, self.y, SRCCOPY);
                SelectObject(mem, old);
                let mut info = BITMAPINFO::default();
                info.bmiHeader = BITMAPINFOHEADER {
                    biSize: size_of::<BITMAPINFOHEADER>() as u32,
                    biWidth: w,
                    biHeight: -h,
                    biPlanes: 1,
                    biBitCount: 32,
                    ..Default::default()
                };
                ok = copied != 0
                    && GetDIBits(
                        mem,
                        bmp,
                        0,
                        h as u32,
                        pixels.as_mut_ptr().cast(),
                        &mut info,
                        DIB_RGB_COLORS,
                    ) == h;
            }
            if !bmp.is_null() {
                DeleteObject(bmp);
            }
            if !mem.is_null() {
                DeleteDC(mem);
            }
            ReleaseDC(null_mut(), dc);
            if !ok {
                return Err("Display capture failed.".into());
            }
        }
        self.guard()?;
        Ok(Frame { w, h, pixels })
    }

    pub fn glide(&self, (x, y): Pos, ms: u64) -> Result<()> {
        self.guard()?;
        if x < 0 || x >= self.w || y < 0 || y >= self.h {
            return Err("Target outside Roblox.".into());
        }
        let mut p = POINT::default();
        if unsafe { GetCursorPos(&mut p) } == 0 {
            return Err("Pointer unavailable.".into());
        }
        let dx = self.x + x - p.x;
        let dy = self.y + y - p.y;
        let begin = Instant::now();
        let duration = if dx.abs() + dy.abs() < 30 {
            ms.min(125)
        } else {
            ms
        };
        loop {
            self.guard()?;
            let t = (begin.elapsed().as_secs_f64() * 1000.0 / duration as f64).min(1.0);
            let eased = t * t * (3.0 - 2.0 * t);
            let u = p.x + (dx as f64 * eased).round() as i32;
            let v = p.y + (dy as f64 * eased).round() as i32;
            if unsafe { SetCursorPos(u, v) } == 0 {
                return Err("Windows could not move the pointer.".into());
            }
            if t >= 1.0 {
                break;
            }
            sleep(Duration::from_millis(7));
        }
        self.wait(115)
    }
    fn pointer(&self, at: Pos) -> Result<()> {
        self.guard()?;
        unsafe {
            let mut p = POINT::default();
            if GetCursorPos(&mut p) == 0
                || (p.x - self.x - at.0).abs() > 7
                || (p.y - self.y - at.1).abs() > 7
            {
                return Err(
                    "Roblox moved the pointer. Turn off Shift Lock and zoom out of first person."
                        .into(),
                );
            }
            if GetAncestor(WindowFromPoint(p), GA_ROOT) != self.hwnd {
                return Err("Another window covers the Roblox target.".into());
            }
            if GetAsyncKeyState(VK_LBUTTON as i32) < 0 {
                return Err("Release the left mouse button before starting.".into());
            }
        }
        Ok(())
    }
    fn input(flags: u32, data: u32) -> Result<()> {
        let input = INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dwFlags: flags,
                    mouseData: data,
                    ..Default::default()
                },
            },
        };
        if unsafe { SendInput(1, &input, size_of::<INPUT>() as i32) } != 1 {
            return Err(
                "Windows blocked mouse input. Run both apps with the same permissions.".into(),
            );
        }
        Ok(())
    }
    pub fn scroll(&self, at: Pos, steps: i32) -> Result<()> {
        self.pointer(at)?;
        Self::input(MOUSEEVENTF_WHEEL, (steps * 120) as u32)
    }
    pub fn click(&self, at: Pos, hold: u64) -> Result<()> {
        self.pointer(at)?;
        Self::input(MOUSEEVENTF_LEFTDOWN, 0)?;
        // Always release a successful press, including when stopped mid-click.
        let result = self.wait(hold);
        Self::input(MOUSEEVENTF_LEFTUP, 0).or_else(|_| Self::input(MOUSEEVENTF_LEFTUP, 0))?;
        result
    }
}
