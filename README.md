# PSXC

A Windows desktop UI prototype for Pet Simulator X. All activity is simulated locally. No game connection, input hooks or automated clicks.

[Download PSXC for Windows x64](https://github.com/fynnIol/psxc/raw/refs/heads/main/downloads/PSXC.exe) · [Source ZIP](downloads/PSXC-source.zip) · [SHA-256 checksums](downloads/SHA256SUMS.txt)

The sidebar contains **Dashboard**, **Farming**, **Hatching**, **Misc**, **Christmas** and **Settings**. The Christmas tab previews Farm Gingerbread Chests. Its switch is disabled and excluded from the simulation. Profiles live in Settings. Farming, egg hatching and reward claims share their switches with the dashboard. Expand Activity on the dashboard to see the session log.

Select a profile, enable one or more controls and press **Start preview**. Every five seconds adds one loop and one simulated action per enabled control. Stop the preview to edit. Preferences persist locally. The log lasts until exit.

## Development

Use Windows x64 with Node 24, Rust stable MSVC, Visual Studio C++ build tools and WebView2.

- Run `npm ci` to install dependencies.
- Run `npm run dev` for browser development.
- Run `npm run build` then `npm test` for the browser smoke test with installed Chrome.
- Run `npm run desktop` to build `src-tauri/target/release/psxc.exe`.

The web preview hides the native title bar buttons. The Windows executable requires WebView2.

## Breakable Lens

[Download Breakable Lens for Windows x64](https://github.com/fynnIol/psxc/raw/refs/heads/main/downloads/BreakableLens.exe) · [Setup and source](BreakableLens)

Separate, untested screen overlay. Choose General, Tech World or Fantasy World. Import reference crops for classic matching or use [Training Studio](BreakableLens#training-studio) to label screenshots and train a local YOLO model. AI training requires a separate [trainer setup](BreakableLens/setup-trainer.ps1). START shows matches and F8 stops scanning. No images or trained models are bundled.
