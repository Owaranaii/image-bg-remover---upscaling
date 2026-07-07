"""Generic ONNX-based image upscaling (super-resolution).

This module deliberately does NOT bundle, download, or train any model.
It only:
  1. Detects .onnx model files the user has placed in `UPSCALE_MODELS_DIR`
     (see app/config.py), and
  2. Runs whichever one the user picks, via onnxruntime, on a full image.

Compatible with common single-image super-resolution ONNX exports (e.g.
Real-ESRGAN / ESRGAN anime models, waifu2x ONNX exports, and similar) that
take one NCHW RGB float tensor in and return one larger NCHW/HWC RGB float
tensor out. Exotic architectures with multiple inputs/outputs or unusual
tensor layouts are not guaranteed to work - the output shape is inspected
at runtime rather than assumed.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np
from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal

from app.config import UPSCALE_MODELS_DIR
from app.logger import get_logger

logger = get_logger()

try:
    import onnxruntime as ort
except ImportError as exc:  # pragma: no cover - surfaced at startup, not testable here
    raise ImportError(
        "onnxruntime is not installed. Run 'pip install onnxruntime' first."
    ) from exc


@dataclass(frozen=True)
class UpscaleModelInfo:
    """A detected ONNX model file, ready to be loaded on demand."""

    name: str
    path: Path


def detect_upscale_models(directory: Optional[Path] = None) -> List[UpscaleModelInfo]:
    """Scan `directory` (default: UPSCALE_MODELS_DIR) for `*.onnx` files.

    Nothing is downloaded, bundled, or assumed to exist - this purely
    reports whatever the user has already dropped into the folder, sorted
    alphabetically by file name.
    """
    directory = directory or UPSCALE_MODELS_DIR
    if not directory.exists():
        return []
    return [UpscaleModelInfo(name=p.stem, path=p) for p in sorted(directory.glob("*.onnx"))]


class OnnxUpscaler:
    """Loads one ONNX super-resolution model and runs it on a full image.

    The session (loaded model) is cached per instance; construct a new
    `OnnxUpscaler` (or call `load`) when the user switches models.
    """

    def __init__(self) -> None:
        self._session: Optional["ort.InferenceSession"] = None
        self._loaded_path: Optional[Path] = None
        self._input_name: Optional[str] = None

    @property
    def loaded_model_path(self) -> Optional[Path]:
        return self._loaded_path

    def load(self, model_path: Path) -> None:
        if self._loaded_path == model_path and self._session is not None:
            return
        logger.info("Loading upscale model: %s", model_path)
        self._session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self._input_name = self._session.get_inputs()[0].name
        self._loaded_path = model_path

    def upscale(self, image: Image.Image) -> Image.Image:
        """Run the loaded model on `image` and return the upscaled RGB result.

        Raises RuntimeError if no model has been loaded yet.
        """
        if self._session is None or self._input_name is None:
            raise RuntimeError("No upscale model loaded. Call load() first.")

        rgb_image = image.convert("RGB")
        array = np.asarray(rgb_image).astype(np.float32) / 255.0  # H, W, 3
        tensor = np.transpose(array, (2, 0, 1))[None, ...].astype(np.float32)  # 1, 3, H, W

        logger.info("Running upscale inference on %dx%d image", *rgb_image.size)
        outputs = self._session.run(None, {self._input_name: tensor})
        output = outputs[0]

        return self._postprocess(output)

    @staticmethod
    def _postprocess(output: np.ndarray) -> Image.Image:
        """Normalize a handful of common ONNX SR output layouts to an RGB image."""
        if output.ndim == 4:
            output = output[0]  # drop batch dim -> (C, H, W) or (H, W, C)

        if output.ndim != 3:
            raise RuntimeError(f"Unexpected model output shape: {output.shape}")

        # (C, H, W) -> (H, W, C) when the channel axis is first and small.
        if output.shape[0] in (1, 3) and output.shape[-1] not in (1, 3):
            output = np.transpose(output, (1, 2, 0))

        if output.shape[-1] == 1:
            output = np.repeat(output, 3, axis=-1)
        elif output.shape[-1] > 3:
            output = output[:, :, :3]

        # Outputs may be in [0, 1] or [0, 255] depending on the model.
        if output.max() > 1.5:
            output = output / 255.0
        output = np.clip(output, 0.0, 1.0)

        output_uint8 = np.round(output * 255.0).astype(np.uint8)
        return Image.fromarray(output_uint8, mode="RGB")


class UpscaleWorker(QObject):
    """Runs upscaling on a worker thread to keep the UI responsive."""

    finished = Signal(object)  # emits a PIL.Image.Image
    error = Signal(str)

    def __init__(self, upscaler: OnnxUpscaler, model_path: Path, image: Image.Image) -> None:
        super().__init__()
        self._upscaler = upscaler
        self._model_path = model_path
        self._image = image

    def run(self) -> None:
        try:
            self._upscaler.load(self._model_path)
            result = self._upscaler.upscale(self._image)
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            logger.exception("Upscaling failed")
            self.error.emit(str(exc))


def start_upscale_thread(upscaler: OnnxUpscaler, model_path: Path, image: Image.Image):
    """Create and start a QThread + UpscaleWorker pair.

    Returns (thread, worker) - the caller MUST keep references to both alive
    for the duration of the operation (e.g. as instance attributes), otherwise
    Qt may garbage-collect them mid-run.
    """
    thread = QThread()
    worker = UpscaleWorker(upscaler, model_path, image)
    worker.moveToThread(thread)

    thread.started.connect(worker.run)
    worker.finished.connect(thread.quit)
    worker.error.connect(thread.quit)

    return thread, worker
