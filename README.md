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
to `%USERPROFILE%\.u2net\`. This requires an internet connection the first time
each model is used; subsequent runs use the cached weights.

## Project layout

```
anime_bg_remover/
├── main.py                # Entry point
├── requirements.txt
└── app/
    ├── config.py           # Constants, model list, wand/zoom defaults
    ├── logger.py           # Logging setup (writes to %LOCALAPPDATA%\AnimeBG Remover\logs)
    ├── processing.py        # rembg wrapper + QThread worker
    ├── selection.py          # Magic wand flood-fill + remove/keep-only array ops (numpy/scipy)
    ├── widgets.py             # ImageViewer: zoom, click-to-select, selection overlay
    └── main_window.py          # Main window: menu, control panel, image panels
```

## Features

- **Left panel (~25%)**: file picker, model selection, alpha matting parameters,
  output options (mask-only, post-process mask, background color fill), a full
  Magic Wand tool, and Remove/Save actions.
- **Right panel (~75%)**: original image and background-removed result side by side,
  each independently zoomable/pannable, with a checkerboard behind transparent areas.
- **Threaded processing**: background removal runs off the UI thread so the window
  stays responsive; the loaded rembg model session is cached and reused across runs
  unless you switch models.

### Zoom

- Each image panel has its own `-` / `+` / `Fit` buttons and a live zoom percentage.
- **Ctrl + mouse wheel** zooms in/out over either panel; plain wheel/scrollbars pan.
- Zoom range is 10%–800% (`MIN_ZOOM` / `MAX_ZOOM` in `config.py`).
- Zoom is per-panel and manual — there's no "sync zoom between panels" or
  auto-refit-on-window-resize; use "Fit" to re-center after resizing the window.

### Magic Wand

1. Check **"Enable Magic Wand"** — the cursor becomes a crosshair over the
   **Background Removed** panel (selection is intentionally scoped to the result
   image, since that's what you're editing).
2. Click a pixel to flood-fill select the connected region of similar color
   (adjust **Tolerance**, 0–255, before or after — re-clicking re-selects).
3. **Shift+Click** adds another region to the current selection instead of
   replacing it.
4. The selection is shown as a translucent orange overlay; it does not alter
   the actual image until you act on it.
5. **Remove Selected** clears the alpha of the selected pixels (cuts them out).
   **Keep Only Selected** does the opposite (clears everything *except* the
   selection) — handy for isolating a piece the auto-removal missed.
6. **Clear Selection** discards the current selection without editing anything.
7. **Undo Last Edit** reverts the most recent Remove/Keep-only action (up to
   `UNDO_STACK_LIMIT = 10` steps, in-memory only — not persisted to disk).

Selection matching is based on RGB color distance only (alpha is ignored), using
4-connected flood fill (`scipy.ndimage.label`), so it won't jump across
disconnected regions of similar color — click each region separately (or
Shift+Click each one) if you need to select several at once.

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
- **New dependency**: `scipy` was added (for the wand's flood-fill labeling) —
  make sure to re-run `pip install -r requirements.txt` after pulling this update.
