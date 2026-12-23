"""Rendering subpackage for Telegram slides and PNG story cards."""

from tg_wrapped.rendering.cards import CARD_NAMES, render_all_cards, render_card_bytes
from tg_wrapped.rendering.text_slides import (
    SLIDE_TITLES,
    TOTAL_SLIDES,
    render_share_summary,
    render_slide,
)

__all__ = [
    "CARD_NAMES",
    "SLIDE_TITLES",
    "TOTAL_SLIDES",
    "render_all_cards",
    "render_card_bytes",
    "render_share_summary",
    "render_slide",
]
