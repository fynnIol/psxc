# Breakable Lens

Standalone Windows x64 companion to Nexus. This build has not been run or tested.

## Training Studio

**Your annotations work with GPU scanning before you train.** Save boxes in Studio, select Done, then press START in the same world with AI mode off. With Fast scan and GPU acceleration on, D3D11 uses the labeled parts of your screenshots as temporary templates alongside your imported references. The overlay shows **Studio N** for the number of usable Studio crops. The gallery remains reserved for manually imported images. You can switch off **Include Training Studio boxes in Classic scans** in Detection settings.

Fast scan selects up to 12 boxes per enabled category, including the last saved example and a range of sizes. Disable Fast scan to consider all boxes using the full search. Duplicate, blank, missing or very small crops may be skipped. Lens uses the original screenshot pixels in memory and leaves your scene files and annotations in place.

**After training**, Lens selects AI mode once for each new completed export, including an existing export on first launch after this upgrade. With GPU acceleration enabled, look for **TensorRT FP16** or **YOLO DirectML** to confirm that the model uses the GPU provider. You can turn AI mode back off to use Classic. Lens remembers the choice until another model finishes. Edits to your boxes affect Classic on the next scan. Train again to include new labels in the AI model.

1. Select a world. Add any missing categories in the main window, then open **Training Studio**. Each world has an independent dataset and model. Classic reference crops stay separate.
2. Use **Ctrl+V** or **Add screenshots** for full gameplay scenes. Include different distances, backgrounds and angles. Avoid screenshots containing private chat. The left column switches scenes.
3. Select a category on the right, then drag a tight rectangle over each visible example. Switch categories to label the other targets. Right-click a box to remove it. **Ctrl+Z** undoes the last edit on the current scene. Labels save automatically. Mark an empty scene **Background only** if it has no targets. Unmarked empty scenes are skipped.
4. **Export YOLO** creates a standalone dataset with PNGs, normalized boxes and data.yaml. **Train model** makes its own snapshot, so you can skip manual export. The split aims for 20% validation while retaining every class in training. At least two labeled scenes are needed, with enough repeated classes to hold out a scene. Two is only a technical minimum. Use many varied, fully labeled scenes for a useful model.
5. Choose epochs and click **Train model**. The external CPU trainer downloads YOLOv8n weights on first use and may fetch supporting files such as fonts. An internet connection is needed for these downloads. Training can take a long time. Check the log and epoch bar. Cancel before closing the dialog if you want to stop. Previous models stay on disk.
6. After **Model ready**, choose **Done**, enable **AI mode**, set the confidence next to it (35% initially) and press **START**. **F8** stops scanning. ONNX Runtime prefers DirectML when GPU acceleration is enabled, with CPU fallback. Scan regions, tracking and enabled classes apply in both modes. The classic similarity controls apply only to template matching. Neither score is a guarantee of accuracy.

**Storage.** Studio keeps screenshots, labels and dated run folders in `%LOCALAPPDATA%\BreakableLens\Training\<world>`. Runs contain dataset copies, so allow disk space. The trainer writes validation metrics to `fit/results.csv` and exports the best checkpoint to `model.onnx`. A completed export updates `runs/current.txt`. Removing a scene excludes it from future exports and keeps its PNG and prior runs. Renaming categories preserves their IDs. Deleting a category leaves old boxes marked for removal or relabeling.

**Trainer setup on another PC.** Install Python 3.12 x64 with the Windows py launcher and run `./setup-trainer.ps1` in PowerShell from this source directory. This creates a separate CPU environment under `%LOCALAPPDATA%\BreakableLens\Trainer-v1` and downloads the training dependencies. Annotation, dataset export and scanning with a previously exported model use the packaged application. No trained breakable model is included.

## Choose a world

Select **General**, **Tech World** or **Fantasy World** before adding images. Each world keeps its own categories, references, enabled switches, minimum match and size setting. START scans only the selected world. Its name appears on the overlay. Stop scanning with F8 before changing worlds.

General and Fantasy World use **Coins, Presents, Vaults, Diamonds and Crates**. Tech World also has **Cubes**. Use the same Coins category for individual coins and stacks.

On first opening the updated app, Lens combines matching coin and stack categories in each world, removes duplicate image entries and keeps the coin threshold when both had overrides. Categories outside this list move into the world's `archived` metadata. Lens retains their image files. The original index is backed up as `library-before-category-merge.json`. These are metadata backups, not separate copies of the images.

Earlier AI models can still display both coin classes as Coins. When Studio first updates affected annotations it saves `annotations-before-category-merge.json`, combines coin labels and drops retired labels from the active dataset. Review old scenes for crates and Tech cubes before retraining. Adding a new category does not teach an existing model to recognize it.

To reuse images, select them in the gallery and click **Copy references to…**. Pick a world and a destination category. With no selection, the whole current category is copied. Removing a reference from one world preserves copies used elsewhere.

## Paste from Snipping Tool

Choose the world and category, then press **Win+Shift+S** and snip one breakable. Return to the Lens window and press **Ctrl+V** or click **Paste**. Stop scanning first with F8. Lens reads the clipboard only on paste.

Each paste saves a separate PNG under `%LOCALAPPDATA%\BreakableLens\Snips\<world>`, named with the category and time. **Open folder** opens the Snips directory. Removing references does not erase these PNGs. Duplicate pastes save new PNGs but do not add duplicate entries to the category.

If the crop is too small, too large or lacks detail, the original PNG is still saved. For a usable reference, keep each side between 14 and 1200 pixels and crop closely around the object.

## Set up a library

1. Choose a category or add a breakable with the name you want on screen. No reference images are bundled.
2. Click **Add images** and select one or more cropped PNG, JPEG, BMP or WebP files. Crop to one visible object at the same resolution you play at. Include several angles and distances. Avoid text, pets, HUD and wide borders. Use ordinary screenshots with opaque backgrounds.
3. Check **Include in scan** for each category to use. The sidebar shows the number of references per category.
4. Put the game on your primary display in windowed or borderless mode. Click **START**. The manager minimizes and a transparent overlay shows the name and match score for each detection.
5. Hold **F8** briefly to stop and restore the library, or restore it from the taskbar and click **STOP**.

## Detection settings

**World minimum** controls the minimum match score for the selected world. Choose a category and set **Category minimum** to override it from 50% to 99%. **Use world** clears the override. Raise the minimum if you get false positives or lower it if matches are missing. The default for new libraries is 82%. Scores measure similarity, not the probability of a correct label. Old and new scores may differ for the same image.

**Multiple sizes** checks up to seven sizes per reference at 65%, 80%, 90%, 100%, 110%, 125% and 150%. Turn this off for the original size only. Very small scales and templates larger than the scan region are skipped.

Open **Detection settings** for the following per-world controls. These features are initially enabled.

- **Fast scan** removes the old 33 ms delay and adjusts the number of templates per frame according to recent search times. The native Direct3D 11 path screens up to 24 templates in a single dispatch. It estimates correlations from 64 samples, selects a candidate per 16 × 16 cell for each template, then checks candidates against the full resized template and color settings. A reduced scene up to 720 × 540 and partial template sweeps favor speed. Tiny references can trigger a higher-resolution fallback. Fast scan can miss adjacent or small objects. Turn it off to use the full classic search, or to slow the update rate for AI.
- **Mask likely background pixels** estimates the floor from colors along the reference border. It excludes connected background pixels during detailed matching. If the estimate leaves too little usable detail, the full crop is used. Turn this off if your objects blend into the floor.
- **Check foreground colors** compares corresponding pixels in Lab color space, with more tolerance for brightness than hue. Disable it to match across color variants.
- **Smooth boxes and bridge short gaps** tracks overlapping objects of the same category, smooths positions and scores, and carries a missed match for at most one scan when the last observation was within 400 ms.
- **GPU acceleration** uses Direct3D 11 on the hardware adapter with the most dedicated video memory for fast classic matching, OpenCL for full classic matching, and TensorRT or DirectML for YOLO. CPU fallback is available. Some steps, including detailed candidate verification, still run on the CPU.

### Reading performance

**DXGI** means DirectX desktop duplication is active. **MSS** indicates the fallback. Capture runs separately and keeps only the latest frame. Detection can reuse the last image on a static desktop to continue rotating through templates. If protected capture or a display mode blocks the overlay, try a borderless window.

**D3D11** indicates the native classic matcher. **YOLO DirectML** indicates that the DirectML execution provider is active for the model. **CPU** indicates fallback or disabled GPU acceleration. A fraction such as 12/84 means 12 template variants were searched across the scan region this update, out of 84 total. Recent hits also get local rechecks between passes.

**ms** measures processing time for the current scan, excluding the wait for a frame. **FPS** counts completed detection updates over roughly half a second. This is separate from the game frame rate, the number of new screen frames captured and the overlay redraw rate. Overlay updates are coalesced on an 8 ms timer. No fixed FPS is guaranteed. Reduce the scan area or disable unused categories to improve full-library coverage.

The scan area diagram is a schematic. **Full display** includes the whole primary screen. **Center** trims the edges. Adjust each edge from 0% to 45% to exclude interface elements, then save. Only complete matches inside the selected rectangle are labeled. A smaller region and fewer active templates may help performance. Up to 100 matches appear at once.

Only visible objects can be detected. Other apps on the primary display can also match. Exclusive fullscreen, protected content and some display configurations may prevent capture or drawing. Stop before changing monitors or display scaling. No game inputs are generated.

## Local data

While scanning, the app captures the selected primary display region in memory. It does not save screen frames or upload them. Imported references are copied into %LOCALAPPDATA%\BreakableLens alongside library.json. Removing a reference deletes unused managed copies only. Originals stay in place.

Existing libraries keep their worlds, reference files and settings. On the first launch with an existing library, Lens saves a one-time copy of the metadata as `library-before-detection-settings.json`. This is a backup of the index and settings only. Automatic masks are temporary and never written back to the reference images.

## Build on Windows

Use Python 3.12 x64 in a clean virtual environment from this folder. Open an x64 Visual Studio developer shell with the Windows SDK, MSVC and fxc available. Use only the DirectML ONNX Runtime distribution in this environment.

```powershell
python -m pip install -r requirements.txt
.\build-native.cmd native
python -m PyInstaller Lens.spec
```

## NVIDIA fast path

Run `setup-rtx.ps1` once with Python 3.12 x64 and a recent NVIDIA driver supporting CUDA 12.8. Allow several GB for the optional runtime. The installer uses the separate Trainer-RTX environment. The ordinary Studio trainer remains independent.

Enable AI mode, Fast scan, GPU acceleration and Prefer TensorRT FP16. The first scan of a new ONNX model may take several minutes to compile. A cached engine lives beside the model and is keyed by ONNX contents, GPU name and TensorRT version. Only use locally compiled engines. The source ONNX and training checkpoint remain intact. If a driver update invalidates an engine, stop scanning and remove only its fp16-*.engine cache file to rebuild.

The primary display must be driven by the NVIDIA GPU. DXGI capture and a D3D11 compute shader produce a letterboxed 640-pixel RGB tensor in a CUDA-mapped buffer. The cropped texture is copied on the GPU. Full frames never cross into CPU memory on this path. CUDA NMS filters overlapping predictions. Capture and inference overlap, and the UI receives only the most recent results. The overlay uses an 8 ms timer and updates changed regions. The FPS counter measures completed results delivered to Lens. Actual throughput depends on display updates, game load, driver and GPU. A static screen may stop producing frames.

Look for **DXGI • TensorRT FP16** in the overlay. If the worker fails, Lens switches to ONNX Runtime. See `%LOCALAPPDATA%\BreakableLens\rtx.log` for diagnostics. Disable the TensorRT preference to force the usual ONNX Runtime path. F8 stops the worker and overlay.

