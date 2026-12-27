use crate::{
    screen::{Frame, Game},
    sight::{self, key, menu, Row},
};
use std::{
    collections::{HashMap, VecDeque},
    sync::{
        atomic::{AtomicBool, Ordering::SeqCst},
        Mutex,
    },
    thread,
    time::{Duration, Instant},
};
use windows::{
    Media::Ocr::OcrEngine,
    Win32::System::WinRT::{RoInitialize, RoUninitialize, RO_INIT_MULTITHREADED},
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_F8};
pub type Result<T> = std::result::Result<T, String>;
static RUNNING: AtomicBool = AtomicBool::new(false);
static STOP: AtomicBool = AtomicBool::new(false);
#[derive(serde::Serialize, Clone, Default)]
pub struct Status {
    running: bool,
    message: String,
    events: Vec<String>,
    visits: usize,
    alerts: usize,
}
static STATE: Mutex<Option<Status>> = Mutex::new(None);
fn update(f: impl FnOnce(&mut Status)) {
    let mut s = STATE.lock().unwrap();
    f(s.get_or_insert_with(Status::default))
}
fn note(msg: impl Into<String>) {
    let msg = msg.into();
    update(|s| {
        s.message = msg.clone();
        s.events.insert(0, msg);
        s.events.truncate(60);
    })
}
#[tauri::command]
pub fn farm_status() -> Status {
    let mut s = STATE.lock().unwrap().clone().unwrap_or_default();
    s.running = RUNNING.load(SeqCst);
    s
}
#[tauri::command]
pub fn stop_farm() {
    STOP.store(true, SeqCst);
}
pub fn check() -> Result<()> {
    if STOP.load(SeqCst) || unsafe { GetAsyncKeyState(VK_F8 as i32) } != 0 {
        stop_farm();
        Err("Stopped".into())
    } else {
        Ok(())
    }
}
#[tauri::command]
pub fn start_farm() -> Result<()> {
    if RUNNING
        .compare_exchange(false, true, SeqCst, SeqCst)
        .is_err()
    {
        return Err("Already running".into());
    }
    // Clear any F8 press that predates this session.
    unsafe {
        GetAsyncKeyState(VK_F8 as i32);
    }
    STOP.store(false, SeqCst);
    update(|s| *s = Status::default());
    note("Switch to Roblox within 20 seconds. F8 stops.");
    let started = thread::Builder::new()
        .name("PSXC Christmas".into())
        .spawn(|| {
            // Listen independently of potentially slow OCR calls.
            let listener = thread::spawn(|| {
                while !STOP.load(SeqCst) {
                    if check().is_err() {
                        break;
                    }
                    thread::sleep(Duration::from_millis(12));
                }
            });
            let result = std::panic::catch_unwind(|| {
                unsafe { RoInitialize(RO_INIT_MULTITHREADED) }.map_err(|e| e.to_string())?;
                let outcome = run();
                unsafe { RoUninitialize() };
                outcome
            });
            stop_farm();
            let _ = listener.join();
            note(match result {
                Ok(Err(e)) => e,
                Ok(Ok(_)) => "Stopped".into(),
                Err(_) => "Scanner stopped unexpectedly.".into(),
            });
            RUNNING.store(false, SeqCst);
        });
    if let Err(e) = started {
        RUNNING.store(false, SeqCst);
        return Err(e.to_string());
    }
    Ok(())
}

fn find_menu(g: &Game) -> Result<(Frame, Vec<Row>)> {
    for _ in 0..8 {
        let f = g.capture(false)?;
        if let Some(rows) = menu(&f) {
            return Ok((f, rows));
        }
        g.wait(110)?;
    }
    Err("Teleport list not recognized. Keep the full menu visible.".into())
}
fn travel(g: &Game, ocr: &OcrEngine, zone: &str) -> Result<()> {
    let target = key(zone);
    note(format!("Opening Teleport for {zone}"));
    let f = g.capture(false)?;
    if menu(&f).is_none() {
        let button = sight::remote(&f)?;
        g.glide(button)?;
        let fresh = sight::remote(&g.capture(false)?)?;
        if (fresh.0 - button.0).abs() > 12 || (fresh.1 - button.1).abs() > 12 {
            return Err("Teleport button moved.".into());
        }
        g.send(button, 0)?;
        g.wait(460)?;
    }
    let (_, rows) = find_menu(g)?;
    let center = rows[rows.len() / 2];
    let scroll = (center.x + center.width / 4, center.y);
    g.glide(scroll)?;
    note("Scrolling to Shop");
    find_menu(g)?;
    let mut top = false;
    let mut last = String::new();
    let mut same = 0;
    for step in 0..110 {
        g.guard()?;
        if !top {
            if step >= 26 {
                break;
            }
            g.send(scroll, 12)?;
            g.wait(310)?
        }
        let (frame, rows) = find_menu(g)?;
        if !top {
            if rows[0].label(&frame, ocr)? != "shop" {
                continue;
            }
            top = true;
            note(format!("Looking for {zone}"));
        }
        let mut signature = String::new();
        for row in rows {
            let label = row.label(&frame, ocr)?;
            if label == target {
                let pos = row.pos();
                g.glide(pos)?;
                let (now, visible) = find_menu(g)?;
                let hit = visible.iter().find(|b| {
                    (b.y - pos.1).abs() < b.height / 3 && (b.x - pos.0).abs() < b.width / 5
                });
                if let Some(b) = hit {
                    if b.label(&now, ocr)? == target {
                        g.send(pos, 0)?;
                        note(format!("Clicked {zone}"));
                        if target != "shop" {
                            update(|s| s.visits += 1)
                        }
                        g.wait(1450)?;
                        if menu(&g.capture(false)?).is_some() {
                            return Err(format!(
                                "{zone} did not close the list. Check access to that zone."
                            ));
                        }
                        return Ok(());
                    }
                }
                return Err(format!("Stopped because the {zone} row changed."));
            }
            signature.push_str(&label);
            signature.push('|');
        }
        if signature == last {
            same += 1
        } else {
            same = 0
        }
        if same >= 3 {
            break;
        }
        last = signature;
        g.send(scroll, -2)?;
        g.wait(275)?;
    }
    Err(format!("Could not verify {zone} in the teleport list."))
}
#[derive(Default)]
struct Watch {
    counts: HashMap<String, usize>,
    missing: HashMap<String, u8>,
    pending: VecDeque<String>,
}
impl Watch {
    fn observe(&mut self, zones: Vec<String>, initial: bool) {
        // An empty scan can mean the chat panel faded or was closed.
        // It must not reset the history and replay it on reopening.
        if zones.is_empty() {
            return;
        }
        let mut current = HashMap::new();
        for zone in zones {
            let k = key(&zone);
            let n = current.entry(k.clone()).or_insert(0usize);
            *n += 1;
            let old = self.counts.get(&k).copied().unwrap_or(0);
            if (initial && *n == 1) || (!initial && *n > old) {
                update(|s| s.alerts += 1);
                note(format!(
                    "{} chest in {zone}",
                    if initial { "Visible" } else { "New" }
                ));
                self.pending.push_back(zone);
            }
        }
        // Require consecutive absences before considering an old occurrence gone.
        self.counts.retain(|k, count| {
            let n = current.get(k).copied().unwrap_or(0);
            let miss = self.missing.entry(k.clone()).or_default();
            if n < *count {
                *miss += 1
            } else {
                *miss = 0
            }
            if *miss >= 5 {
                *count = n;
                *miss = 0
            }
            *count > 0
        });
        for (k, n) in current {
            let c = self.counts.entry(k).or_default();
            *c = (*c).max(n)
        }
    }
}
fn run() -> Result<()> {
    let ocr = sight::engine()?;
    let until = Instant::now() + Duration::from_secs(20);
    let g = loop {
        check()?;
        if let Some(g) = Game::foreground() {
            break g;
        }
        if Instant::now() >= until {
            return Err("No foreground Roblox Player window found.".into());
        }
        thread::sleep(Duration::from_millis(45));
    };
    g.wait(650)?;
    let mut watch = Watch::default();
    // Preserve messages that could scroll away while navigating to Shop.
    let past = sight::messages(&g.capture(true)?, &ocr)?;
    travel(&g, &ocr, "Shop")?;
    watch.observe(past, true);
    let mut watching = false;
    loop {
        let zones = sight::messages(&g.capture(true)?, &ocr)?;
        let first_visible = watch.counts.is_empty();
        watch.observe(zones, first_visible);
        if let Some(zone) = watch.pending.pop_front() {
            watching = false;
            travel(&g, &ocr, &zone)?;
        } else {
            if !watching {
                note("Watching visible chat for Gingerbread Chests");
                watching = true
            }
            g.wait(620)?;
        }
    }
}
