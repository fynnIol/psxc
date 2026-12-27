use crate::{
    screen::{Frame, Game, Point, Pos},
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
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_ESCAPE, VK_F7, VK_F8};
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
pub async fn pick_point(window: tauri::WebviewWindow) -> Result<Point> {
    RUNNING
        .compare_exchange(false, true, SeqCst, SeqCst)
        .map_err(|_| "Already running")?;
    STOP.store(false, SeqCst);
    unsafe {
        GetAsyncKeyState(VK_F8 as i32);
    }
    let result = async {
        let target = Game::activate()?;
        window.hide().map_err(|e| e.to_string())?;
        tauri::async_runtime::spawn_blocking(move || {
            let end = Instant::now() + Duration::from_secs(30);
            while Instant::now() < end {
                check()?;
                if unsafe { GetAsyncKeyState(VK_ESCAPE as i32) } < 0 {
                    return Err("Calibration cancelled.".into());
                }
                if unsafe { GetAsyncKeyState(VK_F7 as i32) } < 0 {
                    return Game::foreground(target)
                        .ok_or("Focus Roblox before pressing F7.")?
                        .pick();
                }
                thread::sleep(Duration::from_millis(12));
            }
            Err("Calibration timed out. Hover the button and press F7.".into())
        })
        .await
        .map_err(|e| e.to_string())?
    }
    .await;
    RUNNING.store(false, SeqCst);
    let _ = window.show();
    let _ = window.set_focus();
    result
}

#[tauri::command]
pub fn start_farm(
    window: tauri::WebviewWindow,
    glide: u64,
    hold: u64,
    history: bool,
    delay: u64,
    backend: String,
    remote: Option<Point>,
    shop: Option<Point>,
) -> Result<()> {
    let opts = Options {
        glide: glide.clamp(200, 900),
        hold: hold.clamp(60, 200),
        history,
        delay: delay.min(1000),
        autoit: false,
        remote,
        shop,
    };
    if RUNNING
        .compare_exchange(false, true, SeqCst, SeqCst)
        .is_err()
    {
        return Err("Already running".into());
    }
    let target = match Game::activate() {
        Ok(t) => t,
        Err(e) => {
            RUNNING.store(false, SeqCst);
            return Err(e);
        }
    };
    if let Err(e) = window.hide() {
        RUNNING.store(false, SeqCst);
        return Err(e.to_string());
    }
    let restore = window.clone();
    // Clear any F8 press that predates this session.
    unsafe {
        GetAsyncKeyState(VK_F8 as i32);
    }
    STOP.store(false, SeqCst);
    update(|s| *s = Status::default());
    note("Focusing Roblox Player");
    let started = thread::Builder::new()
        .name("PSXC Christmas".into())
        .spawn(move || {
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
                let outcome = crate::autoit::prepare(&backend)
                    .and_then(|autoit| run(target, Options { autoit, ..opts }));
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
            let _ = restore.show();
            if Game::foreground(target).is_some() {
                let _ = restore.set_focus();
            }
        });
    if let Err(e) = started {
        let _ = window.show();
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
#[derive(Clone, Copy)]
struct Options {
    glide: u64,
    hold: u64,
    history: bool,
    delay: u64,
    autoit: bool,
    remote: Option<Point>,
    shop: Option<Point>,
}
fn open_list(g: &Game, opts: Options) -> Result<Vec<Row>> {
    for attempt in 0..2 {
        let frame = g.capture(false)?;
        if let Some(rows) = menu(&frame) {
            return Ok(rows);
        }
        let button = match opts.remote {
            Some(p) => p.resolve(g)?,
            None => sight::remote(&frame)?,
        };
        note(if attempt == 0 {
            "Moving to the teleport remote"
        } else {
            "Retrying the remote click"
        });
        g.glide(button, opts.glide)?;
        g.wait(opts.delay)?;
        let hover = g.capture(false)?;
        if let Some(rows) = menu(&hover) {
            return Ok(rows);
        }
        if opts.remote.is_none() && !sight::remote_near(&hover, button) {
            return Err("Remote changed on hover. No click sent.".into());
        }
        g.click(button, opts.hold + attempt * 40, opts.autoit)?;
        note("Remote clicked. Waiting for Teleport");
        g.wait(300)?;
        for _ in 0..14 {
            if let Some(rows) = menu(&g.capture(false)?) {
                return Ok(rows);
            }
            g.wait(110)?;
        }
        // Leave the hover region before looking for the idle remote again.
        if attempt == 0 {
            g.glide(((button.0 * 3).min(frame.w - 1), button.1), opts.glide)?;
        }
    }
    Err("Two remote clicks sent. Couldn't confirm the Teleport menu.".into())
}
fn contains(row: Row, pos: Pos) -> bool {
    (row.x - pos.0).abs() < row.width * 45 / 100 && (row.y - pos.1).abs() < row.height * 45 / 100
}
fn shop_at_top(rows: &[Row], frame: &Frame, ocr: &OcrEngine, manual: bool) -> Result<bool> {
    if rows[0].label(frame, ocr)? == "shop" {
        return Ok(true);
    }
    Ok(manual
        && rows.len() >= 3
        && rows[1].label(frame, ocr)? == "town"
        && rows[2].label(frame, ocr)? == "forest")
}
fn choose(g: &Game, ocr: &OcrEngine, zone: &str, row: Row, opts: Options) -> Result<()> {
    let target = key(zone);
    let manual = target == "shop" && opts.shop.is_some();
    let pos = if manual {
        opts.shop.unwrap().resolve(g)?
    } else {
        row.pos()
    };
    if !contains(row, pos) {
        return Err("Saved Shop point misses the first row. Recalibrate under Christmas.".into());
    }
    g.glide(pos, opts.glide)?;
    for attempt in 0..2 {
        g.wait(opts.delay)?;
        let (now, visible) = find_menu(g)?;
        // Re-read the original crop as well as the hover-sized row.
        let hit = visible
            .iter()
            .find(|b| (b.y - pos.1).abs() < b.height / 3 && (b.x - pos.0).abs() < b.width / 5);
        let matched = if manual {
            if !contains(visible[0], pos) || !shop_at_top(&visible, &now, ocr, true)? {
                return Err("Cannot verify the saved Shop point.".into());
            }
            true
        } else if let Some(b) = hit {
            b.label(&now, ocr)? == target
        } else {
            false
        };
        if !matched && !(row.still_matches(&now) && row.label(&now, ocr)? == target) {
            return Err(format!("The {zone} row changed before clicking."));
        }
        g.click(pos, opts.hold + attempt * 40, opts.autoit)?;
        note(format!("Clicked {zone}"));
        g.wait(400)?;
        for _ in 0..12 {
            if menu(&g.capture(false)?).is_none() {
                if target != "shop" {
                    update(|s| s.visits += 1)
                }
                g.wait(1100)?;
                return Ok(());
            }
            g.wait(120)?;
        }
        if attempt == 0 {
            note(format!("Checking {zone} before retrying"))
        }
    }
    Err(format!(
        "{zone} is still open. Check that this zone is unlocked."
    ))
}
fn travel(g: &Game, ocr: &OcrEngine, zone: &str, opts: Options) -> Result<()> {
    let target = key(zone);
    note(format!("Opening Teleport for {zone}"));
    let rows = open_list(g, opts)?;
    let center = rows[rows.len() / 2];
    let scroll = (center.x + center.width / 4, center.y);
    g.glide(scroll, opts.glide)?;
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
            g.scroll(scroll, 12)?;
            g.wait(310)?
        }
        let (frame, rows) = find_menu(g)?;
        if !top {
            if !shop_at_top(&rows, &frame, ocr, opts.shop.is_some())? {
                continue;
            }
            if target == "shop" {
                return choose(g, ocr, zone, rows[0], opts);
            }
            top = true;
            note(format!("Looking for {zone}"));
        }
        let mut signature = String::new();
        for row in rows {
            let label = row.label(&frame, ocr)?;
            if label == target {
                return choose(g, ocr, zone, row, opts);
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
        g.scroll(scroll, -2)?;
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
fn run(target: (usize, u32), opts: Options) -> Result<()> {
    let ocr = sight::engine()?;
    let deadline = Instant::now() + Duration::from_secs(4);
    let client = loop {
        check()?;
        if let Some(candidate) = Game::client(target) {
            thread::sleep(Duration::from_millis(260));
            if Game::client(target) == Some(candidate) {
                break candidate;
            }
        }
        if Instant::now() >= deadline {
            return Err("The Roblox window didn't finish opening.".into());
        }
        thread::sleep(Duration::from_millis(50));
    };
    for point in [opts.remote, opts.shop].into_iter().flatten() {
        point.resolve(&client)?;
    }
    note(if opts.autoit {
        "AutoItX clicks"
    } else {
        "Windows clicks"
    });
    for attempt in 1..=3 {
        if Game::foreground(target).is_some() {
            break;
        }
        note(format!("Retrying Roblox focus ({attempt}/3)"));
        client.retry_focus()?;
        thread::sleep(Duration::from_millis(300));
    }
    note("Clicking Roblox to focus");
    client.focus_click(opts.glide, opts.hold, opts.delay, opts.autoit)?;
    let until = Instant::now() + Duration::from_secs(5);
    let g = loop {
        check()?;
        if let Some(g) = Game::foreground(target) {
            thread::sleep(Duration::from_millis(220));
            if Game::foreground(target) == Some(g) {
                break g;
            }
        }
        if Instant::now() >= until {
            return Err("Windows did not focus Roblox. Open Roblox Player and try again.".into());
        }
        thread::sleep(Duration::from_millis(45));
    };
    g.wait(650)?;
    let mut watch = Watch::default();
    // Preserve messages that could scroll away while navigating to Shop.
    let past = sight::messages(&g.capture(true)?, &ocr)?;
    travel(&g, &ocr, "Shop", opts)?;
    if opts.history {
        watch.observe(past, true);
    } else {
        for zone in past {
            *watch.counts.entry(key(&zone)).or_default() += 1
        }
    }
    let mut watching = false;
    loop {
        let zones = sight::messages(&g.capture(true)?, &ocr)?;
        let first_visible = watch.counts.is_empty();
        watch.observe(zones, first_visible);
        if let Some(zone) = watch.pending.pop_front() {
            watching = false;
            travel(&g, &ocr, &zone, opts)?;
        } else {
            if !watching {
                note("Watching visible chat for Gingerbread Chests");
                watching = true
            }
            g.wait(620)?;
        }
    }
}
