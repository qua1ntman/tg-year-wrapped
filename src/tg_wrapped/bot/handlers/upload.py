"""Handlers for /demo and Telegram Desktop JSON/ZIP export uploads."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.bot.keyboards import owner_choice_keyboard, slide_keyboard
from tg_wrapped.bot.states import UploadStates
from tg_wrapped.config import Settings
from tg_wrapped.models import MultiYearResult
from tg_wrapped.rendering.text_slides import render_slide
from tg_wrapped.sources.demo import iter_demo_chats
from tg_wrapped.sources.telegram_export import (
    ExportValidationError,
    inspect_export_metadata,
    iter_telegram_export,
)
from tg_wrapped.storage.repository import ReportRepository
from tg_wrapped.webapp.compact import CompactReportError, decode_compact_webapp_report

router = Router(name="upload")


def _run_demo_analysis(year: int) -> MultiYearResult:
    return analyze_stream(
        iter_demo_chats(year=year),
        target_year=year,
        max_years=1,
        owner_id="user100001",
        owner_name="Алексей (Демо)",
        source_kind="demo",
    )


def _run_export_analysis(
    file_path: Path,
    owner_id: str | None,
    owner_name: str | None,
    settings: Settings,
) -> MultiYearResult:
    chats = iter_telegram_export(
        file_path,
        owner_id=owner_id,
        owner_name=owner_name,
        max_uncompressed_bytes=settings.max_uncompressed_bytes,
    )
    return analyze_stream(
        chats,
        target_year=None,
        max_years=settings.max_years_per_import,
        owner_id=owner_id,
        owner_name=owner_name,
        source_kind="export",
    )


async def _send_demo(target: Message | CallbackQuery, settings: Settings, repo: ReportRepository, user_id: int) -> None:
    msg_obj = target.message if isinstance(target, CallbackQuery) else target
    if msg_obj is None:
        return
    status = await msg_obj.answer("🎭 Генерирую демонстрационные итоги года...")
    result = await asyncio.to_thread(_run_demo_analysis, settings.default_year)
    active_year = await repo.save_multi_year(user_id, result)
    if active_year is None:
        await status.edit_text("Не удалось сформировать демо-отчёт.")
        return
    report = result.reports[active_year]
    years = await repo.list_years(user_id)
    await status.edit_text(
        render_slide(report, 0),
        reply_markup=slide_keyboard(report, 0, years),
    )


@router.message(Command("demo"))
async def cmd_demo(message: Message, settings: Settings, repo: ReportRepository) -> None:
    if message.from_user is None:
        return
    await _send_demo(message, settings, repo, message.from_user.id)


@router.callback_query(F.data == "act:demo")
async def cb_demo(callback: CallbackQuery, settings: Settings, repo: ReportRepository) -> None:
    await callback.answer("Запускаю демо-режим...")
    await _send_demo(callback, settings, repo, callback.from_user.id)


async def _finalize_export_file(
    status_msg: Message,
    file_path: Path,
    owner_id: str | None,
    owner_name: str | None,
    user_id: int,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    try:
        result = await asyncio.to_thread(
            _run_export_analysis, file_path, owner_id, owner_name, settings
        )
    except ExportValidationError as exc:
        await status_msg.edit_text(f"❌ <b>Не удалось прочитать файл:</b> {exc}")
        return
    except Exception:
        await status_msg.edit_text(
            "❌ Произошла ошибка при разборе экспорта. Убедитесь, что это JSON-экспорт из Telegram Desktop."
        )
        return
    finally:
        file_path.unlink(missing_ok=True)

    if not result.reports:
        await status_msg.edit_text(
            "😕 В этом экспорте не найдено сообщений в личных или групповых чатах."
        )
        return

    active_year = await repo.save_multi_year(user_id, result)
    assert active_year is not None
    report = result.reports[active_year]
    years = await repo.list_years(user_id)
    await status_msg.edit_text(
        render_slide(report, 0),
        reply_markup=slide_keyboard(report, 0, years),
    )


@router.message(F.document)
async def handle_document_upload(
    message: Message,
    bot: Bot,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    if message.from_user is None or message.document is None:
        return
    doc = message.document
    filename = (doc.file_name or "export").lower()

    if not (filename.endswith(".json") or filename.endswith(".zip")):
        await message.answer(
            "📄 Пожалуйста, пришли файл с расширением <code>.json</code> (обычно <code>result.json</code>) "
            "или <code>.zip</code>-архив с ним. Подробнее: /export_help"
        )
        return

    if doc.file_size and doc.file_size > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // (1024 * 1024)
        await message.answer(
            f"⚠️ Файл слишком большой для Telegram Bot API ({doc.file_size / (1024 * 1024):.1f} МБ при лимите {limit_mb} МБ).\n\n"
            "💡 <b>Что сделать:</b>\n"
            "1. Если это <code>result.json</code> — сожми его в <b>.zip</b> (размер уменьшится в 10–15 раз).\n"
            "2. Или проанализируй локально через CLI: <code>tg-wrapped analyze result.json</code>."
        )
        return

    settings.ensure_dirs()
    suffix = ".zip" if filename.endswith(".zip") else ".json"
    temp_path = settings.temp_dir / f"upload_{message.from_user.id}_{uuid.uuid4().hex}{suffix}"

    status = await message.answer("⏳ Скачиваю и проверяю экспорт...")
    try:
        await bot.download(doc, destination=temp_path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        await status.edit_text(
            "❌ Не удалось скачать файл с серверов Telegram. "
            "Попробуй сжать JSON в .zip и отправить ещё раз."
        )
        return

    try:
        preview = await asyncio.to_thread(
            inspect_export_metadata, temp_path, settings.max_uncompressed_bytes
        )
    except ExportValidationError as exc:
        temp_path.unlink(missing_ok=True)
        await status.edit_text(f"❌ {exc}")
        return
    except Exception:
        temp_path.unlink(missing_ok=True)
        await status.edit_text("❌ Не удалось прочитать структуру JSON-файла.")
        return

    if preview.owner_id is None and preview.candidate_senders:
        await state.set_state(UploadStates.choosing_owner)
        await state.update_data(
            pending_file=str(temp_path),
            candidates=preview.candidate_senders,
        )
        await status.edit_text(
            "🤔 Это экспорт отдельного чата, где не указан владелец профиля.\n"
            "<b>Выбери, кто из участников — это ты:</b>",
            reply_markup=owner_choice_keyboard(preview.candidate_senders),
        )
        return

    await status.edit_text("⚙️ Считаю метрики, словарь и биоритмы... Это займёт пару секунд.")
    await _finalize_export_file(
        status,
        temp_path,
        preview.owner_id,
        preview.owner_name,
        message.from_user.id,
        settings,
        repo,
    )


@router.callback_query(UploadStates.choosing_owner, F.data.startswith("own:"))
async def cb_choose_owner(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    await callback.answer()
    data = await state.get_data()
    pending_str = data.get("pending_file")
    candidates: list[tuple[str, str, int]] = data.get("candidates") or []
    await state.clear()

    if not pending_str:
        if callback.message:
            await callback.message.edit_text("Сессия загрузки устарела. Отправь файл заново.")
        return

    temp_path = Path(pending_str)
    choice = (callback.data or "").split(":", 1)[1]
    if choice == "cancel":
        temp_path.unlink(missing_ok=True)
        if callback.message:
            await callback.message.edit_text("Загрузка отменена, временный файл удалён.")
        return

    try:
        idx = int(choice)
        owner_id, owner_name, _ = candidates[idx]
    except (ValueError, IndexError):
        temp_path.unlink(missing_ok=True)
        if callback.message:
            await callback.message.edit_text("Некорректный выбор участника. Отправь файл заново.")
        return

    if callback.message is None:
        temp_path.unlink(missing_ok=True)
        return

    await callback.message.edit_text(f"⚙️ Считаю итоги для <b>{owner_name}</b>...")
    await _finalize_export_file(
        callback.message,
        temp_path,
        owner_id,
        owner_name,
        callback.from_user.id,
        settings,
        repo,
    )


@router.message(F.web_app_data)
async def handle_web_app_data(message: Message, repo: ReportRepository) -> None:
    """Receive compact precomputed report sent via Telegram.WebApp.sendData() (no backend server needed)."""
    if message.from_user is None or message.web_app_data is None:
        return
    fallback_name = message.from_user.full_name or message.from_user.username
    try:
        report = decode_compact_webapp_report(
            message.web_app_data.data,
            fallback_owner_name=fallback_name,
        )
    except CompactReportError as exc:
        await message.answer(f"❌ Не удалось принять итоги из Mini App: {exc}")
        return

    uid = message.from_user.id
    result = MultiYearResult(
        reports={report.year: report},
        available_years={report.year: report.total_messages_all},
        owner_id=f"user{uid}",
        owner_name=report.owner_name,
        source_kind="webapp_send_data",
    )
    await repo.save_multi_year(uid, result)
    years = await repo.list_years(uid)
    await message.answer(
        render_slide(report, 0),
        reply_markup=slide_keyboard(report, 0, years),
    )
