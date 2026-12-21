"""Application configuration loaded from environment variables and .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for Telegram Year Wrapped bot and CLI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = Field(default="", alias="BOT_TOKEN")
    telegram_api_id: int | None = Field(default=None, alias="TELEGRAM_API_ID")
    telegram_api_hash: str | None = Field(default=None, alias="TELEGRAM_API_HASH")
    local_bot_api_url: str | None = Field(default=None, alias="TELEGRAM_BOT_API_URL")

    data_dir: Path = Field(default=Path("data"), alias="DATA_DIR")
    max_upload_mb: int = Field(default=20, alias="MAX_UPLOAD_MB")
    max_uncompressed_mb: int = Field(default=500, alias="MAX_UNCOMPRESSED_MB")
    default_year: int = Field(default=2026, alias="DEFAULT_YEAR")
    max_years_per_import: int = Field(default=5, alias="MAX_YEARS_PER_IMPORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Telegram Mini App (Web App) для клиентской фильтрации по году и упаковки в ZIP
    webapp_url: str | None = Field(default=None, alias="WEBAPP_URL")
    webapp_api_url: str | None = Field(default=None, alias="WEBAPP_API_URL")
    webapp_allowed_origins: str = Field(default="*", alias="WEBAPP_ALLOWED_ORIGINS")
    webapp_host: str = Field(default="127.0.0.1", alias="WEBAPP_HOST")
    webapp_port: int = Field(default=8088, alias="WEBAPP_PORT")
    webapp_enabled: bool = Field(default=True, alias="WEBAPP_ENABLED")
    webapp_max_upload_mb: int = Field(default=30, alias="WEBAPP_MAX_UPLOAD_MB")

    # Донаты и поддержка проекта (Telegram Stars XTR и/или внешняя HTTPS-ссылка)
    donate_stars_enabled: bool = Field(default=True, alias="DONATE_STARS_ENABLED")
    donate_url: str | None = Field(default=None, alias="DONATE_URL")
    donate_support_contact: str | None = Field(default=None, alias="DONATE_SUPPORT_CONTACT")

    @field_validator("telegram_api_id", mode="before")
    @classmethod
    def _empty_int_to_none(cls, value: object) -> object:
        if value in ("", None):
            return None
        return value

    @field_validator(
        "telegram_api_hash",
        "local_bot_api_url",
        "webapp_url",
        "webapp_api_url",
        "donate_url",
        "donate_support_contact",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def donate_url_valid(self) -> bool:
        """Whether an HTTPS external donation URL is configured."""
        return bool(self.donate_url and self.donate_url.strip().lower().startswith("https://"))

    @property
    def donate_enabled(self) -> bool:
        """Whether at least one donation method (Stars or HTTPS link) is enabled."""
        return self.donate_stars_enabled or self.donate_url_valid

    @property
    def mtproto_enabled(self) -> bool:
        """Whether optional Telethon MTProto sync credentials are configured."""
        return bool(self.telegram_api_id and self.telegram_api_hash)

    @property
    def webapp_public_https(self) -> bool:
        """Whether a public HTTPS Mini App URL is configured (required by Telegram Bot API)."""
        return bool(self.webapp_url and self.webapp_url.strip().lower().startswith("https://"))

    @property
    def webapp_max_upload_bytes(self) -> int:
        return self.webapp_max_upload_mb * 1024 * 1024

    @property
    def db_path(self) -> Path:
        return self.data_dir / "wrapped.db"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def temp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def max_upload_bytes(self) -> int:
        if self.local_bot_api_url:
            return 2000 * 1024 * 1024
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_uncompressed_bytes(self) -> int:
        return self.max_uncompressed_mb * 1024 * 1024

    def ensure_dirs(self) -> None:
        """Create required runtime directories if they do not exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    """Load settings from environment / .env."""
    return Settings()
