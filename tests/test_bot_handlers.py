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


def test_webapp_reply_and_browser_url_keyboards() -> None:
    from tg_wrapped.bot.keyboards import main_menu_keyboard, webapp_reply_keyboard

    url = "https://qua1ntman.github.io/tg-year-wrapped/"
    kb = main_menu_keyboard(mtproto_enabled=False, has_report=False, webapp_url=url)
    assert kb.inline_keyboard[0][0].web_app is not None
    assert kb.inline_keyboard[0][0].web_app.url == url
    assert kb.inline_keyboard[1][0].url == url

    rkb = webapp_reply_keyboard(url)
    assert rkb is not None
    assert rkb.keyboard[0][0].web_app is not None
    assert rkb.keyboard[0][0].web_app.url == url
    assert webapp_reply_keyboard("http://127.0.0.1:8088") is None


async def test_handle_web_app_data_saves_and_replies_slide(tmp_path: Path) -> None:
    import json
    from aiogram.types import Message, WebAppData
    from tg_wrapped.bot.handlers.upload import handle_web_app_data

    repo = ReportRepository(tmp_path / "wad.db")
    await repo.init()

    compact = json.dumps(
        {
            "v": 1,
            "y": 2026,
            "ta": 120,
            "mm": 65,
            "im": 55,
            "ac": 2,
            "pc": 2,
            "tw": 480,
            "tc": 2600,
            "ad": 30,
            "ms": 10,
            "h": [0] * 20 + [20, 25, 15, 5],
            "wd": [10, 10, 10, 10, 10, 8, 7],
            "mo": [5] * 11 + [10],
            "w": [["кофе", 12]],
            "ch": [["Маша", "p", 40, 35, 75, "кофе", 12, 5, 3, 2, 120, 90]],
        },
        ensure_ascii=False,
    )

    msg = MagicMock(spec=Message)
    msg.from_user = MagicMock(spec=User)
    msg.from_user.id = 888
    msg.from_user.full_name = "Тест Пользователь"
    msg.from_user.username = "test_user"
    msg.web_app_data = MagicMock(spec=WebAppData)
    msg.web_app_data.data = compact
    msg.answer = AsyncMock()

    await handle_web_app_data(msg, repo)

    msg.answer.assert_awaited_once()
    saved = await repo.get_report(888, year=2026)
    assert saved is not None
    assert saved.source_kind == "webapp_send_data"
    assert saved.my_messages == 65
    assert saved.top_chat_by_me is not None
    assert saved.top_chat_by_me.title == "Маша"
