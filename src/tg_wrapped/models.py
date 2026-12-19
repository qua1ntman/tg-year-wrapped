"""Domain models for normalized messages and Year Wrapped analytics reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class ChatType(StrEnum):
    """Normalized Telegram chat category."""

    PERSONAL = "personal"
    GROUP = "group"
    SAVED = "saved"
    CHANNEL = "channel"
    BOT = "bot"
    UNKNOWN = "unknown"


class MediaType(StrEnum):
    """Normalized message media kind."""

    NONE = "none"
    PHOTO = "photo"
    VIDEO = "video"
    VOICE = "voice"
    VIDEO_NOTE = "video_note"
    STICKER = "sticker"
    ANIMATION = "animation"
    AUDIO = "audio"
    DOCUMENT = "document"
    POLL = "poll"


@dataclass(slots=True)
class ChatMeta:
    """Metadata describing a single Telegram chat."""

    chat_id: str
    title: str
    chat_type: ChatType


@dataclass(slots=True)
class NormalizedMessage:
    """Source-agnostic normalized message used by the analytics engine."""

    msg_id: int
    timestamp: datetime
    sender_id: str | None
    sender_name: str | None
    is_from_owner: bool
    text: str = ""
    links: tuple[str, ...] = ()
    media_type: MediaType = MediaType.NONE
    duration_seconds: int = 0
    sticker_emoji: str | None = None
    is_forwarded: bool = False
    is_reply: bool = False
    is_edited: bool = False
    is_service_call: bool = False
    reactions: tuple[tuple[str, int], ...] = ()


class WordStat(BaseModel):
    """Word frequency entry after morphological/stem grouping."""

    word: str
    count: int


class PhraseStat(BaseModel):
    """Bigram phrase frequency entry."""

    phrase: str
    count: int


class EmojiStat(BaseModel):
    """Emoji or reaction frequency entry."""

    emoji: str
    count: int


class DomainStat(BaseModel):
    """Shared URL domain frequency entry."""

    domain: str
    count: int


class ChatSummary(BaseModel):
    """Aggregated analytics for an individual chat."""

    chat_id: str
    title: str
    chat_type: ChatType
    my_messages: int
    other_messages: int
    total_messages: int
    my_share: float = Field(description="Share of owner's messages among total_messages (0..1)")
    top_word: str | None = None
    peak_month: int | None = None  # 1..12
    night_messages: int = 0
    initiated_by_me: int = 0
    initiated_by_other: int = 0
    my_median_reply_sec: float | None = None
    other_median_reply_sec: float | None = None
    voice_seconds: int = 0
    media_count: int = 0


class Badge(BaseModel):
    """Unlocked achievement badge."""

    id: str
    title: str
    icon: str
    description: str
    metric_text: str


class Archetype(BaseModel):
    """User messaging persona archetype."""

    id: str
    title: str
    subtitle: str
    description: str


class Chronotype(BaseModel):
    """User diurnal activity chronotype."""

    id: str
    title: str
    icon: str
    description: str


class YearWrappedReport(BaseModel):
    """Complete Year Wrapped analytics report for a single calendar year."""

    year: int
    owner_name: str | None = None
    source_kind: str = "export"

    # Slide 1: Overview
    total_messages_all: int = 0
    my_messages: int = 0
    incoming_messages: int = 0
    my_share_pct: float = 0.0
    active_chats_total: int = 0
    personal_chats_count: int = 0
    group_chats_count: int = 0
    saved_messages_count: int = 0
    channel_messages_skipped: int = 0
    bot_messages_skipped: int = 0
    total_words: int = 0
    total_chars: int = 0
    book_comparison: str = ""
    active_days: int = 0
    total_days_in_year: int = 365
    max_streak_days: int = 0
    longest_detox_days: int = 0
    longest_detox_range: str | None = None

    # Slide 2: Social Circle
    top_chat_by_me: ChatSummary | None = None
    top_chat_by_total: ChatSummary | None = None
    top_personal_chats: list[ChatSummary] = Field(default_factory=list)
    top_group_chats: list[ChatSummary] = Field(default_factory=list)
    top_chats_all: list[ChatSummary] = Field(default_factory=list)
    most_balanced_chat: ChatSummary | None = None
    most_initiated_by_me: ChatSummary | None = None
    most_initiated_by_other: ChatSummary | None = None
    night_companion_chat: ChatSummary | None = None

    # Slide 3: Vocabulary & Expressions
    top_word: WordStat | None = None
    top_words: list[WordStat] = Field(default_factory=list)
    top_phrases: list[PhraseStat] = Field(default_factory=list)
    unique_words_count: int = 0
    lexical_diversity_per_1k: float = 0.0
    longest_meaningful_word: str | None = None
    laugh_counts: dict[str, int] = Field(default_factory=dict)
    favorite_laugh_style: str | None = None
    top_emojis: list[EmojiStat] = Field(default_factory=list)
    top_reactions: list[EmojiStat] = Field(default_factory=list)

    # Slide 4: Biorhythms
    peak_hour: int = 0
    chronotype: Chronotype = Field(
        default_factory=lambda: Chronotype(
            id="balanced",
            title="Дневной ритм",
            icon="☀️",
            description="Ты равномерно распределяешь общение в течение дня.",
        )
    )
    hourly_counts: list[int] = Field(default_factory=lambda: [0] * 24)
    night_messages_count: int = 0
    night_messages_pct: float = 0.0
    weekday_counts: list[int] = Field(default_factory=lambda: [0] * 7)
    busiest_weekday: int = 0
    quietest_weekday: int = 0
    weekend_share_pct: float = 0.0
    monthly_counts: list[int] = Field(default_factory=lambda: [0] * 12)
    busiest_month: int = 1
    quietest_month: int = 1
    record_day_date: str | None = None
    record_day_count: int = 0
    record_day_top_chat: str | None = None
    daily_counts: dict[str, int] = Field(default_factory=dict)

    # Slide 5: Formats & Style
    media_counts: dict[str, int] = Field(default_factory=dict)
    voice_count: int = 0
    video_note_count: int = 0
    voice_total_seconds: int = 0
    max_voice_seconds: int = 0
    calls_count: int = 0
    calls_total_seconds: int = 0
    stickers_count: int = 0
    top_sticker_emojis: list[EmojiStat] = Field(default_factory=list)
    avg_words_per_msg: float = 0.0
    avg_chars_per_msg: float = 0.0
    messaging_style_label: str = "Сбалансированный"
    longest_message_chars: int = 0
    longest_message_words: int = 0
    longest_message_chat: str | None = None
    question_messages_count: int = 0
    exclamation_messages_count: int = 0
    replies_count: int = 0
    edited_count: int = 0

    # Slide 6: Speed & Habits
    my_median_reply_sec: float | None = None
    fastest_responder_chat: ChatSummary | None = None
    avg_burst_length: float = 1.0
    max_burst_length: int = 1
    forwarded_count: int = 0
    links_count: int = 0
    top_domains: list[DomainStat] = Field(default_factory=list)

    # Slide 7: Persona & Badges
    archetype: Archetype = Field(
        default_factory=lambda: Archetype(
            id="balanced_master",
            title="Мастер баланса",
            subtitle="Гармоничный стиль общения",
            description="Ты одинаково уверенно чувствуешь себя и в личных диалогах, и в живых группах.",
        )
    )
    badges: list[Badge] = Field(default_factory=list)


@dataclass(slots=True)
class MultiYearResult:
    """Result of streaming analysis across one or more years."""

    reports: dict[int, YearWrappedReport] = field(default_factory=dict)
    available_years: dict[int, int] = field(default_factory=dict)
    owner_id: str | None = None
    owner_name: str | None = None
    source_kind: str = "export"
