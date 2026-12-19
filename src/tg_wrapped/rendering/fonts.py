"""Cross-platform Cyrillic font discovery and safe text layout helpers for Pillow."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import ImageDraw, ImageFont

# Strip color emojis, variation selectors, ZWJ, and non-BMP pictographs
_UNSAFE_CARD_CHARS_RE = re.compile(
    "["
    "\U00010000-\U0010FFFF"  # Supplementary planes (most emojis)
    "\u2600-\u27BF"          # Dingbats & misc symbols
    "\uFE00-\uFE0F"          # Variation selectors
    "\u200D"                 # Zero-width joiner
    "\u20E3"                 # Combining enclosing keycap
    "]+",
    flags=re.UNICODE,
)

_FONT_CANDIDATES: dict[str, list[str]] = {
    "bold": [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ],
    "semibold": [
        r"C:\Windows\Fonts\seguisb.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "regular": [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ],
    "light": [
        r"C:\Windows\Fonts\segoeuisl.ttf",
        r"C:\Windows\Fonts\segoeuil.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "mono": [
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ],
}


@lru_cache(maxsize=16)
def _resolve_font_path(weight: str) -> str | None:
    env_override = os.environ.get(f"TG_WRAPPED_FONT_{weight.upper()}")
    if env_override and Path(env_override).exists():
        return env_override
    for candidate in _FONT_CANDIDATES.get(weight, _FONT_CANDIDATES["regular"]):
        if Path(candidate).exists():
            return candidate
    return None


@lru_cache(maxsize=128)
def get_font(weight: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a TrueType font with Cyrillic support, falling back cleanly if needed."""
    path = _resolve_font_path(weight)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def sanitize_for_card(text: str | None, fallback: str = "—") -> str:
    """Remove glyphs unsupported by standard desktop TTF fonts to avoid missing-glyph boxes."""
    if not text:
        return fallback
    cleaned = _UNSAFE_CARD_CHARS_RE.sub("", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or fallback


def text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> float:
    """Measure pixel width of a single-line string."""
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[2] - bbox[0])


def truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: float,
) -> str:
    """Truncate text with ellipsis so it fits within max_width pixels."""
    safe = sanitize_for_card(text, fallback="")
    if not safe:
        return ""
    if text_width(draw, safe, font) <= max_width:
        return safe
    ellipsis = "..."
    lo, hi = 0, len(safe)
    best = ellipsis
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = safe[:mid].rstrip() + ellipsis
        if text_width(draw, cand, font) <= max_width:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: float,
    max_lines: int = 3,
) -> list[str]:
    """Word-wrap sanitized text to fit within max_width and max_lines."""
    safe = sanitize_for_card(text, fallback="")
    if not safe:
        return []
    words = safe.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip() if current else word
        if text_width(draw, trial, font) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
                current = word
            else:
                lines.append(truncate_text(draw, word, font, max_width))
                current = ""
            if len(lines) == max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    elif current and len(lines) == max_lines:
        lines[-1] = truncate_text(draw, lines[-1] + " " + current, font, max_width)
    return lines
