"""Application configuration, credential validation, Streamlit secrets support, and secret redaction."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass

from dotenv import load_dotenv

# Load environment variables from local .env without failing if the file or key is absent.
load_dotenv()

DEFAULT_MODEL_NAME = "gemini-3.5-flash-lite"
MODEL_NAME = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL_NAME
DEFAULT_TIMEOUT_SECONDS = 120.0
MAX_REVIEW_REVISIONS = 2

_PLACEHOLDER_VALUES = {
    "",
    "replace_with_your_own_key",
    "replace_with_your_tavily_key",
    "your_api_key_here",
    "changeme",
    "none",
}

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"AQ\.[0-9A-Za-z\-_.]{16,}"),
    re.compile(r"tvly-[0-9A-Za-z\-_]{10,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?([A-Za-z0-9\-_\.]{8,})['\"]?"),
)


class ConfigurationError(ValueError):
    """Raised when required application configuration or credentials are missing."""


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for the marketing strategist pipeline."""

    google_api_key: str
    tavily_api_key: str = ""
    model_name: str = DEFAULT_MODEL_NAME
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_review_revisions: int = MAX_REVIEW_REVISIONS


def _read_streamlit_secret(name: str) -> str | None:
    """Safely read a secret from Streamlit `st.secrets` when running in Streamlit."""
    try:
        import streamlit as st

        secrets = getattr(st, "secrets", None)
        if secrets is None:
            return None
        value = secrets.get(name)
        if value is not None:
            return str(value)
    except Exception:
        return None
    return None


def _get_config_value(name: str) -> str | None:
    """Read configuration from environment variables first, falling back to Streamlit secrets."""
    env_val = os.getenv(name)
    if env_val is not None and env_val.strip():
        return env_val.strip()
    secret_val = _read_streamlit_secret(name)
    if secret_val is not None and secret_val.strip():
        return secret_val.strip()
    return None


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Redact known API keys and credential patterns from log or error strings."""
    if not text:
        return text
    sanitized = text
    env_google_key = _get_config_value("GOOGLE_API_KEY") or ""
    env_tavily_key = _get_config_value("TAVILY_API_KEY") or ""
    candidates = [
        s
        for s in (*extra_secrets, env_google_key, env_tavily_key)
        if s and len(s) >= 6
    ]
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
    key = _get_config_value("GOOGLE_API_KEY")
    if not key:
        return None
    cleaned = key.strip()
    if cleaned.lower() in _PLACEHOLDER_VALUES:
        return None
    return cleaned


def get_tavily_api_key() -> str | None:
    """Return the configured TAVILY_API_KEY if present and non-placeholder."""
    key = _get_config_value("TAVILY_API_KEY")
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
            "Missing required credential 'GOOGLE_API_KEY'. "
            "Set GOOGLE_API_KEY in local .env or Streamlit secrets before running live campaigns."
        )
    return key


def get_settings(*, require_api_key: bool = True) -> Settings:
    """Load and optionally validate runtime settings from environment or Streamlit secrets."""
    api_key = validate_credentials() if require_api_key else (get_api_key() or "")
    tavily_key = get_tavily_api_key() or ""
    model_name = _get_config_value("GEMINI_MODEL") or DEFAULT_MODEL_NAME
    timeout_raw = _get_config_value("REQUEST_TIMEOUT_SECONDS") or ""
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
        tavily_api_key=tavily_key,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
        max_review_revisions=MAX_REVIEW_REVISIONS,
    )
