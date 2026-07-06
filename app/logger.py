"""Centralized logging configuration."""
import logging
import sys

from app.config import APP_NAME, LOG_DIR


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure and return the application logger (file + console handlers)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"{APP_NAME.replace(' ', '_').lower()}.log"

    logger = logging.getLogger(APP_NAME)
    logger.setLevel(level)
    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger


def get_logger() -> logging.Logger:
    """Retrieve the already-configured application logger."""
    return logging.getLogger(APP_NAME)
