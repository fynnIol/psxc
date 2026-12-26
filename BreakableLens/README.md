# Breakable Lens

Standalone Windows x64 companion to Nexus. This build has not been run or tested.

## Choose a world

Select **General**, **Tech World** or **Fantasy World** before adding images. Each world keeps its own categories, references, enabled switches, minimum match and size setting. START scans only the selected world. Its name appears on the overlay. Stop scanning with F8 before changing worlds.

Your previous library opens under **General**. The first upgrade saves the previous category and settings file as `library-before-worlds.json`. This backup contains metadata only. The two new worlds start with empty reference slots.

To reuse images, select them in the gallery and click **Copy references to…**. Pick a world and a destination category. With no selection, the whole current category is copied. Removing a reference from one world preserves copies used elsewhere.

## Paste from Snipping Tool

Choose the world and category, then press **Win+Shift+S** and snip one breakable. Return to the Lens window and press **Ctrl+V** or click **Paste**. Stop scanning first with F8. Lens reads the clipboard only on paste.

Each paste saves a separate PNG under `%LOCALAPPDATA%\BreakableLens\Snips\<world>`, named with the category and time. **Open folder** opens the Snips directory. Removing references does not erase these PNGs. Duplicate pastes save new PNGs but do not add duplicate entries to the category.

If the crop is too small, too large or lacks detail, the original PNG is still saved. For a usable reference, keep each side between 14 and 1200 pixels and crop closely around the object.

## Set up a library

1. Choose a category or add a breakable with the name you want on screen. The eight starter categories are editable examples. No reference images are bundled.
2. Click **Add images** and select one or more cropped PNG, JPEG, BMP or WebP files. Crop to one visible object at the same resolution you play at. Include several angles and distances. Avoid text, pets, HUD and wide borders. Use ordinary screenshots with opaque backgrounds.
3. Check **Include in scan** for each category to use. The sidebar shows the number of references per category.
4. Put the game on your primary display in windowed or borderless mode. Click **START**. The manager minimizes and a transparent overlay shows the name and match score for each detection.
5. Hold **F8** briefly to stop and restore the library, or restore it from the taskbar and click **STOP**.

## Detection settings

**World minimum** controls the minimum match score for the selected world. Choose a category and set **Category minimum** to override it from 50% to 99%. **Use world** clears the override. Raise the minimum if you get false positives or lower it if matches are missing. The default for new libraries is 82%. Scores measure similarity, not the probability of a correct label. Old and new scores may differ for the same image.

**Multiple sizes** checks up to seven sizes per reference at 65%, 80%, 90%, 100%, 110%, 125% and 150%. Turn this off for the original size only. Very small scales and templates larger than the scan region are skipped.

Open **Detection settings** for the following per-world controls. These features are initially enabled.

- **Mask likely background pixels** estimates the floor from colors along the reference border. It excludes connected background pixels during detailed matching. If the estimate leaves too little usable detail, the full crop is used. Turn this off if your objects blend into the floor.
- **Check foreground colors** compares corresponding pixels in Lab color space, with more tolerance for brightness than hue. Disable it to match across color variants.
- **Smooth boxes and bridge short gaps** tracks overlapping objects of the same category, smooths positions and scores, and carries a missed match for at most one scan when the last observation was within 400 ms.
- **Prefer OpenCL GPU** asks OpenCV to use an available OpenCL GPU for template searches and peak filtering. The overlay shows the selected backend and scan rate. OpenCV can run individual operations on the CPU. Lens falls back to CPU if a GPU is unavailable or GPU matching fails. Performance depends on the driver and library size.

The scan area diagram is a schematic. **Full display** includes the whole primary screen. **Center** trims the edges. Adjust each edge from 0% to 45% to exclude interface elements, then save. Only complete matches inside the selected rectangle are labeled. A smaller region and fewer active templates may help performance. Up to 100 matches appear at once.

Only visible objects can be detected. Other apps on the primary display can also match. Exclusive fullscreen, protected content and some display configurations may prevent capture or drawing. Stop before changing monitors or display scaling. No game inputs are generated.

## Local data

While scanning, the app captures the selected primary display region in memory. It does not save screen frames or upload them. Imported references are copied into %LOCALAPPDATA%\BreakableLens alongside library.json. Removing a reference deletes unused managed copies only. Originals stay in place.

Existing libraries keep their worlds, reference files and settings. On the first launch with an existing library, Lens saves a one-time copy of the metadata as `library-before-detection-settings.json`. This is a backup of the index and settings only. Automatic masks are temporary and never written back to the reference images.

## Build on Windows

Use Python 3.12 x64 in a virtual environment from this folder.

```powershell
python -m pip install -r requirements.txt
python -m PyInstaller --onefile --windowed --name BreakableLens --icon ../src-tauri/icons/icon.ico lens.py
```

