"""Smoke tests for bot dispatcher, keyboards, and handlers."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import CallbackQuery, User

from tg_wrapped.bot.app import create_dispatcher
from tg_wrapped.bot.handlers.upload import cb_demo
from tg_wrapped.config import Settings
from tg_wrapped.storage.repository import ReportRepository


def test_create_dispatcher_registers_all_routers(tmp_path: Path) -> None:
    settings = Settings(bot_token="123456:TEST", data_dir=tmp_path)
    repo = ReportRepository(tmp_path / "bot.db")
    dp = create_dispatcher(settings, repo)
    router_names = [r.name for r in dp.sub_routers]
    assert router_names == ["start", "upload", "report", "mtproto"]


async def test_demo_callback_generates_and_saves_report(tmp_path: Path) -> None:
    settings = Settings(bot_token="123456:TEST", data_dir=tmp_path, default_year=2026)
    repo = ReportRepository(tmp_path / "demo.db")
    await repo.init()

    status_msg = MagicMock()
    status_msg.edit_text = AsyncMock()

    callback = MagicMock(spec=CallbackQuery)
    callback.from_user = MagicMock(spec=User)
    callback.from_user.id = 777
    callback.answer = AsyncMock()
    callback.message = MagicMock()
    callback.message.answer = AsyncMock(return_value=status_msg)

    await cb_demo(callback, settings, repo)

    callback.answer.assert_awaited_once()
    status_msg.edit_text.assert_awaited_once()
    saved = await repo.get_report(777, year=2026)
    assert saved is not None
    assert saved.my_messages > 1000
