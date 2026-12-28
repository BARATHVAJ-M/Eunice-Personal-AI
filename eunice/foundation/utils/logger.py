"""Structured, Secret-Masking Logger for EUNICE."""
import logging
from logging.handlers import RotatingFileHandler
import os
import sys


class SecretMaskingFormatter(logging.Formatter):
    """Formatter that automatically redacts sensitive credentials from logs."""

    def format(self, record):
        orig_msg = super().format(record)
        try:
            from eunice.foundation.config import settings
            return settings.mask_secret(orig_msg)
        except Exception:
            return orig_msg


def _resolve_log_path() -> str:
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    configured = "storage/eunice.log"
    try:
        from eunice.foundation.config import settings
        configured = settings.paths.logs_file or configured
    except Exception:
        pass
    return configured if os.path.isabs(configured) else os.path.join(base_dir, configured)


def setup_logger(name: str = "EUNICE") -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(logging.INFO)
        console_fmt = SecretMaskingFormatter("[%(asctime)s] [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S")
        ch.setFormatter(console_fmt)
        logger.addHandler(ch)

        log_path = _resolve_log_path()
        os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)

        fh = RotatingFileHandler(log_path, maxBytes=5_000_000, backupCount=3, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        file_fmt = SecretMaskingFormatter("[%(asctime)s] [%(levelname)s] [%(filename)s:%(lineno)d]: %(message)s")
        fh.setFormatter(file_fmt)
        logger.addHandler(fh)

    return logger


logger = setup_logger()
eunice_logger = logger
