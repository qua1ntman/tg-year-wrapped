"""Inline keyboards with compact callback_data (< 64 bytes)."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from tg_wrapped.models import YearWrappedReport
from tg_wrapped.rendering.text_slides import TOTAL_SLIDES


def _is_https_url(url: str | None) -> bool:
    return bool(url and url.strip().lower().startswith("https://"))


def main_menu_keyboard(
    mtproto_enabled: bool,
    has_report: bool = False,
    webapp_url: str | None = None,
    donate_enabled: bool = True,
) -> InlineKeyboardMarkup:
    """Start / main menu keyboard."""
    _ = webapp_url  # Kept for signature compatibility; launch uses bottom Reply keyboard.
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="🎭 Посмотреть демо-итоги", callback_data="act:demo")],
        [InlineKeyboardButton(text="📖 Как выгрузить переписки (JSON/ZIP)", callback_data="act:export_help")],
    ]
    if mtproto_enabled:
        rows.append(
            [InlineKeyboardButton(text="🔐 Синхронизировать через Telegram (MTProto)", callback_data="act:mtproto")]
        )
    if has_report:
        rows.append([InlineKeyboardButton(text="📊 Открыть мои итоги", callback_data="act:open_report")])
    if donate_enabled:
        rows.append([InlineKeyboardButton(text="💛 Поддержать проект", callback_data="act:donate")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def donate_keyboard(
    stars_enabled: bool = True,
    donate_url: str | None = None,
) -> InlineKeyboardMarkup:
    """Inline keyboard with Telegram Stars tiers and optional external donation URL."""
    rows: list[list[InlineKeyboardButton]] = []
    if stars_enabled:
        rows.append(
            [
                InlineKeyboardButton(text="⭐ 25 звёзд (кофе)", callback_data="don:xtr:25"),
                InlineKeyboardButton(text="⭐ 50 звёзд", callback_data="don:xtr:50"),
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(text="⭐ 150 звёзд", callback_data="don:xtr:150"),
                InlineKeyboardButton(text="⭐ 500 звёзд", callback_data="don:xtr:500"),
            ]
        )
    if _is_https_url(donate_url):
        rows.append([InlineKeyboardButton(text="💳 Поддержать по ссылке", url=str(donate_url).strip())])
    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="act:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def webapp_reply_keyboard(webapp_url: str | None) -> ReplyKeyboardMarkup | None:
    """Reply keyboard WebApp button (required by Telegram to allow WebApp.sendData())."""
    if not _is_https_url(webapp_url):
        return None
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="✨ Посчитать итоги (Mini App)",
                    web_app=WebAppInfo(url=str(webapp_url).strip()),
                )
            ]
        ],
        resize_keyboard=True,
    )


def export_help_keyboard(webapp_url: str | None = None) -> InlineKeyboardMarkup | None:
    """Optional inline keyboard with Mini App button under export instructions."""
    if not _is_https_url(webapp_url):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📦 Открыть Mini App и сжать экспорт",
                    web_app=WebAppInfo(url=str(webapp_url).strip()),
                )
            ]
        ]
    )


def slide_keyboard(
    report: YearWrappedReport,
    slide_idx: int,
    available_years: list[int],
) -> InlineKeyboardMarkup:
    """Navigation and export keyboard attached to each report slide."""
    y = report.year
    prev_idx = (slide_idx - 1) % TOTAL_SLIDES
    next_idx = (slide_idx + 1) % TOTAL_SLIDES

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data=f"sl:{y}:{prev_idx}"),
            InlineKeyboardButton(text=f"📄 {slide_idx + 1}/{TOTAL_SLIDES}", callback_data=f"sl:{y}:{slide_idx}"),
            InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"sl:{y}:{next_idx}"),
        ],
        [
            InlineKeyboardButton(text="📊 Цифры", callback_data=f"sl:{y}:0"),
            InlineKeyboardButton(text="👥 Чаты", callback_data=f"sl:{y}:1"),
            InlineKeyboardButton(text="🗣 Слова", callback_data=f"sl:{y}:2"),
            InlineKeyboardButton(text="⏰ Ритм", callback_data=f"sl:{y}:3"),
        ],
        [
            InlineKeyboardButton(text="🎙 Стиль", callback_data=f"sl:{y}:4"),
            InlineKeyboardButton(text="⚡ Темп", callback_data=f"sl:{y}:5"),
            InlineKeyboardButton(text="🏅 Ачивки", callback_data=f"sl:{y}:6"),
            InlineKeyboardButton(text="🎁 Экспорт", callback_data=f"sl:{y}:7"),
        ],
        [
            InlineKeyboardButton(text="🖼 Карточки (5 PNG)", callback_data=f"act:cards:{y}"),
            InlineKeyboardButton(text="🌐 HTML-отчёт", callback_data=f"act:html:{y}"),
        ],
        [
            InlineKeyboardButton(text="🔍 Детали по чатам", callback_data=f"ch_list:{y}"),
            InlineKeyboardButton(text="💛 Поддержать", callback_data="act:donate"),
        ],
    ]

    bottom_row: list[InlineKeyboardButton] = []
    if len(available_years) > 1:
        bottom_row.append(InlineKeyboardButton(text=f"📅 Год: {y}", callback_data="yr_menu"))
    bottom_row.append(InlineKeyboardButton(text="🗑 Удалить данные", callback_data="act:del_ask"))
    rows.append(bottom_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def chat_picker_keyboard(report: YearWrappedReport) -> InlineKeyboardMarkup:
    """List top chats so the user can inspect per-chat mini-wrapped details."""
    rows: list[list[InlineKeyboardButton]] = []
    for idx, chat in enumerate(report.top_chats_all[:10]):
        title = chat.title[:28] + ("…" if len(chat.title) > 28 else "")
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{idx + 1}. {title} ({chat.my_messages})",
                    callback_data=f"ch:{report.year}:{idx}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Вернуться к слайдам", callback_data=f"sl:{report.year}:1")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def chat_detail_keyboard(year: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔍 Другой чат", callback_data=f"ch_list:{year}")],
            [InlineKeyboardButton(text="⬅️ Вернуться к слайдам", callback_data=f"sl:{year}:1")],
        ]
    )


def year_picker_keyboard(years: list[int], active_year: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if y == active_year else ''}{y} год",
                callback_data=f"yr:{y}",
            )
        ]
        for y in years
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"sl:{active_year}:0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def owner_choice_keyboard(candidates: list[tuple[str, str, int]]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{name[:26]} ({cnt} сообщ.)",
                callback_data=f"own:{idx}",
            )
        ]
        for idx, (_sid, name, cnt) in enumerate(candidates)
    ]
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="own:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def delete_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить всё", callback_data="act:del_yes"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="act:del_no"),
            ]
        ]
    )


def mtproto_method_keyboard(is_authorized: bool, default_year: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if is_authorized:
        rows.append(
            [InlineKeyboardButton(text=f"🚀 Собрать итоги за {default_year} год", callback_data=f"mtp:sync:{default_year}")]
        )
        rows.append(
            [InlineKeyboardButton(text=f"📅 Собрать за {default_year - 1} год", callback_data=f"mtp:sync:{default_year - 1}")]
        )
        rows.append([InlineKeyboardButton(text="🚪 Выйти из аккаунта (/logout)", callback_data="mtp:logout")])
    else:
        rows.append([InlineKeyboardButton(text="📱 Войти по QR-коду (быстрее)", callback_data="mtp:qr")])
        rows.append([InlineKeyboardButton(text="☎️ Войти по номеру телефона", callback_data="mtp:phone")])
    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="act:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
