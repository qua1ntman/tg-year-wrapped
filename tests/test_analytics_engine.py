"""Tests for streaming analytics engine and multi-year partitioning."""

from datetime import datetime

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.models import ChatMeta, ChatType, MediaType, NormalizedMessage


def test_analytics_engine_metrics_and_multiyear() -> None:
    c_personal = ChatMeta("u2", "Аня", ChatType.PERSONAL)
    c_group = ChatMeta("g1", "Друзья", ChatType.GROUP)
    c_channel = ChatMeta("ch1", "Канал новостей", ChatType.CHANNEL)

    msgs_personal = [
        # 2025 message (should go into 2025 report)
        NormalizedMessage(1, datetime(2025, 12, 31, 23, 50), "u1", "Я", True, "С наступающим"),
        # 2026 messages (out of chronological order to test sorting)
        NormalizedMessage(3, datetime(2026, 2, 10, 1, 15), "u1", "Я", True, "ахахах отличный мем https://github.com/test", links=("https://github.com/test",)),
        NormalizedMessage(2, datetime(2026, 2, 10, 1, 10), "u2", "Аня", False, "смотри что нашла"),
        NormalizedMessage(4, datetime(2026, 2, 10, 1, 16), "u1", "Я", True, "супер идея!", media_type=MediaType.VOICE, duration_seconds=35),
        NormalizedMessage(5, datetime(2026, 2, 11, 14, 0), "u1", "Я", True, "привет еще раз", media_type=MediaType.STICKER, sticker_emoji="🔥"),
        NormalizedMessage(6, datetime(2026, 2, 15, 15, 0), "u1", "Я", True, "вернулся после паузы!"),
    ]
    msgs_group = [
        NormalizedMessage(10, datetime(2026, 2, 10, 18, 0), "u1", "Я", True, "супер идея ребята!"),
        NormalizedMessage(11, datetime(2026, 2, 10, 18, 2), "u3", "Боб", False, "согласен"),
    ]
    msgs_channel = [
        NormalizedMessage(20, datetime(2026, 2, 10, 12, 0), "ch1", "Канал", False, "новость дня"),
    ]

    res = analyze_stream(
        [(c_personal, msgs_personal), (c_group, msgs_group), (c_channel, msgs_channel)],
        max_years=5,
        owner_id="u1",
        owner_name="Я",
    )

    assert set(res.reports.keys()) == {2026, 2025}
    r26 = res.reports[2026]
    assert r26.my_messages == 5
    assert r26.incoming_messages == 2
    assert r26.total_messages_all == 7
    assert r26.channel_messages_skipped == 1
    assert r26.voice_count == 1
    assert r26.voice_total_seconds == 35
    assert r26.stickers_count == 1
    assert r26.max_streak_days == 2  # Feb 10 + Feb 11
    assert r26.longest_detox_days == 3  # Feb 12, 13, 14
    assert r26.my_median_reply_sec == 300.0  # 01:15 - 01:10
    assert r26.max_burst_length == 2  # 01:15 + 01:16
    assert r26.top_domains[0].domain == "github.com"
    assert r26.top_chat_by_me is not None
    assert r26.top_chat_by_me.title == "Аня"
