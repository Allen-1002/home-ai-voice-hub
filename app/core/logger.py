import logging
from typing import Optional

from app.config import get_settings


def get_logger(name: str) -> logging.Logger:
    settings = get_settings()
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))
    return logger


def sanitize_message(message: str, secrets: Optional[list[str]] = None) -> str:
    secrets = secrets or []
    for secret in secrets:
        if secret:
            message = message.replace(secret, "***")
    return message
