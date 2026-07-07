"""Application-wide configuration and constants."""
import os
from pathlib import Path

APP_NAME = "AnimeBG Remover"
APP_VERSION = "1.0.0"

# Log directory. Windows-only: uses the standard local app-data location.
LOG_DIR = Path.home() / "AppData" / "Local" / APP_NAME / "logs"

# ---------------------------------------------------------------------------
# Models directory: everything lives inside the project folder instead of the
# user's home directory, so the app (and its model weights) stays portable
# and self-contained.
#
#   <project root>/models/rembg/    -> rembg (background removal) ONNX weights
#   <project root>/models/upscale/  -> user-supplied upscaling ONNX models
#
# BASE_DIR resolves to the project root regardless of current working
# directory (parent of the app/ package).
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

MODELS_DIR = BASE_DIR / "models"
REMBG_MODELS_DIR = MODELS_DIR / "rembg"
UPSCALE_MODELS_DIR = MODELS_DIR / "upscale"

REMBG_MODELS_DIR.mkdir(parents=True, exist_ok=True)
UPSCALE_MODELS_DIR.mkdir(parents=True, exist_ok=True)

# rembg reads the U2NET_HOME environment variable to decide where to
# download/cache its ONNX weights. This MUST be set before `rembg` is
# imported anywhere (see app/processing.py), so config.py sets it as soon as
# it is loaded - config is imported before processing in every entry point.
os.environ.setdefault("U2NET_HOME", str(REMBG_MODELS_DIR))

# Supported input image extensions for the file picker.
SUPPORTED_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")

# rembg models available for selection in the UI.
# Key: display label shown in the combo box, Value: rembg model identifier.
# See https://github.com/danielgatis/rembg for the authoritative model list.
AVAILABLE_MODELS = {
    "Anime (isnet-anime) - Recommended": "isnet-anime",
    "General (isnet-general-use)": "isnet-general-use",
    "General (u2net)": "u2net",
    "General Lightweight (u2netp)": "u2netp",
    "Human Segmentation (u2net_human_seg)": "u2net_human_seg",
    "Cloth Segmentation (u2net_cloth_seg)": "u2net_cloth_seg",
    "Object (silueta)": "silueta",
}

DEFAULT_MODEL_LABEL = "Anime (isnet-anime) - Recommended"

# Magic wand defaults
DEFAULT_WAND_TOLERANCE = 32
MAX_WAND_TOLERANCE = 255

# Zoom limits and step factor used by ImageViewer
MIN_ZOOM = 0.1
MAX_ZOOM = 8.0
ZOOM_STEP_FACTOR = 1.25

# Number of prior edits kept for the "Undo Last Edit" action
UNDO_STACK_LIMIT = 10
