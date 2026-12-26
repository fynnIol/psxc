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

## Match scores

The percentage is a normalized grayscale template match with a color difference penalty. It does not represent the probability a label is correct. The 82% default is a starting point. Increase the threshold for fewer false matches. Lower it if correct objects are missed. Multiple sizes compares 80%, 100% and 125% of each reference. Disable it or use fewer references if scans lag. The overlay shows up to 100 matches and overlapping candidates compete by score.

Only visible objects can be detected. Other apps on the primary display can also match. Exclusive fullscreen, protected content and some display configurations may prevent capture or drawing. Stop before changing monitors or display scaling. No game inputs are generated.

## Local data

While scanning, the app processes the entire primary display in memory. It does not save screen frames or upload them. Imported references are copied into %LOCALAPPDATA%\BreakableLens alongside library.json. Removing a reference deletes unused managed copies only. Originals stay in place.

## Build on Windows

Use Python 3.12 x64 in a virtual environment from this folder.

```powershell
python -m pip install -r requirements.txt
python -m PyInstaller --onefile --windowed --name BreakableLens --icon ../src-tauri/icons/icon.ico lens.py
```

