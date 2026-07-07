# Anime Background Remover (Windows 11)

A PySide6 desktop UI for removing image backgrounds with [rembg](https://github.com/danielgatis/rembg),
tuned primarily for anime/illustration art via the `isnet-anime` model.

## Setup

1. Install Python 3.9–3.11 (rembg/onnxruntime compatibility is best in this range).
2. From the project folder, create a virtual environment and install dependencies:

   ```powershell
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Run the app:

   ```powershell
   python main.py
   ```

On first use of a given model, rembg will automatically download its ONNX weights
into `models/rembg/` **inside the project folder** (not your user profile). This
requires an internet connection the first time each model is used; subsequent
runs use the cached weights.

## Project layout

```
anime_bg_remover/
├── main.py                # Entry point
├── requirements.txt
├── models/
│   ├── rembg/              # Background-removal ONNX weights (auto-downloaded here)
│   └── upscale/             # Drop your own upscaling .onnx model(s) here
└── app/
    ├── config.py           # Constants, model list, wand/zoom defaults, models dir
    ├── logger.py           # Logging setup (writes to %LOCALAPPDATA%\AnimeBG Remover\logs)
    ├── processing.py        # rembg wrapper + QThread worker
    ├── selection.py          # Magic wand flood-fill + remove/keep-selection array ops
    ├── upscaling.py           # ONNX model detection + generic upscaling inference
    ├── widgets.py             # ImageViewer: zoom, click-to-select, selection overlay
    └── main_window.py          # Main window: menu, tabs, control panels, image panels
```

## Features

- **Two tabs**: "Background Removal" (original workflow) and "Upscale" (new).
- **Left panel (~25%)**: file picker, model selection, alpha matting parameters,
  output options (mask-only, post-process mask, background color fill), a full
  Magic Wand tool, and Remove/Save actions.
- **Right panel (~75%)**: original image and background-removed result side by side,
  each independently zoomable/pannable, with a checkerboard behind transparent areas.
- **Threaded processing**: background removal and upscaling both run off the UI
  thread so the window stays responsive; the loaded rembg model session is cached
  and reused across runs unless you switch models.
- **Self-contained models**: all model weights (rembg's downloaded weights and
  any upscaling models you add) live under `models/` inside the project folder,
  not in your user profile.

### Window controls

- The app always launches full screen, which hides the OS title bar (and its
  minimize/close buttons) on most platforms, so in-app **minimize (`–`)** and
  **close (`✕`)** buttons are provided in the top-right corner of the menu bar.
- Press **F11** or **Esc** to toggle between full screen and a normal window
  (e.g. to reach OS window controls) at any time.

### Zoom

- Each image panel has its own `-` / `+` / `Fit` buttons and a live zoom percentage.
- **Plain mouse wheel** (no modifier needed) zooms in/out over either panel;
  panning is via the scrollbars.
- Zoom range is 10%–800% (`MIN_ZOOM` / `MAX_ZOOM` in `config.py`).
- Zoom is per-panel and manual — there's no "sync zoom between panels" or
  auto-refit-on-window-resize; use "Fit" to re-center after resizing the window.

### Full screen

- The app always launches full screen (`window.showFullScreen()` in `main.py`).
- Press **F11** or **Esc** to toggle back to a normal window (e.g. to reach OS
  window controls) and again to return to full screen.

### Magic Wand

1. Check **"Enable Magic Wand"** — the cursor becomes a crosshair over the
   **Original** panel (selection is intentionally scoped to the original
   image — you pick a region by its true, unedited color, and that selection
   is then applied to the result).
2. Click a pixel to flood-fill select the connected region of similar color
   (adjust **Tolerance** with the 0–255 horizontal slider, before or after —
   re-clicking re-selects).
3. **Shift+Click** adds another region to the current selection instead of
   replacing it.
4. The selection is shown as a translucent orange overlay on the **Original**
   panel; it does not alter the actual image until you act on it.
5. **Remove Selected** clears the alpha of the selected pixels in the result
   (cuts them out). **Keep Selection** does the opposite: it restores the
   selected pixels from the original image into the result at full opacity,
   *in addition to* whatever the result already contains — nothing outside
   the selection is cleared. This is handy for adding back a piece the
   auto-removal (or a previous edit) cut away by mistake.
6. **Clear Selection** discards the current selection without editing anything.
7. **Undo Last Edit** reverts the most recent Remove/Keep-selection action (up
   to `UNDO_STACK_LIMIT = 10` steps, in-memory only — not persisted to disk).

Selection matching is based on RGB color distance only (alpha is ignored), using
4-connected flood fill (`scipy.ndimage.label`), so it won't jump across
disconnected regions of similar color — click each region separately (or
Shift+Click each one) if you need to select several at once.

### Upscale tab

- **No model is bundled or downloaded.** Drop your own `.onnx` super-resolution
  model file(s) (e.g. a Real-ESRGAN / ESRGAN anime export, waifu2x ONNX export,
  etc.) into `models/upscale/`, then click **Refresh** in the tab to detect them.
- Pick a detected model from the dropdown, **Open Image...**, then **Upscale**.
  Inference runs on a worker thread via `onnxruntime` so the UI stays responsive.
- **Save Result...** writes the upscaled image as PNG.
- The module (`app/upscaling.py`) only assumes a common single-input,
  single-output image tensor layout; unusual architectures (multiple
  inputs/outputs, non-image tensors) aren't guaranteed to work.

## Known limitations / trade-offs

- **Magic Wand selection is single-tool (flood fill only)** — there's no
  rectangle/lasso/brush selection; adding those would be straightforward to
  layer on top of the same `selection.py` + overlay mechanism if needed later.
- **Drag-and-drop is not implemented** — file selection is via the "Open Image..."
  button / `Ctrl+O` only, per your explicit choice (keeps dependencies minimal).
- **Windows-only**: log paths assume `%LOCALAPPDATA%`; no cross-platform checks
  were added intentionally.
- **Model downloads**: the first run of any given model requires internet access
  to fetch the ONNX weights; there's no offline/bundled-model handling.
- **Output format**: "Save Result" always writes PNG (needed to preserve the alpha
  channel produced by background removal).
- **Upscale tab has no bundled model**: `models/upscale/` starts empty by
  design — you must supply your own `.onnx` super-resolution model. The
  wrapper in `app/upscaling.py` handles common single-input/single-output
  image tensor layouts; it does not do tiling for very large images, so
  extremely large inputs are run through the model in one shot and may be
  slow or memory-heavy depending on the model.
- **New dependency**: `scipy` was added (for the wand's flood-fill labeling) —
  make sure to re-run `pip install -r requirements.txt` after pulling this update.
