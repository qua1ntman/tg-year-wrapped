"""Shared source helpers and actor ID normalization."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol

from tg_wrapped.models import ChatMeta, NormalizedMessage


class ChatStreamSource(Protocol):
    """Protocol for any source yielding (ChatMeta, Iterator[NormalizedMessage])."""

    def __iter__(self) -> Iterator[tuple[ChatMeta, Iterator[NormalizedMessage]]]: ...


def normalize_actor_id(raw_id: object) -> str | None:
    """Normalize Telegram Desktop / Telethon actor IDs (e.g. 'user123', 123 -> 'user123')."""
    if raw_id is None:
        return None
    if isinstance(raw_id, int):
        return f"user{raw_id}"
    s = str(raw_id).strip()
    if not s:
        return None
    if s.isdigit():
        return f"user{s}"
    return s
