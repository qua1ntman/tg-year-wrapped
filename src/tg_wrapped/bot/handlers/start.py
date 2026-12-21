"""Start, help, export instructions, privacy, and data deletion handlers."""

from __future__ import annotations

from typing import Any

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from tg_wrapped.bot.keyboards import (
    delete_confirm_keyboard,
    main_menu_keyboard,
    slide_keyboard,
    webapp_reply_keyboard,
)
from tg_wrapped.config import Settings
from tg_wrapped.rendering.text_slides import render_slide
from tg_wrapped.storage.repository import ReportRepository

router = Router(name="start")

_START_TEXT = (
    "👋 <b>Привет! Я бот «Итоги года в Telegram».</b>\n\n"
    "Я превращаю твою переписку за год в персональный отчёт с 8 интерактивными слайдами, "
    "5 карточками для Stories и календарём активности:\n"
    "• главное слово года, любимые фразы, стиль смеха и словарный запас;\n"
    "• чат №1, баланс 50/50, кто пишет первым и ночной собеседник;\n"
    "• биоритмы по часам и месяцам, хронотип и рекордный «День Х»;\n"
    "• голосовые подкасты, стикеры, скорость ответа, ссылки и твой архетип года.\n\n"
    "<b>Как передать переписки?</b>\n"
    "{webapp_note}"
    "1️⃣ <b>Самый безопасный способ:</b> пришли сюда файл <code>result.json</code> или "
    "<code>.zip</code> с экспортом из Telegram Desktop.\n"
    "2️⃣ <b>Хочешь просто посмотреть?</b> Нажми кнопку ниже или команду /demo.\n"
    "{mtproto_note}"
    "\n📋 <b>Доступные команды:</b>\n"
    "{commands_block}"
)

_QUICK_LAUNCH_POINTER = (
    "👇 <b>Кнопка быстрого запуска:</b> нажми «✨ Посчитать итоги (Mini App)» внизу — "
    "после расчёта на устройстве можно отправить итоги прямо в этот чат и получить "
    "5 PNG-карточек и HTML-отчёт как обычные фото и файл."
)


def _build_export_help_text(webapp_url: str | None) -> str:
    """Build export instructions pointing to the bottom Reply WebApp button when enabled."""
    if webapp_url:
        step5 = (
            "5. Открой наш <b>Mini App</b> кнопкой <b>«✨ Посчитать итоги (Mini App)»</b> "
            "внизу экрана — он прямо на твоём устройстве посчитает итоги за нужный год "
            "и отправит результат в чат. Или сожми <code>result.json</code> в <b>.zip</b> вручную и пришли сюда."
        )
        pointer_block = f"\n\n{_QUICK_LAUNCH_POINTER}"
    else:
        step5 = (
            "5. Сожми <code>result.json</code> в <b>.zip</b> и пришли файл сюда "
            "(можно отправить и обычный <code>result.json</code> до 20 МБ)."
        )
        pointer_block = ""

    return (
        "📖 <b>Как выгрузить переписки из Telegram Desktop</b>\n\n"
        "1. Открой <b>Telegram Desktop</b> на компьютере.\n"
        "2. Зайди в <b>Настройки → Продвинутые → Экспорт данных из Telegram</b> "
        "(<i>Settings → Advanced → Export Telegram data</i>).\n"
        "3. Отметь нужные разделы (личные чаты, приватные группы). Медиа можно <b>отключить</b>, "
        "чтобы файл весил мало и выгрузился за минуту.\n"
        "4. Внизу в пункте <b>Формат</b> выбери <b>JSON</b> (не HTML!).\n"
        f"{step5}\n\n"
        "💡 <i>Если экспорт огромный даже в ZIP: используй локальный CLI "
        "<code>tg-wrapped analyze result.json</code> на своём ПК.</i>"
        f"{pointer_block}"
    )

_PRIVACY_TEXT = (
    "🔒 <b>Приватность и безопасность данных</b>\n\n"
    "• Загруженный файл <code>result.json</code> / <code>.zip</code> обрабатывается в потоковом "
    "режиме и <b>удаляется сразу после подсчёта цифр</b> — тексты твоих сообщений нигде не хранятся.\n"
    "• В базе данных сохраняются только агрегированные итоги (счётчики, топ-слова, графики), "
    "чтобы ты мог листать слайды и скачивать карточки.\n"
    "• В любой момент выполни /delete_data — я полностью удалю все твои сохранённые отчёты.\n"
    "• Если использовался вход через MTProto — команда /logout завершит сессию в Telegram и удалит файл сессии."
)


async def _send_home(target: Message | CallbackQuery, settings: Settings, repo: ReportRepository, user_id: int) -> None:
    has_report = (await repo.get_report(user_id)) is not None
    webapp_url = settings.webapp_url if settings.webapp_public_https else None
    webapp_note = (
        "✨ <b>Удобнее всего (Mini App):</b> нажми кнопку «✨ Посчитать итоги (Mini App)» внизу — "
        "расчёт пройдёт 100% на твоём устройстве, а карточки и отчёт прилетят прямо в этот чат.\n"
        if webapp_url
        else ""
    )
    mtproto_note = (
        "3️⃣ <b>Прямая синхронизация:</b> включена — можешь авторизоваться через MTProto кнопкой ниже.\n"
        if settings.mtproto_enabled
        else ""
    )
    commands_lines = [
        "/start — главное меню",
        "/demo — демо-итоги года",
        "/report — открыть последний отчёт",
        "/export_help — как выгрузить переписки (JSON/ZIP)",
    ]
    if settings.donate_enabled:
        commands_lines.append("/donate — поддержать проект")
    commands_lines.extend(
        [
            "/privacy — приватность и хранение данных",
            "/delete_data — удалить все сохранённые данные",
        ]
    )
    if settings.mtproto_enabled:
        commands_lines.append("/logout — выйти из MTProto-сессии")
    text = _START_TEXT.format(
        webapp_note=webapp_note,
        mtproto_note=mtproto_note,
        commands_block="\n".join(commands_lines),
    )
    kb = main_menu_keyboard(
        mtproto_enabled=settings.mtproto_enabled,
        has_report=has_report,
        webapp_url=webapp_url,
        donate_enabled=settings.donate_enabled,
    )
    if isinstance(target, CallbackQuery) and target.message:
        await target.message.answer(text, reply_markup=kb)
    elif isinstance(target, Message):
        await target.answer(text, reply_markup=kb)
        reply_kb = webapp_reply_keyboard(webapp_url)
        if reply_kb is not None:
            await target.answer(_QUICK_LAUNCH_POINTER, reply_markup=reply_kb)


@router.message(Command("start", "help"))
async def cmd_start(
    message: Message,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    await state.clear()
    if message.from_user is None:
        return
    await _send_home(message, settings, repo, message.from_user.id)


@router.callback_query(F.data == "act:home")
async def cb_home(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    await callback.answer()
    await state.clear()
    await _send_home(callback, settings, repo, callback.from_user.id)


@router.message(Command("export_help"))
async def cmd_export_help(message: Message, settings: Settings) -> None:
    webapp_url = settings.webapp_url if settings.webapp_public_https else None
    await message.answer(
        _build_export_help_text(webapp_url),
        reply_markup=webapp_reply_keyboard(webapp_url),
    )


@router.callback_query(F.data == "act:export_help")
async def cb_export_help(callback: CallbackQuery, settings: Settings) -> None:
    await callback.answer()
    if callback.message:
        webapp_url = settings.webapp_url if settings.webapp_public_https else None
        await callback.message.answer(
            _build_export_help_text(webapp_url),
            reply_markup=webapp_reply_keyboard(webapp_url),
        )


@router.message(Command("privacy"))
async def cmd_privacy(message: Message) -> None:
    await message.answer(_PRIVACY_TEXT)


@router.message(Command("report"))
async def cmd_report(message: Message, repo: ReportRepository) -> None:
    if message.from_user is None:
        return
    uid = message.from_user.id
    report = await repo.get_report(uid)
    if report is None:
        await message.answer(
            "У тебя пока нет готового отчёта. Пришли файл <code>result.json</code> / <code>.zip</code> "
            "или запусти /demo!"
        )
        return
    years = await repo.list_years(uid)
    await message.answer(
        render_slide(report, 0),
        reply_markup=slide_keyboard(report, 0, years),
    )


@router.callback_query(F.data == "act:open_report")
async def cb_open_report(callback: CallbackQuery, repo: ReportRepository) -> None:
    await callback.answer()
    uid = callback.from_user.id
    report = await repo.get_report(uid)
    if callback.message is None:
        return
    if report is None:
        await callback.message.answer("Отчёт не найден. Загрузи экспорт или запусти /demo.")
        return
    years = await repo.list_years(uid)
    await callback.message.answer(
        render_slide(report, 0),
        reply_markup=slide_keyboard(report, 0, years),
    )


@router.message(Command("delete_data"))
async def cmd_delete_data(message: Message) -> None:
    await message.answer(
        "🗑 Точно удалить все твои сохранённые итоги года из базы бота?",
        reply_markup=delete_confirm_keyboard(),
    )


@router.callback_query(F.data == "act:del_ask")
async def cb_del_ask(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "🗑 Точно удалить все твои сохранённые итоги года из базы бота?",
            reply_markup=delete_confirm_keyboard(),
        )


@router.callback_query(F.data == "act:del_yes")
async def cb_del_yes(
    callback: CallbackQuery,
    repo: ReportRepository,
    mtproto_service: Any = None,
) -> None:
    await callback.answer("Данные удалены")
    uid = callback.from_user.id
    deleted = await repo.delete_user_data(uid)
    if mtproto_service is not None:
        try:
            await mtproto_service.logout_and_delete(uid)
        except Exception:
            pass
    if callback.message:
        await callback.message.edit_text(
            f"✅ Готово! Удалено отчётов: <b>{deleted}</b>. Все данные очищены."
        )


@router.callback_query(F.data == "act:del_no")
async def cb_del_no(callback: CallbackQuery) -> None:
    await callback.answer("Отменено")
    if callback.message:
        await callback.message.edit_text("Удаление отменено — твои итоги на месте.")
