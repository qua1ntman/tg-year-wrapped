"""Cryptographic validation of Telegram Mini App initData (HMAC-SHA256)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl


class WebAppAuthError(ValueError):
    """Raised when Telegram Mini App initData is missing, invalid, or expired."""


@dataclass(slots=True)
class WebAppUser:
    """Verified Telegram user extracted from Mini App initData."""

    id: int
    first_name: str = ""
    last_name: str = ""
    username: str | None = None

    @property
    def full_name(self) -> str:
        full = f"{self.first_name} {self.last_name}".strip()
        return full or self.username or str(self.id)


def validate_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age_seconds: int = 86400,
    now_ts: int | None = None,
) -> WebAppUser:
    """Validate Telegram WebApp initData according to official Bot API spec.

    Reference: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
    """
    if not bot_token or not bot_token.strip():
        raise WebAppAuthError("BOT_TOKEN не задан на сервере.")
    if not init_data or not init_data.strip():
        raise WebAppAuthError("Отсутствует подпись Telegram initData.")

    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    provided_hash = pairs.pop("hash", None)
    if not provided_hash:
        raise WebAppAuthError("В initData отсутствует поле hash.")

    auth_date_raw = pairs.get("auth_date")
    if not auth_date_raw:
        raise WebAppAuthError("В initData отсутствует поле auth_date.")

    user_raw = pairs.get("user")
    if not user_raw:
        raise WebAppAuthError("В initData отсутствует поле user.")

    data_check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, provided_hash.lower()):
        raise WebAppAuthError("Неверная криптографическая подпись initData.")

    try:
        auth_date = int(auth_date_raw)
    except ValueError as exc:
        raise WebAppAuthError("Некорректное значение auth_date.") from exc

    current_ts = int(time.time()) if now_ts is None else int(now_ts)
    age = current_ts - auth_date
    if age > max_age_seconds:
        raise WebAppAuthError("Срок действия сессии Mini App истёк. Переоткрой приложение в боте.")
    if age < -300:
        raise WebAppAuthError("Некорректная метка времени auth_date (из будущего).")

    try:
        user_obj = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise WebAppAuthError("Не удалось разобрать данные пользователя в initData.") from exc

    if not isinstance(user_obj, dict) or "id" not in user_obj:
        raise WebAppAuthError("В initData не найден id пользователя.")

    try:
        uid = int(user_obj["id"])
    except (ValueError, TypeError) as exc:
        raise WebAppAuthError("Некорректный id пользователя в initData.") from exc

    return WebAppUser(
        id=uid,
        first_name=str(user_obj.get("first_name") or ""),
        last_name=str(user_obj.get("last_name") or ""),
        username=str(user_obj["username"]) if user_obj.get("username") else None,
    )
