class AppError(Exception):
    """Base exception for application errors."""


class ConfigError(AppError):
    """Raised when configuration is invalid or missing."""
