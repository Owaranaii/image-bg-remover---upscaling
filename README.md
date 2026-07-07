# Anime Background Remover (Windows 11)

A PySide6 desktop UI for removing image backgrounds with [rembg](https://github.com/danielgatis/rembg),
tuned primarily for anime/illustration art via the `isnet-anime` model. It also
includes a simple ONNX-based image upscaling tab.

This README is split into two parts:

- **[User Guide](#user-guide)** — installing and using the app, for anyone who
  just wants to remove backgrounds or upscale images.
- **[Technical Guide](#technical-guide)** — architecture, module responsibilities,
  and extension points, for anyone modifying the code.

---

## User Guide

### Setup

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

### The window

- The app opens as a normal, resizable window with the standard Windows title
  bar — minimize, maximize/restore, and close buttons are always available
  there, and you can resize the window from any edge or corner, or maximize it.
- Press **F11** (or **Esc**) to toggle full screen if you want to hide the
  title bar and taskbar temporarily; press it again to return to the normal
  window.

### Background Removal tab

1. **Open Image...** (`Ctrl+O`), or **drag and drop** an image file straight onto
   the **Original** panel, to load a source image.
2. Pick a **Model** — `isnet-anime` is recommended for anime/illustration art;
   other general-purpose and specialized models are also available.
3. Optionally enable **Alpha Matting** for softer, more accurate edges on
   difficult images, and tune its thresholds.
4. Optionally set **Output Options**: mask-only output, mask post-processing
   (edge smoothing), or filling the background with a solid color instead of
   transparency.
5. Click **Remove Background**. The result appears in the right-hand panel
   next to the original.
6. **Save Result...** writes the output as a PNG (to preserve transparency).

#### Magic Wand (touch-up tool)

1. Check **Enable Magic Wand** — the cursor becomes a crosshair over the
   **Original** panel. Selection is based on the original, unedited image so
   your picks are unaffected by prior edits.
2. Click a pixel to select the connected region of similar color (flood fill).
   Adjust **Tolerance** (0–255) to widen or narrow the color match.
3. **Shift+Click** adds another region to the current selection.
4. The selection shows as a translucent orange overlay; it doesn't change the
   image until you act on it.
5. **Remove Selected** erases (makes transparent) the selected pixels in the
   result. **Keep Selection** restores the selected pixels from the original
   image into the result at full opacity, *in addition to* what's already
   there — nothing outside the selection is cleared. Useful for restoring a
   piece that automatic removal cut away by mistake.
6. **Clear Selection** discards the current selection without editing anything.
7. **Undo Last Edit** reverts the most recent Remove/Keep action (up to the
   last 10 edits, in-memory only — not saved to disk).

Selection matching uses RGB color distance only (alpha is ignored) with
4-connected flood fill, so it won't jump across disconnected regions of
similar color — click or Shift+Click each region separately if you need
several at once.

### Upscale tab

- **No model is bundled or downloaded.** Drop your own `.onnx` super-resolution
  model file(s) (e.g. a Real-ESRGAN / ESRGAN anime export, waifu2x ONNX export,
  etc.) into `models/upscale/`, then click **Refresh** to detect them.
- Pick a detected model, **Open Image...**, then **Upscale**. Inference runs
  on a background thread so the window stays responsive. Long model file
  names are truncated with "..." in the dropdown; hover an entry (open or
  closed) to see its full name as a tooltip.
- **Save Result...** writes the upscaled image as PNG.

### Zoom & navigation

- Each image panel has its own `-` / `+` / `Fit` buttons and a live zoom
  percentage.
- Plain mouse wheel (no modifier needed) zooms in/out over either panel.
- **Click and drag the image** to pan around it — the cursor becomes an open
  hand, and a closed hand while dragging (on the Original panel, a quick
  click without moving still triggers the Magic Wand instead of a pan).
- Zoom range is 10%–800%. Zoom is per-panel and manual — use **Fit** to
  re-center after resizing the window.

### Known limitations

- Magic Wand is flood-fill only — no rectangle/lasso/brush selection.
- No drag-and-drop; loading a file is via **Open Image...** / `Ctrl+O` only.
- Windows-only log paths (`%LOCALAPPDATA%`); no other OS-specific handling.
- Model downloads require an internet connection the first time a given
  rembg model is used.
- **Save Result** always writes PNG, to preserve the alpha channel.
- The upscale wrapper does not tile large images, so very large inputs run
  through the model in a single pass and may be slow or memory-heavy.

---

## Technical Guide

### Project layout

```
anime_bg_remover/
├── main.py                # Entry point: creates QApplication + MainWindow
├── requirements.txt
├── models/
│   ├── rembg/              # Background-removal ONNX weights (auto-downloaded here)
│   └── upscale/             # User-supplied upscaling .onnx model(s)
└── app/
    ├── config.py           # Constants, model list, wand/zoom defaults, models dir
    ├── logger.py           # Logging setup (writes to %LOCALAPPDATA%\AnimeBG Remover\logs)
    ├── processing.py        # rembg wrapper + QThread worker for background removal
    ├── selection.py          # Magic wand flood-fill + remove/keep-selection array ops
    ├── upscaling.py           # ONNX model detection + generic upscaling inference
    ├── widgets.py             # ImageViewer: zoom, click-to-select, selection overlay
    └── main_window.py          # Main window: menu, tabs, control panels, image panels
```

### Architecture overview

- **`main.py`** builds the `QApplication`, applies the `Fusion` style, and
  shows `MainWindow` as a normal window (`window.show()`), so the app relies
  on the OS-native title bar for minimize/maximize/close and standard edge/
  corner resizing rather than any custom chrome.
- **`MainWindow`** (`app/main_window.py`) owns all UI construction and event
  wiring for both tabs. It holds no image-processing logic itself — it calls
  into `processing.py`, `selection.py`, and `upscaling.py` and updates the
  view in response to their results/signals.
- **Threading**: both background removal (`processing.py`) and upscaling
  (`upscaling.py`) run their work in a `QObject` worker moved to a `QThread`
  (`start_removal_thread` / `start_upscale_thread`), keeping the UI
  responsive. `MainWindow` must keep references to the thread/worker pair
  alive for the duration of the run (stored as instance attributes) or Qt
  may garbage-collect them mid-operation.
- **Model caching**: `BackgroundRemover` and `OnnxUpscaler` each cache their
  loaded session and only reload when the requested model changes.
- **Self-contained models**: `config.py` resolves `BASE_DIR` from its own
  file location (not the current working directory) so `models/rembg/` and
  `models/upscale/` always live inside the project folder regardless of
  where the app is launched from. `U2NET_HOME` is set as soon as `config.py`
  is imported, before `rembg` itself is imported anywhere, since rembg reads
  that variable at import time.
- **Selection/edit model**: `selection.py` is pure NumPy/SciPy with no Qt
  dependency, operating on RGBA arrays. `MainWindow` converts between PIL
  images and NumPy arrays at the boundary and maintains a bounded undo stack
  (`UNDO_STACK_LIMIT` in `config.py`) of full-resolution result snapshots.
- **`widgets.ImageViewer`** renders a checkerboard background composited with
  the image and an optional translucent selection overlay, all pre-rendered
  at full resolution (`_rebuild_full_res_pixmap`) and then scaled per zoom
  level (`_render`) so zooming doesn't require recompositing.
- **Pan vs. click-to-select**: `_ImageCanvas` (in `widgets.py`) distinguishes
  a plain click from a pan drag by a small movement threshold
  (`_DRAG_THRESHOLD_PX`) — if the mouse moves past it before release, the
  gesture becomes a pan (translated into scrollbar movement by
  `ImageViewer._on_canvas_dragged`) instead of emitting `clicked`/
  `pixel_clicked`. The magic wand's crosshair cursor is layered on top of
  this via `_ImageCanvas.set_idle_cursor`, which the pan logic restores to
  after each drag.
- **Drag-and-drop opening**: `_ZoomableScrollArea` optionally accepts file
  drops and emits `file_dropped`; `ImageViewer` relays this as its own
  `file_dropped` signal when constructed with `accept_drops=True`. Only the
  Original panel's viewer opts in (`_build_image_panel` in
  `main_window.py`); `MainWindow._load_image_file` is the shared path used
  by both the file dialog and drag-and-drop.

### UI layout notes

- The left-side control panel in each tab is built inside a `QScrollArea` so
  it stays usable at the app's minimum window size.
- The Alpha Matting form (`QFormLayout`) uses `WrapAllRows`, stacking each
  label above its field instead of side-by-side, so labels don't get
  squeezed or truncated in the narrow panel.
- Both model combo boxes go through `MainWindow._configure_elided_combo`,
  which fixes their width (`AdjustToMinimumContentsLengthWithIcon` +
  `setMinimumContentsLength`) so a long item (e.g. a long `.onnx` file name)
  can't stretch the combo box or the panel around it; the displayed/listed
  text elides with "..." and the full text is available as a tooltip.
- Full screen (`F11`/`Esc`, see `MainWindow.keyPressEvent`) is a user-toggled
  convenience, not the default launch state — the window always starts in
  normal, resizable mode.

### Extension points

- **New rembg models**: add an entry to `AVAILABLE_MODELS` in `config.py`
  (display label → rembg model identifier); no other code changes needed.
- **New selection tools**: layer on top of the same mask + overlay mechanism
  in `selection.py` / `widgets.ImageViewer.set_selection_overlay`.
- **New upscaling backends**: `upscaling.py`'s pre/post-processing assumes a
  single-input, single-output NCHW/HWC RGB tensor; unusual architectures
  (multiple inputs/outputs, non-image tensors) will need adjustments to
  `OnnxUpscaler._postprocess` and `upscale`.

### Dependencies

See `requirements.txt`. Notably `scipy` is used only for the wand's
flood-fill labeling (`scipy.ndimage.label`).
