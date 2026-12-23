"""Handlers for slide navigation, year switching, and PNG cards export."""

from __future__ import annotations

import asyncio

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, CallbackQuery, InputMediaPhoto

from tg_wrapped.bot.keyboards import (
    slide_keyboard,
    year_picker_keyboard,
)
from tg_wrapped.rendering.cards import render_all_cards
from tg_wrapped.rendering.text_slides import render_slide
from tg_wrapped.storage.repository import ReportRepository

router = Router(name="report")


async def _safe_edit(callback: CallbackQuery, text: str, reply_markup: object) -> None:
    if callback.message is None:
        return
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup)  # type: ignore[arg-type]
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


@router.callback_query(F.data.startswith("sl:"))
async def cb_slide(callback: CallbackQuery, repo: ReportRepository) -> None:
    await callback.answer()
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        return
    try:
        year = int(parts[1])
        slide_idx = int(parts[2])
    except ValueError:
        return

    uid = callback.from_user.id
    report = await repo.get_report(uid, year=year)
    if report is None:
        if callback.message:
            await callback.message.answer("Отчёт не найден. Загрузи экспорт или запусти /demo.")
        return
    years = await repo.list_years(uid)
    await _safe_edit(callback, render_slide(report, slide_idx), slide_keyboard(report, slide_idx, years))


@router.callback_query(F.data == "yr_menu")
async def cb_year_menu(callback: CallbackQuery, repo: ReportRepository) -> None:
    await callback.answer()
    uid = callback.from_user.id
    years = await repo.list_years(uid)
    report = await repo.get_report(uid)
    if not years or report is None:
        return
    await _safe_edit(
        callback,
        "📅 <b>Выбери год для просмотра итогов:</b>",
        year_picker_keyboard(years, report.year),
    )


@router.callback_query(F.data.startswith("yr:"))
async def cb_year_select(callback: CallbackQuery, repo: ReportRepository) -> None:
    await callback.answer()
    try:
        year = int((callback.data or "").split(":", 1)[1])
    except ValueError:
        return
    uid = callback.from_user.id
    report = await repo.get_report(uid, year=year)
    if report is None:
        return
    await repo.set_active_year(uid, year)
    years = await repo.list_years(uid)
    await _safe_edit(
        callback,
        render_slide(report, 0),
        slide_keyboard(report, 0, years),
    )


@router.callback_query(F.data.startswith("act:cards:"))
async def cb_send_cards(callback: CallbackQuery, repo: ReportRepository) -> None:
    if callback.message is None:
        await callback.answer()
        return
    try:
        year = int((callback.data or "").split(":")[2])
    except (ValueError, IndexError):
        await callback.answer()
        return

    report = await repo.get_report(callback.from_user.id, year=year)
    if report is None:
        await callback.answer("Отчёт не найден.", show_alert=True)
        return

    await callback.answer("Рисую 5 карточек...")
    cards = await asyncio.to_thread(render_all_cards, report)
    media = []
    for idx, (fname, png_bytes) in enumerate(cards):
        caption = f"🖼 <b>Telegram Wrapped {report.year}</b> — карточки для Stories" if idx == 0 else None
        media.append(
            InputMediaPhoto(
                media=BufferedInputFile(png_bytes, filename=fname),
                caption=caption,
            )
        )
    await callback.message.answer_media_group(media=media)
