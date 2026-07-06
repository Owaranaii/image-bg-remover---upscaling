"""Background removal processing logic using rembg."""
from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Optional, Tuple

from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal

from app.logger import get_logger

logger = get_logger()

try:
    from rembg import new_session, remove
except ImportError as exc:  # pragma: no cover - surfaced at startup, not testable here
    raise ImportError(
        "rembg is not installed. Run 'pip install rembg[cpu]' (or rembg[gpu]) first."
    ) from exc


@dataclass
class RemovalOptions:
    """Options mapped directly to rembg.remove() parameters. No invented fields."""

    model_name: str = "isnet-anime"
    alpha_matting: bool = False
    alpha_matting_foreground_threshold: int = 240
    alpha_matting_background_threshold: int = 10
    alpha_matting_erode_size: int = 10
    only_mask: bool = False
    post_process_mask: bool = False
    background_color: Optional[Tuple[int, int, int, int]] = None  # RGBA; None = transparent


class BackgroundRemover:
    """Thin wrapper around rembg session management and removal calls.

    The rembg session (which holds the loaded ONNX model) is cached and only
    rebuilt when the requested model changes, avoiding repeated disk/model
    loads on every removal.
    """

    def __init__(self) -> None:
        self._session = None
        self._session_model_name: Optional[str] = None

    def _get_session(self, model_name: str):
        if self._session is None or self._session_model_name != model_name:
            logger.info("Loading rembg model: %s", model_name)
            self._session = new_session(model_name)
            self._session_model_name = model_name
        return self._session

    def remove_background(self, image: Image.Image, options: RemovalOptions) -> Image.Image:
        """Run background removal on a PIL image and return the result as an RGBA PIL image."""
        session = self._get_session(options.model_name)

        buffer = io.BytesIO()
        image.convert("RGBA").save(buffer, format="PNG")
        input_bytes = buffer.getvalue()

        logger.info(
            "Removing background | model=%s alpha_matting=%s only_mask=%s "
            "post_process=%s bgcolor=%s",
            options.model_name,
            options.alpha_matting,
            options.only_mask,
            options.post_process_mask,
            options.background_color,
        )

        output_bytes = remove(
            input_bytes,
            session=session,
            alpha_matting=options.alpha_matting,
            alpha_matting_foreground_threshold=options.alpha_matting_foreground_threshold,
            alpha_matting_background_threshold=options.alpha_matting_background_threshold,
            alpha_matting_erode_size=options.alpha_matting_erode_size,
            only_mask=options.only_mask,
            post_process_mask=options.post_process_mask,
            bgcolor=options.background_color,
        )

        result_image = Image.open(io.BytesIO(output_bytes))
        result_image.load()
        return result_image


class RemovalWorker(QObject):
    """Runs background removal on a worker thread to keep the UI responsive."""

    finished = Signal(object)  # emits a PIL.Image.Image
    error = Signal(str)

    def __init__(self, remover: BackgroundRemover, image: Image.Image, options: RemovalOptions) -> None:
        super().__init__()
        self._remover = remover
        self._image = image
        self._options = options

    def run(self) -> None:
        try:
            result = self._remover.remove_background(self._image, self._options)
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            logger.exception("Background removal failed")
            self.error.emit(str(exc))


def start_removal_thread(remover: BackgroundRemover, image: Image.Image, options: RemovalOptions):
    """Create and start a QThread + RemovalWorker pair.

    Returns (thread, worker) - the caller MUST keep references to both alive
    for the duration of the operation (e.g. as instance attributes), otherwise
    Qt may garbage-collect them mid-run.
    """
    thread = QThread()
    worker = RemovalWorker(remover, image, options)
    worker.moveToThread(thread)

    thread.started.connect(worker.run)
    worker.finished.connect(thread.quit)
    worker.error.connect(thread.quit)

    return thread, worker
