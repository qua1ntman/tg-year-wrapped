"""Streaming Telegram Desktop JSON / ZIP export parser using ijson."""

from __future__ import annotations

import io
import json
import zipfile
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import IO, Any

import ijson

from tg_wrapped.models import ChatMeta, ChatType, MediaType, NormalizedMessage
from tg_wrapped.sources.base import normalize_actor_id


class ExportValidationError(ValueError):
    """Raised when an uploaded export file is invalid, unsupported, or unsafe."""


@dataclass(slots=True)
class ExportPreview:
    """Lightweight metadata extracted before full streaming analytics."""

    is_full_export: bool
    owner_id: str | None = None
    owner_name: str | None = None
    chat_title: str | None = None
    candidate_senders: list[tuple[str, str, int]] = field(default_factory=list)


class _BoundedReader(io.RawIOBase):
    """Stream wrapper enforcing maximum uncompressed bytes read from ZIP/JSON."""

    def __init__(self, inner: IO[bytes], max_bytes: int) -> None:
        super().__init__()
        self._inner = inner
        self._max_bytes = max_bytes
        self.bytes_read = 0

    @property
    def closed(self) -> bool:
        return bool(getattr(self._inner, "closed", False))

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        chunk = self._inner.read(size)
        if chunk:
            self.bytes_read += len(chunk)
            if self.bytes_read > self._max_bytes:
                raise ExportValidationError(
                    f"Распакованный файл превышает лимит безопасности ({self._max_bytes // (1024 * 1024)} МБ)."
                )
        return chunk

    def readinto(self, buffer: bytearray | memoryview) -> int:  # type: ignore[override]
        chunk = self.read(len(buffer))
        n = len(chunk)
        buffer[:n] = chunk
        return n

    def close(self) -> None:
        self._inner.close()


def _find_json_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Validate ZIP member paths against traversal and locate JSON export files."""
    json_infos: list[zipfile.ZipInfo] = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        posix = PurePosixPath(info.filename)
        if posix.is_absolute() or ".." in posix.parts:
            raise ExportValidationError("Архив содержит небезопасный путь.")
        if info.filename.lower().endswith(".json"):
            json_infos.append(info)

    if not json_infos:
        raise ExportValidationError(
            "Внутри ZIP-архива не найден файл result.json (экспорт должен быть в формате JSON)."
        )

    # Prefer result.json, then largest JSON files
    json_infos.sort(
        key=lambda i: (0 if PurePosixPath(i.filename).name.lower() == "result.json" else 1, -i.file_size)
    )
    return json_infos


@contextmanager
def _open_export_json_streams(
    path: Path,
    max_uncompressed_bytes: int,
) -> Iterator[list[IO[bytes]]]:
    """Yield one or more binary streams of Telegram export JSON files."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        if path.stat().st_size > max_uncompressed_bytes:
            raise ExportValidationError("JSON-файл превышает допустимый размер.")
        with path.open("rb") as f:
            yield [_BoundedReader(f, max_uncompressed_bytes)]  # type: ignore[list-item]
        return

    if suffix == ".zip":
        try:
            with zipfile.ZipFile(path, "r") as zf:
                members = _find_json_members(zf)
                total_claimed = sum(m.file_size for m in members)
                if total_claimed > max_uncompressed_bytes:
                    raise ExportValidationError(
                        f"Суммарный размер JSON в архиве превышает лимит "
                        f"({max_uncompressed_bytes // (1024 * 1024)} МБ)."
                    )
                opened: list[IO[bytes]] = []
                try:
                    remaining = max_uncompressed_bytes
                    for m in members:
                        raw_stream = zf.open(m, "r")
                        opened.append(_BoundedReader(raw_stream, remaining))  # type: ignore[arg-type]
                    yield opened
                finally:
                    for s in opened:
                        try:
                            s.close()
                        except Exception:
                            pass
        except zipfile.BadZipFile as exc:
            raise ExportValidationError("Файл повреждён или не является корректным ZIP-архивом.") from exc
        return

    raise ExportValidationError("Поддерживаются только файлы .json и .zip с экспортом Telegram Desktop.")


def _detect_chat_type(raw_type: str | None, chat_id: str, owner_id: str | None, title: str) -> ChatType:
    t = (raw_type or "").lower()
    if t == "saved_messages" or (owner_id and chat_id == owner_id):
        return ChatType.SAVED
    if t == "personal_chat":
        return ChatType.PERSONAL
    if t in {"private_group", "private_supergroup", "public_supergroup", "basic_group", "group"}:
        return ChatType.GROUP
    if t in {"private_channel", "public_channel", "channel"}:
        return ChatType.CHANNEL
    if t in {"bot_chat", "bot"}:
        return ChatType.BOT
    if "saved messages" in title.lower() or "избранное" in title.lower():
        return ChatType.SAVED
    return ChatType.UNKNOWN


def _extract_text_and_links(raw_text: Any, raw_entities: Any = None) -> tuple[str, tuple[str, ...]]:
    """Normalize Telegram Desktop text field (str or mixed list of str/dict)."""
    links: list[str] = []

    if isinstance(raw_text, str):
        text = raw_text
    elif isinstance(raw_text, list):
        parts: list[str] = []
        for item in raw_text:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                txt = item.get("text")
                if isinstance(txt, str):
                    parts.append(txt)
                etype = item.get("type")
                href = item.get("href")
                if etype == "text_link" and isinstance(href, str) and href:
                    links.append(href)
                elif etype == "link" and isinstance(txt, str) and txt:
                    links.append(txt)
        text = "".join(parts)
    else:
        text = ""

    if isinstance(raw_entities, list):
        for ent in raw_entities:
            if isinstance(ent, dict):
                etype = ent.get("type")
                href = ent.get("href")
                if etype == "text_link" and isinstance(href, str) and href:
                    links.append(href)
                elif etype == "link" and isinstance(ent.get("text"), str) and ent["text"]:
                    links.append(ent["text"])

    return text, tuple(dict.fromkeys(links))


def _parse_timestamp(raw_msg: dict[str, Any]) -> datetime | None:
    date_str = raw_msg.get("date")
    if isinstance(date_str, str) and date_str:
        try:
            dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            return dt.replace(tzinfo=None) if dt.tzinfo else dt
        except ValueError:
            pass
    unix_raw = raw_msg.get("date_unixtime")
    if unix_raw is not None:
        try:
            return datetime.fromtimestamp(int(unix_raw), tz=timezone.utc).replace(tzinfo=None)
        except (ValueError, TypeError, OSError):
            pass
    return None


def _detect_media_type(raw_msg: dict[str, Any]) -> MediaType:
    if raw_msg.get("poll") is not None:
        return MediaType.POLL
    raw_media = str(raw_msg.get("media_type") or "").lower()
    mapping = {
        "voice_message": MediaType.VOICE,
        "video_message": MediaType.VIDEO_NOTE,
        "sticker": MediaType.STICKER,
        "animation": MediaType.ANIMATION,
        "video_file": MediaType.VIDEO,
        "audio_file": MediaType.AUDIO,
    }
    if raw_media in mapping:
        return mapping[raw_media]
    if raw_msg.get("photo"):
        return MediaType.PHOTO
    if raw_msg.get("file"):
        mime = str(raw_msg.get("mime_type") or "").lower()
        if mime.startswith("video/"):
            return MediaType.VIDEO
        if mime.startswith("audio/"):
            return MediaType.AUDIO
        return MediaType.DOCUMENT
    return MediaType.NONE


def _extract_reactions(raw_msg: dict[str, Any]) -> tuple[tuple[str, int], ...]:
    raw_rx = raw_msg.get("reactions")
    if not isinstance(raw_rx, list):
        return ()
    out: list[tuple[str, int]] = []
    for item in raw_rx:
        if not isinstance(item, dict):
            continue
        em = item.get("emoji")
        cnt = item.get("count", 0)
        if isinstance(em, str) and em and isinstance(cnt, int) and cnt > 0:
            out.append((em, cnt))
    return tuple(out)


def _convert_raw_message(
    raw_msg: dict[str, Any],
    owner_id: str | None,
    owner_name: str | None,
    chat_type: ChatType,
) -> NormalizedMessage | None:
    mtype = raw_msg.get("type")
    if mtype not in ("message", "service"):
        return None

    ts = _parse_timestamp(raw_msg)
    if ts is None:
        return None

    is_service_call = False
    if mtype == "service":
        if raw_msg.get("action") == "phone_call":
            is_service_call = True
        else:
            return None

    msg_id = int(raw_msg.get("id") or 0)
    sender_id = normalize_actor_id(raw_msg.get("from_id") or raw_msg.get("actor_id"))
    raw_sender_name = raw_msg.get("from") or raw_msg.get("actor")
    sender_name = str(raw_sender_name) if raw_sender_name else "Удалённый аккаунт"

    if chat_type == ChatType.SAVED:
        is_owner = True
    elif owner_id and sender_id:
        is_owner = sender_id == owner_id
    elif owner_name and raw_sender_name:
        is_owner = str(raw_sender_name).strip().lower() == owner_name.strip().lower()
    else:
        is_owner = False

    text, links = _extract_text_and_links(raw_msg.get("text"), raw_msg.get("text_entities"))
    media_type = _detect_media_type(raw_msg) if not is_service_call else MediaType.NONE
    duration = int(raw_msg.get("duration_seconds") or 0)
    sticker_emoji = raw_msg.get("sticker_emoji")
    if sticker_emoji is not None:
        sticker_emoji = str(sticker_emoji)

    return NormalizedMessage(
        msg_id=msg_id,
        timestamp=ts,
        sender_id=sender_id,
        sender_name=sender_name,
        is_from_owner=is_owner,
        text=text,
        links=links,
        media_type=media_type,
        duration_seconds=duration,
        sticker_emoji=sticker_emoji,
        is_forwarded=bool(raw_msg.get("forwarded_from")),
        is_reply=raw_msg.get("reply_to_message_id") is not None,
        is_edited=bool(raw_msg.get("edited") or raw_msg.get("edited_unixtime")),
        is_service_call=is_service_call,
        reactions=_extract_reactions(raw_msg),
    )


def inspect_export_metadata(
    path: Path,
    max_uncompressed_bytes: int = 500_000_000,
) -> ExportPreview:
    """Quickly inspect export header to identify export kind and owner."""
    with _open_export_json_streams(path, max_uncompressed_bytes) as streams:
        stream = streams[0]
        owner_id: str | None = None
        owner_name: str | None = None
        chat_title: str | None = None
        has_chats = False
        has_messages = False
        sender_counts: Counter[tuple[str, str]] = Counter()

        try:
            parser = ijson.parse(stream)
            # Peek top-level keys and personal_information cleanly
            pi_buf: dict[str, Any] = {}
            in_pi = False
            pi_key: str | None = None
            in_messages = False
            cur_msg_from_id: str | None = None
            cur_msg_from: str | None = None
            msg_samples = 0

            for prefix, event, value in parser:
                if prefix == "personal_information" and event == "start_map":
                    in_pi = True
                elif in_pi and prefix.startswith("personal_information."):
                    key = prefix.split(".", 1)[1]
                    if event in ("string", "number"):
                        pi_buf[key] = value
                elif prefix == "personal_information" and event == "end_map":
                    in_pi = False
                    owner_id = normalize_actor_id(pi_buf.get("user_id"))
                    first = str(pi_buf.get("first_name") or "").strip()
                    last = str(pi_buf.get("last_name") or "").strip()
                    full_name = f"{first} {last}".strip()
                    owner_name = full_name or None

                if prefix == "chats" and event == "start_map":
                    has_chats = True
                    # Once we know personal_information and see chats, full export is ready
                    if owner_id or len(streams) == 1:
                        break

                if prefix == "name" and event == "string" and not has_chats:
                    chat_title = str(value)

                if prefix == "messages" and event == "start_array":
                    has_messages = True
                    in_messages = True

                if in_messages:
                    if prefix == "messages.item" and event == "start_map":
                        cur_msg_from_id = None
                        cur_msg_from = None
                    elif prefix == "messages.item.from_id" and event in ("string", "number"):
                        cur_msg_from_id = normalize_actor_id(value)
                    elif prefix == "messages.item.from" and event == "string":
                        cur_msg_from = str(value)
                    elif prefix == "messages.item" and event == "end_map":
                        if cur_msg_from_id:
                            sender_counts[(cur_msg_from_id, cur_msg_from or cur_msg_from_id)] += 1
                            msg_samples += 1
                        if msg_samples >= 400:
                            break
        except ijson.JSONError as exc:
            raise ExportValidationError("Файл не является корректным JSON-экспортом Telegram.") from exc

        if not has_chats and not has_messages:
            raise ExportValidationError(
                "Не найдены разделы chats или messages. Выгрузите историю из Telegram Desktop в формате JSON."
            )

        candidates = [
            (sid, sname, cnt)
            for (sid, sname), cnt in sender_counts.most_common(6)
        ]
        return ExportPreview(
            is_full_export=has_chats,
            owner_id=owner_id,
            owner_name=owner_name,
            chat_title=chat_title,
            candidate_senders=candidates,
        )


def iter_telegram_export(
    path: Path,
    *,
    owner_id: str | None = None,
    owner_name: str | None = None,
    max_uncompressed_bytes: int = 500_000_000,
) -> Iterator[tuple[ChatMeta, Iterator[NormalizedMessage]]]:
    """Stream chats and normalized messages from a Telegram Desktop JSON or ZIP export."""
    preview = inspect_export_metadata(path, max_uncompressed_bytes=max_uncompressed_bytes)
    eff_owner_id = normalize_actor_id(owner_id) or preview.owner_id
    eff_owner_name = owner_name or preview.owner_name

    with _open_export_json_streams(path, max_uncompressed_bytes) as streams:
        for idx, stream in enumerate(streams):
            # Re-check whether this particular JSON stream is full export or single-chat
            # Read a buffered wrapper or detect via ijson; easiest: read first 4KB peek via BufferedReader
            buf_stream = io.BufferedReader(stream)  # type: ignore[arg-type]
            head = buf_stream.peek(4096).decode("utf-8", errors="ignore")
            is_full = '"chats"' in head and '"messages"' not in head[:250]

            # Fallback heuristic if head was ambiguous
            if not is_full and preview.is_full_export and idx == 0:
                is_full = True

            if is_full:
                try:
                    for raw_chat in ijson.items(buf_stream, "chats.list.item"):
                        if not isinstance(raw_chat, dict):
                            continue
                        chat_id = normalize_actor_id(raw_chat.get("id")) or f"chat_{idx}"
                        raw_title = raw_chat.get("name")
                        title = str(raw_title) if raw_title else "Удалённый аккаунт"
                        chat_type = _detect_chat_type(
                            raw_chat.get("type"), chat_id, eff_owner_id, title
                        )
                        if chat_type == ChatType.SAVED and not raw_title:
                            title = "Избранное"
                        meta = ChatMeta(chat_id=chat_id, title=title, chat_type=chat_type)
                        raw_msgs = raw_chat.get("messages") or []
                        msgs = []
                        for rm in raw_msgs:
                            if isinstance(rm, dict):
                                nm = _convert_raw_message(rm, eff_owner_id, eff_owner_name, chat_type)
                                if nm is not None:
                                    msgs.append(nm)
                        yield meta, iter(msgs)
                except ijson.JSONError as exc:
                    raise ExportValidationError("Ошибка при потоковом чтении chats.list из JSON.") from exc
            else:
                # Single-chat result.json: stream messages one by one
                # Extract top-level chat metadata if present in head
                chat_id = f"single_chat_{idx}"
                title = preview.chat_title or f"Чат #{idx + 1}"
                raw_type = None
                try:
                    # Lightweight regex/json snippet check on head for id/name/type
                    for key in ("id", "name", "type"):
                        pass
                    # Parse stream with ijson.kvitems? No, ijson.items(buf_stream, "messages.item") handles all sizes!
                    # Let's extract name/type/id from head safely if complete enough
                    if '"messages"' in head:
                        prefix_json = head.split('"messages"', 1)[0].rstrip(", \r\n\t") + "}"
                        try:
                            meta_dict = json.loads(prefix_json)
                            if isinstance(meta_dict, dict):
                                if meta_dict.get("id") is not None:
                                    chat_id = normalize_actor_id(meta_dict["id"]) or chat_id
                                if meta_dict.get("name"):
                                    title = str(meta_dict["name"])
                                raw_type = meta_dict.get("type")
                        except json.JSONDecodeError:
                            pass

                    chat_type = _detect_chat_type(raw_type, chat_id, eff_owner_id, title)
                    if chat_type == ChatType.UNKNOWN:
                        chat_type = ChatType.PERSONAL
                    meta = ChatMeta(chat_id=chat_id, title=title, chat_type=chat_type)

                    def _msg_gen() -> Iterator[NormalizedMessage]:
                        for rm in ijson.items(buf_stream, "messages.item"):
                            if isinstance(rm, dict):
                                nm = _convert_raw_message(rm, eff_owner_id, eff_owner_name, chat_type)
                                if nm is not None:
                                    yield nm

                    yield meta, _msg_gen()
                except ijson.JSONError as exc:
                    raise ExportValidationError("Ошибка при чтении messages из JSON-файла.") from exc
