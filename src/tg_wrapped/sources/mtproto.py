"""Optional MTProto (Telethon) synchronization service for direct chat history analysis."""

from __future__ import annotations

import asyncio
import io
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import qrcode
from PIL import Image

from tg_wrapped.analytics.engine import MultiYearAnalyzer
from tg_wrapped.models import ChatMeta, ChatType, MediaType, MultiYearResult, NormalizedMessage

try:
    from telethon import TelegramClient
    from telethon.errors import (
        FloodWaitError,
        PasswordHashInvalidError,
        PhoneCodeExpiredError,
        PhoneCodeInvalidError,
        SessionPasswordNeededError,
    )
    from telethon.tl.types import (
        DocumentAttributeAudio,
        DocumentAttributeSticker,
        DocumentAttributeVideo,
        MessageEntityTextUrl,
        MessageEntityUrl,
        MessageMediaDocument,
        MessageMediaPhoto,
        MessageMediaPoll,
        User,
    )

    TELETHON_AVAILABLE = True
except ImportError:  # pragma: no cover - optional extra
    TELETHON_AVAILABLE = False


class MTProtoError(RuntimeError):
    """Domain error raised during MTProto authentication or sync."""


@dataclass(slots=True)
class PendingAuthSession:
    """In-memory Telethon client awaiting QR scan, code, or 2FA password."""

    client: Any
    phone: str | None = None
    phone_code_hash: str | None = None
    qr_login: Any = None


def _render_qr_png(url: str) -> bytes:
    qr = qrcode.QRCode(border=2, box_size=10)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
    # Add clean padding
    canvas = Image.new("RGB", (img.width + 48, img.height + 48), "#FFFFFF")
    canvas.paste(img, (24, 24))
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def sanitize_telegram_code(raw: str) -> str:
    """Strip spaces, dashes, and non-digits so Telegram doesn't invalidate shared codes."""
    return re.sub(r"[\s\-_]+", "", raw.strip())


class MTProtoSyncService:
    """Manages per-user Telethon sessions, QR/Phone auth, and safe chat history collection."""

    def __init__(self, api_id: int, api_hash: str, sessions_dir: Path) -> None:
        if not TELETHON_AVAILABLE:
            raise MTProtoError("Библиотека telethon не установлена. Установите extra `[mtproto]`.")
        self.api_id = api_id
        self.api_hash = api_hash
        self.sessions_dir = sessions_dir
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self._pending: dict[int, PendingAuthSession] = {}

    def session_path(self, user_id: int) -> Path:
        return self.sessions_dir / f"user_{user_id}"

    def has_session_file(self, user_id: int) -> bool:
        return self.session_path(user_id).with_suffix(".session").exists()

    async def _new_client(self, user_id: int) -> TelegramClient:
        client = TelegramClient(
            str(self.session_path(user_id)),
            self.api_id,
            self.api_hash,
            device_model="TG Year Wrapped",
            system_version="1.0",
            app_version="0.1.0",
        )
        await client.connect()
        return client

    async def is_authorized(self, user_id: int) -> bool:
        if not self.has_session_file(user_id):
            return False
        client = await self._new_client(user_id)
        try:
            return bool(await client.is_user_authorized())
        finally:
            await client.disconnect()

    async def start_qr_login(self, user_id: int) -> tuple[bytes, Any]:
        """Initialize QR login and return (qr_png_bytes, qr_login_object)."""
        await self._cleanup_pending(user_id)
        client = await self._new_client(user_id)
        if await client.is_user_authorized():
            await client.disconnect()
            raise MTProtoError("ALREADY_AUTHORIZED")

        qr_login = await client.qr_login()
        self._pending[user_id] = PendingAuthSession(client=client, qr_login=qr_login)
        return _render_qr_png(qr_login.url), qr_login

    async def wait_qr_login(self, user_id: int, timeout: float = 90.0) -> str:
        """Wait for QR scan. Returns 'ok' or '2fa_required'."""
        pending = self._pending.get(user_id)
        if not pending or pending.qr_login is None:
            raise MTProtoError("QR-сессия не найдена или истекла.")
        try:
            await pending.qr_login.wait(timeout=timeout)
            await pending.client.disconnect()
            self._pending.pop(user_id, None)
            return "ok"
        except SessionPasswordNeededError:
            return "2fa_required"
        except asyncio.TimeoutError as exc:
            await self._cleanup_pending(user_id)
            raise MTProtoError("Время действия QR-кода истекло. Попробуйте ещё раз.") from exc

    async def send_phone_code(self, user_id: int, phone: str) -> None:
        """Send login code to user's phone number."""
        await self._cleanup_pending(user_id)
        client = await self._new_client(user_id)
        try:
            sent = await client.send_code_request(phone.strip())
            self._pending[user_id] = PendingAuthSession(
                client=client,
                phone=phone.strip(),
                phone_code_hash=sent.phone_code_hash,
            )
        except Exception as exc:
            await client.disconnect()
            raise MTProtoError(f"Не удалось отправить код: {exc}") from exc

    async def sign_in_code(self, user_id: int, raw_code: str) -> str:
        """Complete code verification. Returns 'ok' or '2fa_required'."""
        pending = self._pending.get(user_id)
        if not pending or not pending.phone:
            raise MTProtoError("Сессия входа по телефону не найдена. Начните заново.")
        code = sanitize_telegram_code(raw_code)
        try:
            await pending.client.sign_in(
                phone=pending.phone,
                code=code,
                phone_code_hash=pending.phone_code_hash,
            )
            await pending.client.disconnect()
            self._pending.pop(user_id, None)
            return "ok"
        except SessionPasswordNeededError:
            return "2fa_required"
        except (PhoneCodeInvalidError, PhoneCodeExpiredError) as exc:
            raise MTProtoError("Неверный или просроченный код подтверждения.") from exc
        except Exception as exc:
            raise MTProtoError(f"Ошибка входа: {exc}") from exc

    async def sign_in_password(self, user_id: int, password: str) -> None:
        """Complete 2FA cloud password verification."""
        pending = self._pending.get(user_id)
        if not pending:
            raise MTProtoError("Сессия входа не найдена. Начните заново.")
        try:
            await pending.client.sign_in(password=password)
            await pending.client.disconnect()
            self._pending.pop(user_id, None)
        except PasswordHashInvalidError as exc:
            raise MTProtoError("Неверный пароль двухфакторной аутентификации.") from exc
        except Exception as exc:
            raise MTProtoError(f"Ошибка проверки 2FA: {exc}") from exc

    async def _cleanup_pending(self, user_id: int) -> None:
        pending = self._pending.pop(user_id, None)
        if pending is not None:
            try:
                await pending.client.disconnect()
            except Exception:
                pass

    async def logout_and_delete(self, user_id: int) -> bool:
        """Log out from Telegram MTProto session and delete local session files."""
        await self._cleanup_pending(user_id)
        removed = False
        session_file = self.session_path(user_id).with_suffix(".session")
        if session_file.exists():
            client = await self._new_client(user_id)
            try:
                if await client.is_user_authorized():
                    await client.log_out()
            except Exception:
                pass
            finally:
                try:
                    await client.disconnect()
                except Exception:
                    pass
            for suffix in (".session", ".session-journal"):
                p = self.session_path(user_id).with_suffix(suffix)
                if p.exists():
                    p.unlink(missing_ok=True)
                    removed = True
        return removed

    async def collect_year_report(
        self,
        user_id: int,
        target_year: int,
        progress_cb: Callable[[str], Awaitable[None]] | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> MultiYearResult:
        """Collect all messages for target_year via Telethon and compute YearWrappedReport."""
        client = await self._new_client(user_id)
        try:
            if not await client.is_user_authorized():
                raise MTProtoError("MTProto-сессия не авторизована.")

            me = await client.get_me()
            owner_id = f"user{me.id}"
            owner_name = f"{me.first_name or ''} {me.last_name or ''}".strip() or None

            dialogs = await client.get_dialogs()
            analyzer = MultiYearAnalyzer(
                target_year=target_year,
                max_years=1,
                source_kind="mtproto",
            )
            year_start = datetime(target_year, 1, 1, tzinfo=timezone.utc)
            year_end = datetime(target_year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

            total_dialogs = len(dialogs)
            processed = 0
            total_msgs_seen = 0

            for idx, dialog in enumerate(dialogs, start=1):
                if cancel_event and cancel_event.is_set():
                    raise MTProtoError("Синхронизация отменена пользователем.")

                entity = dialog.entity
                chat_type = self._classify_entity(entity, me.id)
                if chat_type in (ChatType.CHANNEL, ChatType.BOT):
                    continue

                chat_id = f"chat_{dialog.id}"
                if chat_type == ChatType.SAVED:
                    title = "Избранное"
                else:
                    title = dialog.name or "Удалённый аккаунт"

                meta = ChatMeta(chat_id=chat_id, title=title, chat_type=chat_type)
                chat_msgs: list[NormalizedMessage] = []

                while True:
                    try:
                        async for m in client.iter_messages(entity, offset_date=year_end):
                            if cancel_event and cancel_event.is_set():
                                raise MTProtoError("Синхронизация отменена пользователем.")
                            if m.date is None:
                                continue
                            m_date_utc = m.date if m.date.tzinfo else m.date.replace(tzinfo=timezone.utc)
                            if m_date_utc < year_start:
                                break
                            if m_date_utc.year != target_year:
                                continue
                            nm = self._convert_telethon_message(m, owner_id, owner_name, chat_type)
                            if nm is not None:
                                chat_msgs.append(nm)
                                total_msgs_seen += 1
                        break
                    except FloodWaitError as fw:
                        if progress_cb:
                            await progress_cb(
                                f"⏳ Пауза Telegram (FloodWait) на {fw.seconds + 1} сек... "
                                f"Обработано чатов: {idx}/{total_dialogs}"
                            )
                        await asyncio.sleep(fw.seconds + 1)

                if chat_msgs:
                    chat_msgs.sort(key=lambda item: item.timestamp)
                    analyzer.process_chat(meta, chat_msgs)

                processed += 1
                if progress_cb and (processed % 5 == 0 or idx == total_dialogs):
                    await progress_cb(
                        f"🔄 Сканирование чатов за {target_year} год: "
                        f"{idx}/{total_dialogs} (сообщений: {total_msgs_seen:,})".replace(",", " ")
                    )

            return analyzer.finalize(owner_id=owner_id, owner_name=owner_name)
        finally:
            await client.disconnect()

    @staticmethod
    def _classify_entity(entity: Any, my_id: int) -> ChatType:
        if isinstance(entity, User):
            if entity.id == my_id:
                return ChatType.SAVED
            if getattr(entity, "bot", False):
                return ChatType.BOT
            return ChatType.PERSONAL
        if getattr(entity, "broadcast", False):
            return ChatType.CHANNEL
        return ChatType.GROUP

    @staticmethod
    def _convert_telethon_message(
        msg: Any,
        owner_id: str,
        owner_name: str | None,
        chat_type: ChatType,
    ) -> NormalizedMessage | None:
        if getattr(msg, "action", None) is not None and not getattr(msg, "message", None):
            return None
        ts = msg.date.astimezone().replace(tzinfo=None) if msg.date.tzinfo else msg.date

        is_owner = bool(getattr(msg, "out", False)) or chat_type == ChatType.SAVED
        sender_id = owner_id if is_owner else f"user{getattr(msg, 'sender_id', '0')}"
        text = getattr(msg, "message", "") or ""

        links: list[str] = []
        for ent in getattr(msg, "entities", None) or ():
            if isinstance(ent, MessageEntityTextUrl) and getattr(ent, "url", None):
                links.append(ent.url)
            elif isinstance(ent, MessageEntityUrl) and text:
                links.append(text[ent.offset : ent.offset + ent.length])

        media_type = MediaType.NONE
        duration = 0
        sticker_emoji: str | None = None
        media = getattr(msg, "media", None)

        if isinstance(media, MessageMediaPhoto):
            media_type = MediaType.PHOTO
        elif isinstance(media, MessageMediaPoll):
            media_type = MediaType.POLL
        elif isinstance(media, MessageMediaDocument) and getattr(media, "document", None):
            doc = media.document
            mime = (getattr(doc, "mime_type", "") or "").lower()
            attrs = getattr(doc, "attributes", None) or ()
            media_type = MediaType.DOCUMENT
            if mime == "video/mp4" and any(
                type(a).__name__ == "DocumentAttributeAnimated" for a in attrs
            ):
                media_type = MediaType.ANIMATION
            for attr in attrs:
                if isinstance(attr, DocumentAttributeSticker):
                    media_type = MediaType.STICKER
                    sticker_emoji = attr.alt or None
                    break
                if isinstance(attr, DocumentAttributeAudio):
                    duration = int(getattr(attr, "duration", 0) or 0)
                    media_type = MediaType.VOICE if getattr(attr, "voice", False) else MediaType.AUDIO
                    break
                if isinstance(attr, DocumentAttributeVideo):
                    duration = int(getattr(attr, "duration", 0) or 0)
                    media_type = (
                        MediaType.VIDEO_NOTE
                        if getattr(attr, "round_message", False)
                        else MediaType.VIDEO
                    )
                    break

        reactions: list[tuple[str, int]] = []
        rx_obj = getattr(msg, "reactions", None)
        if rx_obj and getattr(rx_obj, "results", None):
            for r in rx_obj.results:
                em = getattr(getattr(r, "reaction", None), "emoticon", None)
                if em and getattr(r, "count", 0) > 0:
                    reactions.append((em, int(r.count)))

        return NormalizedMessage(
            msg_id=int(msg.id),
            timestamp=ts,
            sender_id=sender_id,
            sender_name=owner_name if is_owner else None,
            is_from_owner=is_owner,
            text=text,
            links=tuple(dict.fromkeys(links)),
            media_type=media_type,
            duration_seconds=duration,
            sticker_emoji=sticker_emoji,
            is_forwarded=getattr(msg, "fwd_from", None) is not None,
            is_reply=getattr(msg, "reply_to", None) is not None,
            is_edited=getattr(msg, "edit_date", None) is not None,
            reactions=tuple(reactions),
        )
