# PSXC

Windows x64 desktop app for Pet Simulator X. Version 1.3 opens Dashboard with session controls, counts, recent activity and timing. The Christmas tab contains the route and movement controls. The active profile at the bottom left opens Settings.

The startup screen restores local preferences, preloads artwork and fonts, reads session state and checks for English Windows OCR. Startup does not capture the screen or move the mouse. If the reader is unavailable, the dashboard shows a notice and Start retries initialization. Disable Interface animations in Settings for a shorter startup transition.

[Download PSXC for Windows x64](https://github.com/fynnIol/psxc/raw/refs/heads/main/downloads/PSXC.exe) · [Source ZIP](downloads/PSXC-source.zip) · [SHA-256 checksums](downloads/SHA256SUMS.txt)

## Farm Gingerbread Chests

1. Open Roblox Player with the left teleport remote visible, an unlocked pointer and English chat open at the upper left. Keep the menu and chat unobstructed. Install English OCR through Windows language settings if needed.
2. Choose **Christmas → Start**. PSXC requests focus for the topmost visible Roblox Player window and hides itself. It glides to a visible point inside Roblox and sends one focus click, even if Windows already activated the game. Close popups before starting since the game may act on this click. PSXC checks foreground ownership before continuing to the teleport remote. Keep Shift Lock off. The cursor eases into the teleport remote over 500 ms by default, holds the click for 100 ms, scrolls to the top and selects Shop. PSXC checks the menu after each click and retries once if the same target is still present.
3. With **Visit past alerts once** enabled, PSXC queues each distinct zone in visible brown-orange Gingerbread Chest announcements once at startup. It continues looking for new announcements, opens Teleport and searches down the scrollable list for a matching zone name. It checks the row again before clicking. The zone counter advances when a zone click dismisses the menu. Arrival and chest collection are unverified.
4. Press **F8** to stop and bring back PSXC. Switching away from the Roblox window, moving or resizing it, or failing to recognize a target stops the session. Check Activity for details.

The app reads visible pixels in memory. No screenshots or chat logs are uploaded. Zone names from matching messages appear in the local session log. Hidden messages are unavailable. Identical messages with an unchanged visible count may be indistinguishable. Screen scaling, custom UI, effects, locked zones or OCR errors can cause missed or incorrect matches. This version handles teleporting only. It does not break chests, hatch eggs or claim rewards. The other profile switches save preferences for later.

## Development

Use Windows x64 with Node 24, Rust stable MSVC, Visual Studio C++ build tools and WebView2.

- Run `npm ci` to install dependencies.
- Run `npm run dev` for browser development.
- Run `npm run build` then `npm test` for the browser smoke test with installed Chrome.
- Run `npm run desktop` to build `src-tauri/target/release/psxc.exe`.

The browser build disables native automation and hides the window buttons. The Windows executable requires WebView2.

## Breakable Lens

[Download Breakable Lens for Windows x64](https://github.com/fynnIol/psxc/raw/refs/heads/main/downloads/BreakableLens.exe) · [Setup and source](BreakableLens)

Separate, untested screen overlay. Choose General, Tech World or Fantasy World. Import reference crops for classic matching or use [Training Studio](BreakableLens#training-studio) to label screenshots and train a local YOLO model. AI training requires a separate [trainer setup](BreakableLens/setup-trainer.ps1). START shows matches and F8 stops scanning. No images or trained models are bundled.
