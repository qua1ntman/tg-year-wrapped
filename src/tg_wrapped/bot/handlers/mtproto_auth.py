"""Handlers for optional Telethon MTProto direct sync (QR + Phone/Code/2FA + /logout)."""

from __future__ import annotations

import asyncio
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from tg_wrapped.bot.keyboards import mtproto_method_keyboard, slide_keyboard
from tg_wrapped.bot.states import MTProtoStates
from tg_wrapped.config import Settings
from tg_wrapped.rendering.text_slides import render_slide
from tg_wrapped.sources.mtproto import MTProtoError
from tg_wrapped.storage.repository import ReportRepository

router = Router(name="mtproto")


async def _run_mtproto_collection(
    status_msg: Message,
    user_id: int,
    year: int,
    mtproto_service: Any,
    repo: ReportRepository,
) -> None:
    last_text = ""

    async def progress(text: str) -> None:
        nonlocal last_text
        if text == last_text:
            return
        last_text = text
        try:
            await status_msg.edit_text(text)
        except Exception:
            pass

    try:
        result = await mtproto_service.collect_year_report(
            user_id=user_id,
            target_year=year,
            progress_cb=progress,
        )
    except MTProtoError as exc:
        await status_msg.edit_text(f"❌ {exc}")
        return
    except Exception as exc:
        await status_msg.edit_text(f"❌ Ошибка синхронизации: {exc}")
        return

    if not result.reports:
        await status_msg.edit_text(f"😕 За {year} год сообщений в личных и групповых чатах не найдено.")
        return

    active_year = await repo.save_multi_year(user_id, result)
    assert active_year is not None
    report = result.reports[active_year]
    years = await repo.list_years(user_id)
    await status_msg.edit_text(
        render_slide(report, 0),
        reply_markup=slide_keyboard(report, 0, years),
    )


@router.callback_query(F.data == "act:mtproto")
async def cb_mtproto_entry(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    mtproto_service: Any = None,
) -> None:
    await callback.answer()
    await state.clear()
    if callback.message is None:
        return
    if not settings.mtproto_enabled or mtproto_service is None:
        await callback.message.answer(
            "🔐 Прямая синхронизация через MTProto не настроена.\n"
            "Задайте <code>TELEGRAM_API_ID</code> и <code>TELEGRAM_API_HASH</code> в <code>.env</code> "
            "или просто отправьте файл <code>result.json</code> / <code>.zip</code>."
        )
        return

    is_auth = await mtproto_service.is_authorized(callback.from_user.id)
    text = (
        "🔐 <b>Прямая синхронизация через Telegram (MTProto)</b>\n\n"
        + (
            "✅ Твоя сессия уже подключена. Выбери год для анализа:"
            if is_auth
            else "Выбери удобный способ входа (мы не храним пароль и читаем историю только для подсчёта итогов):"
        )
    )
    await callback.message.answer(
        text,
        reply_markup=mtproto_method_keyboard(is_auth, settings.default_year),
    )


@router.callback_query(F.data == "mtp:qr")
async def cb_mtp_qr(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
    mtproto_service: Any = None,
) -> None:
    await callback.answer()
    if callback.message is None or mtproto_service is None:
        return
    uid = callback.from_user.id
    try:
        qr_bytes, _ = await mtproto_service.start_qr_login(uid)
    except MTProtoError as exc:
        if str(exc) == "ALREADY_AUTHORIZED":
            status = await callback.message.answer("🔄 Сессия активна, начинаю сбор итогов...")
            await _run_mtproto_collection(status, uid, settings.default_year, mtproto_service, repo)
            return
        await callback.message.answer(f"❌ {exc}")
        return

    qr_msg = await callback.message.answer_photo(
        photo=BufferedInputFile(qr_bytes, filename="telegram_qr_login.png"),
        caption=(
            "📱 <b>Отсканируй QR-код в Telegram:</b>\n"
            "Настройки → Устройства → Подключить устройство.\n"
            "<i>Код действует ~90 секунд.</i>"
        ),
    )

    try:
        outcome = await mtproto_service.wait_qr_login(uid, timeout=90.0)
    except MTProtoError as exc:
        await callback.message.answer(f"❌ {exc}")
        return
    finally:
        try:
            await qr_msg.delete()
        except Exception:
            pass

    if outcome == "2fa_required":
        await state.set_state(MTProtoStates.waiting_password)
        await callback.message.answer(
            "🔑 Включена двухфакторная аутентификация (облачный пароль).\n"
            "Отправь облачный пароль ответным сообщением — я сразу его удалю из чата после проверки."
        )
        return

    status = await callback.message.answer("✅ Вход выполнен! Начинаю анализ переписок...")
    await _run_mtproto_collection(status, uid, settings.default_year, mtproto_service, repo)


@router.callback_query(F.data == "mtp:phone")
async def cb_mtp_phone(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if callback.message is None:
        return
    await state.set_state(MTProtoStates.waiting_phone)
    await callback.message.answer(
        "☎️ Введи номер телефона в международном формате (например: <code>+79991234567</code>):"
    )


@router.message(MTProtoStates.waiting_phone)
async def msg_mtp_phone(
    message: Message,
    state: FSMContext,
    mtproto_service: Any = None,
) -> None:
    if message.from_user is None or not message.text or mtproto_service is None:
        return
    try:
        await mtproto_service.send_phone_code(message.from_user.id, message.text)
    except MTProtoError as exc:
        await message.answer(f"❌ {exc}")
        return
    await state.set_state(MTProtoStates.waiting_code)
    await message.answer(
        "📩 Код подтверждения отправлен в Telegram.\n"
        "Введи его сюда (для безопасности можно с пробелами или дефисами, например: <code>12-345</code>):"
    )


@router.message(MTProtoStates.waiting_code)
async def msg_mtp_code(
    message: Message,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
    mtproto_service: Any = None,
) -> None:
    if message.from_user is None or not message.text or mtproto_service is None:
        return
    uid = message.from_user.id
    try:
        outcome = await mtproto_service.sign_in_code(uid, message.text)
    except MTProtoError as exc:
        await message.answer(f"❌ {exc}")
        return

    if outcome == "2fa_required":
        await state.set_state(MTProtoStates.waiting_password)
        await message.answer(
            "🔑 Введи облачный пароль (2FA). Сообщение будет немедленно удалено после проверки:"
        )
        return

    await state.clear()
    status = await message.answer("✅ Вход выполнен! Запускаю сбор переписок...")
    await _run_mtproto_collection(status, uid, settings.default_year, mtproto_service, repo)


@router.message(MTProtoStates.waiting_password)
async def msg_mtp_password(
    message: Message,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
    mtproto_service: Any = None,
) -> None:
    if message.from_user is None or not message.text or mtproto_service is None:
        return
    password = message.text
    try:
        await message.delete()
    except Exception:
        pass

    uid = message.from_user.id
    try:
        await mtproto_service.sign_in_password(uid, password)
    except MTProtoError as exc:
        await message.answer(f"❌ {exc}\nПопробуй ещё раз или /start для отмены.")
        return

    await state.clear()
    status = await message.answer("✅ Пароль принят! Начинаю анализ переписок...")
    await _run_mtproto_collection(status, uid, settings.default_year, mtproto_service, repo)


@router.callback_query(F.data.startswith("mtp:sync:"))
async def cb_mtp_sync(
    callback: CallbackQuery,
    repo: ReportRepository,
    mtproto_service: Any = None,
) -> None:
    await callback.answer()
    if callback.message is None or mtproto_service is None:
        return
    try:
        year = int((callback.data or "").split(":")[2])
    except (ValueError, IndexError):
        return
    status = await callback.message.answer(f"🔄 Начинаю синхронизацию за {year} год...")
    await _run_mtproto_collection(status, callback.from_user.id, year, mtproto_service, repo)


@router.message(Command("logout"))
async def cmd_logout(message: Message, state: FSMContext, mtproto_service: Any = None) -> None:
    await state.clear()
    if message.from_user is None:
        return
    if mtproto_service is None:
        await message.answer("MTProto-синхронизация не используется — активной сессии нет.")
        return
    removed = await mtproto_service.logout_and_delete(message.from_user.id)
    if removed:
        await message.answer("🚪 Выход выполнен, файл MTProto-сессии удалён.")
    else:
        await message.answer("Активная MTProto-сессия не найдена.")


@router.callback_query(F.data == "mtp:logout")
async def cb_mtp_logout(callback: CallbackQuery, state: FSMContext, mtproto_service: Any = None) -> None:
    await callback.answer()
    await state.clear()
    if callback.message is None:
        return
    if mtproto_service is None:
        return
    await mtproto_service.logout_and_delete(callback.from_user.id)
    await callback.message.edit_text("🚪 Выход выполнен, файл MTProto-сессии удалён.")
