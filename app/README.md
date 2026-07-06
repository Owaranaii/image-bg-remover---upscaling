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
    ├── config.py           # Constants, model list
    ├── logger.py           # Logging setup (writes to %LOCALAPPDATA%\AnimeBG Remover\logs)
    ├── processing.py        # rembg wrapper + QThread worker
    ├── widgets.py            # ImageViewer (checkerboard transparency display)
    └── main_window.py         # Main window: menu, control panel, image panels
```

## Features

- **Left panel (~25%)**: file picker, model selection, alpha matting parameters,
  output options (mask-only, post-process mask, background color fill),
  a "Magic Wand" placeholder button, and Remove/Save actions.
- **Right panel (~75%)**: original image and background-removed result side by side,
  each independently scrollable/scaled, with a checkerboard behind transparent areas.
- **Threaded processing**: background removal runs off the UI thread so the window
  stays responsive; the loaded rembg model session is cached and reused across runs
  unless you switch models.

## Known limitations / trade-offs

- **Magic Wand / manual selection is a placeholder only** — clicking it shows an
  informational dialog. No selection or manual masking logic is implemented, per
  the current requirements.
- **Drag-and-drop is not implemented** — file selection is via the "Open Image..."
  button / `Ctrl+O` only, per your explicit choice (keeps dependencies minimal).
- **Windows-only**: log paths assume `%LOCALAPPDATA%`; no cross-platform checks
  were added intentionally.
- **Model downloads**: the first run of any given model requires internet access
  to fetch the ONNX weights; there's no offline/bundled-model handling.
- **Output format**: "Save Result" always writes PNG (needed to preserve the alpha
  channel produced by background removal).
