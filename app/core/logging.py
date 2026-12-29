import logging
import os
import sys

from app.core.config import settings


def setup_logging() -> logging.Logger:
    """Configures structured console logging for the application."""
    log_format = "%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    stream_name = os.environ.get("SMART_ATTENDANCE_LOG_STREAM", "stdout").strip().lower()
    stream = sys.stderr if stream_name == "stderr" else sys.stdout

    logging.basicConfig(
        level=level, format=log_format, handlers=[logging.StreamHandler(stream)], force=True
    )
    return logging.getLogger("smart_attendance")


logger = setup_logging()
