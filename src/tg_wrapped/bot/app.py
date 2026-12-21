"""Telegram bot application factory and polling runner."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonCommands

from tg_wrapped.bot.handlers import donate, mtproto_auth, report, start, upload
from tg_wrapped.config import Settings
from tg_wrapped.storage.repository import ReportRepository

logger = logging.getLogger(__name__)


def create_bot(settings: Settings) -> Bot:
    """Create aiogram Bot instance with HTML parse mode and optional local Bot API server."""
    session = None
    if settings.local_bot_api_url:
        api = TelegramAPIServer.from_base(settings.local_bot_api_url)
        session = AiohttpSession(api=api)

    return Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher(settings: Settings, repo: ReportRepository) -> Dispatcher:
    """Create Dispatcher with all routers and injected dependencies."""
    dp = Dispatcher(storage=MemoryStorage())
    dp.workflow_data["settings"] = settings
    dp.workflow_data["repo"] = repo

    mtproto_service = None
    if settings.mtproto_enabled and settings.telegram_api_id and settings.telegram_api_hash:
        try:
            from tg_wrapped.sources.mtproto import TELETHON_AVAILABLE, MTProtoSyncService

            if TELETHON_AVAILABLE:
                mtproto_service = MTProtoSyncService(
                    api_id=settings.telegram_api_id,
                    api_hash=settings.telegram_api_hash,
                    sessions_dir=settings.sessions_dir,
                )
        except Exception as exc:
            logger.warning("Failed to initialize MTProtoSyncService: %s", exc)

    dp.workflow_data["mtproto_service"] = mtproto_service

    dp.include_router(start.router)
    dp.include_router(upload.router)
    dp.include_router(report.router)
    dp.include_router(mtproto_auth.router)
    dp.include_router(donate.router)
    return dp


async def _set_commands(bot: Bot, mtproto_enabled: bool = False) -> None:
    commands = [
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="demo", description="Посмотреть демо-итоги года"),
        BotCommand(command="report", description="Открыть последний отчёт"),
        BotCommand(command="export_help", description="Как выгрузить переписки (JSON/ZIP)"),
        BotCommand(command="donate", description="Поддержать проект"),
        BotCommand(command="privacy", description="Приватность и хранение данных"),
        BotCommand(command="delete_data", description="Удалить все мои данные"),
    ]
    if mtproto_enabled:
        commands.append(BotCommand(command="logout", description="Выйти из MTProto-сессии"))
    await bot.set_my_commands(commands)


def _build_bot_description(mtproto_enabled: bool = False) -> str:
    """First-open bot description shown before clicking Start (<= 512 chars)."""
    lines = [
        "Персональные «Итоги года в Telegram»: 8 интерактивных слайдов, "
        "5 карточек для Stories и календарь активности.",
        "",
        "Доступные команды:",
        "/start — главное меню и быстрый старт",
        "/demo — посмотреть демо-итоги года",
        "/report — открыть последний отчёт",
        "/export_help — как выгрузить переписки (JSON/ZIP)",
        "/donate — поддержать проект",
        "/privacy — приватность и хранение данных",
        "/delete_data — удалить все сохранённые данные",
    ]
    if mtproto_enabled:
        lines.append("/logout — выйти из MTProto-сессии")
    return "\n".join(lines)


async def configure_bot_menu_and_description(bot: Bot, settings: Settings) -> None:
    """Register bot commands, reset chat menu button to commands, and set description."""
    await _set_commands(bot, mtproto_enabled=settings.mtproto_enabled)
    try:
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    except Exception as exc:
        logger.warning("Failed to set commands chat menu button: %s", exc)
    try:
        await bot.set_my_description(
            description=_build_bot_description(mtproto_enabled=settings.mtproto_enabled)
        )
    except Exception as exc:
        logger.warning("Failed to set bot description: %s", exc)


async def run_bot(settings: Settings) -> None:
    """Initialize database, optional Mini App server, and start long polling."""
    settings.ensure_dirs()
    repo = ReportRepository(settings.db_path)
    await repo.init()

    bot = create_bot(settings)
    dp = create_dispatcher(settings, repo)

    await configure_bot_menu_and_description(bot, settings)

    webapp_runner = None
    if settings.webapp_enabled:
        from tg_wrapped.webapp.server import start_webapp_runner

        webapp_runner = await start_webapp_runner(settings, repo, bot=bot)

    logger.info("Starting Telegram Year Wrapped bot...")
    try:
        await dp.start_polling(bot)
    finally:
        if webapp_runner is not None:
            await webapp_runner.cleanup()
        await bot.session.close()
