"""Tests for Pillow PNG cards and Telegram HTML slides."""

import io

from PIL import Image

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.rendering.cards import CARD_NAMES, render_all_cards
from tg_wrapped.rendering.fonts import sanitize_for_card
from tg_wrapped.rendering.text_slides import TOTAL_SLIDES, render_slide
from tg_wrapped.sources.demo import iter_demo_chats


def _demo_report():
    res = analyze_stream(iter_demo_chats(year=2026, seed=7), target_year=2026, owner_name="Тест <script>alert(1)</script>")
    return res.reports[2026]


def test_sanitize_for_card_strips_color_emojis() -> None:
    assert sanitize_for_card("Привет 🔥🚀 мир!") == "Привет мир!"
    assert sanitize_for_card("🔥", fallback="—") == "—"


def test_render_all_5_png_cards() -> None:
    report = _demo_report()
    cards = render_all_cards(report)
    assert len(cards) == 5
    for (fname, data), expected_name in zip(cards, CARD_NAMES, strict=True):
        assert fname == expected_name
        assert len(data) > 20_000
        img = Image.open(io.BytesIO(data))
        assert img.size == (1080, 1350)


def test_render_text_slides_and_html_escaping() -> None:
    report = _demo_report()
    for idx in range(TOTAL_SLIDES):
        txt = render_slide(report, idx)
        assert 50 < len(txt) < 4096
        assert "<script>" not in txt
