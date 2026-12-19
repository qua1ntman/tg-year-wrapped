"""Rendering subpackage for Telegram slides, PNG story cards, and standalone HTML reports."""

from tg_wrapped.rendering.cards import CARD_NAMES, render_all_cards, render_card_bytes
from tg_wrapped.rendering.html_report import render_html_report
from tg_wrapped.rendering.text_slides import (
    SLIDE_TITLES,
    TOTAL_SLIDES,
    render_chat_detail,
    render_share_summary,
    render_slide,
)

__all__ = [
    "CARD_NAMES",
    "SLIDE_TITLES",
    "TOTAL_SLIDES",
    "render_all_cards",
    "render_card_bytes",
    "render_chat_detail",
    "render_html_report",
    "render_share_summary",
    "render_slide",
]
