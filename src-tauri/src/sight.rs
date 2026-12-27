use crate::{
    farm::{check, Result},
    landmarks::{ICON, SHOP},
    screen::{Frame, Pos},
};
use windows::{
    core::HSTRING,
    Globalization::Language,
    Graphics::Imaging::{BitmapPixelFormat, SoftwareBitmap},
    Media::Ocr::OcrEngine,
    Storage::Streams::DataWriter,
};
pub fn engine() -> Result<OcrEngine> {
    for code in ["en-US", "en-GB", "en"] {
        if let Ok(language) = Language::CreateLanguage(&HSTRING::from(code)) {
            if let Ok(reader) = OcrEngine::TryCreateFromLanguage(&language) {
                return Ok(reader);
            }
        }
    }
    Err("Install English OCR in Windows language settings.".into())
}
fn read(ocr: &OcrEngine, mask: &[u8], w: i32, h: i32) -> Result<String> {
    check()?;
    let run = || -> windows::core::Result<String> {
        let writer = DataWriter::new()?;
        writer.WriteBytes(mask)?;
        let bitmap = SoftwareBitmap::CreateCopyFromBuffer(
            &writer.DetachBuffer()?,
            BitmapPixelFormat::Gray8,
            w,
            h,
        )?;
        let lines = ocr.RecognizeAsync(&bitmap)?.join()?.Lines()?;
        let mut text = Vec::new();
        for i in 0..lines.Size()? {
            text.push(lines.GetAt(i)?.Text()?.to_string());
        }
        Ok(text.join("\n"))
    };
    run().map_err(|e| format!("Windows OCR failed. {e}"))
}
pub fn key(s: &str) -> String {
    s.chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .map(|c| c.to_ascii_lowercase())
        .collect()
}
fn blue((r, g, b): (i32, i32, i32)) -> bool {
    r < 126 && g > 128 && g < 222 && b > 198 && b - g > 32 && g - r > 55
}
fn white((r, g, b): (i32, i32, i32)) -> bool {
    r > 185 && g > 190 && b > 192
}
fn orange((r, g, b): (i32, i32, i32)) -> bool {
    r > 159 && g > 61 && g < 161 && b > 29 && b < 124 && r - g > 73 && g - b > 17 && g - b < 77
}
pub fn remote(f: &Frame) -> Result<Pos> {
    locate(f, None)
}
pub fn remote_near(f: &Frame, at: Pos) -> bool {
    if locate(f, Some(at)).is_ok() {
        return true;
    }
    // A game-drawn pointer may obscure the red stick. Only at the confirmed
    // location, compare the surrounding blue disc AND the metal body.
    let (cx, cy) = at;
    for rad in (15..=(f.h / 6).min(175)).step_by(2) {
        if cx < rad || cx > rad * 3 {
            continue;
        }
        let (mut disc, mut metal, mut disc_total, mut metal_total) = (0, 0, 0, 0);
        for &(i, j, r, g, b) in ICON {
            if i * i + j * j < 13 || (i >= 0 && j >= 0) {
                continue;
            }
            let c = f.rgb(cx + i * rad / 7, cy + j * rad / 7);
            if blue((r, g, b)) {
                disc_total += 1;
                if blue(c) || (c.2 > 210 && c.2 - c.0 > 75 && c.1 > 145) {
                    disc += 1
                }
            } else {
                metal_total += 1;
                if !blue(c) && (c.0 - r).abs() + (c.1 - g).abs() + (c.2 - b).abs() < 112 {
                    metal += 1
                }
            }
        }
        if disc_total >= 12
            && metal_total >= 12
            && disc * 100 >= disc_total * 72
            && metal * 100 >= metal_total * 54
        {
            return true;
        }
    }
    false
}
fn locate(f: &Frame, near: Option<Pos>) -> Result<Pos> {
    let mut best = if near.is_some() { 124 } else { 93 };
    let mut hit = None;
    // The red joystick button seeds a scale search over the left toolbar.
    for y in (16..f.h - 16).step_by(3) {
        if y % 30 == 1 {
            check()?
        }
        for x in (8..(f.w / 4).min(420)).step_by(3) {
            let (r, g, b) = f.rgb(x, y);
            if r < 125 || r - g < 70 || r - b < 55 {
                continue;
            }
            let mut rad = 15;
            while rad <= (f.h / 6).min(165) {
                let cx = x - rad * 14 / 49;
                let cy = y - rad * 16 / 49;
                if near.is_some_and(|(u, v)| (cx - u).abs() > rad / 3 || (cy - v).abs() > rad / 3) {
                    rad += (rad / 22).max(1);
                    continue;
                }
                if cx > rad
                    && cx < rad * 3
                    && cy > rad
                    && cy + rad < f.h
                    && (near.is_some() || blue(f.rgb(cx + rad * 5 / 7, cy - rad * 3 / 7)))
                {
                    let mut score = 0;
                    for &(i, j, a, b, c) in ICON {
                        let (u, v, w) = f.rgb(cx + i * rad / 7, cy + j * rad / 7);
                        score += (a - u).abs() + (b - v).abs() + (c - w).abs();
                        if score >= best * ICON.len() as i32 {
                            break;
                        }
                    }
                    score /= ICON.len() as i32;
                    if score < best {
                        best = score;
                        hit = Some((cx, cy))
                    }
                }
                rad += (rad / 22).max(1);
            }
        }
    }
    hit.ok_or_else(|| "Teleport remote not found on the left. Make the toolbar visible.".into())
}
#[derive(Clone, Copy)]
pub struct Row {
    pub x: i32,
    pub y: i32,
    pub width: i32,
    pub height: i32,
}
impl Row {
    pub fn pos(self) -> Pos {
        (self.x, self.y)
    }
    fn shop(self, f: &Frame) -> bool {
        let mut diff = 0;
        for (j, bits) in SHOP.iter().enumerate() {
            for i in 0..30 {
                let x = self.x + (385 + i * 5 - 458) * self.width / 603;
                let y = self.y + (268 + j as i32 * 5 - 289) * self.width / 603;
                if white(f.rgb(x, y)) != ((bits >> i) & 1 != 0) {
                    diff += 1
                }
            }
        }
        diff < 58
    }
    pub fn still_matches(self, f: &Frame) -> bool {
        // Hover often brightens the fill without changing the white text.
        let mut colored = 0;
        for i in [-3, -2, 2, 3] {
            let (r, g, b) = f.rgb(self.x + self.width * i / 10, self.y);
            if b > 185 && b > r + 55 && g > 110 {
                colored += 1
            }
        }
        colored >= 2
    }
    pub fn label(self, f: &Frame, ocr: &OcrEngine) -> Result<String> {
        if self.shop(f) {
            return Ok("shop".into());
        }
        let w = 480;
        let h = (self.height * w * 5 / (self.width * 4)).clamp(32, 128);
        let mut mask = vec![255; ((w + 24) * (h + 24)) as usize];
        for j in 0..h {
            for i in 0..w {
                let x = self.x + (i - w / 2) * self.width * 4 / (5 * w);
                let y = self.y + (j - h / 2) * self.height / h;
                if white(f.rgb(x, y)) {
                    mask[((j + 12) * (w + 24) + i + 12) as usize] = 0
                }
            }
        }
        Ok(key(&read(ocr, &mask, w + 24, h + 24)?))
    }
}
// Group horizontal slices of the blue controls, ignoring white lettering.
// Only accept a centered stack with the red close button above its right edge.
pub fn menu(f: &Frame) -> Option<Vec<Row>> {
    let mut rows: Vec<Row> = Vec::new();
    let mut band: Option<(i32, i32, i32, i32)> = None;
    for y in (0..f.h).step_by(2) {
        let mut run = 0;
        let mut begin = 0;
        let mut slice = None;
        for x in (f.w / 12..f.w * 11 / 12).step_by(2) {
            let c = f.rgb(x, y);
            if blue(c) {
                if run == 0 {
                    begin = x
                }
                run += 2;
            } else if run > 0 && !(white(c) || (c.2 > 205 && c.1 > 147 && c.0 > 90)) {
                let width = x - begin;
                if width > f.w / 10
                    && width > 110
                    && width < f.h * 2
                    && run * 3 > width
                    && (begin + x - f.w).abs() < width / 5
                {
                    slice = Some(((begin + x) / 2, width));
                    break;
                }
                run = 0;
            }
        }
        if let Some((cx, w)) = slice {
            if let Some((x, top, ww, last)) = band {
                if y - last <= 6 && (ww - w).abs() < ww / 6 {
                    band = Some((if w > ww { cx } else { x }, top, ww.max(w), y));
                    continue;
                }
            }
        }
        if let Some((x, top, width, last)) = band {
            if slice.is_none() && y - last <= 6 {
                continue;
            }
            let height = last - top + 2;
            if height * 10 >= width && height * 5 <= width {
                rows.push(Row {
                    x,
                    y: (last + top) / 2,
                    width,
                    height,
                })
            }
        }
        band = slice.map(|(x, w)| (x, y, w, y));
    }
    // Ignore unrelated blue controls outside the dominant row stack.
    let first = *rows.iter().max_by_key(|a| {
        rows.iter()
            .filter(|b| (a.width - b.width).abs() < a.width / 9 && (a.x - b.x).abs() < a.width / 12)
            .count()
    })?;
    rows.retain(|r| {
        (r.width - first.width).abs() < first.width / 9 && (r.x - first.x).abs() < first.width / 12
    });
    if rows.len() < 2 {
        return None;
    }
    let first = rows[0];
    let mut red = 0;
    for y in ((first.y - first.width * 2 / 3).max(0)..first.y).step_by(3) {
        for x in (first.x + first.width / 2..(first.x + first.width * 7 / 10).min(f.w)).step_by(3) {
            let (r, g, b) = f.rgb(x, y);
            if r > 204 && g < 108 && b < 121 {
                red += 1
            }
        }
    }
    if red * 9 < first.width * first.width / 400 {
        return None;
    }
    Some(rows)
}
pub fn messages(f: &Frame, ocr: &OcrEngine) -> Result<Vec<String>> {
    let z = if f.w > 880 { 2 } else { 3 };
    let (w, h) = (f.w * z, f.h * z);
    let mut mask = vec![255; (w * h) as usize];
    let mut pixels = 0;
    for y in 0..f.h {
        for x in 0..f.w {
            if !orange(f.rgb(x, y)) {
                continue;
            }
            pixels += 1;
            for dy in 0..z {
                let i = ((y * z + dy) * w + x * z) as usize;
                mask[i..i + z as usize].fill(0)
            }
        }
    }
    if pixels < 75 {
        return Ok(Vec::new());
    }
    let text = read(ocr, &mask, w, h)?.replace('\n', " ");
    let lower = text
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_ascii_lowercase();
    let mut zones = vec![];
    for part in lower.split("gingerbread").skip(1) {
        let Some((before, rest)) = part.split_once("spawned") else {
            continue;
        };
        if key(before) != "chesthas" {
            continue;
        }
        let Some(tail) = rest.trim_start().strip_prefix("in ") else {
            continue;
        };
        let name = if let Some((zone, _)) = tail.split_once('(') {
            zone
        } else {
            let short = tail.split(['!', ')']).next().unwrap_or("");
            [
                "spawn world",
                "tech world",
                "fantasy world",
                "cat world",
                "pixel world",
                "axolotl ocean",
                "doodle world",
                "kawaii world",
                "limbo",
                "christmas world",
            ]
            .iter()
            .find_map(|s| short.split_once(s).map(|v| v.0))
            .unwrap_or("")
        };
        let name = name
            .trim()
            .trim_matches(|ch: char| !ch.is_ascii_alphanumeric());
        if (2..=38).contains(&name.len())
            && name.split_whitespace().count() <= 6
            && name
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || " -'".contains(c))
        {
            zones.push(name.to_string());
        }
    }
    Ok(zones)
}
