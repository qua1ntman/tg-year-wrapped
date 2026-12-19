"""Telegram Mini App (Web App) server and client-side export shrinker."""

from tg_wrapped.webapp.auth import WebAppAuthError, WebAppUser, validate_init_data

__all__ = [
    "WebAppAuthError",
    "WebAppUser",
    "validate_init_data",
]
