"""Application configuration, credential validation, and secret redaction."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass

from dotenv import load_dotenv

# Load environment variables from .env without failing if the file or key is absent.
load_dotenv()

DEFAULT_MODEL_NAME = "gemini-2.5-flash"
MODEL_NAME = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL_NAME
DEFAULT_TIMEOUT_SECONDS = 120.0
MAX_REVIEW_REVISIONS = 2

_PLACEHOLDER_VALUES = {
    "",
    "replace_with_your_own_key",
    "your_api_key_here",
    "changeme",
    "none",
}

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?([A-Za-z0-9\-_\.]{8,})['\"]?"),
)


class ConfigurationError(ValueError):
    """Raised when required application configuration or credentials are missing."""


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for the marketing strategist pipeline."""

    google_api_key: str
    model_name: str = DEFAULT_MODEL_NAME
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_review_revisions: int = MAX_REVIEW_REVISIONS


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Redact known API keys and credential patterns from log or error strings."""
    if not text:
        return text
    sanitized = text
    env_key = os.getenv("GOOGLE_API_KEY", "")
    candidates = [s for s in (*extra_secrets, env_key) if s and len(s) >= 6]
    for secret in candidates:
        sanitized = sanitized.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups >= 2:
            sanitized = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Logging filter that strips credential strings from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure application logger with secret redaction."""
    logger = logging.getLogger("omni_channel_agent")
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)
    else:
        for handler in logger.handlers:
            if not any(isinstance(f, SecretRedactingFilter) for f in handler.filters):
                handler.addFilter(SecretRedactingFilter())
    return logger


def get_api_key() -> str | None:
    """Return the configured GOOGLE_API_KEY if present and non-placeholder."""
    key = os.getenv("GOOGLE_API_KEY")
    if not key:
        return None
    cleaned = key.strip()
    if cleaned.lower() in _PLACEHOLDER_VALUES:
        return None
    return cleaned


def validate_credentials() -> str:
    """Validate that GOOGLE_API_KEY is set and not a placeholder."""
    key = get_api_key()
    if not key:
        raise ConfigurationError(
            "Missing required environment variable 'GOOGLE_API_KEY'. "
            "Copy .env.example to .env and set a valid GOOGLE_API_KEY before running."
        )
    return key


def get_settings(*, require_api_key: bool = True) -> Settings:
    """Load and optionally validate runtime settings from environment variables."""
    api_key = validate_credentials() if require_api_key else (get_api_key() or "")
    model_name = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL_NAME
    timeout_raw = os.getenv("REQUEST_TIMEOUT_SECONDS", "").strip()
    timeout_seconds = DEFAULT_TIMEOUT_SECONDS
    if timeout_raw:
        try:
            timeout_seconds = max(5.0, float(timeout_raw))
        except ValueError as exc:
            raise ConfigurationError(
                f"Invalid REQUEST_TIMEOUT_SECONDS value '{timeout_raw}'. Must be a number."
            ) from exc
    return Settings(
        google_api_key=api_key,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
        max_review_revisions=MAX_REVIEW_REVISIONS,
    )
