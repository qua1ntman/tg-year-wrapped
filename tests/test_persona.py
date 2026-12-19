"""Tests for persona archetypes, chronotypes, badges, and book comparisons."""

from tg_wrapped.analytics.persona import (
    book_comparison,
    compute_badges,
    determine_archetype,
    determine_chronotype,
)
from tg_wrapped.models import YearWrappedReport


def test_book_comparison_tiers() -> None:
    assert "дневника" in book_comparison(1000)
    assert "Маленького принца" in book_comparison(32_000)
    assert "Войны и мира" in book_comparison(600_000)


def test_chronotype_and_archetype_variants() -> None:
    hourly_night = [100, 80, 60, 40, 20, 10] + [5] * 18
    chrono = determine_chronotype(hourly_night)
    assert chrono.id == "night_owl"

    rep = YearWrappedReport(
        year=2026,
        my_messages=1000,
        night_messages_count=260,
        night_messages_pct=26.0,
        max_streak_days=30,
        total_words=60_000,
        active_days=120,
        active_chats_total=10,
    )
    arch = determine_archetype(rep)
    assert arch.id == "night_philosopher"

    badges = compute_badges(rep)
    badge_ids = {b.id for b in badges}
    assert {"marathoner", "night_owl", "novelist"} <= badge_ids
